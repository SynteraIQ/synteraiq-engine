"""
AOP Upload Processing Service

Handles Excel/CSV file uploads with validation and bulk imports for AOP projects.
"""

import io
import csv
import json
from typing import List, Dict, Any, Optional, Set, Tuple
from uuid import UUID, uuid4
from decimal import Decimal, InvalidOperation
from datetime import datetime
import time
import logging

import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from core_platform.entities.finance import (
    AOPProject, AOPProjectYear,
    ProjectPriority, AOPUploadHistory
)
from core_platform.entities.core import Workspace
from core_platform.entities.core.department import Department
from core_platform.repositories import (
    AOPProjectRepository, AOPProjectYearRepository, WorkspaceRepository
)
from core_platform.services.core.department_service import DepartmentService
from core_platform.schemas.finance.capex import (
    AOPUploadResponse, AOPDashboardMetrics, DepartmentMetrics
)
from ..finance_config_service import get_finance_config_service
from core_platform.configuration.finance.column_mapping_loader import ColumnMappingLoader

logger = logging.getLogger(__name__)

class AOPUploadService:
    """Service for processing AOP project uploads with validation."""

    # Column mapping now loaded from config/finance/aop_column_mapping.json
    # Old hardcoded COLUMN_MAPPING removed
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
            'db_field': 'department'  # Store department name as text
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
        self._existing_projects: Set[str] = set()
        self._existing_project_numbers: Dict[str, UUID] = {}  # Track project_no to id mapping
        self._base_currency: Optional[str] = None
        
        # Initialize column mapping loader
        self.mapping_loader = ColumnMappingLoader(session)

    async def upload_aop(
        self,
        file: bytes,
        filename: str,
        account_id: UUID,
        user_id: UUID
    ) -> Dict[str, Any]:
        """
        Process AOP upload file with validation and duplicate checking.

        Args:
            file: File content bytes
            filename: Original filename for format detection
            account_id: Account UUID
            user_id: User UUID performing upload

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
                logger.info(f"[AOP] Starting upload: file={filename}, account={account_id}, user={user_id}")
                logger.info(f"[AOP] Base currency: {self._base_currency}")

                # 1. Parse Excel/CSV
                logger.info(f"[AOP] Parsing file: {filename}, size={len(file)} bytes")
                if filename.lower().endswith('.csv'):
                    rows = await self._parse_csv(file)
                elif filename.lower().endswith(('.xlsx', '.xls')):
                    rows = await self._parse_excel(file)
                else:
                    raise ValueError("Unsupported file format. Use CSV or Excel.")

                if not rows:
                    raise ValueError("No data found in uploaded file")

                logger.info(f"[AOP] ✓ Parsed {len(rows)} rows from file")

                # 2. Load column mapping configuration for this account
                column_config = await self.mapping_loader.load_mapping(
                    account_id=account_id,
                    config_name="aop_column_mapping"
                )
                self.COLUMN_MAPPING = column_config.get('column_mapping', {})
                self.YEAR_PATTERNS = column_config.get('year_patterns', {}).get('field_types', {})
                logger.info(f"Loaded column mapping with {len(self.COLUMN_MAPPING)} field definitions")
                
                # 3. Load existing projects for duplicate checking
                await self._load_existing_projects(account_id)

                # 4. Load department mappings
                # No longer need to load departments since we store them as text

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

                        # Check if project_no already exists - if so, mark for update
                        project_no = project_data.get('project_no')
                        if project_no and project_no in self._existing_project_numbers:
                            logger.info(f"Row {row_num}: Project number '{project_no}' already exists, will be updated")
                            # Mark for update instead of skip
                            project_data['_update_existing'] = True
                            project_data['_existing_id'] = self._existing_project_numbers[project_no]
                            projects_updated += 1

                        # Check for duplicates within file (by project_no)
                        if project_no and project_no in duplicate_check:
                            errors.append(f"Row {row_num}: Duplicate project number '{project_no}' in file")
                            projects_skipped += 1
                            continue

                        if project_no:
                            duplicate_check.add(project_no)

                        # Store department name directly as text
                        # No need to resolve to workspace ID anymore
                        project_data['department'] = project_data.get('dept_name', 'Unknown')

                        validated_projects.append(project_data)

                    except Exception as e:
                        errors.append(f"Row {row_num}: {str(e)}")
                        continue

                # 6. Create/update projects and year allocations
                if validated_projects:
                    # Separate new and existing projects
                    new_projects = [p for p in validated_projects if not p.get('_update_existing')]
                    existing_projects = [p for p in validated_projects if p.get('_update_existing')]
                    
                    # Create new projects
                    if new_projects:
                        created_count = await self._bulk_create_projects(
                            new_projects,
                            account_id,
                            user_id
                        )
                        projects_created = created_count
                    
                    # Update existing projects
                    if existing_projects:
                        updated_count = await self._bulk_update_existing_projects(
                            existing_projects,
                            account_id,
                            user_id
                        )
                        # Update count already incremented above
                elif len(errors) > 0 and projects_created == 0:
                    # If no projects were validated and we have errors, provide helpful message
                    logger.warning(f"No valid projects found. Total errors: {len(errors)}")
                    if len(errors) > 0 and "Missing required fields" in errors[0]:
                        # Add a helpful message about column names
                        errors.insert(0, "File format issue: Unable to find required columns. Please ensure your file has columns for: Project Name/Description, Department/Unit, and Cost/Budget/Amount")

                # Commit is automatic with session.begin()

            # 7. Prepare summary
            processing_time = time.time() - start_time
            processing_time_ms = int(processing_time * 1000)

            # Success means no errors occurred during processing
            # Projects being created, updated, or skipped are all valid outcomes
            is_success = len(errors) == 0 and (projects_created > 0 or projects_updated > 0 or projects_skipped > 0)
            
            # Determine status
            if is_success:
                status = 'success'
            elif len(errors) > 0 and (projects_created > 0 or projects_updated > 0):
                status = 'partial'
            else:
                status = 'failed'
            
            logger.info(f"Upload summary: created={projects_created}, updated={projects_updated}, skipped={projects_skipped}, errors={len(errors)}, success={is_success}")
            
            # Log the actual errors for debugging
            if errors:
                logger.warning(f"Upload errors: {errors}")

            # 8. Save upload history
            try:
                # Get file extension
                file_ext = filename.split('.')[-1].lower() if '.' in filename else ''
                
                # Get default workspace for upload history
                workspace_stmt = select(Workspace).where(
                    Workspace.account_id == account_id
                ).limit(1)
                workspace_result = await self.session.execute(workspace_stmt)
                default_workspace = workspace_result.scalar_one_or_none()
                
                if not default_workspace:
                    raise ValueError(f"No workspace found for account {account_id}")
                
                upload_history = AOPUploadHistory(
                    account_id=account_id,
                    workspace_id=default_workspace.id,
                    filename=filename,
                    original_filename=filename,
                    file_size=len(file) if isinstance(file, bytes) else 0,
                    file_type=file_ext.upper(),
                    status=status.upper(),
                    projects_created=projects_created,
                    projects_updated=projects_updated,
                    projects_skipped=projects_skipped,
                    error_details=errors[:10] if errors else [],
                    processing_notes=f"Processed {len(rows)} rows",
                    uploaded_by=user_id,
                    uploaded_at=datetime.utcnow(),
                    processed_at=datetime.utcnow(),
                    created_by=user_id,
                    updated_by=user_id
                )
                
                self.session.add(upload_history)
                await self.session.commit()
                logger.info(f"Saved upload history with ID: {upload_history.id}")
                
            except Exception as history_error:
                logger.error(f"Failed to save upload history: {history_error}", exc_info=True)
                # Don't fail the upload if history save fails

            return {
                'success': is_success,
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
            logger.error(f"Upload processing failed: {e}", exc_info=True)
            await self.session.rollback()
            
            # Save failed upload history
            try:
                processing_time_ms = int((time.time() - start_time) * 1000)
                file_ext = filename.split('.')[-1].lower() if '.' in filename else ''
                
                # Get default workspace for upload history
                workspace_stmt = select(Workspace).where(
                    Workspace.account_id == account_id
                ).limit(1)
                workspace_result = await self.session.execute(workspace_stmt)
                default_workspace = workspace_result.scalar_one_or_none()
                
                if not default_workspace:
                    logger.error(f"No workspace found for account {account_id}")
                    # Skip saving history if no workspace
                    raise
                
                upload_history = AOPUploadHistory(
                    account_id=account_id,
                    workspace_id=default_workspace.id,
                    filename=filename,
                    original_filename=filename,
                    file_size=len(file) if isinstance(file, bytes) else 0,
                    file_type=file_ext.upper(),
                    status='FAILED',
                    projects_created=0,
                    projects_updated=0,
                    projects_skipped=0,
                    error_details=[str(e)],
                    processing_notes=f"Upload failed: {str(e)}",
                    uploaded_by=user_id,
                    uploaded_at=datetime.utcnow(),
                    processed_at=datetime.utcnow(),
                    created_by=user_id,
                    updated_by=user_id
                )
                
                self.session.add(upload_history)
                await self.session.commit()
                logger.info(f"Saved failed upload history with ID: {upload_history.id}")
                
            except Exception as history_error:
                logger.error(f"Failed to save upload history for failed upload: {history_error}", exc_info=True)
            
            return {
                'success': False,
                'error': str(e),
                'errors': [str(e)],
                'projects_created': 0,
                'projects_updated': 0,
                'projects_skipped': 0,
                'total_rows': 0,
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
        final_data['status'] = extracted_data.get('project_status') or extracted_data.get('status')  # Map from project_status or status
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
            return Decimal('0')  # Default to 0 for None/NaN values

        # Convert to string and clean
        str_value = str(value).strip()
        
        # Handle empty strings
        if not str_value or str_value.lower() in ['nan', 'null', 'none', '']:
            return Decimal('0')

        # Remove currency symbols and formatting
        str_value = str_value.replace('$', '').replace(',', '').replace(' ', '')
        str_value = str_value.replace('₹', '').replace('Rs.', '').replace('Rs', '')
        
        # Final check after cleaning
        if not str_value:
            return Decimal('0')
        
        try:
            return Decimal(str_value)
        except (ValueError, InvalidOperation):
            logger.warning(f"Could not parse amount value: {value}, defaulting to 0")
            return Decimal('0')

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
        # Note: ProjectType and ProjectNature are now string fields, not enums
        if config['enum_class'] == 'ProjectType':
            # Type is now a string field, just return the value as-is or default
            return value or config.get('default', 'GROWTH')
        elif config['enum_class'] == 'ProjectNature':
            # Nature is now a string field, just return the value as-is or default
            return value or config.get('default', 'NEW')
        elif config['enum_class'] == 'ProjectPriority':
            return self._map_enum_value(value, ProjectPriority, ProjectPriority.MEDIUM)

        return config.get('default', value.upper() if value else '')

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
                'approved': Decimal('0'),
                'actuals_till_date': Decimal('0'),
                'estimate': Decimal('0'),
                'likely': Decimal('0')
            }
        
        # Ensure all years have required financial fields with defaults
        for year_key, year_data in years.items():
            # Set defaults for missing financial fields
            year_data.setdefault('planned', Decimal('0'))
            year_data.setdefault('approved', Decimal('0'))
            year_data.setdefault('actuals_till_date', Decimal('0'))
            year_data.setdefault('estimate', Decimal('0'))
            year_data.setdefault('likely', Decimal('0'))

        return list(years.values())

    async def _load_existing_projects(self, account_id: UUID):
        """Load existing projects for duplicate checking."""
        stmt = select(AOPProject).where(
            and_(
                AOPProject.account_id == account_id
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
            # Department is now stored as text, no need to look up workspace
            dept_name = project.department

            key = f"{project.name}_{dept_name}"
            self._existing_projects.add(key)

    # Removed _load_departments method - no longer needed since department is stored as text
    # Removed _get_dept_id method - no longer needed since department is stored as text

    async def _bulk_create_projects(
        self,
        projects_data: List[Dict],
        account_id: UUID,
        user_id: UUID
    ) -> int:
        """
        Bulk create projects with year allocations.
        Now handles department entity creation/lookup.

        Returns:
            Number of projects created
        """
        # Get default workspace for the account
        from sqlalchemy import select, and_
        workspace_stmt = select(Workspace).where(
            and_(
                Workspace.account_id == account_id
            )
        ).limit(1)
        workspace_result = await self.session.execute(workspace_stmt)
        default_workspace = workspace_result.scalar_one_or_none()

        if not default_workspace:
            raise ValueError(f"No workspace found for account {account_id}")

        # Initialize department service
        dept_service = DepartmentService(self.session)
        
        # Cache for departments to avoid repeated lookups
        department_cache = {}
        
        created_projects = []

        for idx, data in enumerate(projects_data, 1):
            dept_name = data.get('department', 'Unknown')
            logger.info(f"[AOP] Processing project {idx}/{len(projects_data)}: {data.get('name', 'Unknown')}, dept={dept_name}")
            
            # Get or create department entity
            if dept_name not in department_cache:
                logger.info(f"[AOP] Creating/finding department for: {dept_name}")
                department = await dept_service.find_or_create_department(
                    account_id=account_id,
                    department_code=dept_name[:50],  # Use first 50 chars as code
                    department_name=dept_name,
                    check_workspace=True,
                    default_workspace_id=default_workspace.id
                )
                department_cache[dept_name] = department
                logger.info(f"[AOP] Department cached: {dept_name} -> id={department.id}")
            else:
                department = department_cache[dept_name]
                logger.info(f"[AOP] Using cached department: {dept_name}")
            
            # Use department's workspace if available, otherwise use default
            project_workspace_id = department.workspace_id if department.workspace_id else default_workspace.id
            logger.info(f"[AOP] Project will use workspace: {project_workspace_id} (dept_workspace={department.workspace_id is not None})")
            
            # Create project entity
            # Use fiscal_year from data if available, otherwise use current year
            fiscal_year = data.get('fiscal_year', datetime.now().year)
            
            project = AOPProject(
                id=uuid4(),
                account_id=account_id,
                workspace_id=project_workspace_id,  # Use department workspace or default
                department=dept_name,  # Keep department name for backward compatibility
                department_id=department.id,  # Link to department entity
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
                status=data.get('status') or 'draft',  # Use status from Excel if provided, otherwise default to 'draft'
                fiscal_year=fiscal_year  # Add fiscal year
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
                        account_id=account_id,  # Add account_id for TenantScopedMixin
                        **year_data
                    )
                    all_years.append(year)

            # Bulk insert years
            for year in all_years:
                self.session.add(year)

            await self.session.flush()

        return len(created_projects)

    async def _bulk_update_existing_projects(
        self,
        projects_data: List[Dict[str, Any]],
        account_id: UUID,
        user_id: UUID
    ) -> int:
        """
        Update existing projects with new data from upload.
        
        Args:
            projects_data: List of project data dicts with '_existing_id' field
            account_id: Account UUID
            user_id: User performing the upload
            
        Returns:
            Number of projects updated
        """
        from sqlalchemy import update, delete
        
        updated_count = 0
        
        # Get default workspace for departments
        workspace_stmt = select(Workspace).where(
            Workspace.account_id == account_id
        ).limit(1)
        workspace_result = await self.session.execute(workspace_stmt)
        default_workspace = workspace_result.scalar_one_or_none()
        
        if not default_workspace:
            raise ValueError(f"No workspace found for account {account_id}")
        
        for data in projects_data:
            project_id = data.get('_existing_id')
            if not project_id:
                continue
                
            # Handle department update if department name changed
            dept_name = data.get('department')
            department_id = None
            if dept_name:
                # Get or create department entity
                dept_service = DepartmentService(self.session)
                department = await dept_service.find_or_create_department(
                    account_id=account_id,
                    department_code=dept_name[:50],
                    department_name=dept_name,
                    check_workspace=True,
                    default_workspace_id=default_workspace.id
                )
                department_id = department.id
            
            # Prepare update data (exclude internal fields)
            update_data = {
                'name': data.get('name'),
                'description': data.get('description'),
                'department': dept_name,  # Update department name
                'department_id': department_id,  # Update department link
                'type': data.get('type'),
                'nature': data.get('nature'),
                'priority': data.get('priority'),
                'category': data.get('category'),
                'wbs_number': data.get('wbs_number'),
                'io_wbs_issued': data.get('io_wbs_issued', False),
                'covered_in_mytp': data.get('covered_in_mytp', False),
                'updated_at': datetime.utcnow(),
                'updated_by': user_id
            }
            
            # Only update status if provided in Excel, otherwise keep existing
            if data.get('status'):
                update_data['status'] = data['status']
            
            # Remove None values to avoid overwriting with NULL
            update_data = {k: v for k, v in update_data.items() if v is not None}
            
            # Update the project
            stmt = (
                update(AOPProject)
                .where(AOPProject.id == project_id)
                .where(AOPProject.account_id == account_id)
                .values(**update_data)
            )
            
            await self.session.execute(stmt)
            
            # Update year allocations if provided
            if 'years' in data and data['years']:
                # Delete existing years for this project
                delete_stmt = (
                    delete(AOPProjectYear)
                    .where(AOPProjectYear.project_id == project_id)
                )
                await self.session.execute(delete_stmt)
                
                # Add new year allocations
                for year_data in data['years']:
                    year = AOPProjectYear(
                        id=uuid4(),
                        project_id=project_id,
                        account_id=account_id,
                        **year_data
                    )
                    self.session.add(year)
            
            updated_count += 1
            
        await self.session.flush()
        return updated_count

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
        department = filters.get('department') if filters else None
        status = filters.get('status') if filters else None
        type_filter = filters.get('type') if filters else None
        limit = filters.get('limit', 100) if filters else 100
        offset = filters.get('offset', 0) if filters else 0

        projects = await self.project_repo.list_by_account(
            account_id=account_id,
            department=department,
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
                'department': project.department,
                'type': project.type if project.type else None,  # String field
                'nature': project.nature if project.nature else None,  # String field
                'priority': project.priority if project.priority else None,  # Already a string from enum
                'status': project.status if project.status else None,  # String field
                'created_at': project.created_at.isoformat() if project.created_at else None,
                'updated_at': project.updated_at.isoformat() if project.updated_at else None,
                'years': []
            }

            # Add year breakdowns with all fields
            if hasattr(project, 'years'):
                total_planned = Decimal('0')
                for year in project.years:
                    year_dict = {
                        'id': str(year.id),
                        'fiscal_year': year.fiscal_year,
                        'currency': year.currency,
                        'exchange_rate': float(year.exchange_rate) if year.exchange_rate else 1.0,
                        'amount_in_currency': float(year.amount_in_currency) if year.amount_in_currency else None,
                        'amount_in_base': float(year.amount_in_base) if year.amount_in_base else None,
                        'planned': float(year.planned),
                        'approved': float(year.approved),
                        'actuals_till_date': float(year.actuals_till_date),
                        'estimate': float(year.estimate),
                        'likely': float(year.likely),
                        'balance': float(year.balance),  # Computed property
                        'created_at': year.created_at.isoformat() if year.created_at else None,
                        'updated_at': year.updated_at.isoformat() if year.updated_at else None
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
                    'department': dept.department,
                    'dept_name': dept.dept_name,
                    'project_count': dept.project_count,
                    'total_budget': float(dept.total_budget)
                }
                for dept in metrics.by_department
            ],
            'by_status': metrics.projects_by_status,
            'by_type': metrics.projects_by_type,
            'by_priority': metrics.projects_by_priority
        }
