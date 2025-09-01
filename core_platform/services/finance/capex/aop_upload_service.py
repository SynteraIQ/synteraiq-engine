"""
AOP Upload Processing Service

Handles Excel/CSV file uploads with validation and bulk imports for AOP projects.
"""

import io
import csv
import json
import os
from typing import List, Dict, Any, Optional, Set
from uuid import UUID, uuid4
from decimal import Decimal, InvalidOperation
from datetime import datetime
import time
import logging

import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from core_platform.db.async_session import AsyncSessionLocal
from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus

from core_platform.entities.finance import (
    AOPProject, AOPProjectYear, AOPUploadHistory
)
from core_platform.constants import (
    PROPOSAL_PRIORITY_LOW, PROPOSAL_PRIORITY_MEDIUM, 
    PROPOSAL_PRIORITY_HIGH, PROPOSAL_PRIORITY_CRITICAL
)
from core_platform.entities.core import Account, Workspace
from core_platform.repositories.finance.capex.aop_project import AOPProjectRepository
from core_platform.repositories.finance.capex.aop_upload_history import AOPUploadHistoryRepository
from core_platform.utils import service_transaction, TransactionMode
# AOPProjectYearRepository not yet implemented - will be added when needed
from core_platform.repositories.core.workspace import WorkspaceRepository
from core_platform.services.core.department_service import DepartmentService
# from ..finance_config_service import get_finance_config_service  # Not yet implemented
from core_platform.configuration.finance.column_mapping_loader import ColumnMappingLoader

# Configuration constants
MAX_FILE_SIZE_MB = 50
MAX_ROWS_PER_UPLOAD = 5000
DEFAULT_FISCAL_YEAR = datetime.now().year
SUPPORTED_FILE_TYPES = ['.xlsx', '.xls', '.csv']

logger = logging.getLogger(__name__)

class AOPUploadService(BaseService):
    """Service for processing AOP project uploads with validation."""

    # Column mapping loaded from configuration
    COLUMN_MAPPING = None
    YEAR_PATTERNS = None

    def __init__(self, session: AsyncSession):
        super().__init__(session)
        self._project_repo = AOPProjectRepository(session)
        # self._year_repo = AOPProjectYearRepository(session)  # Not yet implemented
        self._history_repo = AOPUploadHistoryRepository(session)
        self._workspace_repo = WorkspaceRepository(session)
        # self.finance_config = get_finance_config_service(session)  # Not yet implemented
        self._existing_projects: Set[str] = set()
        self._existing_project_numbers: Dict[str, UUID] = {}  # Track project_no to id mapping
        self._base_currency: Optional[str] = None
        
        # Load column mapping from configuration file
        self._load_column_mapping()
        
        # Initialize column mapping loader (for additional features if needed)
        self.mapping_loader = ColumnMappingLoader(session)
    
    def get_service_name(self) -> str:
        """Return the service name for logging and metrics."""
        return "AOPUploadService"
    
    def _load_column_mapping(self):
        """Load column mapping configuration from JSON file."""
        # Get the configuration file path
        config_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))),
            'configuration', 'finance', 'aop_column_mapping.json'
        )
        
        try:
            with open(config_path, 'r') as f:
                config = json.load(f)
                
            # Load column mapping
            AOPUploadService.COLUMN_MAPPING = config.get('column_mapping', {})
            
            # Load year patterns
            year_patterns = config.get('year_patterns', {})
            AOPUploadService.YEAR_PATTERNS = year_patterns.get('field_types', {
                'planned': ['PLANNED', 'PLAN', 'BUDGET'],
                'approved': ['APPROVED', 'APPROVAL', 'SANCTIONED'],
                'actuals': ['ACTUAL', 'ACTUALS', 'SPENT', 'EXPENDITURE'],
                'estimate': ['ESTIMATE', 'EST', 'FORECAST'],
                'likely': ['LIKELY', 'PROBABLE', 'EXPECTED']
            })
            
            # Store other config items for later use
            self.boolean_values = config.get('boolean_values', {
                'true': ['true', 'yes', 'y', '1', 'ok', 'done', 'issued', '✓', 'x', 'complete'],
                'false': ['false', 'no', 'n', '0', 'pending', 'not issued', '-', 'incomplete']
            })
            
            self.currency_symbols = config.get('currency_symbols', {
                'remove': ['$', '₹', '€', '£', '¥', 'Rs.', 'Rs', 'INR', 'USD', 'EUR'],
                'thousands_separator': [',', ' '],
                'decimal_separator': '.'
            })
            
            logger.info(f"Loaded column mapping from {config_path}")
            logger.info(f"Loaded {len(self.COLUMN_MAPPING)} field mappings")
            
        except FileNotFoundError:
            logger.error(f"Column mapping configuration not found at {config_path}")
            # Fall back to minimal defaults
            AOPUploadService.COLUMN_MAPPING = {
                'project_name': {'aliases': ['Project Name', 'Name'], 'required': True, 'type': 'string', 'db_field': 'name'},
                'department': {'aliases': ['Department', 'Dept'], 'required': True, 'type': 'string', 'db_field': 'department'},
                'cost': {'aliases': ['Cost', 'Budget', 'Total Cost'], 'required': True, 'type': 'decimal', 'db_field': 'total_budget'}
            }
            AOPUploadService.YEAR_PATTERNS = {
                'planned': ['PLANNED', 'PLAN', 'BUDGET'],
                'approved': ['APPROVED', 'APPROVAL', 'SANCTIONED'],
                'actuals': ['ACTUAL', 'ACTUALS', 'SPENT', 'EXPENDITURE'],
                'estimate': ['ESTIMATE', 'EST', 'FORECAST'],
                'likely': ['LIKELY', 'PROBABLE', 'EXPECTED']
            }
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in column mapping configuration: {e}")
            raise

    @service_transaction(mode=TransactionMode.READ_WRITE)
    async def upload_aop(
        self,
        file: bytes,
        filename: str,
        account_id: UUID,
        user_id: UUID,
        fiscal_year: Optional[str] = None,
        version_note: Optional[str] = None,
        workspace_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Process AOP upload file with validation and duplicate checking.
        
        Transaction Flow:
        1. Parse & Validate - No transaction (read-only)
        2. Create/Update Projects - Batched transactions
        3. Save Upload History - Separate transaction (always saved)

        Args:
            file: File content bytes
            filename: Original filename for format detection
            account_id: Account UUID
            user_id: User UUID performing upload
            fiscal_year: Optional fiscal year for the upload
            version_note: Optional version note for tracking
            workspace_id: Optional specific workspace ID (defaults to account's default)

        Returns:
            Summary dictionary with projects created, skipped, and errors
        """
        start_time = time.time()
        upload_id = uuid4()  # Generate unique upload session ID
        
        # Initialize result tracking
        upload_result = {
            'upload_id': str(upload_id),
            'projects_created': 0,
            'projects_updated': 0,
            'projects_skipped': 0,
            'errors': [],
            'rows_processed': 0,
            'validation_errors': [],
            'processing_errors': []
        }

        try:
            # Phase 1: Parse and validate file (NO TRANSACTION)
            logger.info(f"[Upload {upload_id}] Starting upload: {filename}")
            
            # Parse file without transaction
            parsed_data = await self._parse_and_validate_file(
                file, filename, account_id, upload_id
            )
            
            if not parsed_data['success']:
                upload_result['errors'] = parsed_data['errors']
                upload_result['validation_errors'] = parsed_data['errors']
                # Save failed upload history
                await self._save_upload_history(
                    upload_id, filename, account_id, user_id, 
                    upload_result, 'FAILED', start_time, file
                )
                return ServiceResult.error_result(
                    message="File validation failed",
                    errors=parsed_data['errors'][:10],  # First 10 errors
                    metadata=upload_result
                )
            
            # Phase 2: Process projects in batches with separate transactions
            process_result = await self._process_projects_batch(
                parsed_data['projects'],
                account_id,
                workspace_id,
                user_id,
                upload_id
            )
            
            # Update result tracking
            upload_result.update(process_result)
            
            # Phase 3: Save upload history (SEPARATE TRANSACTION - always saved)
            status = self._determine_upload_status(upload_result)
            await self._save_upload_history(
                upload_id, filename, account_id, user_id,
                upload_result, status, start_time, file,
                fiscal_year, version_note
            )
            
            # Return appropriate result based on status
            if status == 'SUCCESS':
                return ServiceResult.success_result(
                    message="Upload completed successfully",
                    data=upload_result
                )
            elif status == 'PARTIAL':
                return ServiceResult.warning_result(
                    message="Upload partially completed with errors",
                    data=upload_result,
                    warnings=upload_result['errors'][:10]
                )
            else:
                return ServiceResult.error_result(
                    message="Upload failed",
                    errors=upload_result['errors'][:10],
                    metadata=upload_result
                )
                
        except Exception as e:
            logger.error(f"[Upload {upload_id}] Unexpected error: {e}", exc_info=True)
            upload_result['errors'].append(f"System error: {str(e)}")
            
            # Try to save error in history
            try:
                await self._save_upload_history(
                    upload_id, filename, account_id, user_id,
                    upload_result, 'FAILED', start_time, file
                )
            except:
                pass  # Don't fail if history save fails
            
            return ServiceResult.error_result(
                message="Upload processing failed",
                errors=[f"System error: {str(e)}"],
                metadata=upload_result
            )

    async def _do_upload(self, file: bytes, filename: str, account_id: UUID, user_id: UUID, start_time: float, 
                         projects_created: int, projects_updated: int, projects_skipped: int, errors: list,
                         fiscal_year: Optional[str] = None, version_note: Optional[str] = None, workspace_id: Optional[UUID] = None):
        """Internal method to perform the actual upload."""
        default_workspace = None
        
        # 0. Get account base currency from account settings
        account_stmt = select(Account).where(Account.id == account_id)
        account_result = await self.session.execute(account_stmt)
        account = account_result.scalar_one_or_none()
        
        if not account:
            raise ValueError(f"Account {account_id} not found")
        
        self._base_currency = account.currency or "INR"  # Use account currency or default to INR
        logger.info(f"[AOP] Starting upload: file={filename}, account={account_id}, user={user_id}")
        logger.info(f"[AOP] Base currency from account: {self._base_currency}")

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
                # The department field is already set from validation
                # If missing, the service will create one with the name
                if 'department' not in project_data or not project_data.get('department'):
                    project_data['department'] = 'General'

                validated_projects.append(project_data)

            except Exception as e:
                errors.append(f"Row {row_num}: {str(e)}")
                continue

        # 6. Create/update projects using AOPProjectService
        if validated_projects:
            # Use the AOPProjectService for bulk operations
            from .aop_project_service import AOPProjectService
            project_service = AOPProjectService(self.session)
            
            # Use provided workspace or get default workspace for the account
            if workspace_id:
                workspace_stmt = select(Workspace).where(
                    Workspace.id == workspace_id,
                    Workspace.account_id == account_id
                )
                workspace_result = await self.session.execute(workspace_stmt)
                default_workspace = workspace_result.scalar_one_or_none()
                if not default_workspace:
                    raise ValueError(f"Workspace {workspace_id} not found for account {account_id}")
            else:
                workspace_stmt = select(Workspace).where(
                    Workspace.account_id == account_id
                ).limit(1)
                workspace_result = await self.session.execute(workspace_stmt)
                default_workspace = workspace_result.scalar_one_or_none()
                
                if not default_workspace:
                    raise ValueError(f"No workspace found for account {account_id}")
            
            # Call the project service's bulk operation
            result = await project_service.bulk_create_or_update(
                account_id=account_id,
                workspace_id=default_workspace.id,
                projects_data=validated_projects,
                user_id=user_id,
                mode='create_or_update'
            )
            
            # Extract data from ServiceResult
            if result.success and result.data:
                projects_created = result.data.get('created', 0)
                projects_updated = result.data.get('updated', 0)  
                projects_skipped = result.data.get('skipped', 0)
                
                # Add any errors from bulk operation
                if result.data.get('errors'):
                    errors.extend(result.data['errors'])
            else:
                # Handle failed ServiceResult
                if result.message:
                    errors.append(f"Bulk operation failed: {result.message}")
                if result.errors:
                    errors.extend(result.errors)
        elif len(errors) > 0 and projects_created == 0:
            # If no projects were validated and we have errors, provide helpful message
            logger.warning(f"No valid projects found. Total errors: {len(errors)}")
            if len(errors) > 0 and "Missing required fields" in errors[0]:
                # Add a helpful message about column names
                errors.insert(0, "File format issue: Unable to find required columns. Please ensure your file has columns for: Project Name/Description, Department/Unit, and Cost/Budget/Amount")

        # 7. Prepare summary
        processing_time = time.time() - start_time
        processing_time_ms = int(processing_time * 1000)

        # Calculate total processed successfully
        total_successful = projects_created + projects_updated
        total_attempted = len(validated_projects) if validated_projects else len(rows)
        
        # Determine status based on success rate
        # - success: All records processed successfully (100% success)
        # - partial: Some records succeeded, some failed (1-99% success)
        # - failed: No records succeeded (0% success)
        if total_successful > 0 and len(errors) == 0:
            status = 'success'
            is_success = True
        elif total_successful > 0 and len(errors) > 0:
            status = 'partial'
            is_success = False  # UI should show this as partial success
        else:
            status = 'failed'
            is_success = False

        logger.info(f"Upload summary: created={projects_created}, updated={projects_updated}, skipped={projects_skipped}, errors={len(errors)}, status={status}")

        # Log the actual errors for debugging
        if errors:
            logger.warning(f"Upload errors: {errors}")

        # 8. Save upload history for audit trail
        try:
                # Get default workspace if we don't have one
                if not default_workspace:
                    workspace_stmt = select(Workspace).where(
                        Workspace.account_id == account_id
                    ).limit(1)
                    workspace_result = await self.session.execute(workspace_stmt)
                    default_workspace = workspace_result.scalar_one_or_none()
                
                if default_workspace:
                    # Calculate success rate as integer percentage
                    success_rate_int = int(round((total_successful / total_attempted * 100) if total_attempted > 0 else 0))
                    
                    upload_history = AOPUploadHistory(
                        account_id=account_id,
                        workspace_id=default_workspace.id,
                        filename=filename,
                        original_filename=filename,
                        file_size=len(file) if isinstance(file, bytes) else 0,
                        file_type=filename.split('.')[-1].upper() if '.' in filename else 'CSV',
                        status=status.upper(),  # Store as uppercase
                        projects_created=projects_created,
                        projects_updated=projects_updated,
                        projects_skipped=projects_skipped,
                        total_rows=len(rows),
                        total_successful=total_successful,
                        total_failed=len(errors),
                        success_rate=success_rate_int,
                        error_details=errors[:10] if errors else [],  # Store first 10 errors
                        error_count=len(errors),
                        processing_notes=f"Processed {len(rows)} rows from {filename}. FY: {fiscal_year or 'Not specified'}. Note: {version_note or 'None'}",
                        message=self._get_status_message(status, total_successful, len(errors)),
                        processing_time=int(processing_time * 1000),  # Convert to milliseconds
                        uploaded_by=user_id,
                        uploaded_at=datetime.utcnow(),
                        processed_at=datetime.utcnow(),
                        created_by=user_id,
                        updated_by=user_id
                    )
                    
                self.session.add(upload_history)
                await self.session.commit()
                logger.info(f"Saved upload history with ID: {upload_history.id}, status: {status.upper()}, success_rate: {success_rate_int}%")
                
        except Exception as history_error:
            logger.error(f"Failed to save upload history: {history_error}", exc_info=True)
            # Don't fail the upload if history save fails

        # Format file size for display
        file_size_bytes = len(file) if isinstance(file, bytes) else 0
        if file_size_bytes > 1024 * 1024:
            file_size_display = f"{file_size_bytes / (1024*1024):.2f} MB"
        elif file_size_bytes > 1024:
            file_size_display = f"{file_size_bytes / 1024:.1f} KB"
        else:
            file_size_display = f"{file_size_bytes} bytes"
        
        upload_result = {
            'success': is_success,
            'status': status,  # Include explicit status for UI
            'projects_created': projects_created,
            'projects_updated': projects_updated,
            'projects_skipped': projects_skipped,
            'total_rows': len(rows),
            'total_successful': total_successful,
            'total_failed': len(errors),
            'success_rate': round((total_successful / total_attempted * 100) if total_attempted > 0 else 0, 1),
            'errors': errors[:10] if len(errors) > 10 else errors,  # Limit errors to first 10
            'error_count': len(errors),  # Include total error count
            'processing_time': processing_time,
            'uploaded_by': str(user_id),
            'uploaded_at': datetime.utcnow().isoformat(),
            'message': self._get_status_message(status, total_successful, len(errors)),
            'file_size': file_size_bytes,  # Size in bytes
            'file_size_display': file_size_display  # Formatted size
        }
        
        if is_success:
            return ServiceResult.success_result(
                message=upload_result['message'],
                data=upload_result,
                metadata={
                    "upload_stats": {
                        "total_processed": total_attempted,
                        "success_rate": upload_result['success_rate'],
                        "processing_time": processing_time
                    }
                }
            )
        else:
            return ServiceResult.warning_result(
                message=upload_result['message'],
                data=upload_result,
                warnings=[f"Upload partially failed with {len(errors)} errors"],
                metadata={
                    "upload_stats": {
                        "total_processed": total_attempted,
                        "success_rate": upload_result['success_rate'],
                        "processing_time": processing_time
                    }
                }
            )
    
    def _get_status_message(self, status: str, successful: int, failed: int) -> str:
        """Generate user-friendly status message."""
        if status == 'success':
            return f"Successfully processed {successful} record(s)"
        elif status == 'partial':
            return f"Partially successful: {successful} record(s) processed, {failed} failed"
        else:
            return f"Upload failed: {failed} error(s) encountered"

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
        final_data['department'] = extracted_data.get('department', '')  # Changed from dept_name to department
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
        year_allocations = self._extract_year_allocations(row, final_data['total_budget'])
        final_data['year_allocations'] = year_allocations  # Changed from 'years' to 'year_allocations'

        result['data'] = final_data

        return result

    def _get_field(self, row: Dict[str, Any], field_names: list) -> Optional[str]:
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

        # Remove currency symbols from configuration
        currency_config = getattr(self, 'currency_symbols', {})
        symbols_to_remove = currency_config.get('remove', 
                                                ['$', '₹', '€', '£', '¥', 'Rs.', 'Rs', 'INR', 'USD', 'EUR'])
        for symbol in symbols_to_remove:
            str_value = str_value.replace(symbol, '')
        
        # Remove thousands separators
        separators = currency_config.get('thousands_separator', [',', ' '])
        for sep in separators:
            str_value = str_value.replace(sep, '')

        # Final check after cleaning
        if not str_value:
            return Decimal('0')

        try:
            return Decimal(str_value)
        except (ValueError, InvalidOperation):
            logger.warning(f"Could not parse amount value: {value}, defaulting to 0")
            return Decimal('0')

    def _map_priority_value(self, value: Optional[str], default: str = PROPOSAL_PRIORITY_MEDIUM):
        """Map string value to priority constant."""
        if not value:
            return default

        value_lower = str(value).lower().strip()
        
        # Direct mapping
        priority_map = {
            'low': PROPOSAL_PRIORITY_LOW,
            'medium': PROPOSAL_PRIORITY_MEDIUM,
            'high': PROPOSAL_PRIORITY_HIGH,
            'critical': PROPOSAL_PRIORITY_CRITICAL,
            # Numeric mappings
            '1': PROPOSAL_PRIORITY_CRITICAL,
            '2': PROPOSAL_PRIORITY_HIGH,
            '3': PROPOSAL_PRIORITY_MEDIUM,
            '4': PROPOSAL_PRIORITY_LOW,
            # Aliases
            'urgent': PROPOSAL_PRIORITY_CRITICAL,
            'normal': PROPOSAL_PRIORITY_MEDIUM,
            'p1': PROPOSAL_PRIORITY_CRITICAL,
            'p2': PROPOSAL_PRIORITY_HIGH,
            'p3': PROPOSAL_PRIORITY_MEDIUM,
            'p4': PROPOSAL_PRIORITY_LOW
        }
        
        return priority_map.get(value_lower, default)

    def _map_enum_with_config(self, value: str, config: Dict[str, Any], field_key: str):
        """Map enum value using configuration mapping."""
        if not value:
            return config.get('default', '')

        value_lower = str(value).lower().strip()

        # Check value mapping first if it exists
        if 'value_mapping' in config:
            mapped_value = config['value_mapping'].get(value_lower)
            if mapped_value:
                return mapped_value

        # For string fields (type, nature, status), return the original value
        # These are now free-text fields that can contain any value
        if field_key in ['type', 'nature', 'project_status', 'status']:
            return str(value).strip()
        
        # Only apply enum validation for actual enum fields
        if field_key == 'priority':
            # Priority uses constants mapping
            return self._map_priority_value(value, PROPOSAL_PRIORITY_MEDIUM)

        # Default: return the value as-is for string fields
        return str(value).strip() if value else config.get('default', '')

    def _parse_boolean(self, value: Any) -> bool:
        """Parse boolean value from various formats."""
        if isinstance(value, bool):
            return value

        if value is None:
            return False

        str_value = str(value).lower().strip()
        # Use configuration if loaded, otherwise use defaults
        true_values = getattr(self, 'boolean_values', {}).get('true', 
                             ['true', 'yes', 'y', '1', 'ok', 'done', 'issued', '✓', 'x', 'complete'])
        return str_value in true_values

    def _extract_year_allocations(self, row: Dict[str, Any], total_budget: Decimal) -> List[Dict[str, Any]]:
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
        from sqlalchemy.orm import selectinload
        
        stmt = select(AOPProject).where(
            and_(
                AOPProject.account_id == account_id
            )
        ).options(selectinload(AOPProject.department_entity))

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
            # Use the department entity's name
            dept_name = project.department_entity.name if project.department_entity else 'Unknown'

            key = f"{project.name}_{dept_name}"
            self._existing_projects.add(key)

    async def get_upload_history(
        self,
        account_id: UUID,
        limit: int = 10,
        offset: int = 0,
        workspace_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get upload history for an account.
        
        Args:
            account_id: Account UUID
            limit: Maximum records to return
            offset: Pagination offset
            workspace_id: Optional workspace filter
            
        Returns:
            Dictionary with history records and metadata
        """
        from core_platform.entities.core import User
        from sqlalchemy import select
        
        # Get history records using BaseRepository pattern (returns tuple)
        history_records, total_count, total_pages = await self._history_repo.get_history_by_account(
            account_id=account_id,
            limit=limit,
            offset=offset,
            workspace_id=workspace_id
        )
        
        # Fetch user details for each history record
        for record in history_records:
            if hasattr(record, 'uploaded_by') and record.uploaded_by:
                # Get user details
                user_stmt = select(User).where(User.id == record.uploaded_by)
                user_result = await self.session.execute(user_stmt)
                user = user_result.scalar_one_or_none()
                
                # Add user details to record
                if user:
                    record.uploader_name = f"{user.first_name} {user.last_name}".strip() or user.email
                    record.uploader_email = user.email
                else:
                    record.uploader_name = "Unknown User"
                    record.uploader_email = None
        
        # Get statistics
        stats = await self._history_repo.get_upload_stats(
            account_id=account_id,
            workspace_id=workspace_id
        )
        
        try:
            history_data = {
                'history': history_records,
                'total': total_count,
                'total_pages': total_pages,
                'limit': limit,
                'offset': offset,
                'stats': stats
            }
            
            return ServiceResult.success_result(
                message=f"Retrieved {len(history_records)} upload history records",
                data=history_data,
                metadata={
                    "account_id": str(account_id),
                    "total_count": total_count,
                    "total_pages": total_pages,
                    "pagination": {
                        "limit": limit,
                        "offset": offset,
                        "has_more": offset + len(history_records) < total_count
                    }
                }
            )
        except Exception as e:
            logger.error(f"Error getting upload history: {e}")
            return ServiceResult.error_result(
                message="Failed to retrieve upload history",
                errors=[f"Database error: {str(e)}"]
            )
    
    # Note: Bulk operations have been moved to AOPProjectService
    # This service now focuses only on parsing, validating, and preparing data for import
    
    # ========================================
    # New Helper Methods for Improved Upload Flow
    # ========================================
    
    async def _parse_and_validate_file(
        self, 
        file: bytes, 
        filename: str,
        account_id: UUID,
        upload_id: UUID
    ) -> Dict[str, Any]:
        """
        Parse and validate file without transaction.
        
        Returns:
            Dictionary with success flag, parsed projects, and errors
        """
        try:
            logger.info(f"[Upload {upload_id}] Parsing file: {filename}")
            
            # Parse file based on extension
            if filename.lower().endswith('.csv'):
                rows = await self._parse_csv(file)
            elif filename.lower().endswith(('.xlsx', '.xls')):
                rows = await self._parse_excel(file)
            else:
                return {
                    'success': False,
                    'errors': ["Unsupported file format. Use CSV or Excel."]
                }
            
            if not rows:
                return {
                    'success': False,
                    'errors': ["No data found in uploaded file"]
                }
            
            logger.info(f"[Upload {upload_id}] Parsed {len(rows)} rows")
            
            # Load column mapping
            column_config = await self.mapping_loader.load_mapping(
                account_id=account_id,
                config_name="aop_column_mapping"
            )
            self.COLUMN_MAPPING = column_config.get('column_mapping', {})
            self.YEAR_PATTERNS = column_config.get('year_patterns', {}).get('field_types', {})
            
            # Load existing projects for duplicate checking
            await self._load_existing_projects(account_id)
            
            # Validate and prepare projects
            validated_projects = []
            errors = []
            duplicate_check = set()
            
            for row_num, row in enumerate(rows, start=2):
                try:
                    # Skip empty rows
                    if not any(value for value in row.values() if value and str(value).strip()):
                        continue
                    
                    # Validate row
                    validation_result = self._validate_row(row, row_num)
                    if validation_result['error']:
                        errors.append(validation_result['error'])
                        continue
                    
                    project_data = validation_result['data']
                    project_no = project_data.get('project_no')
                    
                    # Check for duplicates within file
                    if project_no and project_no in duplicate_check:
                        errors.append(f"Row {row_num}: Duplicate project number '{project_no}' in file")
                        continue
                    
                    if project_no:
                        duplicate_check.add(project_no)
                        # Mark if existing for update
                        if project_no in self._existing_project_numbers:
                            project_data['_update_existing'] = True
                            project_data['_existing_id'] = self._existing_project_numbers[project_no]
                    
                    # Set default department if missing
                    if 'department' not in project_data or not project_data.get('department'):
                        project_data['department'] = 'General'
                    
                    validated_projects.append(project_data)
                    
                except Exception as e:
                    errors.append(f"Row {row_num}: {str(e)}")
            
            # Return results
            return {
                'success': len(validated_projects) > 0,
                'projects': validated_projects,
                'errors': errors,
                'total_rows': len(rows),
                'valid_count': len(validated_projects)
            }
            
        except Exception as e:
            logger.error(f"[Upload {upload_id}] Parse error: {e}", exc_info=True)
            return {
                'success': False,
                'errors': [f"File parsing failed: {str(e)}"]
            }
    
    async def _process_projects_batch(
        self,
        projects: List[Dict[str, Any]],
        account_id: UUID,
        workspace_id: Optional[UUID],
        user_id: UUID,
        upload_id: UUID,
        batch_size: int = 50
    ) -> Dict[str, Any]:
        """
        Process projects in batches with separate transactions.
        
        Each batch is processed in its own transaction for better error isolation.
        """
        from .aop_project_service import AOPProjectService
        from core_platform.db.async_session import AsyncSessionLocal
        
        result = {
            'projects_created': 0,
            'projects_updated': 0,
            'projects_skipped': 0,
            'errors': [],
            'processing_errors': [],
            'rows_processed': 0
        }
        
        # Get or validate workspace using current session (read-only)
        if workspace_id:
            workspace_stmt = select(Workspace).where(
                Workspace.id == workspace_id,
                Workspace.account_id == account_id
            )
        else:
            workspace_stmt = select(Workspace).where(
                Workspace.account_id == account_id
            ).limit(1)
        
        workspace_result = await self.session.execute(workspace_stmt)
        workspace = workspace_result.scalar_one_or_none()
        
        if not workspace:
            result['errors'].append(f"No workspace found for account {account_id}")
            return result
        
        # Process in batches
        total_projects = len(projects)
        
        for batch_start in range(0, total_projects, batch_size):
            batch_end = min(batch_start + batch_size, total_projects)
            batch = projects[batch_start:batch_end]
            
            logger.info(
                f"[Upload {upload_id}] Processing batch {batch_start//batch_size + 1}: "
                f"projects {batch_start + 1}-{batch_end} of {total_projects}"
            )
            
            # Each batch gets its own session and transaction
            async with AsyncSessionLocal() as batch_session:
                try:
                    async with batch_session.begin():
                        project_service = AOPProjectService(batch_session)
                        
                        batch_result = await project_service.bulk_create_or_update(
                            account_id=account_id,
                            workspace_id=workspace.id,
                            projects_data=batch,
                            user_id=user_id,
                            mode='create_or_update'
                        )
                        
                        if batch_result.success and batch_result.data:
                            result['projects_created'] += batch_result.data.get('created', 0)
                            result['projects_updated'] += batch_result.data.get('updated', 0)
                            result['projects_skipped'] += batch_result.data.get('skipped', 0)
                            result['rows_processed'] += len(batch)
                            
                            if batch_result.data.get('errors'):
                                result['processing_errors'].extend(batch_result.data['errors'])
                        else:
                            # Batch failed - record error but continue with next batch
                            error_msg = f"Batch {batch_start//batch_size + 1} failed: {batch_result.message}"
                            result['errors'].append(error_msg)
                            result['processing_errors'].append(error_msg)
                            logger.error(f"[Upload {upload_id}] {error_msg}")
                            
                except Exception as e:
                    # Log batch failure but continue processing
                    error_msg = f"Batch {batch_start//batch_size + 1} error: {str(e)}"
                    result['errors'].append(error_msg)
                    result['processing_errors'].append(error_msg)
                    logger.error(f"[Upload {upload_id}] {error_msg}", exc_info=True)
        
        return result
    
    async def _save_upload_history(
        self,
        upload_id: UUID,
        filename: str,
        account_id: UUID,
        user_id: UUID,
        result: Dict[str, Any],
        status: str,
        start_time: float,
        file: bytes,
        fiscal_year: Optional[str] = None,
        version_note: Optional[str] = None
    ) -> None:
        """
        Save upload history in separate transaction.
        
        This ensures history is always saved regardless of project processing results.
        """
        try:
            # Create new session for history to avoid transaction conflicts
            async with AsyncSessionLocal() as history_session:
                async with history_session.begin():
                    # Get workspace for history
                    workspace_stmt = select(Workspace).where(
                        Workspace.account_id == account_id
                    ).limit(1)
                    workspace_result = await history_session.execute(workspace_stmt)
                    workspace = workspace_result.scalar_one_or_none()
                    
                    if workspace:
                        processing_time = time.time() - start_time
                        total_attempted = result.get('rows_processed', 0)
                        total_successful = result['projects_created'] + result['projects_updated']
                        success_rate = int((total_successful / total_attempted * 100) if total_attempted > 0 else 0)
                        
                        upload_history = AOPUploadHistory(
                            id=upload_id,
                            account_id=account_id,
                            workspace_id=workspace.id,
                            filename=filename,
                            original_filename=filename,
                            file_size=len(file) if isinstance(file, bytes) else 0,
                            file_type=filename.split('.')[-1].upper() if '.' in filename else 'CSV',
                            status=status.upper(),
                            projects_created=result['projects_created'],
                            projects_updated=result['projects_updated'],
                            projects_skipped=result['projects_skipped'],
                            total_rows=result.get('total_rows', result.get('rows_processed', 0)),
                            total_successful=total_successful,
                            total_failed=len(result.get('errors', [])),
                            success_rate=success_rate,
                            error_details=result.get('errors', [])[:10],  # First 10 errors
                            error_count=len(result.get('errors', [])),
                            processing_notes=f"FY: {fiscal_year or 'Not specified'}. Note: {version_note or 'None'}",
                            message=self._get_status_message(status, total_successful, len(result.get('errors', []))),
                            processing_time=int(processing_time * 1000),  # milliseconds
                            uploaded_by=user_id,
                            uploaded_at=datetime.utcnow(),
                            processed_at=datetime.utcnow(),
                            created_by=user_id,
                            updated_by=user_id
                        )
                        
                        history_session.add(upload_history)
                        await history_session.flush()
                    
                    logger.info(
                        f"[Upload {upload_id}] Saved history: status={status}, "
                        f"success_rate={success_rate}%, created={result['projects_created']}, "
                        f"updated={result['projects_updated']}"
                    )
                    
        except Exception as e:
            logger.error(f"[Upload {upload_id}] Failed to save history: {e}", exc_info=True)
            # Don't raise - history save failure shouldn't fail the upload
    
    def _determine_upload_status(self, result: Dict[str, Any]) -> str:
        """
        Determine upload status based on results.
        
        Returns: 'SUCCESS', 'PARTIAL', or 'FAILED'
        """
        total_successful = result['projects_created'] + result['projects_updated']
        has_errors = len(result.get('errors', [])) > 0
        
        if total_successful > 0 and not has_errors:
            return 'SUCCESS'
        elif total_successful > 0 and has_errors:
            return 'PARTIAL'
        else:
            return 'FAILED'
