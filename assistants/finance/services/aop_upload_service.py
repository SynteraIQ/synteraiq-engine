"""
AOP Upload Processing Service

Handles Excel/CSV file uploads with validation and bulk imports for AOP projects.
"""

import io
import csv
import json
from typing import List, Dict, Any, Optional, Set, Tuple
from uuid import UUID, uuid4
from decimal import Decimal
from datetime import datetime
import time
import logging

import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from core_platform.entities.finance import (
    AOPProject, AOPProjectYear,
    ProjectType, ProjectNature, ProjectPriority, ProjectStatus
)
from core_platform.entities.core import Workspace
from core_platform.data_layer.finance_repository import (
    AOPProjectRepository, AOPProjectYearRepository
)
from core_platform.data_layer.core_repository import WorkspaceRepository
from assistants.finance.schemas.aop_upload_schema import (
    AOPUploadResponse, AOPDashboardMetrics, DepartmentMetrics
)
from assistants.finance.services.finance_config_service import get_finance_config_service

logger = logging.getLogger(__name__)


class AOPUploadService:
    """Service for processing AOP project uploads with validation."""
    
    # Required columns as per Annexure I
    REQUIRED_COLUMNS = {
        'project_name': ['Project Name', 'Name', 'PROJECT_NAME', 'project_name'],
        'department': ['Department', 'Dept', 'DEPARTMENT', 'department', 'Dept Name'],
        'project_no': ['Project No', 'Project Number', 'PROJECT_NO', 'project_no'],
        'type': ['Type', 'Project Type', 'TYPE', 'type'],
        'nature': ['Nature', 'Project Nature', 'NATURE', 'nature'],
        'priority': ['Priority', 'PRIORITY', 'priority'],
        'cost': ['Cost', 'Budget', 'Total Cost', 'COST', 'cost', 'Amount']
    }
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.project_repo = AOPProjectRepository(session)
        self.year_repo = AOPProjectYearRepository(session)
        self.workspace_repo = WorkspaceRepository(session)
        self.finance_config = get_finance_config_service(session)
        self._dept_cache: Dict[str, UUID] = {}
        self._existing_projects: Set[str] = set()
        self._base_currency: Optional[str] = None
    
    async def upload_aop(
        self,
        file: bytes,
        filename: str,
        account_id: UUID,
        user_id: UUID,
        version_note: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Process AOP upload file with validation and duplicate checking.
        
        Args:
            file: File content bytes
            filename: Original filename for format detection
            account_id: Account UUID
            user_id: User UUID performing upload
            version_note: Optional note for this version
            
        Returns:
            Summary dictionary with projects created, skipped, and errors
        """
        start_time = time.time()
        
        # Initialize counters
        projects_created = 0
        projects_skipped = 0
        projects_updated = 0
        errors = []
        
        try:
            # Begin transaction
            async with self.session.begin():
                
                # 0. Get account base currency
                self._base_currency = await self.finance_config.get_base_currency(account_id)
                logger.info(f"Using base currency: {self._base_currency} for account {account_id}")
                
                # 1. Parse Excel/CSV
                logger.info(f"Parsing file: {filename}")
                if filename.lower().endswith('.csv'):
                    rows = await self._parse_csv(file)
                elif filename.lower().endswith(('.xlsx', '.xls')):
                    rows = await self._parse_excel(file)
                else:
                    raise ValueError("Unsupported file format. Use CSV or Excel.")
                
                if not rows:
                    raise ValueError("No data found in uploaded file")
                
                logger.info(f"Parsed {len(rows)} rows from file")
                
                # 2. Load existing projects for duplicate checking
                await self._load_existing_projects(account_id)
                
                # 3. Load department mappings
                await self._load_departments(account_id)
                
                # 4. Get next version number
                version = await self._get_next_version(account_id)
                logger.info(f"Using version number: {version}")
                
                # 5. Validate and process each row
                validated_projects = []
                duplicate_check = set()
                
                for row_num, row in enumerate(rows, start=2):
                    try:
                        # Validate required fields
                        validation_result = self._validate_row(row, row_num)
                        if validation_result['error']:
                            errors.append(validation_result['error'])
                            continue
                        
                        project_data = validation_result['data']
                        
                        # Check for duplicates within file
                        duplicate_key = f"{project_data['name']}_{project_data['dept_name']}"
                        if duplicate_key in duplicate_check:
                            errors.append(f"Row {row_num}: Duplicate project '{project_data['name']}' in department '{project_data['dept_name']}'")
                            projects_skipped += 1
                            continue
                        
                        duplicate_check.add(duplicate_key)
                        
                        # Check for existing projects in database
                        if duplicate_key in self._existing_projects:
                            logger.info(f"Skipping existing project: {duplicate_key}")
                            projects_skipped += 1
                            continue
                        
                        # Map department name to ID
                        dept_id = await self._get_dept_id(project_data['dept_name'], account_id)
                        if not dept_id:
                            errors.append(f"Row {row_num}: Department '{project_data['dept_name']}' not found")
                            continue
                        
                        project_data['dept_id'] = dept_id
                        validated_projects.append(project_data)
                        
                    except Exception as e:
                        errors.append(f"Row {row_num}: {str(e)}")
                        continue
                
                # 6. Create projects and year allocations
                if validated_projects:
                    created_count = await self._bulk_create_projects(
                        validated_projects, 
                        account_id, 
                        version,
                        user_id
                    )
                    projects_created = created_count
                
                # Commit is automatic with session.begin()
                
            # 7. Prepare summary
            processing_time = time.time() - start_time
            
            return {
                'success': len(errors) == 0,
                'version': version,
                'version_note': version_note,
                'projects_created': projects_created,
                'projects_updated': projects_updated,
                'projects_skipped': projects_skipped,
                'total_rows': len(rows),
                'errors': errors,
                'processing_time': processing_time,
                'uploaded_by': str(user_id),
                'uploaded_at': datetime.utcnow().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Upload processing failed: {e}")
            await self.session.rollback()
            return {
                'success': False,
                'error': str(e),
                'errors': [str(e)],
                'projects_created': 0,
                'projects_skipped': 0,
                'processing_time': time.time() - start_time
            }
    
    async def _parse_csv(self, content: bytes) -> List[Dict[str, Any]]:
        """Parse CSV file content."""
        try:
            text_content = content.decode('utf-8-sig')  # Handle BOM
            reader = csv.DictReader(io.StringIO(text_content))
            
            rows = []
            for row in reader:
                # Clean column names and values
                cleaned_row = {}
                for k, v in row.items():
                    if k:
                        key = k.strip()
                        value = v.strip() if v else None
                        cleaned_row[key] = value
                rows.append(cleaned_row)
            
            return rows
            
        except Exception as e:
            raise ValueError(f"Failed to parse CSV: {str(e)}")
    
    async def _parse_excel(self, content: bytes) -> List[Dict[str, Any]]:
        """Parse Excel file content."""
        try:
            df = pd.read_excel(io.BytesIO(content), sheet_name=0)
            
            # Clean column names
            df.columns = df.columns.str.strip()
            
            # Replace NaN with None
            df = df.where(pd.notnull(df), None)
            
            # Convert to list of dicts
            rows = df.to_dict('records')
            
            return rows
            
        except Exception as e:
            raise ValueError(f"Failed to parse Excel: {str(e)}")
    
    def _validate_row(self, row: Dict[str, Any], row_num: int) -> Dict[str, Any]:
        """
        Validate a single row for required fields.
        
        Returns:
            Dict with 'data' (if valid) or 'error' (if invalid)
        """
        result = {'data': None, 'error': None}
        
        # Extract required fields
        project_name = self._get_field(row, self.REQUIRED_COLUMNS['project_name'])
        department = self._get_field(row, self.REQUIRED_COLUMNS['department'])
        project_no = self._get_field(row, self.REQUIRED_COLUMNS['project_no'])
        type_val = self._get_field(row, self.REQUIRED_COLUMNS['type'])
        nature_val = self._get_field(row, self.REQUIRED_COLUMNS['nature'])
        priority_val = self._get_field(row, self.REQUIRED_COLUMNS['priority'])
        cost = self._get_field(row, self.REQUIRED_COLUMNS['cost'])
        
        # Check required fields
        missing_fields = []
        if not project_name:
            missing_fields.append('Project Name')
        if not department:
            missing_fields.append('Department')
        if not cost:
            missing_fields.append('Cost/Budget')
        
        if missing_fields:
            result['error'] = f"Row {row_num}: Missing required fields: {', '.join(missing_fields)}"
            return result
        
        # Validate budget is not null or zero
        try:
            budget_amount = self._parse_amount(cost)
            if budget_amount <= 0:
                result['error'] = f"Row {row_num}: Invalid budget amount (must be > 0)"
                return result
        except:
            result['error'] = f"Row {row_num}: Invalid budget format: {cost}"
            return result
        
        # Generate project number if not provided
        if not project_no:
            project_no = f"AUTO-{uuid4().hex[:8].upper()}"
        
        # Map enums with defaults
        type_enum = self._map_enum_value(type_val, ProjectType, ProjectType.GROWTH)
        nature_enum = self._map_enum_value(nature_val, ProjectNature, ProjectNature.NEW)
        priority_enum = self._map_enum_value(priority_val, ProjectPriority, ProjectPriority.MEDIUM)
        
        # Extract additional fields
        description = self._get_field(row, ['Description', 'Desc', 'description', 'DESC'])
        category = self._get_field(row, ['Category', 'category', 'CATEGORY'])
        wbs_number = self._get_field(row, ['WBS', 'WBS Number', 'wbs_number'])
        
        # Extract year allocations
        years = self._extract_year_allocations(row, budget_amount)
        
        result['data'] = {
            'project_no': project_no,
            'name': project_name,
            'dept_name': department,
            'description': description,
            'type': type_enum,
            'nature': nature_enum,
            'priority': priority_enum,
            'category': category,
            'wbs_number': wbs_number,
            'total_budget': budget_amount,
            'years': years
        }
        
        return result
    
    def _get_field(self, row: Dict, field_names: List[str]) -> Optional[str]:
        """Get field value trying multiple column name variations."""
        for name in field_names:
            value = row.get(name)
            if value is not None and str(value).strip():
                return str(value).strip()
        return None
    
    def _parse_amount(self, value: Any) -> Decimal:
        """Parse amount value to Decimal."""
        if value is None:
            raise ValueError("Amount is None")
        
        # Convert to string and clean
        str_value = str(value).strip()
        
        # Remove currency symbols and formatting
        str_value = str_value.replace('$', '').replace(',', '').replace(' ', '')
        str_value = str_value.replace('₹', '').replace('Rs.', '').replace('Rs', '')
        
        return Decimal(str_value)
    
    def _map_enum_value(self, value: Optional[str], enum_class, default):
        """Map string value to enum."""
        if not value:
            return default.value
        
        value_upper = value.upper()
        
        # Try exact match
        for member in enum_class:
            if member.value.upper() == value_upper:
                return member.value
        
        # Try partial match
        for member in enum_class:
            if member.value.upper() in value_upper or value_upper in member.value.upper():
                return member.value
        
        return default.value
    
    def _extract_year_allocations(self, row: Dict, total_budget: Decimal) -> List[Dict]:
        """
        Extract year allocations from row.
        If no year columns found, create default allocation for current year.
        """
        years = {}
        current_year = datetime.now().year
        
        # Look for year-specific columns
        for key, value in row.items():
            if not key or not value:
                continue
            
            key_upper = str(key).upper()
            
            # Look for fiscal year patterns
            for year in range(current_year, current_year + 7):
                patterns = [
                    f'FY{year}',
                    f'FY_{year}',
                    f'FY-{year}',
                    f'FY{str(year)[2:]}',
                    f'{year}'
                ]
                
                for pattern in patterns:
                    if pattern in key_upper:
                        if year not in years:
                            years[year] = {
                                'fiscal_year': year,
                                'currency': self._base_currency or 'USD',
                                'exchange_rate': Decimal('1.0')
                            }
                        
                        # Determine field type
                        if 'PLANNED' in key_upper or 'PLAN' in key_upper:
                            years[year]['planned'] = self._parse_amount(value)
                        elif 'APPROVED' in key_upper:
                            years[year]['approved'] = self._parse_amount(value)
                        elif 'ACTUAL' in key_upper:
                            years[year]['actuals_till_date'] = self._parse_amount(value)
                        else:
                            years[year]['planned'] = self._parse_amount(value)
                        break
        
        # If no year allocations found, create default for current FY
        if not years:
            years[current_year] = {
                'fiscal_year': current_year,
                'currency': self._base_currency or 'USD',
                'exchange_rate': Decimal('1.0'),
                'planned': total_budget,
                'approved': Decimal('0')
            }
        
        return list(years.values())
    
    async def _load_existing_projects(self, account_id: UUID):
        """Load existing projects for duplicate checking."""
        stmt = select(AOPProject).where(
            and_(
                AOPProject.account_id == account_id,
                AOPProject.deleted_at.is_(None)
            )
        )
        
        result = await self.session.execute(stmt)
        projects = result.scalars().all()
        
        # Build set of existing project keys (name_dept)
        self._existing_projects = set()
        for project in projects:
            # Get department name
            if project.dept_id in self._dept_cache:
                dept_name = self._dept_cache[project.dept_id]
            else:
                workspace = await self.workspace_repo.get_by_id(project.dept_id)
                if workspace:
                    dept_name = workspace.name
                    self._dept_cache[project.dept_id] = dept_name
                else:
                    dept_name = str(project.dept_id)
            
            key = f"{project.name}_{dept_name}"
            self._existing_projects.add(key)
    
    async def _load_departments(self, account_id: UUID):
        """Load all departments for the account."""
        workspaces = await self.workspace_repo.get_by_account(account_id)
        
        for workspace in workspaces:
            # Cache by name variations
            self._dept_cache[workspace.name] = workspace.id
            self._dept_cache[workspace.name.upper()] = workspace.id
            self._dept_cache[workspace.name.lower()] = workspace.id
            
            # Also cache by slug
            if hasattr(workspace, 'slug'):
                self._dept_cache[workspace.slug] = workspace.id
    
    async def _get_dept_id(self, dept_name: str, account_id: UUID) -> Optional[UUID]:
        """Get department ID from name."""
        # Check cache first
        if dept_name in self._dept_cache:
            return self._dept_cache[dept_name]
        
        # Try variations
        for variation in [dept_name, dept_name.upper(), dept_name.lower()]:
            if variation in self._dept_cache:
                return self._dept_cache[variation]
        
        # Not found - try to create if it looks like a valid department name
        if dept_name and len(dept_name) > 2:
            # Create new workspace/department
            workspace = Workspace(
                id=uuid4(),
                account_id=account_id,
                name=dept_name,
                slug=dept_name.lower().replace(' ', '-'),
                type='department'
            )
            
            self.session.add(workspace)
            await self.session.flush()
            
            self._dept_cache[dept_name] = workspace.id
            return workspace.id
        
        return None
    
    async def _get_next_version(self, account_id: UUID) -> int:
        """Get next version number for the account."""
        latest = await self.project_repo.get_latest_version(account_id)
        return latest + 1
    
    async def _bulk_create_projects(
        self,
        projects_data: List[Dict],
        account_id: UUID,
        version: int,
        user_id: UUID
    ) -> int:
        """
        Bulk create projects with year allocations.
        
        Returns:
            Number of projects created
        """
        created_projects = []
        
        for data in projects_data:
            # Create project entity
            project = AOPProject(
                id=uuid4(),
                account_id=account_id,
                dept_id=data['dept_id'],
                project_no=data['project_no'],
                name=data['name'],
                description=data.get('description'),
                type=data['type'],
                nature=data['nature'],
                priority=data['priority'],
                category=data.get('category'),
                wbs_number=data.get('wbs_number'),
                io_wbs_issued=False,
                covered_in_mytp=False,
                status=ProjectStatus.DRAFT,
                version=version
            )
            
            created_projects.append(project)
        
        # Bulk insert projects
        if created_projects:
            for project in created_projects:
                self.session.add(project)
            
            await self.session.flush()
            
            # Create year allocations
            all_years = []
            for i, project in enumerate(created_projects):
                for year_data in projects_data[i]['years']:
                    year = AOPProjectYear(
                        id=uuid4(),
                        project_id=project.id,
                        **year_data
                    )
                    all_years.append(year)
            
            # Bulk insert years
            for year in all_years:
                self.session.add(year)
            
            await self.session.flush()
        
        return len(created_projects)
    
    async def list_projects(
        self,
        account_id: UUID,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Fetch all projects with year breakdowns.
        
        Args:
            account_id: Account UUID
            filters: Optional filters (dept_id, status, type, etc.)
            
        Returns:
            List of projects with year data
        """
        # Build query
        dept_id = filters.get('dept_id') if filters else None
        status = filters.get('status') if filters else None
        type_filter = filters.get('type') if filters else None
        limit = filters.get('limit', 100) if filters else 100
        offset = filters.get('offset', 0) if filters else 0
        
        projects = await self.project_repo.list_by_account(
            account_id=account_id,
            dept_id=dept_id,
            status=status,
            limit=limit,
            offset=offset
        )
        
        # Convert to dict format with year breakdowns
        result = []
        for project in projects:
            project_dict = {
                'id': str(project.id),
                'project_no': project.project_no,
                'name': project.name,
                'description': project.description,
                'dept_id': str(project.dept_id),
                'type': project.type.value if project.type else None,
                'nature': project.nature.value if project.nature else None,
                'priority': project.priority.value if project.priority else None,
                'status': project.status.value if project.status else None,
                'version': project.version,
                'created_at': project.created_at.isoformat() if project.created_at else None,
                'updated_at': project.updated_at.isoformat() if project.updated_at else None,
                'years': []
            }
            
            # Add year breakdowns
            if hasattr(project, 'years'):
                total_planned = Decimal('0')
                for year in project.years:
                    year_dict = {
                        'fiscal_year': year.fiscal_year,
                        'planned': float(year.planned),
                        'approved': float(year.approved),
                        'actuals': float(year.actuals_till_date),
                        'likely': float(year.likely)
                    }
                    project_dict['years'].append(year_dict)
                    total_planned += year.planned
                
                project_dict['total_budget'] = float(total_planned)
            
            result.append(project_dict)
        
        return result
    
    async def get_dashboard_metrics(
        self,
        account_id: UUID
    ) -> Dict[str, Any]:
        """
        Return dashboard metrics: total projects, budget, grouped by department.
        
        Args:
            account_id: Account UUID
            
        Returns:
            Dashboard metrics dictionary
        """
        from assistants.finance.services import AOPDashboardService
        
        dashboard_service = AOPDashboardService(self.session)
        metrics = await dashboard_service.get_dashboard_metrics(account_id)
        
        # Convert to simplified format
        return {
            'total_projects': metrics.total_projects,
            'total_budget': float(metrics.total_budget),
            'by_department': [
                {
                    'dept_id': str(dept.dept_id),
                    'dept_name': dept.dept_name,
                    'project_count': dept.project_count,
                    'total_budget': float(dept.total_budget)
                }
                for dept in metrics.by_department
            ],
            'by_status': metrics.projects_by_status,
            'by_type': metrics.projects_by_type,
            'by_priority': metrics.projects_by_priority,
            'latest_version': metrics.latest_version
        }