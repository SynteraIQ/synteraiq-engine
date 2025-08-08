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

    # Comprehensive column mapping configuration
    # Maps database field names to possible Excel column names
    COLUMN_MAPPING = {
        # Required fields
        'project_name': {
            'aliases': ['Project Name', 'Name', 'PROJECT_NAME', 'project_name',
                       'Project', 'PROJECT', 'Project Title', 'Title',
                       'Description', 'Item Description', 'Project Description',
                       'Work Description', 'Activity', 'Task', 'Item',
                       'Particulars', 'Details', 'Work Item', 'Scope'],
            'required': True,
            'type': 'string',
            'db_field': 'name'
        },
        'department': {
            'aliases': ['Department', 'Dept', 'DEPARTMENT', 'department',
                       'Dept Name', 'Department Name', 'Unit', 'Division',
                       'Department/Unit', 'Dept.', 'Business Unit', 'BU',
                       'Cost Center', 'CC', 'Location', 'Site', 'Plant',
                       'Section', 'Team', 'Group', 'Area', 'Zone'],
            'required': True,
            'type': 'string',
            'db_field': 'dept_id'  # Will be resolved to workspace ID
        },
        'project_no': {
            'aliases': ['Project No', 'Project Number', 'PROJECT_NO', 'project_no',
                       'Project Code', 'Code', 'Project ID', 'Proj No', 'Project No.',
                       'S.No', 'Sr.No', 'Sr. No.', 'Serial No', 'Sl No', 'S. No.',
                       'Item No', 'Item Number', 'No.', '#', 'ID', 'Ref No',
                       'Reference', 'WBS', 'WBS Code'],
            'required': False,  # Auto-generated if not provided
            'type': 'string',
            'db_field': 'project_no'
        },

        # Enum fields with mapping
        'type': {
            'aliases': ['Type', 'Project Type', 'TYPE', 'type', 'Category',
                       'Classification', 'Class', 'Kind', 'Project Category'],
            'required': False,
            'type': 'enum',
            'db_field': 'type',
            'enum_class': 'ProjectType',
            'default': 'GROWTH',
            'value_mapping': {
                'growth': 'GROWTH',
                'maintenance': 'MAINTENANCE',
                'replacement': 'REPLACEMENT',
                'regulatory': 'REGULATORY',
                'strategic': 'STRATEGIC',
                'capex': 'GROWTH',  # Common alias
                'opex': 'MAINTENANCE',  # Common alias
                'new': 'GROWTH',
                'expansion': 'GROWTH',
                'upgrade': 'REPLACEMENT',
                'compliance': 'REGULATORY'
            }
        },
        'nature': {
            'aliases': ['Nature', 'Project Nature', 'NATURE', 'nature',
                       'Work Nature', 'Nature of Work', 'Scope Type'],
            'required': False,
            'type': 'enum',
            'db_field': 'nature',
            'enum_class': 'ProjectNature',
            'default': 'NEW',
            'value_mapping': {
                'new': 'NEW',
                'expansion': 'EXPANSION',
                'upgrade': 'UPGRADE',
                'refurbishment': 'REFURBISHMENT',
                'greenfield': 'NEW',  # Common alias
                'brownfield': 'EXPANSION',  # Common alias
                'modification': 'UPGRADE',
                'renovation': 'REFURBISHMENT'
            }
        },
        'priority': {
            'aliases': ['Priority', 'PRIORITY', 'priority', 'Importance',
                       'Priority Level', 'Urgency', 'Criticality', 'Rank'],
            'required': False,
            'type': 'enum',
            'db_field': 'priority',
            'enum_class': 'ProjectPriority',
            'default': 'MEDIUM',
            'value_mapping': {
                'critical': 'CRITICAL',
                'high': 'HIGH',
                'medium': 'MEDIUM',
                'low': 'LOW',
                '1': 'CRITICAL',  # Numeric priority mapping
                '2': 'HIGH',
                '3': 'MEDIUM',
                '4': 'LOW',
                'urgent': 'CRITICAL',
                'normal': 'MEDIUM',
                'p1': 'CRITICAL',
                'p2': 'HIGH',
                'p3': 'MEDIUM',
                'p4': 'LOW'
            }
        },

        # Financial fields
        'cost': {
            'aliases': ['Cost', 'Budget', 'Total Cost', 'COST', 'cost',
                       'Amount', 'Total Budget', 'Project Cost', 'Value',
                       'Capital Cost', 'CAPEX', 'Investment', 'Total Amount',
                       'Budget (INR)', 'Budget (Rs)', 'Budget Rs', 'Budget Amount',
                       'Total Value', 'Project Value', 'Estimated Cost', 'Estimate',
                       'Expenditure', 'Expense', 'Outlay', 'Allocation',
                       'Sanctioned Amount', 'Approved Budget', 'Total'],
            'required': True,
            'type': 'decimal',
            'db_field': 'total_budget'
        },

        # Optional fields
        'description': {
            'aliases': ['Description', 'DESCRIPTION', 'description',
                       'Details', 'Project Description', 'Summary'],
            'required': False,
            'type': 'string',
            'db_field': 'description'
        },
        'wbs_number': {
            'aliases': ['WBS', 'WBS Number', 'WBS Code', 'wbs_number',
                       'Work Breakdown Structure', 'WBS No'],
            'required': False,
            'type': 'string',
            'db_field': 'wbs_number'
        },
        'io_wbs_issued': {
            'aliases': ['IO WBS Issued', 'IO/WBS Issued', 'WBS Issued',
                       'io_wbs_issued', 'IO Issued'],
            'required': False,
            'type': 'boolean',
            'db_field': 'io_wbs_issued'
        },
        'covered_in_mytp': {
            'aliases': ['Covered in MYTP', 'MYTP', 'In MYTP', 'covered_in_mytp',
                       'Multi Year Plan', 'MYP'],
            'required': False,
            'type': 'boolean',
            'db_field': 'covered_in_mytp'
        },
        'category': {
            'aliases': ['Category', 'CATEGORY', 'category', 'Sub Category',
                       'Project Category'],
            'required': False,
            'type': 'string',
            'db_field': 'category'
        }
    }

    # Year column patterns for dynamic year allocation detection
    YEAR_PATTERNS = {
        'planned': ['PLANNED', 'PLAN', 'BUDGET'],
        'approved': ['APPROVED', 'APPROVAL', 'SANCTIONED'],
        'actuals': ['ACTUAL', 'ACTUALS', 'SPENT', 'EXPENDITURE'],
        'estimate': ['ESTIMATE', 'EST', 'FORECAST'],
        'likely': ['LIKELY', 'PROBABLE', 'EXPECTED']
    }

    def __init__(self, session: AsyncSession):
        self.session = session
        self.project_repo = AOPProjectRepository(session)
        self.year_repo = AOPProjectYearRepository(session)
        self.workspace_repo = WorkspaceRepository(session)
        self.finance_config = get_finance_config_service(session)
        self._dept_cache: Dict[str, UUID] = {}
        self._existing_projects: Set[str] = set()
        self._existing_project_numbers: Dict[str, UUID] = {}  # Track project_no to id mapping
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
                        # Skip if row is effectively empty (safety check)
                        if not any(value for value in row.values() if value and str(value).strip()):
                            logger.debug(f"Skipping empty row {row_num}")
                            continue
                        
                        # Validate required fields
                        validation_result = self._validate_row(row, row_num)
                        if validation_result['error']:
                            errors.append(validation_result['error'])
                            logger.warning(f"Validation error: {validation_result['error']}")
                            continue

                        project_data = validation_result['data']
                        
                        # Check if project_no already exists - if so, skip it (versioning will update)
                        project_no = project_data.get('project_no')
                        if project_no and project_no in self._existing_project_numbers:
                            logger.info(f"Row {row_num}: Project number '{project_no}' already exists, will be updated with new version")
                            projects_skipped += 1
                            continue

                        # Check for duplicates within file (by project_no)
                        if project_no and project_no in duplicate_check:
                            errors.append(f"Row {row_num}: Duplicate project number '{project_no}' in file")
                            projects_skipped += 1
                            continue
                        
                        if project_no:
                            duplicate_check.add(project_no)

                        # Department doesn't need to match workspace - just store the name
                        # The dept_id field can be optional or we can generate a placeholder
                        # For now, try to get dept_id but don't fail if not found
                        dept_id = await self._get_dept_id(project_data['dept_name'], account_id)
                        if dept_id:
                            project_data['dept_id'] = dept_id
                        else:
                            # Use a placeholder UUID or leave it null if the field allows
                            # This depends on whether dept_id is required in the database
                            project_data['dept_id'] = uuid4()  # Generate a placeholder ID
                            logger.info(f"Row {row_num}: Department '{project_data['dept_name']}' not found in workspaces, using placeholder ID")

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
                elif len(errors) > 0 and projects_created == 0:
                    # If no projects were validated and we have errors, provide helpful message
                    logger.warning(f"No valid projects found. Total errors: {len(errors)}")
                    if len(errors) > 0 and "Missing required fields" in errors[0]:
                        # Add a helpful message about column names
                        errors.insert(0, "File format issue: Unable to find required columns. Please ensure your file has columns for: Project Name/Description, Department/Unit, and Cost/Budget/Amount")

                # Commit is automatic with session.begin()

            # 7. Prepare summary
            processing_time = time.time() - start_time

            # Success means no errors occurred during processing
            # Projects being skipped (already exist) is not an error
            is_success = len(errors) == 0 and (projects_created > 0 or projects_skipped > 0)
            
            return {
                'success': is_success,
                'version': version,
                'version_note': version_note,
                'projects_created': projects_created,
                'projects_updated': projects_updated,
                'projects_skipped': projects_skipped,
                'total_rows': len(rows),
                'errors': errors[:10] if len(errors) > 10 else errors,  # Limit errors to first 10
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
                'projects_updated': 0,
                'projects_skipped': 0,
                'total_rows': 0,
                'version': 0,
                'version_note': version_note,
                'processing_time': time.time() - start_time,
                'uploaded_by': str(user_id) if 'user_id' in locals() else '',
                'uploaded_at': datetime.utcnow().isoformat()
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
                has_content = False
                for k, v in row.items():
                    if k:
                        key = k.strip()
                        value = v.strip() if v else None
                        cleaned_row[key] = value
                        # Check if this row has any non-empty content
                        if value and value.strip():
                            has_content = True
                
                # Only add rows that have at least some content
                if has_content:
                    rows.append(cleaned_row)

            logger.info(f"Parsed {len(rows)} non-empty rows from CSV")
            return rows

        except Exception as e:
            raise ValueError(f"Failed to parse CSV: {str(e)}")

    async def _parse_excel(self, content: bytes) -> List[Dict[str, Any]]:
        """Parse Excel file content with intelligent header detection."""
        try:
            # Read the raw Excel file without header assumption
            df_raw = pd.read_excel(io.BytesIO(content), sheet_name=0, header=None)
            
            # Find the header row by looking for a row that matches our expected column patterns
            header_row_idx = self._find_header_row(df_raw)
            
            if header_row_idx is None:
                # If no header found, try the default pandas parsing
                logger.warning("Could not detect header row, using default parsing")
                df = pd.read_excel(io.BytesIO(content), sheet_name=0)
            else:
                # Re-read with the detected header row
                logger.info(f"Detected header at row {header_row_idx + 1} (0-indexed: {header_row_idx})")
                df = pd.read_excel(io.BytesIO(content), sheet_name=0, header=header_row_idx)
            
            # Clean column names (remove leading/trailing spaces)
            df.columns = df.columns.str.strip()
            
            # Drop rows where all values are NaN (empty rows)
            df = df.dropna(how='all')
            
            # Drop columns where all values are NaN (empty columns)
            df = df.dropna(axis=1, how='all')

            # Replace NaN with None
            df = df.where(pd.notnull(df), None)

            # Convert to list of dicts
            rows = df.to_dict('records')
            
            # Filter out rows that are effectively empty (all values are None or empty strings)
            filtered_rows = []
            for row in rows:
                # Check if row has at least one non-empty value
                has_content = any(
                    value is not None and str(value).strip() != '' 
                    for value in row.values()
                )
                if has_content:
                    filtered_rows.append(row)
            
            logger.info(f"Parsed {len(filtered_rows)} non-empty rows from Excel (header at row {header_row_idx + 1 if header_row_idx is not None else 1})")

            return filtered_rows

        except Exception as e:
            raise ValueError(f"Failed to parse Excel: {str(e)}")
    
    def _find_header_row(self, df: pd.DataFrame) -> Optional[int]:
        """
        Intelligently detect which row contains the actual headers.
        Looks for rows that contain keywords matching our expected column names.
        """
        # Common header patterns to look for (simplified and more flexible)
        essential_patterns = [
            # Project/Name patterns
            ['project', 'name', 'description', 'item', 'particulars', 'work', 'activity', 
             'scope', 'task', 'title', 'details'],
            # Department/Unit patterns  
            ['department', 'dept', 'unit', 'division', 'center', 'location', 'team',
             'group', 'area', 'zone', 'section', 'bu', 'cc'],
            # Cost/Budget patterns
            ['cost', 'budget', 'amount', 'value', 'expenditure', 'total', 'allocation',
             'expense', 'outlay', 'investment', 'capex', 'inr', 'rs', 'price']
        ]
        
        best_match_row = None
        best_match_score = 0
        best_patterns_matched = 0
        
        # Check first 15 rows (headers can be deeper in complex files)
        for idx in range(min(15, len(df))):
            row = df.iloc[idx]
            
            # Convert row to lowercase strings for matching
            row_values = []
            for val in row:
                if pd.notna(val):
                    row_values.append(str(val).lower().strip())
            
            # Skip rows with too few non-empty values (likely not headers)
            if len([v for v in row_values if v and v != 'nan']) < 2:
                continue
            
            # Check each cell individually for pattern matches
            match_score = 0
            patterns_matched = [False, False, False]
            
            for cell_value in row_values:
                if not cell_value or cell_value == 'nan':
                    continue
                    
                # Check against each pattern group
                for group_idx, pattern_group in enumerate(essential_patterns):
                    for pattern in pattern_group:
                        # Check if pattern is in the cell value
                        if pattern in cell_value or cell_value in pattern:
                            match_score += 1
                            patterns_matched[group_idx] = True
                            break
            
            # Count how many pattern groups were matched
            groups_matched = sum(patterns_matched)
            
            # A good header row should match at least 2 of the 3 essential pattern groups
            # Prefer rows that match more groups, then higher scores
            if groups_matched >= 2:
                if (groups_matched > best_patterns_matched or 
                    (groups_matched == best_patterns_matched and match_score > best_match_score)):
                    best_match_score = match_score
                    best_patterns_matched = groups_matched
                    best_match_row = idx
                    logger.debug(f"Row {idx} matches {groups_matched}/3 groups with score {match_score}")
        
        if best_match_row is not None:
            logger.info(f"Header row detected at row {best_match_row + 1} (index {best_match_row}) "
                       f"with {best_patterns_matched} pattern groups matched")
        else:
            logger.warning("No clear header row detected, will use first row")
        
        return best_match_row

    def _validate_row(self, row: Dict[str, Any], row_num: int) -> Dict[str, Any]:
        """
        Validate a single row for required fields using column mapping.

        Returns:
            Dict with 'data' (if valid) or 'error' (if invalid)
        """
        result = {'data': None, 'error': None}
        extracted_data = {}
        missing_fields = []
        
        # Log the row being processed for debugging
        logger.debug(f"Processing row {row_num}: {list(row.keys())[:5]}...")  # Log first 5 column names

        # Process each field according to mapping configuration
        for field_key, config in self.COLUMN_MAPPING.items():
            # Get field value using aliases
            value = self._get_field(row, config['aliases'])

            # Check if required field is missing
            if config['required'] and not value:
                missing_fields.append(field_key.replace('_', ' ').title())
                logger.debug(f"Row {row_num}: Missing required field '{field_key}', checked aliases: {config['aliases'][:3]}")
                continue

            # Skip optional empty fields
            if not value and not config['required']:
                # Set default for enums
                if config['type'] == 'enum' and 'default' in config:
                    extracted_data[field_key] = config['default']
                continue

            # Process based on field type
            if config['type'] == 'string':
                extracted_data[field_key] = str(value).strip()

            elif config['type'] == 'decimal':
                try:
                    extracted_data[field_key] = self._parse_amount(value)
                    if field_key == 'cost' and extracted_data[field_key] <= 0:
                        result['error'] = f"Row {row_num}: Invalid budget amount (must be > 0)"
                        return result
                except Exception as e:
                    result['error'] = f"Row {row_num}: Invalid {field_key} format: {value}"
                    return result

            elif config['type'] == 'boolean':
                extracted_data[field_key] = self._parse_boolean(value)

            elif config['type'] == 'enum':
                extracted_data[field_key] = self._map_enum_with_config(
                    value, config, field_key
                )

        # Check for missing required fields
        if missing_fields:
            result['error'] = f"Row {row_num}: Missing required fields: {', '.join(missing_fields)}"
            return result

        # Generate project number if not provided
        if 'project_no' not in extracted_data or not extracted_data.get('project_no'):
            extracted_data['project_no'] = f"AUTO-{uuid4().hex[:8].upper()}"

        # Map extracted data fields to final names
        # The extracted_data uses field_key names from COLUMN_MAPPING
        final_data = {}
        
        # Map required fields (using the actual keys from COLUMN_MAPPING)
        final_data['project_no'] = extracted_data.get('project_no')
        final_data['name'] = extracted_data.get('project_name', '')  # field_key is 'project_name'
        final_data['dept_name'] = extracted_data.get('department', '')  # field_key is 'department'
        final_data['total_budget'] = extracted_data.get('cost', Decimal('0'))  # field_key is 'cost'
        
        # Map enum fields
        final_data['type'] = extracted_data.get('type', 'GROWTH')
        final_data['nature'] = extracted_data.get('nature', 'NEW')
        final_data['priority'] = extracted_data.get('priority', 'MEDIUM')
        
        # Map optional fields
        final_data['description'] = extracted_data.get('description')
        final_data['category'] = extracted_data.get('category')
        final_data['wbs_number'] = extracted_data.get('wbs_number')
        final_data['io_wbs_issued'] = extracted_data.get('io_wbs_issued', False)
        final_data['covered_in_mytp'] = extracted_data.get('covered_in_mytp', False)

        # Extract year allocations using the total budget
        years = self._extract_year_allocations(row, final_data['total_budget'])
        final_data['years'] = years

        result['data'] = final_data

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

    def _map_enum_with_config(self, value: str, config: Dict, field_key: str):
        """Map enum value using configuration mapping."""
        if not value:
            return config.get('default', 'MEDIUM')

        value_lower = str(value).lower().strip()

        # Check value mapping first
        if 'value_mapping' in config:
            if value_lower in config['value_mapping']:
                return config['value_mapping'][value_lower]

        # Fall back to enum class mapping
        if config['enum_class'] == 'ProjectType':
            return self._map_enum_value(value, ProjectType, ProjectType.GROWTH)
        elif config['enum_class'] == 'ProjectNature':
            return self._map_enum_value(value, ProjectNature, ProjectNature.NEW)
        elif config['enum_class'] == 'ProjectPriority':
            return self._map_enum_value(value, ProjectPriority, ProjectPriority.MEDIUM)

        return config.get('default', value.upper())

    def _parse_boolean(self, value: Any) -> bool:
        """Parse boolean value from various formats."""
        if isinstance(value, bool):
            return value

        if value is None:
            return False

        str_value = str(value).lower().strip()
        return str_value in ['true', 'yes', 'y', '1', 'ok', 'done', 'issued']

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

        # Build sets for duplicate checking
        self._existing_projects = set()  # For name+dept checking
        self._existing_project_numbers = {}  # Map project_no to project id for updates
        
        for project in projects:
            # Track project numbers
            if project.project_no:
                self._existing_project_numbers[project.project_no] = project.id
            
            # Get department name for name+dept checking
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

        # Department not found - return None
        # Do not auto-create departments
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
