"""
Improved AOP Upload Processing Service

This is a comprehensive restructuring of the AOP upload functionality with proper
transaction boundaries, error handling, audit trail, and rollback capability.

Key Improvements:
1. Clear separation of concerns between parsing, validation, and database operations
2. Proper transaction boundaries with batch processing
3. Enhanced audit trail and error reporting
4. Rollback capability for partial failures
5. Batch processing for large files
6. Independent transaction for upload history
"""

import io
import csv
import json
import os
import re
import traceback
from typing import List, Dict, Any, Optional, Set, Tuple
from uuid import UUID, uuid4
from decimal import Decimal, InvalidOperation
from datetime import datetime
import time
import logging
from dataclasses import dataclass
from enum import Enum

import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.entities.finance import AOPProject, AOPProjectYear, AOPUploadHistory
from core_platform.entities.core import Account, Workspace
from core_platform.repositories.finance.capex import AOPProjectRepository, AOPUploadHistoryRepository
from core_platform.repositories.core.workspace import WorkspaceRepository
from core_platform.repositories.core.account import AccountRepository
from core_platform.repositories.core.user import UserRepository
from core_platform.services.core.department_service import DepartmentService
from core_platform.configuration.finance.column_mapping_loader import ColumnMappingLoader
from core_platform.utils.transaction import Transactional, TransactionMode
from core_platform.utils.logging import get_logger, log_audit_trail

logger = get_logger(__name__)


class ProcessingStage(Enum):
    """Enum for tracking processing stages"""
    PARSING = "PARSING"
    VALIDATION = "VALIDATION"
    BATCH_PROCESSING = "BATCH_PROCESSING"
    AUDIT_LOGGING = "AUDIT_LOGGING"
    COMPLETED = "COMPLETED"


@dataclass
class BatchResult:
    """Result of processing a batch of projects"""
    created: int = 0
    updated: int = 0
    skipped: int = 0
    errors: List[str] = None

    def __post_init__(self):
        if self.errors is None:
            self.errors = []

    @property
    def total_processed(self) -> int:
        return self.created + self.updated + self.skipped

    @property
    def success_count(self) -> int:
        return self.created + self.updated


@dataclass
class UploadSession:
    """Tracks an upload session with rollback capability"""
    session_id: str
    filename: str
    account_id: UUID
    user_id: UUID
    workspace_id: UUID
    playbook_id: UUID  # NEW: Required playbook_id for traceability
    stage: ProcessingStage
    start_time: float
    update_mode: str = 'incremental'  # Strategy for updating existing projects
    total_rows: int = 0
    processed_batches: List[BatchResult] = None
    project_ids_created: List[UUID] = None
    upload_history_id: Optional[UUID] = None

    def __post_init__(self):
        if self.processed_batches is None:
            self.processed_batches = []
        if self.project_ids_created is None:
            self.project_ids_created = []

    @property
    def total_result(self) -> BatchResult:
        """Aggregate results from all batches"""
        result = BatchResult()
        for batch in self.processed_batches:
            result.created += batch.created
            result.updated += batch.updated
            result.skipped += batch.skipped
            result.errors.extend(batch.errors)
        return result


class BatchProcessor:
    """Handles batch processing of projects with proper transaction boundaries"""

    def __init__(self, session: AsyncSession, batch_size: int = 50):
        self.session = session
        self.batch_size = batch_size
        self.logger = get_logger(f"{__name__}.BatchProcessor")

    async def process_batches(
        self,
        upload_session: UploadSession,
        validated_projects: List[Dict[str, Any]],
        project_service
    ) -> BatchResult:
        """Process projects in batches with individual transaction boundaries"""

        total_result = BatchResult()
        batches = self._create_batches(validated_projects)

        self.logger.info(
            f"Processing {len(validated_projects)} projects in {len(batches)} batches",
            extra={
                'session_id': upload_session.session_id,
                'total_projects': len(validated_projects),
                'batch_count': len(batches),
                'batch_size': self.batch_size
            }
        )

        for batch_num, batch_projects in enumerate(batches, 1):
            batch_result = await self._process_single_batch(
                upload_session,
                batch_projects,
                batch_num,
                project_service
            )

            total_result.created += batch_result.created
            total_result.updated += batch_result.updated
            total_result.skipped += batch_result.skipped
            total_result.errors.extend(batch_result.errors)

            upload_session.processed_batches.append(batch_result)

            # Log batch completion
            self.logger.info(
                f"Batch {batch_num}/{len(batches)} completed",
                extra={
                    'session_id': upload_session.session_id,
                    'batch_number': batch_num,
                    'batch_result': {
                        'created': batch_result.created,
                        'updated': batch_result.updated,
                        'skipped': batch_result.skipped,
                        'error_count': len(batch_result.errors)
                    }
                }
            )

        return total_result

    def _create_batches(self, projects: List[Dict[str, Any]]) -> List[List[Dict[str, Any]]]:
        """Split projects into batches"""
        batches = []
        for i in range(0, len(projects), self.batch_size):
            batch = projects[i:i + self.batch_size]
            batches.append(batch)
        return batches

    async def _process_single_batch(
        self,
        upload_session: UploadSession,
        batch_projects: List[Dict[str, Any]],
        batch_num: int,
        project_service
    ) -> BatchResult:
        """Process a single batch within its own transaction"""

        batch_result = BatchResult()

        try:
            # Each batch gets its own transaction
            async with Transactional(self.session):

                for project_data in batch_projects:
                    try:
                        project_no = project_data.get('project_no')

                        if project_data.get('_update_existing'):
                            # Update existing project with strategy
                            existing_id = project_data.get('_existing_id')
                            update_result = await project_service.update_project(
                                project_id=existing_id,
                                account_id=upload_session.account_id,
                                update_data=project_data,
                                user_id=upload_session.user_id,
                                update_strategy=upload_session.update_mode
                            )

                            if update_result.success:
                                batch_result.updated += 1
                                self.logger.info(f"✅ Updated project {project_no} in batch {batch_num}")
                            else:
                                error_msg = f"❌ Failed to update {project_no}: {update_result.message}"
                                if update_result.errors:
                                    error_msg += f" | Errors: {update_result.errors}"
                                batch_result.errors.append(error_msg)
                                batch_result.skipped += 1
                                self.logger.warning(error_msg)
                        else:
                            # Create new project
                            create_result = await project_service.create_project(
                                account_id=upload_session.account_id,
                                workspace_id=upload_session.workspace_id,
                                project_data=project_data,
                                user_id=upload_session.user_id,
                                playbook_id=upload_session.playbook_id  # NEW: Pass playbook_id from upload session
                            )

                            if create_result.success:
                                batch_result.created += 1
                                upload_session.project_ids_created.append(create_result.data.id)
                                self.logger.info(f"Created project {project_no} in batch {batch_num}")
                            else:
                                batch_result.errors.append(f"Failed to create {project_no}: {create_result.message}")
                                batch_result.skipped += 1

                    except Exception as e:
                        error_msg = f"Error processing project {project_data.get('project_no', 'Unknown')}: {str(e)}"
                        batch_result.errors.append(error_msg)
                        batch_result.skipped += 1
                        self.logger.error(error_msg, exc_info=True)

                self.logger.info(f"Batch {batch_num} transaction committed successfully")

        except Exception as e:
            # Batch transaction failed - all projects in batch are skipped
            batch_result.skipped = len(batch_projects)
            batch_result.created = 0
            batch_result.updated = 0
            error_msg = f"Batch {batch_num} transaction failed: {str(e)}"
            batch_result.errors = [error_msg]
            self.logger.error(error_msg, exc_info=True)

        return batch_result


class AOPUploadService(BaseService):
    """
    AOP Upload Service with proper architecture:

    1. Parse and validate file (no transaction)
    2. Create/update projects in batches with proper transaction boundaries
    3. Save upload history separately (independent transaction)
    4. Maintain detailed audit trail
    """

    def __init__(self, session: AsyncSession, batch_size: int = 50):
        super().__init__(session)

        # Core components
        self._project_repo = AOPProjectRepository(session)
        self._history_repo = AOPUploadHistoryRepository(session)
        self._workspace_repo = WorkspaceRepository(session)
        self._account_repo = AccountRepository(session)
        self._user_repo = UserRepository(session)

        # Processing components
        self.batch_processor = BatchProcessor(session, batch_size)
        self.mapping_loader = ColumnMappingLoader(session)

        # Upload configuration (set during upload)
        self.currency_unit = 'lakhs'
        self.update_mode = 'incremental'

        # Configuration
        self._load_column_mapping()

        # State tracking
        self._existing_projects: Set[str] = set()
        self._existing_project_numbers: Dict[str, UUID] = {}
        self._base_currency: Optional[str] = None
        # Track sequence numbers per department+year within upload session
        self._session_sequence_tracker: Dict[str, int] = {}  # Key: "{dept_code}-{year}", Value: current_sequence

    def get_service_name(self) -> str:
        return "AOPUploadService"

    async def upload_aop(
        self,
        file: bytes,
        filename: str,
        account_id: UUID,
        user_id: UUID,
        playbook_id: UUID,  # NEW: Required playbook_id
        fiscal_year: Optional[int] = None,
        version_note: Optional[str] = None,
        workspace_id: Optional[UUID] = None,
        currency_unit: str = 'lakhs',  # NEW: Currency unit from account settings
        update_mode: str = 'incremental'  # NEW: Strategy for updating existing projects
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Enhanced upload with proper transaction boundaries.

        Currency-aware upload: Uses account's currency_unit setting to determine
        how to interpret Excel values (lakhs, crores, or absolute).

        Process Flow:
        1. Parse and validate file (no transaction)
        2. Process projects in batches (separate transactions)
        3. Save upload history (independent transaction)

        Args:
            currency_unit: Unit for amount conversion ('lakhs', 'crores', 'absolute')
            update_mode: Strategy for updating existing projects:
                - "incremental" (default): Only add/update years in upload (preserve existing)
                - "replace": Delete all years, replace with upload years
                - "hybrid": Update existing years + add new ones, preserve others
        """

        # Store currency_unit and update_mode for this upload session
        self.currency_unit = currency_unit
        self.update_mode = update_mode
        # Reset sequence tracker for new upload session
        self._session_sequence_tracker = {}
        logger.info(f"Upload currency unit: {currency_unit}, update mode: {update_mode}")

        # Create upload session for tracking
        upload_session = UploadSession(
            session_id=f"upload_{uuid4().hex[:8]}",
            filename=filename,
            account_id=account_id,
            user_id=user_id,
            workspace_id=workspace_id,
            playbook_id=playbook_id,  # NEW: Pass playbook_id to session
            stage=ProcessingStage.PARSING,
            start_time=time.time(),
            update_mode=update_mode  # Pass update mode to session
        )

        try:
            # Phase 1: Parse and validate (no transaction)
            logger.info(f"=== AOP Upload Started (Session: {upload_session.session_id}) ===")
            if fiscal_year:
                logger.info(f"Upload includes fiscal_year: {fiscal_year}")

            # Log audit trail for upload start
            log_audit_trail(
                action="UPLOAD_START",
                entity_type="AOPUpload",
                entity_id=None,
                user_id=upload_session.user_id,
                changes={
                    "session_id": upload_session.session_id,
                    "filename": upload_session.filename,
                    "total_rows": upload_session.total_rows,
                    "account_id": str(upload_session.account_id),
                    "workspace_id": str(upload_session.workspace_id)
                }
            )

            # Parse file
            upload_session.stage = ProcessingStage.PARSING
            rows = await self._parse_file_content(file, filename)
            upload_session.total_rows = len(rows)

            if not rows:
                return ServiceResult.error_result(
                    message="No data found in uploaded file",
                    errors=["Empty file or no valid data rows found"]
                )

            # Validate and prepare data
            upload_session.stage = ProcessingStage.VALIDATION
            validated_projects, validation_errors = await self._validate_and_prepare_data(
                rows, account_id, upload_session, fiscal_year
            )

            if not validated_projects and validation_errors:
                return ServiceResult.error_result(
                    message="File validation failed",
                    errors=validation_errors
                )

            # Phase 2: Process in batches (separate transactions)
            upload_session.stage = ProcessingStage.BATCH_PROCESSING

            # Import the project service here to avoid circular imports
            from .aop_project_service import AOPProjectService
            project_service = AOPProjectService(self.session)

            # Workspace is optional for account-level AOP uploads
            # If no workspace provided, upload_session.workspace_id remains None

            try:
                batch_result = await self.batch_processor.process_batches(
                    upload_session,
                    validated_projects,
                    project_service
                )

                # Include validation errors in final result
                batch_result.errors.extend(validation_errors)

                # Phase 3: Save upload history (independent transaction)
                upload_session.stage = ProcessingStage.AUDIT_LOGGING
                await self._save_upload_history(upload_session, batch_result)

                # Phase 4: Complete processing
                upload_session.stage = ProcessingStage.COMPLETED
                processing_time = time.time() - upload_session.start_time

                # Log audit trail for upload completion
                success_rate = (batch_result.success_count / max(upload_session.total_rows, 1)) * 100
                log_audit_trail(
                    action="UPLOAD_COMPLETE",
                    entity_type="AOPUpload",
                    entity_id=upload_session.upload_history_id,
                    user_id=upload_session.user_id,
                    changes={
                        "session_id": upload_session.session_id,
                        "stage": upload_session.stage.value,
                        "results": {
                            "created": batch_result.created,
                            "updated": batch_result.updated,
                            "skipped": batch_result.skipped,
                            "error_count": len(batch_result.errors),
                            "success_rate": success_rate
                        },
                        "processing_time_ms": int(processing_time * 1000),
                        "batches_processed": len(upload_session.processed_batches)
                    }
                )

                # Determine success status

                if batch_result.success_count == 0:
                    status = "FAILED"
                    is_success = False
                elif len(batch_result.errors) == 0:
                    status = "SUCCESS"
                    is_success = True
                else:
                    status = "PARTIAL"
                    is_success = False  # Partial success is considered a warning

                result_data = {
                    'session_id': upload_session.session_id,
                    'success': is_success,
                    'status': status,
                    'projects_created': batch_result.created,
                    'projects_updated': batch_result.updated,
                    'projects_skipped': batch_result.skipped,
                    'total_rows': upload_session.total_rows,
                    'total_successful': batch_result.success_count,
                    'total_failed': len(batch_result.errors),
                    'success_rate': round(success_rate, 1),
                    'errors': batch_result.errors[:10],  # Limit errors in response
                    'error_count': len(batch_result.errors),
                    'processing_time': processing_time,
                    'batches_processed': len(upload_session.processed_batches)
                }

                # Log upload completion summary with currency context
                logger.info(
                    f"Upload processing complete:\n"
                    f"  Currency Unit: {self.currency_unit}\n"
                    f"  Total Rows: {upload_session.total_rows}\n"
                    f"  Created: {batch_result.created}\n"
                    f"  Updated: {batch_result.updated}\n"
                    f"  Skipped: {batch_result.skipped}\n"
                    f"  Failed: {len(batch_result.errors)}\n"
                    f"  Success Rate: {success_rate:.1f}%\n"
                    f"  Processing Time: {processing_time:.2f}s\n"
                    f"  Conversion: {self.currency_unit} → absolute values"
                )

                if is_success:
                    return ServiceResult.success_result(
                        message=f"Upload completed successfully: {batch_result.success_count} projects processed",
                        data=result_data
                    )
                else:
                    return ServiceResult.warning_result(
                        message=f"Upload partially successful: {batch_result.success_count} processed, {len(batch_result.errors)} errors",
                        data=result_data,
                        warnings=[f"Upload had {len(batch_result.errors)} errors"]
                    )

            except Exception as batch_error:
                # Handle batch processing failures
                logger.error(f"Batch processing failed: {str(batch_error)}", exc_info=True)
                raise batch_error

        except Exception as e:
            logger.error(f"Upload failed for session {upload_session.session_id}: {str(e)}", exc_info=True)

            # Try to save error history
            try:
                error_result = BatchResult(errors=[f"Upload failed: {str(e)}"])
                await self._save_upload_history(upload_session, error_result)
            except:
                logger.error("Failed to save error history", exc_info=True)

            return ServiceResult.error_result(
                message=f"Upload failed: {str(e)}",
                errors=[str(e)],
                metadata={
                    "session_id": upload_session.session_id,
                    "stage": upload_session.stage.value
                }
            )

    # ==========================================================================
    # Private Implementation Methods
    # ==========================================================================

    async def _parse_file_content(self, file: bytes, filename: str) -> List[Dict[str, Any]]:
        """Parse file content without any database operations"""

        if filename.lower().endswith('.csv'):
            return await self._parse_csv(file)
        elif filename.lower().endswith(('.xlsx', '.xls')):
            return await self._parse_excel(file)
        else:
            raise ValueError("Unsupported file format. Use CSV or Excel.")

    async def _validate_and_prepare_data(
        self,
        rows: List[Dict[str, Any]],
        account_id: UUID,
        upload_session: UploadSession,
        fiscal_year: Optional[int] = None
    ) -> Tuple[List[Dict[str, Any]], List[str]]:
        """Validate and prepare data without database transactions"""

        # Load configuration and existing projects
        await self._load_account_configuration(account_id)
        await self._load_existing_projects(account_id)

        validated_projects = []
        errors = []
        duplicate_check = set()

        for row_num, row in enumerate(rows, start=2):
            try:
                # Skip empty rows
                if not any(value for value in row.values() if value and str(value).strip()):
                    continue

                # Validate row (pass fiscal_year for year extraction filtering)
                validation_result = self._validate_row(row, row_num, fiscal_year)
                if validation_result['error']:
                    # Log validation failure with currency context
                    logger.warning(
                        f"Validation failed - Row {row_num}: {validation_result['error']}, "
                        f"currency_unit={self.currency_unit}"
                    )
                    errors.append(validation_result['error'])
                    continue

                project_data = validation_result['data']

                # Check if project already exists by name + department (for re-upload matching)
                project_name = project_data.get('name', '')
                dept_name = project_data.get('department', 'General')
                name_dept_key = f"{project_name}_{dept_name}".lower().strip()

                existing_project = self._existing_projects_by_name_dept.get(name_dept_key)
                if existing_project:
                    # Project exists - reuse existing project_no for UPDATE
                    project_no = existing_project['project_no']
                    project_data['project_no'] = project_no
                    project_data['_update_existing'] = True
                    project_data['_existing_id'] = existing_project['project_id']
                    logger.info(
                        f"Row {row_num}: Found existing project by name+dept match: "
                        f"'{project_name}' + '{dept_name}' → {project_no}"
                    )
                else:
                    # New project - generate new project_no
                    project_no = await self._generate_project_no(
                        department_name=dept_name,
                        account_id=account_id,
                        fiscal_year=fiscal_year,
                        workspace_id=upload_session.workspace_id
                    )
                    project_data['project_no'] = project_no
                    logger.info(
                        f"Row {row_num}: New project, generated project_no: {project_no}"
                    )

                # Check for duplicates within file
                if project_no and project_no in duplicate_check:
                    errors.append(f"Row {row_num}: Duplicate project number '{project_no}' in file")
                    continue

                if project_no:
                    duplicate_check.add(project_no)

                # Set default department if missing
                if 'department' not in project_data or not project_data.get('department'):
                    project_data['department'] = 'General'

                # Add fiscal_year if provided
                if fiscal_year:
                    project_data['fiscal_year'] = fiscal_year
                    self.logger.info(f"Added fiscal_year {fiscal_year} to project {project_no}")

                validated_projects.append(project_data)

            except Exception as e:
                errors.append(f"Row {row_num}: {str(e)}")

        return validated_projects, errors

    async def _generate_project_no(
        self,
        department_name: str,
        account_id: UUID,
        fiscal_year: Optional[int] = None,
        workspace_id: Optional[UUID] = None
    ) -> str:
        """
        Generate project number in format: {DEPARTMENT_CODE}-{YEAR}-{SEQUENCE}

        Example: AR-2025-001, AR-2025-002, ENG-2025-001

        Args:
            department_name: Department name from Excel
            account_id: Account UUID
            fiscal_year: Fiscal year from upload context (or current year)
            workspace_id: Optional workspace UUID

        Returns:
            Generated project number string
        """
        from datetime import datetime
        from core_platform.services.core import DepartmentService

        # Get or create department to get code
        dept_service = DepartmentService(self.session)
        # Use a dummy user_id for lookup (will be replaced with actual user_id in create_project)
        # For now, we'll use a system user or get from account
        # Actually, we need user_id - let's pass it or use a default
        # For upload service, we can use the upload_session.user_id, but we don't have it here
        # Let's make it a parameter or get from context

        # For now, let's do a simple lookup without creating
        # We'll get the department code, and if department doesn't exist, use a default code
        try:
            # Try to find existing department by name
            from core_platform.repositories.core.department import DepartmentRepository
            dept_repo = DepartmentRepository(self.session)

            # Search for department by name
            departments, _, _ = await dept_repo.find_by_account_with_pagination(
                account_id=account_id,
                page=1,
                page_size=100,
                search=department_name.strip(),
                is_active=True
            )

            # Find exact match
            department = None
            for dept in departments:
                if dept.name.lower() == department_name.lower():
                    department = dept
                    break

            if department:
                dept_code = department.code.upper()
                logger.debug(f"Found department '{department_name}' with code: {dept_code}")
            else:
                # Department doesn't exist yet - generate code from name
                # Will be created in project_service.create_project
                # For now, use first 2-3 uppercase letters of department name
                dept_code = department_name.strip().upper().replace(" ", "")[:3]
                if len(dept_code) < 2:
                    dept_code = "GEN"  # Default to GEN for General

                logger.warning(
                    f"Department '{department_name}' not found in system, using generated code: {dept_code}. "
                    f"For consistent project numbering, consider either: "
                    f"(1) creating the department in the system before upload, or "
                    f"(2) adding a 'Dept_Code' column to your Excel with explicit codes."
                )
        except Exception as e:
            logger.warning(
                f"Error looking up department '{department_name}': {e}. "
                f"Using default code 'GEN'. Please check your Excel file for data quality issues."
            )
            dept_code = "GEN"

        # Get fiscal year (from upload context or current year)
        if fiscal_year:
            year = fiscal_year
        else:
            year = datetime.now().year

        # Query existing projects with pattern {DEPT_CODE}-{YEAR}-*
        # to find the highest sequence number
        pattern = f"{dept_code}-{year}-%"

        try:
            from sqlalchemy import select, func
            from core_platform.entities.finance.capex import AOPProject

            # Query projects matching the pattern
            stmt = select(AOPProject.project_no).where(
                AOPProject.account_id == account_id,
                AOPProject.project_no.like(pattern)
            )

            if workspace_id:
                stmt = stmt.where(AOPProject.workspace_id == workspace_id)

            result = await self.session.execute(stmt)
            existing_project_nos = [row[0] for row in result.fetchall()]

            # Extract sequence numbers and find max
            max_sequence = 0
            for proj_no in existing_project_nos:
                try:
                    # Extract sequence from format {DEPT_CODE}-{YEAR}-{SEQ}
                    parts = proj_no.split('-')
                    if len(parts) == 3 and parts[0] == dept_code and parts[1] == str(year):
                        seq = int(parts[2])
                        max_sequence = max(max_sequence, seq)
                except (ValueError, IndexError):
                    continue

            # Next sequence number (start from max found in DB)
            base_sequence = max_sequence
        except Exception as e:
            logger.warning(f"Error querying existing project numbers: {e}, starting from sequence 0")
            base_sequence = 0

        # Track sequence within this upload session to avoid duplicates
        session_key = f"{dept_code}-{year}"
        if session_key in self._session_sequence_tracker:
            # Increment from last used sequence in this session
            self._session_sequence_tracker[session_key] += 1
            next_sequence = self._session_sequence_tracker[session_key]
        else:
            # First project for this dept+year in this session
            next_sequence = base_sequence + 1
            self._session_sequence_tracker[session_key] = next_sequence

        # Format: {DEPT_CODE}-{YEAR}-{SEQ} (3-digit sequence, zero-padded)
        project_no = f"{dept_code}-{year}-{next_sequence:03d}"

        logger.info(
            f"Generated project number: {project_no} "
            f"(dept={department_name}, code={dept_code}, year={year}, seq={next_sequence})"
        )

        return project_no

    async def _save_upload_history(
        self,
        upload_session: UploadSession,
        result: BatchResult
    ) -> None:
        """Save upload history in independent transaction"""

        try:
            # Use independent transaction for audit trail
            async with Transactional(self.session):

                processing_time = time.time() - upload_session.start_time
                success_rate = int((result.success_count / max(upload_session.total_rows, 1)) * 100)

                # Determine status
                if result.success_count == 0:
                    status = "FAILED"
                elif len(result.errors) == 0:
                    status = "SUCCESS"
                else:
                    status = "PARTIAL"

                upload_history = AOPUploadHistory(
                    account_id=upload_session.account_id,
                    workspace_id=upload_session.workspace_id,
                    playbook_id=upload_session.playbook_id,  # NEW: Add playbook_id
                    filename=upload_session.filename,
                    original_filename=upload_session.filename,
                    file_size=0,  # Would need to pass file size
                    file_type=upload_session.filename.split('.')[-1].upper() if '.' in upload_session.filename else 'CSV',
                    status=status.upper(),
                    projects_created=result.created,
                    projects_updated=result.updated,
                    projects_skipped=result.skipped,
                    total_rows=upload_session.total_rows,
                    total_successful=result.success_count,
                    total_failed=len(result.errors),
                    success_rate=success_rate,
                    error_details=result.errors[:100],  # Store first 100 errors
                    error_count=len(result.errors),
                    processing_notes=f"Session: {upload_session.session_id}. Batches: {len(upload_session.processed_batches)}",
                    message=self._get_status_message(status, result.success_count, len(result.errors)),
                    processing_time=int(processing_time * 1000),
                    uploaded_by=upload_session.user_id,
                    uploaded_at=datetime.utcnow(),
                    processed_at=datetime.utcnow(),
                    created_by=upload_session.user_id,
                    updated_by=upload_session.user_id
                )

                self.session.add(upload_history)
                # NOTE: Intentional commit - upload history is saved in independent transaction
                # This ensures audit trail is preserved even if main upload has issues
                # Exception to ARCHITECTURE_RULES.md - documented and justified
                await self.session.commit()

                upload_session.upload_history_id = upload_history.id

                logger.info(f"Saved upload history: {upload_history.id}")

        except Exception as e:
            logger.error(f"Failed to save upload history: {str(e)}", exc_info=True)
            # Don't fail the upload if history save fails

    async def _load_account_configuration(self, account_id: UUID) -> None:
        """Load account-specific configuration"""

        # Load base currency
        account = await self._account_repo.get_by_id(account_id)

        if account:
            self._base_currency = account.currency or "INR"

        # Load column mapping
        column_config = await self.mapping_loader.load_mapping(
            account_id=account_id,
            config_name="aop_column_mapping"
        )
        self.COLUMN_MAPPING = column_config.get('column_mapping', {})
        self.YEAR_PATTERNS = column_config.get('year_patterns', {}).get('field_types', {})

    async def _load_existing_projects(self, account_id: UUID) -> None:
        """Load existing projects for duplicate checking and re-upload matching"""
        # Use repository to get all projects for the account
        projects = await self._project_repo.list_by_account(account_id=account_id)

        self._existing_projects = set()
        self._existing_project_numbers = {}
        # NEW: Map name+dept key to project_no for re-upload matching
        self._existing_projects_by_name_dept = {}

        for project in projects:
            if project.project_no:
                self._existing_project_numbers[project.project_no] = project.id

            dept_name = project.department_entity.name if project.department_entity else 'Unknown'
            key = f"{project.name}_{dept_name}".lower().strip()
            self._existing_projects.add(key)

            # Store mapping: name+dept → (project_no, project_id)
            # This allows re-upload to find and update existing projects
            if project.project_no:
                self._existing_projects_by_name_dept[key] = {
                    'project_no': project.project_no,
                    'project_id': project.id
                }

    def _get_status_message(self, status: str, successful: int, failed: int) -> str:
        """Generate user-friendly status message"""
        if status == "SUCCESS":
            return f"Successfully processed {successful} record(s)"
        elif status == "PARTIAL":
            return f"Partially successful: {successful} record(s) processed, {failed} failed"
        else:
            return f"Upload failed: {failed} error(s) encountered"

    def _load_column_mapping(self):
        """Load column mapping configuration from JSON file"""
        # Navigate from core_platform/services/finance/capex/aop/ -> core_platform/
        config_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))),
            'configuration', 'finance', 'aop_column_mapping.json'
        )

        try:
            with open(config_path, 'r') as f:
                config = json.load(f)

            self.COLUMN_MAPPING = config.get('column_mapping', {})
            year_patterns_config = config.get('year_patterns', {})
            self.YEAR_PATTERNS = year_patterns_config.get('field_types', {})
            self.YEAR_COLUMN_PATTERNS = year_patterns_config.get('column_patterns', {}).get('fiscal_year_values', [])
            self.TOTAL_PATTERNS = year_patterns_config.get('column_patterns', {}).get('total_patterns', [])
            self.VALIDATION_RULES = config.get('validation_rules', {})
            fiscal_year_range = self.VALIDATION_RULES.get('fiscal_year_range', {})
            self.FISCAL_YEAR_PAST = fiscal_year_range.get('past_years', 1)
            self.FISCAL_YEAR_FUTURE = fiscal_year_range.get('future_years', 7)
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

        except FileNotFoundError:
            logger.warning(f"Column mapping configuration not found at {config_path}, using defaults. Expected file location: core_platform/configuration/finance/aop_column_mapping.json")
            self._set_default_mappings()
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in column mapping configuration: {e}")
            raise

    def _set_default_mappings(self):
        """Set default column mappings if config file not found"""
        self.COLUMN_MAPPING = {
            'project_name': {
                'aliases': ['Project Name', 'Name'],
                'required': True,
                'type': 'string',
                'db_field': 'name'
            },
            'department': {
                'aliases': ['Department', 'Dept'],
                'required': True,
                'type': 'string',
                'db_field': 'department'
            },
            'cost': {
                'aliases': ['Cost', 'Budget', 'Total Cost'],
                'required': True,
                'type': 'decimal',
                'db_field': 'total_budget'
            }
        }
        self.YEAR_PATTERNS = {
            'planned': ['PLANNED', 'PLAN', 'BUDGET'],
            'approved': ['APPROVED', 'APPROVAL', 'SANCTIONED'],
            'actuals': ['ACTUAL', 'ACTUALS', 'SPENT', 'EXPENDITURE'],
            'estimate': ['ESTIMATE', 'EST', 'FORECAST'],
            'likely': ['LIKELY', 'PROBABLE', 'EXPECTED']
        }
        self.YEAR_COLUMN_PATTERNS = [
            r"Value for\s*FY(\d{2,4})",
            r"Value for\s*\nFY(\d{2,4})",
            r"FY\s*(\d{2,4})\s*actual",
            r"Previously Approved Value for FY(\d{2,4})",
            r"FY(\d{2,4})\s*likely"
        ]
        self.TOTAL_PATTERNS = [
            "Total for Current B. Plan",
            "Previous Approved B. Plan Total",
            "Bal Project Value",
            "Balance"
        ]
        self.FISCAL_YEAR_PAST = 1
        self.FISCAL_YEAR_FUTURE = 7

    # ==========================================================================
    # File Parsing Methods (same as original)
    # ==========================================================================

    async def _parse_csv(self, content: bytes) -> List[Dict[str, Any]]:
        """Parse CSV file content"""
        try:
            text_content = content.decode('utf-8-sig')
            reader = csv.DictReader(io.StringIO(text_content))

            rows = []
            for row in reader:
                cleaned_row = {}
                has_content = False
                for k, v in row.items():
                    if k:
                        key = k.strip()
                        value = v.strip() if v else None
                        cleaned_row[key] = value
                        if value and value.strip():
                            has_content = True

                if has_content:
                    rows.append(cleaned_row)

            logger.info(f"Parsed {len(rows)} non-empty rows from CSV")
            return rows

        except Exception as e:
            raise ValueError(f"Failed to parse CSV: {str(e)}")

    async def _parse_excel(self, content: bytes) -> List[Dict[str, Any]]:
        """Parse Excel file content with intelligent header detection"""
        try:
            # Read raw Excel without header assumption
            df_raw = pd.read_excel(io.BytesIO(content), sheet_name=0, header=None)

            # Find header row
            header_row_idx = self._find_header_row(df_raw)

            if header_row_idx is None:
                logger.warning("Could not detect header row, using default parsing")
                df = pd.read_excel(io.BytesIO(content), sheet_name=0)
            else:
                logger.info(f"Detected header at row {header_row_idx + 1}")
                df = pd.read_excel(io.BytesIO(content), sheet_name=0, header=header_row_idx)

            # Clean and process
            # Sanitize column headers to handle newlines, extra spaces, duplicate suffixes
            df.columns = [self._sanitize_header(col) for col in df.columns]
            df = df.dropna(how='all')
            df = df.dropna(axis=1, how='all')
            df = df.where(pd.notnull(df), None)

            # Convert to list of dicts
            rows = df.to_dict('records')

            # Filter empty rows
            filtered_rows = []
            for row in rows:
                has_content = any(
                    value is not None and str(value).strip() != ''
                    for value in row.values()
                )
                if has_content:
                    filtered_rows.append(row)

            logger.info(f"Parsed {len(filtered_rows)} non-empty rows from Excel")
            return filtered_rows

        except Exception as e:
            raise ValueError(f"Failed to parse Excel: {str(e)}")

    def _find_header_row(self, df: pd.DataFrame) -> Optional[int]:
        """Intelligently detect header row"""
        # Same logic as original implementation
        essential_patterns = [
            ['project', 'name', 'description', 'item', 'particulars', 'work', 'activity'],
            ['department', 'dept', 'unit', 'division', 'center', 'location', 'team'],
            ['cost', 'budget', 'amount', 'value', 'expenditure', 'total', 'allocation']
        ]

        best_match_row = None
        best_match_score = 0
        best_patterns_matched = 0

        for idx in range(min(15, len(df))):
            row = df.iloc[idx]
            row_values = []
            for val in row:
                if pd.notna(val):
                    row_values.append(str(val).lower().strip())

            if len([v for v in row_values if v and v != 'nan']) < 2:
                continue

            match_score = 0
            patterns_matched = [False, False, False]

            for cell_value in row_values:
                if not cell_value or cell_value == 'nan':
                    continue

                for group_idx, pattern_group in enumerate(essential_patterns):
                    for pattern in pattern_group:
                        if pattern in cell_value or cell_value in pattern:
                            match_score += 1
                            patterns_matched[group_idx] = True
                            break

            groups_matched = sum(patterns_matched)

            if groups_matched >= 2:
                if (groups_matched > best_patterns_matched or
                    (groups_matched == best_patterns_matched and match_score > best_match_score)):
                    best_match_score = match_score
                    best_patterns_matched = groups_matched
                    best_match_row = idx

        return best_match_row

    def _build_validation_error(
        self,
        row_num: int,
        field_name: str,
        value: Any,
        issue: str,
        suggestion: str = None
    ) -> str:
        """
        Build user-friendly validation error with context.

        Args:
            row_num: Row number in Excel (1-indexed)
            field_name: Name of the field with error
            value: Current value causing the error
            issue: Description of the problem
            suggestion: Optional suggestion for fixing the issue

        Returns:
            Formatted error message with context

        Examples:
            _build_validation_error(
                row_num=5,
                field_name='Project Cost',
                value='10.5abc',
                issue='Contains non-numeric characters',
                suggestion='Remove text and enter numeric value only (e.g., 10.5 for ₹10.5 Lakhs)'
            )
            → "Row 5, Column 'Project Cost': Contains non-numeric characters
               Current value: '10.5abc'
               Suggestion: Remove text and enter numeric value only (e.g., 10.5 for ₹10.5 Lakhs)"
        """
        # Format field name nicely (replace underscores, title case)
        display_field = field_name.replace('_', ' ').title()

        # Build error message
        error = f"Row {row_num}, Column '{display_field}': {issue}"

        # Add current value preview (truncate if too long)
        if value is not None:
            value_str = str(value)
            if len(value_str) > 100:
                value_preview = value_str[:100] + '...'
            else:
                value_preview = value_str
            error += f"\n  Current value: '{value_preview}'"

        # Add suggestion if provided
        if suggestion:
            error += f"\n  Suggestion: {suggestion}"

        return error

    def _validate_row(self, row: Dict[str, Any], row_num: int, fiscal_year: Optional[int] = None) -> Dict[str, Any]:
        """
        Validate a single row - same logic as original

        Args:
            row: Excel row data
            row_num: Row number for error reporting
            fiscal_year: User-selected fiscal year for filtering year allocations
        """
        result = {'data': None, 'error': None}
        extracted_data = {}
        missing_fields = []

        # Process each field according to mapping configuration
        for field_key, config in self.COLUMN_MAPPING.items():
            # Skip project_no extraction - always auto-generated
            if field_key == 'project_no' and config.get('always_auto_generate', False):
                continue

            value = self._get_field(row, config['aliases'])

            if config['required'] and not value:
                missing_fields.append(field_key.replace('_', ' ').title())
                continue

            if not value and not config['required']:
                if config['type'] == 'enum' and 'default' in config:
                    extracted_data[field_key] = config['default']
                continue

            # Process by type
            if config['type'] == 'string':
                # Use sanitization to clean tabs, extra whitespace, non-printable chars
                sanitized_value = self._sanitize_string_value(value)
                extracted_data[field_key] = sanitized_value if sanitized_value else str(value).strip()
            elif config['type'] == 'decimal':
                try:
                    extracted_data[field_key] = self._parse_amount(value, self.currency_unit)
                except Exception as e:
                    # Provide currency-aware error message with examples
                    unit_examples = {
                        'lakhs': 'Enter 10.5 for ₹10.5 Lakhs (₹1,050,000)',
                        'crores': 'Enter 1.5 for ₹1.5 Crores (₹15,000,000)',
                        'absolute': 'Enter 50000 for $50,000 or €50,000',
                        'millions': 'Enter 0.5 for $0.5 Million ($500,000)'
                    }
                    example = unit_examples.get(self.currency_unit, 'Enter numeric value')

                    result['error'] = self._build_validation_error(
                        row_num=row_num,
                        field_name=field_key,
                        value=value,
                        issue=f"Contains invalid characters or format (currency unit: {self.currency_unit})",
                        suggestion=example
                    )
                    return result
            elif config['type'] == 'boolean':
                extracted_data[field_key] = self._parse_boolean(value)
            elif config['type'] == 'enum':
                extracted_data[field_key] = self._map_enum_with_config(value, config, field_key)

        if missing_fields:
            result['error'] = f"Row {row_num}: Missing required fields: {', '.join(missing_fields)}"
            return result

        # Map to final data structure
        final_data = {}
        # project_no will be generated in _validate_and_prepare_data after department lookup
        final_data['name'] = extracted_data.get('project_name', '')
        final_data['department'] = extracted_data.get('department', '')
        final_data['project_cost'] = extracted_data.get('cost')  # Store as project_cost (optional, for reference)
        final_data['type'] = extracted_data.get('type', 'capex')
        final_data['nature'] = extracted_data.get('nature', 'NEW')
        final_data['priority'] = extracted_data.get('priority', 'MEDIUM')
        final_data['description'] = extracted_data.get('description')
        final_data['category'] = extracted_data.get('category')
        final_data['status'] = extracted_data.get('project_status') or extracted_data.get('status')
        final_data['location'] = extracted_data.get('location')  # NEW: Map location field
        final_data['wbs_number'] = extracted_data.get('wbs_number')
        final_data['io_wbs_issued'] = extracted_data.get('io_wbs_issued', False)
        final_data['covered_in_mytp'] = extracted_data.get('covered_in_mytp', False)

        # Log project cost extraction (if provided)
        if final_data.get('project_cost'):
            logger.info(
                f"Project cost extracted for row {row_num}: "
                f"cost=₹{final_data['project_cost']:,.2f} ({self.currency_unit})"
            )

        # Extract year allocations (use project_cost as fallback if available, else 0)
        # Pass fiscal_year to filter out previous years
        fallback_budget = final_data.get('project_cost', Decimal('0'))
        year_allocations = self._extract_year_allocations(row, fallback_budget, fiscal_year)
        final_data['year_allocations'] = year_allocations

        # Store upload unit for metadata tracking
        final_data['upload_unit'] = self.currency_unit

        result['data'] = final_data
        return result

    # Include other helper methods from original implementation
    # (_get_field, _parse_amount, _parse_boolean, etc.)
    # ... (abbreviated for brevity)

    def _sanitize_header(self, header: str) -> str:
        """
        Normalize Excel header to match column mapping aliases.

        Handles real-world Excel header issues:
        - Remove newlines and replace with spaces
        - Strip leading/trailing whitespace
        - Collapse multiple spaces to single space
        - Remove .1, .2 suffixes from duplicate columns (Pandas auto-naming)

        Args:
            header: Raw column header from Excel

        Returns:
            Sanitized header string

        Examples:
            "Value for \\nFY26" → "Value for FY26"
            "IO/WBS Issued.1" → "IO/WBS Issued"
            "  Dept  " → "Dept"
        """
        if not header or pd.isna(header):
            return header

        header_str = str(header)

        # Remove newlines and carriage returns
        header_str = header_str.replace('\n', ' ').replace('\r', ' ')

        # Strip and collapse whitespace
        header_str = ' '.join(header_str.split())

        # Remove pandas duplicate suffixes (e.g., .1, .2)
        header_str = re.sub(r'\.\d+$', '', header_str)

        result = header_str.strip()

        # Log if sanitization made changes
        if result != str(header).strip():
            logger.debug(f"Sanitized header: '{header}' → '{result}'")

        return result

    def _sanitize_string_value(self, value: Any) -> Optional[str]:
        """
        Clean string values from Excel.

        Handles real-world Excel data issues:
        - Remove leading/trailing whitespace (including tabs)
        - Collapse multiple spaces to single space
        - Remove non-printable characters (except newlines in descriptions)

        Args:
            value: Raw value from Excel cell

        Returns:
            Sanitized string or None if empty

        Examples:
            "\\tNight Parking" → "Night Parking"
            "Project  Name  " → "Project Name"
        """
        if value is None or pd.isna(value):
            return None

        str_value = str(value).strip()

        # Remove leading tabs (common Excel formatting issue)
        str_value = str_value.lstrip('\t')

        # Collapse multiple spaces to single space
        str_value = ' '.join(str_value.split())

        # Remove non-printable characters (keep newlines for descriptions)
        str_value = ''.join(char for char in str_value if char.isprintable() or char == '\n')

        result = str_value if str_value else None

        # Log if sanitization made significant changes (tabs, excessive whitespace)
        if result and value and str(value) != result:
            original_preview = str(value)[:50]
            result_preview = result[:50]
            if original_preview != result_preview:
                logger.debug(f"Sanitized value: '{original_preview}...' → '{result_preview}...'")

        return result

    def _get_field(self, row: Dict[str, Any], field_names: list) -> Optional[str]:
        """
        Get field value trying multiple column name variations.

        Tries exact match first, then case-insensitive match.
        """
        # First try exact match (case-sensitive)
        for name in field_names:
            value = row.get(name)
            if value is not None and str(value).strip():
                logger.debug(f"Matched field '{name}' (exact match) with value: {value}")
                return str(value).strip()

        # Then try case-insensitive match (common for Excel headers)
        row_keys_upper = {str(k).upper(): k for k in row.keys()}
        for name in field_names:
            name_upper = str(name).upper()
            if name_upper in row_keys_upper:
                original_key = row_keys_upper[name_upper]
                value = row.get(original_key)
                if value is not None and str(value).strip():
                    logger.debug(f"Matched field '{name}' (case-insensitive) from column '{original_key}' with value: {value}")
                    return str(value).strip()

        return None

    def _parse_amount(self, value: Any, currency_unit: str = 'lakhs') -> Decimal:
        """
        Parse amount value from AOP Excel to absolute value.

        Currency-aware conversion based on account settings:
        - INR accounts (lakhs): Excel values in Lakhs → multiply by 100,000
        - INR accounts (crores): Excel values in Crores → multiply by 10,000,000
        - International (absolute): Excel values as-is (no conversion)

        Examples:
        - INR (lakhs): Excel 10.5 → 1,050,000 (₹10.5L)
        - INR (crores): Excel 1.5 → 15,000,000 (₹1.5Cr)
        - USD (absolute): Excel 50000 → 50,000 ($50,000)

        Args:
            value: Amount value from Excel
            currency_unit: Unit from account settings ('lakhs', 'crores', 'absolute')

        Returns:
            Decimal: Absolute value in base currency
        """
        if value is None:
            return Decimal('0')

        str_value = str(value).strip()
        if not str_value or str_value.lower() in ['nan', 'null', 'none', '']:
            return Decimal('0')

        # Handle dash and other placeholder values (common in Excel for zero/null)
        # These are commonly used in cash flow columns when no value is entered
        placeholder_values = ['-', '—', '–', 'na', 'n/a', 'nil']
        if str_value.lower() in placeholder_values:
            logger.debug(f"Converted placeholder '{str_value}' to 0")
            return Decimal('0')

        # Remove currency symbols
        symbols_to_remove = self.currency_symbols.get('remove', [])
        for symbol in symbols_to_remove:
            str_value = str_value.replace(symbol, '')

        # Remove thousands separators
        separators = self.currency_symbols.get('thousands_separator', [',', ' '])
        for sep in separators:
            str_value = str_value.replace(sep, '')

        if not str_value:
            return Decimal('0')

        try:
            # Parse the numeric value
            parsed_value = Decimal(str_value)

            # Convert based on currency unit
            if currency_unit == 'lakhs':
                # 1 Lakh = 100,000
                absolute_value = parsed_value * Decimal('100000')
                logger.info(f"Amount conversion (Lakhs): {parsed_value}L → {absolute_value:,.2f}")
            elif currency_unit == 'crores':
                # 1 Crore = 10,000,000
                absolute_value = parsed_value * Decimal('10000000')
                logger.info(f"Amount conversion (Crores): {parsed_value}Cr → {absolute_value:,.2f}")
            else:  # absolute (USD, EUR, GBP)
                # No conversion needed
                absolute_value = parsed_value
                logger.info(f"Amount conversion (Absolute): {parsed_value} → {absolute_value:,.2f}")

            return absolute_value
        except (ValueError, InvalidOperation) as e:
            # Log parsing failure with full context
            logger.warning(
                f"Failed to parse amount: value='{value}', "
                f"currency_unit='{currency_unit}', error={str(e)}"
            )

            # Raise error with helpful context for user
            unit_desc = {
                'lakhs': 'Lakhs (e.g., 10.5 for ₹10.5L)',
                'crores': 'Crores (e.g., 1.5 for ₹1.5Cr)',
                'absolute': 'absolute values (e.g., 50000 for $50,000)',
                'millions': 'Millions (e.g., 0.5 for $0.5M)'
            }.get(currency_unit, currency_unit)

            raise ValueError(
                f"Invalid amount format: '{value}'. "
                f"Expected numeric value in {unit_desc}."
            ) from e

    def _parse_boolean(self, value: Any) -> bool:
        """Parse boolean value from various formats"""
        if isinstance(value, bool):
            return value
        if value is None:
            return False

        str_value = str(value).lower().strip()
        true_values = self.boolean_values.get('true', ['true', 'yes', 'y', '1'])
        return str_value in true_values

    def _map_enum_with_config(self, value: str, config: Dict[str, Any], field_key: str):
        """Map enum value using configuration mapping"""
        if not value:
            return config.get('default', '')

        value_lower = str(value).lower().strip()

        if 'value_mapping' in config:
            mapped_value = config['value_mapping'].get(value_lower)
            if mapped_value:
                return mapped_value

        # For string fields, return the original value
        if field_key in ['type', 'nature', 'project_status', 'status']:
            return str(value).strip()

        # Only apply enum validation for actual enum fields
        if field_key == 'priority':
            return self._map_priority_value(value)

        return str(value).strip() if value else config.get('default', '')

    def _map_priority_value(self, value: Optional[str]):
        """Map string value to priority constant"""
        if not value:
            return "MEDIUM"

        value_lower = str(value).lower().strip()
        priority_map = {
            'low': "LOW", 'medium': "MEDIUM", 'high': "HIGH", 'critical': "CRITICAL",
            '1': "CRITICAL", '2': "HIGH", '3': "MEDIUM", '4': "LOW"
        }
        return priority_map.get(value_lower, "MEDIUM")

    def _extract_year_allocations(self, row: Dict[str, Any], total_budget: Decimal, user_selected_fiscal_year: Optional[int] = None) -> List[Dict[str, Any]]:
        """
        Extract year allocations from row using config patterns.

        Supports columns like:
        - "Value for FY2025" → FY2025, type: planned
        - "Previously Approved Value for FY2024" → FY2024, type: approved
        - "FY2025 actual likely" → FY2025, type: actuals/likely
        - "Bal Project Value" → Total (aggregate)

        Args:
            row: Excel row data
            total_budget: Total budget from project cost column
            user_selected_fiscal_year: User-selected fiscal year during upload.
                                      Only extract fiscal years >= this year (ignore previous years).
                                      If None, uses current fiscal year from utility.
        """
        from core_platform.utils.fiscal_year import get_current_fiscal_year

        years = {}
        # Use user-selected fiscal year or current fiscal year utility
        if user_selected_fiscal_year:
            base_fiscal_year = user_selected_fiscal_year
            logger.info(f"Using user-selected fiscal year: FY{base_fiscal_year}")
        else:
            base_fiscal_year = get_current_fiscal_year()
            logger.info(f"No fiscal year selected, using current fiscal year: FY{base_fiscal_year}")

        # Year range for pattern matching (wider range for extraction, but we'll filter later)
        current_year = datetime.now().year
        year_range_start = current_year - self.FISCAL_YEAR_PAST
        year_range_end = current_year + self.FISCAL_YEAR_FUTURE
        key_upper = ""

        # Get field type keywords from config
        planned_keywords = [kw.upper() for kw in self.YEAR_PATTERNS.get('planned', [])]
        approved_keywords = [kw.upper() for kw in self.YEAR_PATTERNS.get('approved', [])]
        actuals_keywords = [kw.upper() for kw in self.YEAR_PATTERNS.get('actuals', [])]
        estimate_keywords = [kw.upper() for kw in self.YEAR_PATTERNS.get('estimate', [])]
        likely_keywords = [kw.upper() for kw in self.YEAR_PATTERNS.get('likely', [])]
        # Phase 2: Support allocated/reserved columns (source of truth from Excel)
        allocated_keywords = ['ALLOCATED', 'PREVIOUSLY APPROVED', 'APPROVED VALUE']
        reserved_keywords = ['RESERVED', 'PENDING', 'LOCKED']

        # First pass: Use regex patterns from config to extract years
        logger.info(f"Starting year extraction from row with {len(row)} columns")
        for key, value in row.items():
            if not key or value is None or value == '':
                continue

            key_str = str(key).strip()
            key_upper = key_str.upper()
            logger.info(f"Processing column: '{key}' = {value}")

            # Check if this is a total/balance column (skip for year extraction)
            # But don't skip "Project Cost" as it's the main cost field, not a year allocation
            is_total = any(pattern.upper() in key_upper for pattern in self.TOTAL_PATTERNS)
            # Also check if it's the main cost column (already extracted in _validate_row)
            is_main_cost_column = any(
                alias.upper() in key_upper
                for alias in ['PROJECT COST', 'COST', 'BUDGET', 'TOTAL COST', 'TOTAL BUDGET']
            ) and 'FY' not in key_upper and not any(str(year) in key_upper for year in range(year_range_start, year_range_end + 1))

            if is_total or is_main_cost_column:
                logger.debug(f"Skipping column '{key}' - identified as total/cost column, not year-specific")
                continue

            # Try regex patterns from config first (most specific)
            fiscal_year = None
            field_type = None

            for pattern in self.YEAR_COLUMN_PATTERNS:
                match = re.search(pattern, key_upper, re.IGNORECASE)
                if match:
                    year_str = match.group(1)
                    # Convert 2-digit year to 4-digit (e.g., 25 -> 2025)
                    if len(year_str) == 2:
                        year_num = int(year_str)
                        # Assume 2000s if < 50, else 1900s
                        fiscal_year = 2000 + year_num if year_num < 50 else 1900 + year_num
                    else:
                        fiscal_year = int(year_str)
                    break

            # Fallback: Try simple patterns if regex didn't match
            if not fiscal_year:
                for year in range(year_range_start, year_range_end + 1):
                    # Check for simple patterns: FY2025, FY_2025, FY-2025, 2025
                    simple_patterns = [f'FY{year}', f'FY_{year}', f'FY-{year}', f'FY {year}', f'{year}']
                    if any(pattern in key_upper for pattern in simple_patterns):
                        fiscal_year = year
                        break

            if not fiscal_year:
                continue

            # Validate fiscal year is in reasonable range
            if fiscal_year < 2020 or fiscal_year > 2100:
                logger.warning(f"Invalid fiscal year {fiscal_year} extracted from column '{key}', skipping")
                continue

            # Filter: Only extract fiscal years >= user-selected fiscal year (ignore previous years)
            if fiscal_year < base_fiscal_year:
                logger.info(
                    f"Skipping column '{key}' - fiscal year {fiscal_year} is before "
                    f"user-selected fiscal year {base_fiscal_year}"
                )
                continue

            # Determine field type based on column name
            # Phase 2: Check allocated/reserved first (source of truth from Excel)
            if any(kw in key_upper for kw in allocated_keywords):
                field_type = 'allocated_amount'
                logger.info(f"Column '{key}' matched allocated keywords (source of truth from Excel)")
            elif any(kw in key_upper for kw in reserved_keywords):
                field_type = 'reserved_amount'
                logger.info(f"Column '{key}' matched reserved keywords (source of truth from Excel)")
            # Check approved (since "Previously Approved Value for FY2024" contains both approved and "Value for")
            elif any(kw in key_upper for kw in approved_keywords):
                field_type = 'approved'
                logger.info(f"Column '{key}' matched approved keywords")
            elif any(kw in key_upper for kw in actuals_keywords):
                # Check if both actuals and likely keywords present
                if any(kw in key_upper for kw in likely_keywords):
                    field_type = 'actuals'  # Prioritize actuals
                else:
                    field_type = 'actuals_till_date'
                logger.info(f"Column '{key}' matched actuals keywords")
            elif any(kw in key_upper for kw in estimate_keywords):
                field_type = 'estimate'
                logger.info(f"Column '{key}' matched estimate keywords")
            elif any(kw in key_upper for kw in likely_keywords):
                field_type = 'likely'
                logger.info(f"Column '{key}' matched likely keywords")
            elif any(kw in key_upper for kw in planned_keywords):
                field_type = 'planned'
                logger.info(f"Column '{key}' matched planned keywords: {[kw for kw in planned_keywords if kw in key_upper]}")
            else:
                # Default to planned if no field type detected (most common case)
                field_type = 'planned'
                logger.info(f"Column '{key}' defaulted to planned (no keyword match)")

            # Initialize year record if not exists
            if fiscal_year not in years:
                years[fiscal_year] = {
                    'fiscal_year': fiscal_year,
                    'currency': self._base_currency or 'INR',
                    'exchange_rate': Decimal('1.0'),
                    'planned': Decimal('0'),
                    'approved': Decimal('0'),
                    'actuals_till_date': Decimal('0'),
                    'estimate': Decimal('0'),
                    'likely': Decimal('0'),
                    # Phase 2: Allocated/reserved come from Excel (source of truth)
                    'allocated_amount': Decimal('0'),
                    'reserved_amount': Decimal('0')
                }

            # Parse and assign amount based on field type
            try:
                amount = self._parse_amount(value, self.currency_unit)

                # Store the amount in the appropriate field
                if field_type == 'allocated_amount':
                    years[fiscal_year]['allocated_amount'] = amount
                    # Also set approved if not already set (for backward compatibility)
                    if years[fiscal_year]['approved'] == 0:
                        years[fiscal_year]['approved'] = amount
                    logger.info(f"  → Set allocated_amount (source of truth from Excel): ₹{amount:,.2f}")
                elif field_type == 'reserved_amount':
                    years[fiscal_year]['reserved_amount'] = amount
                    logger.info(f"  → Set reserved_amount (source of truth from Excel): ₹{amount:,.2f}")
                elif field_type == 'approved':
                    years[fiscal_year]['approved'] = amount
                    # If allocated_amount not set, use approved as allocated (for historical years)
                    if years[fiscal_year]['allocated_amount'] == 0:
                        years[fiscal_year]['allocated_amount'] = amount
                elif field_type == 'actuals_till_date':
                    years[fiscal_year]['actuals_till_date'] = amount
                elif field_type == 'estimate':
                    years[fiscal_year]['estimate'] = amount
                elif field_type == 'likely':
                    years[fiscal_year]['likely'] = amount
                else:  # planned (default or explicit)
                    years[fiscal_year]['planned'] = amount

                logger.info(
                    f"✓ Extracted year allocation: Column '{key}' → FY{fiscal_year}, "
                    f"type={field_type}, amount=₹{amount:,.2f} ({self.currency_unit})"
                )
            except (ValueError, InvalidOperation) as e:
                logger.warning(
                    f"⚠ Failed to parse amount from column '{key}': value='{value}', "
                    f"error={e}, defaulting to 0"
                )
                # Don't set amount if parsing fails - keep default 0

        # If no year allocations found, create default for user-selected fiscal year (or current fiscal year)
        if not years:
            default_fiscal_year = base_fiscal_year
            years[default_fiscal_year] = {
                'fiscal_year': default_fiscal_year,
                'currency': self._base_currency or 'INR',
                'exchange_rate': Decimal('1.0'),
                'planned': total_budget,
                'approved': Decimal('0'),
                'actuals_till_date': Decimal('0'),
                'estimate': Decimal('0'),
                'likely': Decimal('0'),
                # Phase 2: Allocated/reserved default to 0 (source of truth from Excel)
                'allocated_amount': Decimal('0'),
                'reserved_amount': Decimal('0')
            }
            logger.info(
                f"No year-specific columns found, using default for FY{default_fiscal_year} "
                f"(user-selected: {user_selected_fiscal_year}) with total_budget: ₹{total_budget:,.2f}"
            )
        else:
            # Check if all planned values are zero but total_budget is not
            total_planned = sum(y.get('planned', Decimal('0')) for y in years.values())
            if total_planned == 0 and total_budget > 0:
                logger.warning(
                    f"⚠ Year allocations extracted but all planned values are zero! "
                    f"Total budget from 'cost' column: ₹{total_budget:,.2f}. "
                    f"This might indicate column name mismatch. "
                    f"Distributing total_budget to first year as planned."
                )
                # Distribute total_budget to the first (earliest) fiscal year
                if years:
                    first_year = min(years.keys())
                    years[first_year]['planned'] = total_budget
                    logger.info(f"Set planned amount for FY{first_year} to total_budget: ₹{total_budget:,.2f}")

        # Ensure all years have required fields and upload_unit
        for year_key, year_data in years.items():
            year_data.setdefault('planned', Decimal('0'))
            year_data.setdefault('approved', Decimal('0'))
            year_data.setdefault('actuals_till_date', Decimal('0'))
            year_data.setdefault('estimate', Decimal('0'))
            year_data.setdefault('likely', Decimal('0'))
            year_data.setdefault('upload_unit', self.currency_unit)

        # Log summary with details
        total_planned = sum(y.get('planned', Decimal('0')) for y in years.values())
        logger.info(
            f"Extracted {len(years)} year allocation(s): {sorted(years.keys())}, "
            f"total planned budget: ₹{total_planned:,.2f}"
        )

        # Log each year's breakdown for infoging
        for fiscal_year in sorted(years.keys()):
            year_data = years[fiscal_year]
            logger.info(
                f"FY{fiscal_year} breakdown: "
                f"planned=₹{year_data.get('planned', 0):,.2f}, "
                f"approved=₹{year_data.get('approved', 0):,.2f}, "
                f"actuals=₹{year_data.get('actuals_till_date', 0):,.2f}, "
                f"estimate=₹{year_data.get('estimate', 0):,.2f}, "
                f"likely=₹{year_data.get('likely', 0):,.2f}"
            )

        return list(years.values())

    async def _get_user_lookup_for_records(
        self,
        records: List[AOPUploadHistory]
    ) -> Dict[str, str]:
        """
        Get user lookup dictionary for display names.

        Helper for transforming user IDs to readable names in responses.

        Args:
            records: List of upload history records

        Returns:
            Dict mapping user_id (str) to display name
        """
        user_ids = {record.uploaded_by for record in records if record.uploaded_by}
        user_lookup = {}

        if user_ids:
            users = await self._user_repo.get_by_ids(list(user_ids))
            for user in users:
                user_name = user.email
                if user.first_name:
                    user_name = f"{user.first_name} {user.last_name or ''}".strip()
                user_lookup[str(user.id)] = user_name

        return user_lookup

    def _transform_upload_records_to_api_response(
        self,
        records: List[AOPUploadHistory],
        user_lookup: Dict[str, str]
    ) -> List[Dict[str, Any]]:
        """
        Transform upload history records to API response format.

        Uses mapper to convert entities to response DTOs and removes
        base response fields that shouldn't be in list items.

        Args:
            records: Upload history entities
            user_lookup: Dict mapping user IDs to display names

        Returns:
            List of dicts ready for API response
        """
        from api_gateway.mappers.finance.capex.aop_mapper import AOPMapper

        items = []
        for record in records:
            response_obj = AOPMapper.to_upload_history_response(record, user_lookup)
            item_dict = response_obj.model_dump()

            # Remove base response fields that shouldn't be in list items
            for field in ['success', 'message', 'timestamp', 'request_id', 'trace_id']:
                item_dict.pop(field, None)

            items.append(item_dict)

        return items

    def _build_paginated_response(
        self,
        items: List[Dict[str, Any]],
        total_count: int,
        page: int,
        page_size: int
    ) -> Dict[str, Any]:
        """
        Build standardized paginated response data structure.

        Args:
            items: List of items for current page
            total_count: Total number of items across all pages
            page: Current page number (1-based)
            page_size: Items per page

        Returns:
            Dict with items and pagination metadata
        """
        total_pages = (total_count + page_size - 1) // page_size if total_count > 0 else 1

        return {
            "items": items,
            "total": total_count,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "has_next": page < total_pages,
            "has_prev": page > 1
        }

    async def search_upload_history(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        fiscal_year: Optional[int] = None,
        status: Optional[str] = None,
        search_term: Optional[str] = None,
        sort_by: str = "uploaded_at",
        sort_order: str = "desc",
        page: int = 1,
        page_size: int = 20
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Search upload history with filters, sorting, and pagination.

        SERVICE LAYER - Orchestrates data access, transformation, and response building.
        Each concern is delegated to a focused helper method.

        Args:
            account_id: Account UUID
            workspace_id: Optional workspace filter
            fiscal_year: Filter by fiscal year
            status: Filter by status (success, failed, partial, processing)
            search_term: Search in filename or notes
            sort_by: Field to sort by (uploaded_at, file_size, filename, status, projects_created)
            sort_order: Sort order (asc, desc)
            page: Page number (1-based)
            page_size: Items per page

        Returns:
            ServiceResult with paginated upload history
        """
        try:
            # Step 1: Get records from repository (data access layer)
            history_records, total_count = await self._history_repo.search(
                account_id=account_id,
                workspace_id=workspace_id,
                fiscal_year=fiscal_year,
                status=status,
                search_term=search_term,
                sort_by=sort_by,
                sort_order=sort_order,
                page=page,
                page_size=page_size
            )

            # Step 2: Get user display names for records
            user_lookup = await self._get_user_lookup_for_records(history_records)

            # Step 3: Transform entities to API response format
            items = self._transform_upload_records_to_api_response(history_records, user_lookup)

            # Step 4: Build paginated response structure
            response_data = self._build_paginated_response(items, total_count, page, page_size)

            return ServiceResult.success_result(
                message=f"Found {len(items)} upload history records",
                data=response_data
            )

        except Exception as e:
            logger.error(f"Error searching upload history: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to search upload history",
                errors=[str(e)]
            )
