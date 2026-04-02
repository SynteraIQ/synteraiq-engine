"""
AOP Project Service - Production-ready implementation for managing AOP projects.

This service handles:
- CRUD operations for AOP projects
- Year allocation management
- Budget tracking and validation
- Multi-currency support
- Bulk operations for uploads
"""

from typing import List, Optional, Dict, Any
from uuid import UUID, uuid4
from decimal import Decimal
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError
from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
# Removed deprecated audit_financial import - use @audit_event from core_platform.services.audit if needed
from core_platform.utils.logging import (
    get_logger,
    log_timing,
    LogEvent,
    log_audit_trail
)
from core_platform.entities.finance import AOPProject, AOPProjectYear
from core_platform.entities.finance.budget_allocation import BudgetAllocation
from core_platform.repositories.finance.capex import AOPProjectRepository, AOPProjectYearRepository
from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository
from core_platform.exceptions import ValidationException, BusinessException
from core_platform.services.mixins.safe_update_mixin import SafeUpdateMixin
from api_gateway.mappers.finance.capex.aop_mapper import AOPMapper
from core_platform.utils.currency_utils import normalize_unit, format_currency

logger = get_logger(__name__)



class AOPProjectService(BaseService, SafeUpdateMixin):
    """Service for managing AOP Projects with production patterns."""

    def __init__(self, session: AsyncSession):
        """Initialize service with database session."""
        super().__init__(session)

        # Initialize repositories
        self._project_repo = AOPProjectRepository(session)
        self._year_repo = AOPProjectYearRepository(session)
        self._budget_repo = BudgetAllocationRepository(session)

        # Required for SafeUpdateMixin
        self.entity_class = AOPProject
        self.special_fields = {'year_allocations'}  # Fields that need special handling

        # Keep repository for backward compatibility
        self.repository = self._project_repo

    def get_service_name(self) -> str:
        """Return the service name for logging and metrics."""
        return "AOPProjectService"

    async def _write_aop_project_entity_audit(
        self,
        session: AsyncSession,
        project: AOPProject,
        action: str,
        performed_by: Optional[UUID] = None
    ) -> None:
        """Write one row to aop_project_audit_logs for Version History."""
        from core_platform.entities.audit.finance.capex.aop_project import AOPProjectAudit

        def _snapshot(p: AOPProject) -> Dict[str, Any]:
            return {
                "id": str(p.id),
                "project_no": getattr(p, "project_no", None),
                "name": getattr(p, "name", None),
                "department_id": str(p.department_id) if getattr(p, "department_id", None) else None,
                "workspace_id": str(p.workspace_id) if getattr(p, "workspace_id", None) else None,
                "account_id": str(p.account_id) if getattr(p, "account_id", None) else None,
                "playbook_id": str(p.playbook_id) if getattr(p, "playbook_id", None) else None,
                "status": getattr(p, "status", None),
                "fiscal_year": getattr(p, "fiscal_year", None),
            }

        audit = AOPProjectAudit(
            id=uuid4(),
            entity_id=project.id,
            action=action,
            performed_by=performed_by,
            performed_at=datetime.now(timezone.utc),
            new_values=_snapshot(project),
            project_no=project.project_no,
            project_name=project.name,
            department_id=getattr(project, "department_id", None),
            workspace_id=getattr(project, "workspace_id", None),
            account_id=getattr(project, "account_id", None),
            playbook_id=getattr(project, "playbook_id", None),
        )
        from core_platform.services.audit.entity_audit_writers import safe_audit_write
        await safe_audit_write(session, audit)

    @log_timing("create_aop_project")
    async def create_project(
        self,
        account_id: UUID,
        workspace_id: UUID,
        project_data: Dict[str, Any],
        user_id: UUID,
        playbook_id: Optional[UUID] = None  # NEW: Optional playbook_id (can come from project_data or parameter)
    ) -> ServiceResult[AOPProject]:
        """
        Create a new AOP Project.

        Args:
            account_id: Account UUID
            workspace_id: Workspace UUID
            project_data: Project data dictionary
            user_id: User creating the project

        Returns:
            Created AOPProject

        Raises:
            ValidationException: If data validation fails
            BusinessException: If project already exists
        """
        try:

            # NOTE:
            # - Project existence check is done in upload service BEFORE calling create_project
            # - Project_no is always auto-generated in upload service
            # - This method assumes the project doesn't exist and project_no is already set
            # - If project exists, update_project should be called instead

            # Validate only name
            if not project_data.get('name'):
                self.service_logger.log_validation_error(
                    field="name",
                    value="<empty>",
                    rule="required_field",
                    entity_type="AOPProject"
                )
                return ServiceResult.error_result(
                    message="Project name is required",
                    errors=["name field is required"],
                    metadata={"validation_error": True}
                )

            # Get or create department if not provided
            if 'department_id' not in project_data or not project_data['department_id']:
                # Only create department if department name is explicitly provided
                dept_name = project_data.get('department')
                if dept_name and dept_name.strip():
                    from core_platform.services.core import DepartmentService
                    dept_service = DepartmentService(self.session)
                    department = await dept_service.get_or_create_by_name(
                        account_id=account_id,
                        department_name=dept_name.strip(),
                        user_id=user_id
                    )
                    project_data['department_id'] = department.id
                else:
                    # Allow None department - no hardcoded fallback
                    project_data['department_id'] = None

            # Always auto-generate project_no (caller should not provide it)
            project_no = await self._generate_project_no(
                account_id=account_id,
                department_id=project_data['department_id'],
                workspace_id=workspace_id,
                fiscal_year=project_data.get('fiscal_year')
            )
            project_data['project_no'] = project_no

            # Get playbook_id (from parameter or project_data)
            final_playbook_id = playbook_id or project_data.get('playbook_id')
            if not final_playbook_id:
                return ServiceResult.error_result(
                    message="playbook_id is required for AOP projects",
                    errors=["playbook_id must be provided"],
                    metadata={"validation_error": True}
                )

            budget_type = (project_data.get('budget_type') or 'budgeted').lower()
            if budget_type not in ('budgeted', 'unbudgeted'):
                budget_type = 'budgeted'

            # Currency: API optional; defaults to INR on model
            _cur = project_data.get('currency')
            _currency_str = (str(_cur).strip().upper()[:3] if _cur else 'INR')

            # Create project using repository
            project_entity = AOPProject(
                account_id=account_id,
                workspace_id=workspace_id,
                playbook_id=final_playbook_id,  # NEW: Required field
                project_no=project_data['project_no'],
                name=project_data['name'],
                description=project_data.get('description'),
                department_id=project_data['department_id'],
                type=project_data.get('type', 'capex'),
                nature=project_data.get('nature', 'new'),
                priority=project_data.get('priority', 'medium'),
                status=project_data.get('status', 'draft'),
                io_wbs_issued=bool(project_data.get('io_wbs_number') or project_data.get('wbs_number')),
                wbs_number=project_data.get('wbs_number') or project_data.get('io_wbs_number'),
                category=project_data.get('category'),
                location=project_data.get('location'),
                project_cost=project_data.get('project_cost'),  # NEW: Store project_cost (optional, for reference)
                covered_in_mytp=bool(project_data.get('covered_in_mytp', False)),
                currency=_currency_str,
                fiscal_year=project_data.get('fiscal_year'),
                budget_type=budget_type,
                created_by=user_id,
                updated_by=user_id
            )

            project = await self._project_repo.create_entity(project_entity)

            # Add year allocations if provided using repository
            total_project_budget = Decimal('0')
            if 'year_allocations' in project_data:
                # Get upload_unit from project_data (currency-aware: lakhs/crores/absolute)
                upload_unit = project_data.get('upload_unit', 'lakhs')

                for year_data in project_data['year_allocations']:
                    year_entity = AOPProjectYear(
                        account_id=account_id,
                        project_id=project.id,
                        fiscal_year=year_data['fiscal_year'],
                        planned=Decimal(str(year_data.get('planned', 0))),
                        approved=Decimal(str(year_data.get('approved', 0))),
                        actuals_till_date=Decimal(str(year_data.get('actuals_till_date', year_data.get('actuals', 0)))),  # Support both 'actuals' and 'actuals_till_date'
                        estimate=Decimal(str(year_data.get('estimate', 0))),
                        likely=Decimal(str(year_data.get('likely', 0))),
                        # Allocated/reserved come from Excel/manual (source of truth)
                        allocated_amount=Decimal(str(year_data.get('allocated_amount', year_data.get('approved', 0)))),  # From Excel "Previously Approved" or manual
                        reserved_amount=Decimal(str(year_data.get('reserved_amount', 0))),  # From Excel if column exists, or manual
                        upload_unit=year_data.get('upload_unit', upload_unit),  # Use from year_data if provided, otherwise from project_data
                        created_by=user_id,
                        updated_by=user_id
                    )
                    await self._year_repo.create_entity(year_entity)

                    # Accumulate total budget from planned amounts
                    total_project_budget += year_entity.planned

                    # 🆕 AUTO-CREATE BUDGET ALLOCATION FOR THIS PROJECT YEAR
                    # This is the PRODUCTION solution - no scripts needed!
                    if year_entity.planned > 0:
                        await self._create_budget_allocation_for_project_year(
                            project=project,
                            year_entity=year_entity,
                            user_id=user_id,
                            selected_fiscal_year=project_data.get('fiscal_year')
                        )

            # Update persistent total_budget field (Phase 2: Make AOPProjectYear source of truth)
            project.total_budget = total_project_budget
            project.updated_by = user_id
            project.updated_at = datetime.utcnow()
            # Entity is already in session, just flush to persist changes
            await self.session.flush()

            logger.info(
                f"✓ Created AOP project {project.project_no} with ID {project.id}\n"
                f"  Total Budget: ₹{total_project_budget:,.2f} (persistent field updated)\n"
                f"  Budget Allocations: {len(project_data.get('year_allocations', []))} created"
            )

            # Log successful AOP project creation with audit trail
            log_audit_trail(
                action="CREATE",
                entity_type="AOPProject",
                entity_id=project.id,
                user_id=user_id,
                changes={
                    "initial_data": {
                        "project_no": project.project_no,
                        "name": project.name,
                        "department_id": str(project.department_id) if project.department_id else None,
                        "type": project.type,
                        "status": project.status,
                        "fiscal_year": project.fiscal_year
                    },
                    "year_allocations_count": len(project_data.get('year_allocations', []))
                }
            )

            # Notify HOD/SPG when unbudgeted project with zero total planned across years is created
            if total_project_budget == 0:
                try:
                    from core_platform.services.notification_dispatcher import send_notification
                    from core_platform.entities.core.notification_types import NotificationType
                    from core_platform.repositories.core.business_role import BusinessRoleRepository
                    from core_platform.repositories.playbook.role_map import RoleMapRepository

                    role_repo = BusinessRoleRepository(self.session)
                    role_map_repo = RoleMapRepository(self.session)
                    recipients: List[UUID] = []

                    # HOD for department (if department exists)
                    if project.department_id:
                        hod_role = await role_repo.find_by_code(account_id=account_id, code="HOD")
                        if hod_role:
                            hod_ids = await role_map_repo.get_users_by_membership_and_role(
                                business_role_id=hod_role.id,
                                department_id=project.department_id,
                                account_id=account_id
                            )
                            recipients.extend(hod_ids)

                    # SPG (account scope)
                    spg_ids = await role_map_repo.get_user_ids_by_business_role_code("SPG", account_id)
                    recipients.extend(spg_ids)

                    recipients = list(dict.fromkeys(recipients))  # Dedupe
                    if recipients:
                        await send_notification(
                            session=self.session,
                            notification_type=NotificationType.UNBUDGETED_PROJECT_CREATED,
                            recipients=recipients,
                            context={
                                "project_name": project.name,
                                "project_no": project.project_no,
                                "project_id": str(project.id),
                                "department": str(project.department_id) if project.department_id else "",
                            },
                        )
                        logger.info(f"Unbudgeted project notification sent to {len(recipients)} HOD/SPG recipients")
                except Exception as e:
                    logger.warning(f"Failed to send unbudgeted project notification: {e}")

            # Write to entity audit table (aop_project_audit_logs) for Version History
            try:
                await self._write_aop_project_entity_audit(
                    session=self.session,
                    project=project,
                    action="create",
                    performed_by=user_id
                )
            except Exception as e:
                logger.warning(f"Entity audit write failed (project still created): {e}", exc_info=True)

            return ServiceResult.success_result(
                message=f"AOP project '{project.project_no}' created successfully",
                data=project,
                metadata={
                    "project_id": str(project.id),
                    "project_no": project.project_no,
                    "name": project.name,
                    "year_allocations_count": len(project_data.get('year_allocations', [])),
                    "total_budget_allocated": str(total_project_budget),
                    "budget_allocation_created": total_project_budget > 0
                }
            )

        except ValidationException as e:
            logger.error(
                f"AOP project creation validation error: {e}",
                extra={
                    'project_no': project_data.get('project_no'),
                    'project_name': project_data.get('name'),
                    'account_id': str(account_id),
                    'validation_error': str(e)
                }
            )
            return ServiceResult.error_result(
                message=str(e),
                errors=[f"Validation error: {str(e)}"],
                metadata={"validation_error": True}
            )
        except BusinessException as e:
            logger.error(
                f"AOP project creation business error: {e}",
                extra={
                    'project_no': project_data.get('project_no'),
                    'project_name': project_data.get('name'),
                    'account_id': str(account_id),
                    'business_error': str(e)
                }
            )
            return ServiceResult.error_result(
                message=str(e),
                errors=[f"Business error: {str(e)}"],
                metadata={"business_error": True}
            )
        except Exception as e:
            logger.error(f"Error creating AOP project: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to create AOP project: {str(e)}",
                errors=[f"System error: {str(e)}"]
            )

    async def create_or_update(
        self,
        account_id: UUID,
        workspace_id: UUID,
        project_data: Dict[str, Any],
        user_id: UUID,
        playbook_id: Optional[UUID] = None,
        update_strategy: str = 'incremental'
    ) -> ServiceResult[AOPProject]:
        """
        Create or update an AOP project based on name + department.

        This method:
        1. Gets/creates department from project_data['department']
        2. Finds existing project by name + department_id
        3. If found → calls update_project()
        4. If not found → calls create_project()

        Args:
            account_id: Account UUID
            workspace_id: Workspace UUID
            project_data: Project data dictionary (must include 'name' and 'department')
            user_id: User performing the operation
            playbook_id: Optional playbook UUID
            update_strategy: Strategy for updating ('incremental', 'replace', 'hybrid')

        Returns:
            ServiceResult with created/updated AOPProject and metadata indicating action taken
        """
        try:
            # Get project name and department name (required)
            project_name = project_data.get('name', '').strip()
            if not project_name:
                return ServiceResult.error_result(
                    message="Project name is required",
                    errors=["name field is required"],
                    metadata={"validation_error": True}
                )

            dept_name = project_data.get('department', '').strip()
            if not dept_name:
                return ServiceResult.error_result(
                    message="Department is required",
                    errors=["department field is required"],
                    metadata={"validation_error": True}
                )

            # Get or create department - prefer code if provided, otherwise use name
            from core_platform.services.core import DepartmentService
            dept_service = DepartmentService(self.session)

            dept_code = project_data.get('department_code', '').strip()
            if dept_code:
                # Use department code (authoritative identifier)
                department = await dept_service.get_or_create_by_code(
                    account_id=account_id,
                    department_code=dept_code,
                    department_name=dept_name,
                    user_id=user_id
                )
            else:
                # Fall back to name-based lookup (backwards compatibility)
                department = await dept_service.get_or_create_by_name(
                    account_id=account_id,
                    department_name=dept_name,
                    user_id=user_id
                )

            project_data['department_id'] = department.id

            # Find existing project by exact name + department_id match
            # Use direct query for exact match (not partial search)
            from sqlalchemy import select, and_, func
            from core_platform.entities.finance.capex import AOPProject

            stmt = select(AOPProject).where(
                and_(
                    AOPProject.account_id == account_id,
                    AOPProject.department_id == department.id,
                    func.lower(func.trim(AOPProject.name)) == project_name.lower().strip()
                )
            ).limit(1)

            result = await self.session.execute(stmt)
            existing_project = result.scalar_one_or_none()

            if existing_project:
                # Project exists - update it

                update_result = await self.update_project(
                    project_id=existing_project.id,
                    account_id=account_id,
                    update_data=project_data,
                    user_id=user_id,
                    update_strategy=update_strategy
                )

                if update_result.success:
                    # Add metadata to indicate this was an update
                    update_result.metadata = update_result.metadata or {}
                    update_result.metadata['action'] = 'updated'
                    update_result.metadata['was_existing'] = True
                    return update_result
                else:
                    return update_result
            else:
                # Project doesn't exist - create it

                create_result = await self.create_project(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    project_data=project_data,
                    user_id=user_id,
                    playbook_id=playbook_id
                )

                if create_result.success:
                    # Add metadata to indicate this was a create
                    create_result.metadata = create_result.metadata or {}
                    create_result.metadata['action'] = 'created'
                    create_result.metadata['was_existing'] = False
                    return create_result
                else:
                    return create_result

        except Exception as e:
            logger.error(f"Error in create_or_update: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to create or update AOP project",
                errors=[f"System error: {str(e)}"]
            )

    async def get_project(
        self,
        project_id: UUID,
        account_id: UUID
    ) -> ServiceResult[Optional[AOPProject]]:
        """
        Get a project by ID.

        Args:
            project_id: Project UUID
            account_id: Account UUID for security

        Returns:
            AOPProject if found and belongs to account
        """
        # Use repository to fetch project (clean architecture)
        try:
            project = await self._project_repo.get_by_id(
                project_id,
                load_relationships=['years', 'department_entity']
            )

            # Apply account_id security filter
            if project and project.account_id != account_id:
                project = None

            if project:
                return ServiceResult.success_result(
                    message="AOP project found",
                    data=project
                )
            else:
                self.service_logger.log_validation_error(
                    field="project_id",
                    value=str(project_id),
                    rule="project_exists_in_account",
                    entity_type="AOPProject"
                )

                return ServiceResult.success_result(
                    message="AOP project not found",
                    data=None
                )
        except Exception as e:
            logger.error(f"Error getting AOP project: {e}")
            return ServiceResult.error_result(
                message="Failed to retrieve AOP project",
                errors=[f"Database error: {str(e)}"]
            )

    async def _find_by_project_no(
        self,
        account_id: UUID,
        project_no: str
    ) -> Optional[AOPProject]:
        """
        Find project by number using repository (clean architecture).
        """
        # Use repository find_many
        projects = await self._project_repo.find_many(
            filters={
                'account_id': account_id,
                'project_no': project_no
            }
        )
        return projects[0] if projects else None

    async def _generate_project_no(
        self,
        account_id: UUID,
        department_id: UUID,
        workspace_id: Optional[UUID] = None,
        fiscal_year: Optional[int] = None
    ) -> str:
        """
        Generate project number in format: {DEPARTMENT_CODE}-{YEAR}-{SEQUENCE}

        Example: AR-2025-001, AR-2025-002, ENG-2025-001

        Args:
            account_id: Account UUID
            department_id: Department UUID (must exist)
            workspace_id: Optional workspace UUID
            fiscal_year: Fiscal year (or current year if not provided)

        Returns:
            Generated project number string
        """
        from datetime import datetime
        from core_platform.repositories.core.department import DepartmentRepository

        # Get department to get code
        dept_repo = DepartmentRepository(self.session)
        department = await dept_repo.get_by_id(department_id)

        if not department:
            raise ValueError(f"Department {department_id} not found")

        dept_code = department.code.upper()

        # Get fiscal year (from parameter or current year)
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
            # Use prefix matching instead of split('-') to handle dept codes
            # containing hyphens (e.g. NON-AERO-2026-001)
            max_sequence = 0
            prefix = f"{dept_code}-{year}-"
            for proj_no in existing_project_nos:
                try:
                    if proj_no.upper().startswith(prefix):
                        seq = int(proj_no[len(prefix):])
                        max_sequence = max(max_sequence, seq)
                except (ValueError, IndexError):
                    continue

            # Next sequence number
            next_sequence = max_sequence + 1
        except Exception as e:
            logger.warning(f"Error querying existing project numbers: {e}, starting from sequence 1")
            next_sequence = 1

        # Format: {DEPT_CODE}-{YEAR}-{SEQ} (3-digit sequence, zero-padded)
        project_no = f"{dept_code}-{year}-{next_sequence:03d}"

        logger.info(
            f"Generated project number: {project_no} "
            f"(dept_code={dept_code}, year={year}, seq={next_sequence})"
        )

        return project_no

    @log_timing("list_aop_projects")
    async def list_projects(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        playbook_id: Optional[UUID] = None,  # NEW: Optional playbook filter
        search: Optional[str] = None,
        department_id: Optional[UUID] = None,
        department_ids: Optional[List[UUID]] = None,
        status: Optional[str] = None,
        project_type: Optional[str] = None,
        priority: Optional[str] = None,
        fiscal_year: Optional[int] = None,
        unbudgeted_only: bool = False,
        exclude_zero_planned: bool = False,
        limit: int = 100,
        offset: int = 0,
        sort_by: Optional[str] = "created_at",
        sort_order: Optional[str] = "asc"
    ) -> ServiceResult[Dict[str, Any]]:
        """
        List projects with filters using repository pagination.
        unbudgeted_only: when True, only projects with budget_type=unbudgeted (for proposal form when category is Unbudgeted).
        exclude_zero_planned: when True and fiscal_year set, exclude projects with planned=0 for that FY (e.g. proposal dropdown).

        Args:
            account_id: Account UUID
            workspace_id: Optional workspace filter
            search: Optional search term
            department_id: Optional department UUID filter
            status: Optional status filter
            fiscal_year: Optional fiscal year filter
            limit: Max results
            offset: Pagination offset

        Returns:
            ServiceResult with items and total count
        """
        try:
            # Calculate page from offset and limit
            page = (offset // limit) + 1 if limit > 0 else 1
            page_size = limit

            # Build filters (workspace_id should be pre-validated by API layer)
            filters = {"account_id": account_id}
            if workspace_id:
                filters["workspace_id"] = workspace_id
            if playbook_id:
                filters["playbook_id"] = playbook_id

            if department_id:
                filters["department_id"] = department_id
            elif department_ids:
                filters["department_ids"] = department_ids
            if status:
                filters["status"] = status
            # Note: fiscal_year filter would need special handling with join

            # Use repository's list_by_account method with workspace support
            projects = await self._project_repo.list_by_account(
                account_id=account_id,
                workspace_id=workspace_id,
                playbook_id=playbook_id,  # NEW: Pass playbook filter
                dept_id=department_id,
                dept_ids=department_ids,
                status=status,
                project_type=project_type,
                fiscal_year=fiscal_year,  # Now properly handled in repository
                unbudgeted_only=unbudgeted_only,
                exclude_zero_planned=exclude_zero_planned,
                search=search,
                limit=limit,
                offset=offset,
                sort_by=sort_by,
                sort_order=sort_order
            )

            # Get total count with same filters (include fiscal_year/unbudgeted_only/exclude_zero_planned for accurate count)
            total = await self._project_repo.count_by_account(
                account_id=account_id,
                workspace_id=workspace_id,
                dept_id=department_id,
                dept_ids=department_ids,
                status=status,
                project_type=project_type,
                priority=priority,
                fiscal_year=fiscal_year,
                unbudgeted_only=unbudgeted_only,
                exclude_zero_planned=exclude_zero_planned
            )
            total_pages = (total + page_size - 1) // page_size if total > 0 else 1

            # Return raw entities - router will handle transformation
            return ServiceResult.success_result(
                message=f"Found {len(projects)} AOP projects",
                data={
                    "items": projects,
                    "total": total
                },
                metadata={
                    "count": len(projects),
                    "limit": limit,
                    "offset": offset,
                    "total_pages": total_pages,
                    "filters": {
                        "workspace_id": str(workspace_id) if workspace_id else None,
                        "department_id": str(department_id) if department_id else None,
                        "status": status,
                        "fiscal_year": fiscal_year,
                        "search": search
                    }
                }
            )
        except Exception as e:
            logger.error(f"Error listing AOP projects: {e}")
            return ServiceResult.error_result(
                message="Failed to list AOP projects",
                errors=[f"Database error: {str(e)}"]
            )

    @staticmethod
    def _insight_year_rollups(project: Any, fiscal_year_filter: Optional[int]) -> tuple:
        """
        Aggregate amounts from AOPProjectYear rows (absolute rupees).

        When fiscal_year_filter is set, only that FY contributes; otherwise all years.
        """
        from decimal import Decimal as D

        years = list(project.years or [])
        if fiscal_year_filter is not None:
            years = [y for y in years if y.fiscal_year == fiscal_year_filter]
        budget = D("0")
        actuals = D("0")
        allocated = D("0")
        reserved = D("0")
        for y in years:
            budget += D(str(y.planned or 0))
            actuals += D(str(y.actuals_till_date or 0))
            allocated += D(str(y.allocated_amount or 0))
            reserved += D(str(y.reserved_amount or 0))
        balance = budget - actuals
        # Portfolio / rollups: available = planned − allocated − reserved (same slice of years)
        return budget, actuals, balance, allocated, reserved

    async def get_insights(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        playbook_id: Optional[UUID] = None,
        department_filter: Optional[str] = None,
        status_filter: Optional[str] = None,
        fiscal_year_filter: Optional[int] = None,
        department_id: Optional[UUID] = None,
        department_ids: Optional[List[UUID]] = None,
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get aggregated insights for projects.

        BUSINESS LOGIC ONLY - no formatting!
        Mapper handles all display formatting.

        Totals are summed from AOPProjectYear (planned, actuals, allocated, reserved).
        total_available is total_budget − total_allocated − total_reserved (not a sum of row fields).
        Amounts are absolute rupees.

        Args:
            account_id: Account UUID
            workspace_id: Optional workspace filter
            playbook_id: Optional playbook filter
            department_filter: Legacy; if a UUID string, used as dept_id
            department_id: Filter by single department UUID
            department_ids: Filter by multiple department UUIDs (e.g. user's accessible set)
            status_filter: Optional status filter
            fiscal_year_filter: When set, aggregates only that fiscal year's rows per project

        Returns:
            ServiceResult with aggregated data (raw numbers, no formatting)
        """
        try:
            list_kw: Dict[str, Any] = dict(
                account_id=account_id,
                workspace_id=workspace_id,
                playbook_id=playbook_id,
                status=status_filter,
                fiscal_year=fiscal_year_filter,
                limit=10000,
                offset=0,
            )
            if department_ids:
                list_kw["dept_ids"] = department_ids
            elif department_id is not None:
                list_kw["dept_id"] = department_id
            elif department_filter:
                try:
                    list_kw["dept_id"] = UUID(str(department_filter))
                except (ValueError, TypeError):
                    pass

            projects = await self._project_repo.list_by_account(**list_kw)

            if not projects:
                return ServiceResult.success_result(
                    message="No projects found",
                    data={
                        'total_projects': 0,
                        'total_budget': 0.0,
                        'total_actuals': 0.0,
                        'total_balance': 0.0,
                        'total_allocated': 0.0,
                        'total_reserved': 0.0,
                        'total_available': 0.0,
                        'currency': 'INR',
                        'status_breakdown': {},
                        'department_budgets': {}
                    }
                )

            total_budget = 0.0
            total_actuals = 0.0
            total_balance = 0.0
            total_allocated = 0.0
            total_reserved = 0.0
            status_breakdown: Dict[str, Any] = {}
            department_budgets: Dict[str, Any] = {}

            for project in projects:
                b, act, bal, alloc, res = self._insight_year_rollups(
                    project, fiscal_year_filter
                )
                budget_f = float(b)
                actuals_f = float(act)
                balance_f = float(bal)
                alloc_f = float(alloc)
                res_f = float(res)

                total_budget += budget_f
                total_actuals += actuals_f
                total_balance += balance_f
                total_allocated += alloc_f
                total_reserved += res_f

                status = project.status or 'unknown'
                if status not in status_breakdown:
                    status_breakdown[status] = {'count': 0, 'budget': 0.0}
                status_breakdown[status]['count'] += 1
                status_breakdown[status]['budget'] += budget_f

                dept = project.department_entity.name if project.department_entity else 'Unknown'
                if dept not in department_budgets:
                    department_budgets[dept] = {
                        'budget': 0.0,
                        'actuals': 0.0,
                        'balance': 0.0,
                        'allocated': 0.0,
                        'reserved': 0.0,
                        'available': 0.0,
                        'count': 0
                    }
                department_budgets[dept]['budget'] += budget_f
                department_budgets[dept]['actuals'] += actuals_f
                department_budgets[dept]['balance'] += balance_f
                department_budgets[dept]['allocated'] += alloc_f
                department_budgets[dept]['reserved'] += res_f
                department_budgets[dept]['count'] += 1

            total_available = total_budget - total_allocated - total_reserved
            for dept_info in department_budgets.values():
                dept_info['available'] = (
                    dept_info['budget'] - dept_info['allocated'] - dept_info['reserved']
                )

            currency = projects[0].currency if hasattr(projects[0], 'currency') and projects[0].currency else 'INR'

            return ServiceResult.success_result(
                message=f"Calculated insights for {len(projects)} projects",
                data={
                    'total_projects': len(projects),
                    'total_budget': total_budget,
                    'total_actuals': total_actuals,
                    'total_balance': total_balance,
                    'total_allocated': total_allocated,
                    'total_reserved': total_reserved,
                    'total_available': total_available,
                    'currency': currency,
                    'status_breakdown': status_breakdown,
                    'department_budgets': department_budgets
                }
            )

        except Exception as e:
            logger.error(f"Error calculating insights: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to calculate insights",
                errors=[f"Calculation error: {str(e)}"]
            )

    @log_timing("get_project_metadata")
    async def get_metadata(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get metadata for filtering projects including departments, statuses, types, natures, priorities.

        Args:
            account_id: Account UUID
            workspace_id: Optional workspace UUID for filtering

        Returns:
            ServiceResult with metadata dictionary
        """
        try:
            logger.info(f"Fetching project metadata for account {account_id}, workspace {workspace_id}")

            metadata = await self._project_repo.get_filter_metadata(
                account_id=account_id,
                workspace_id=workspace_id
            )

            return ServiceResult.success_result(
                message="Metadata retrieved successfully",
                data=metadata
            )

        except Exception as e:
            logger.error(f"Error fetching metadata: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to fetch metadata",
                errors=[f"Metadata error: {str(e)}"]
            )

    @log_timing("update_aop_project")
    async def update_project(
        self,
        project_id: UUID,
        account_id: UUID,
        update_data: Dict[str, Any],
        user_id: UUID,
        update_strategy: str = "hybrid"
    ) -> ServiceResult[AOPProject]:
        """
        Update an AOP project using safe update mechanism.

        Args:
            project_id: Project UUID
            account_id: Account UUID for validation
            update_data: Update data dictionary
            user_id: User performing update
            update_strategy: Strategy for year allocations update:
                - "incremental": Only add/update years in upload (preserve existing)
                - "replace": Delete all years, replace with upload years
                - "hybrid" (default): Update existing years + add new ones, preserve others

        Returns:
            ServiceResult containing updated AOPProject if found
        """
        try:
            # Log update attempt
            logger.info(
                f"Updating AOP project {project_id}, strategy={update_strategy}",
                extra={
                    'project_id': str(project_id),
                    'account_id': str(account_id),
                    'update_fields': list(update_data.keys()),
                    'update_strategy': update_strategy,
                    'user_id': str(user_id)
                }
            )

            # Extract year_allocations (or years) before safe_update (special handling)
            year_allocations = update_data.pop('year_allocations', None) or update_data.pop('years', None)
            budget_type = (update_data.get('budget_type') or '').lower()

            # Use safe_update from mixin
            result = await self.safe_update(
                entity_id=project_id,
                update_data=update_data,
                user_id=user_id,
                verify_ownership={'account_id': account_id}
            )

            if not result:
                return ServiceResult.error_result(
                    message=f"AOP project {project_id} not found or access denied",
                    errors=["PROJECT_NOT_FOUND"]
                )

            # Handle year allocations with strategy
            if year_allocations is not None:
                await self._update_year_allocations(
                    project_id=project_id,
                    year_allocations=year_allocations,
                    user_id=user_id,
                    update_strategy=update_strategy
                )

            # Recalculate total budget from all years and update persistent field (after year changes)
            if year_allocations is not None or budget_type == 'unbudgeted':
                updated_project = await self._project_repo.get_by_id(
                    project_id,
                    load_relationships=['years']
                )
                if updated_project:
                    # Recalculate total budget (sum of all planned amounts)
                    total_budget = sum(
                        Decimal(str(year.planned or 0))
                        for year in updated_project.years
                    )
                    # Update persistent total_budget field (Phase 2: Make AOPProjectYear source of truth)
                    updated_project.total_budget = total_budget
                    updated_project.updated_by = user_id
                    updated_project.updated_at = datetime.utcnow()
                    # Entity is already in session, just flush to persist changes
                    await self.session.flush()

                    logger.info(
                        f"Recalculated and updated total budget for project {project_id}: "
                        f"₹{total_budget:,.2f} (from {len(updated_project.years)} years, persistent field updated)"
                    )
                    result = updated_project

                    # Sync BudgetAllocations for ALL years (planned>0 and planned==0)
                    # This covers: year_allocations in payload, unbudgeted type change, etc.
                    if year_allocations is not None or budget_type == 'unbudgeted':
                        selected_fiscal_year = update_data.get('fiscal_year')
                        for year_entity in updated_project.years:
                            if year_entity.planned and year_entity.planned > 0:
                                await self._create_budget_allocation_for_project_year(
                                    project=updated_project,
                                    year_entity=year_entity,
                                    user_id=user_id,
                                    selected_fiscal_year=selected_fiscal_year
                                )
                            else:
                                await self._zero_budget_allocation_for_year(
                                    project=updated_project,
                                    year_entity=year_entity,
                                    user_id=user_id,
                                )
                        logger.info(
                            f"Budget allocations synced for project {project_id}"
                        )

            # Log successful update with audit trail
            log_audit_trail(
                action="UPDATE",
                entity_type="AOPProject",
                entity_id=project_id,
                user_id=user_id,
                changes={
                    "updated_fields": list(update_data.keys()) + (['year_allocations'] if year_allocations else []),
                    "update_strategy": update_strategy,
                    "project_no": result.project_no,
                    "project_name": result.name
                }
            )

            # Write to entity audit table (aop_project_audit_logs) for Version History
            try:
                await self._write_aop_project_entity_audit(
                    session=self.session,
                    project=result,
                    action="update",
                    performed_by=user_id
                )
            except Exception as e:
                logger.warning(f"Entity audit write failed (update still succeeded): {e}", exc_info=True)

            return ServiceResult.success_result(
                message=f"AOP project {result.project_no} updated successfully",
                data=result
            )

        except Exception as e:
            logger.error(f"Error updating AOP project: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to update AOP project",
                errors=[f"Update error: {str(e)}"]
            )

    async def _handle_special_fields(
        self,
        entity_id: UUID,
        special_data: Dict[str, Any],
        user_id: Optional[UUID] = None
    ) -> None:
        """
        Handle special fields that need custom processing.

        Args:
            entity_id: Entity (project) UUID
            special_data: Dict[str, Any]ionary containing special fields
            user_id: User performing update
        """
        # Handle year allocations if present
        if 'year_allocations' in special_data:
            await self._update_year_allocations(
                entity_id,
                special_data['year_allocations'],
                user_id
            )

    async def _get_entity_by_id(self, entity_id: UUID) -> Optional[AOPProject]:
        """
        Get entity by ID with eager loading for years.

        Override the base method to include eager loading.

        Args:
            entity_id: Entity UUID

        Returns:
            AOPProject with years loaded or None if not found
        """
        # Use repository to fetch project with relationships (clean architecture)
        return await self._project_repo.get_by_id(
            entity_id,
            load_relationships=['years', 'department_entity']
        )

    async def _update_year_allocations(
        self,
        project_id: UUID,
        year_allocations: List[Dict[str, Any]],
        user_id: Optional[UUID],
        update_strategy: str = "hybrid"
    ) -> None:
        """
        Update year allocations for a project with strategy-based handling.

        Args:
            project_id: Project UUID
            year_allocations: List of year allocation data from upload
            user_id: User performing update
            update_strategy: Strategy for updating:
                - "incremental": Only add/update years in upload (preserve existing)
                - "replace": Delete all years, replace with upload years
                - "hybrid" (default): Update existing years + add new ones, preserve others
        """
        # Get account_id from project (needed for year records)
        project = await self._project_repo.get_by_id(
            project_id,
            load_relationships=['years']
        )
        if not project:
            logger.warning(f"Project {project_id} not found, skipping year allocation update")
            return

        account_id = project.account_id
        existing_years = {year.fiscal_year: year for year in project.years}
        upload_years = {year_data['fiscal_year']: year_data for year_data in year_allocations}

        years_to_update = []
        years_preserved = []
        years_added = []
        years_removed = []

        if update_strategy == "replace":
            # Delete all existing years, replace with upload years
            for existing_year in existing_years.values():
                if existing_year.fiscal_year not in upload_years:
                    years_removed.append(existing_year.fiscal_year)
                    await self._year_repo.delete_entity(existing_year.id)
                    # Deactivate the orphaned BudgetAllocation for this deleted year
                    orphan_alloc = await self._budget_repo.find_by_aop_project_and_year(
                        aop_project_id=project_id,
                        fiscal_year=existing_year.fiscal_year,
                    )
                    if orphan_alloc:
                        orphan_alloc.is_active = False
                        orphan_alloc.total_budget = Decimal("0")
                        orphan_alloc.allocated_amount = Decimal("0")
                        orphan_alloc.reserved = Decimal("0")
                        orphan_alloc.updated_by = user_id
                        orphan_alloc.updated_at = datetime.utcnow()
                        logger.info(
                            f"Deactivated orphaned BudgetAllocation {orphan_alloc.id} "
                            f"for removed FY{existing_year.fiscal_year}"
                        )

            # Add all upload years (will be created new)
            years_to_update = list(upload_years.values())
            years_added = list(upload_years.keys())

        elif update_strategy == "incremental":
            # Only update/add years that are in upload (preserve all others)
            for fiscal_year, year_data in upload_years.items():
                if fiscal_year in existing_years:
                    years_to_update.append(year_data)
                else:
                    years_to_update.append(year_data)
                    years_added.append(fiscal_year)

            years_preserved = [
                fy for fy in existing_years.keys()
                if fy not in upload_years
            ]

        else:  # hybrid (default)
            # Update existing years + add new ones, preserve others not in upload
            for fiscal_year, year_data in upload_years.items():
                if fiscal_year in existing_years:
                    years_to_update.append(year_data)
                else:
                    years_to_update.append(year_data)
                    years_added.append(fiscal_year)

            years_preserved = [
                fy for fy in existing_years.keys()
                if fy not in upload_years
            ]

        # Perform individual create/update for years to update/add
        # Valid columns for AOPProjectYear (exclude non-column fields)
        valid_year_fields = {
            'fiscal_year', 'planned', 'actuals_till_date', 'estimate', 'likely',
            'approved', 'allocated_amount', 'reserved_amount', 'upload_unit',
            'project_id', 'account_id', 'created_by', 'updated_by'
        }

        for year_data in years_to_update:
            fiscal_year = year_data['fiscal_year']
            existing_year = await self._year_repo.find_by_project_and_year(project_id, fiscal_year)

            # Filter to only valid entity columns (exclude currency, exchange_rate, etc.)
            filtered_year_data = {
                k: v for k, v in year_data.items()
                if k in valid_year_fields and v is not None
            }

            if existing_year:
                # Update existing year
                await self._year_repo.update(existing_year.id, filtered_year_data)
            else:
                # Create new year
                filtered_year_data['project_id'] = project_id
                filtered_year_data['account_id'] = account_id
                await self._year_repo.create(**filtered_year_data)

        # Log update summary
        logger.info(
            f"Year allocations updated for project {project_id} (strategy={update_strategy}):\n"
            f"  Added: {len(years_added)} years {years_added}\n"
            f"  Updated: {len(years_to_update) - len(years_added)} years\n"
            f"  Preserved: {len(years_preserved)} years {years_preserved}\n"
            f"  Removed: {len(years_removed)} years {years_removed}"
        )

    async def delete_project(
        self,
        project_id: UUID,
        account_id: UUID,
        user_id: UUID
    ) -> bool:
        """
        Soft delete a project.

        Args:
            project_id: Project UUID
            account_id: Account UUID for validation
            user_id: User performing deletion

        Returns:
            True if deleted, False if not found
        """
        project_result = await self.get_project(project_id, account_id)
        if not project_result.success or not project_result.data:
            self.service_logger.log_validation_error(
                field="project_id",
                value=str(project_id),
                rule="project_exists_for_deletion",
                entity_type="AOPProject"
            )
            return False

        project = project_result.data

        # Soft delete using repository
        deleted = await self._project_repo.soft_delete(project_id, user_id)

        if not deleted:
            return False

        # Log project deletion with audit trail
        log_audit_trail(
            action="SOFT_DELETE",
            entity_type="AOPProject",
            entity_id=project_id,
            user_id=user_id,
            changes={
                "status": {"old": "active", "new": "deleted"},
                "project_no": project.project_no,
                "project_name": project.name,
                "deleted_by": str(user_id)
            }
        )

        logger.info(f"Soft deleted AOP project {project_id}")
        return True


    @log_timing("get_projects_with_budget")
    async def get_projects_with_budget(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID],
        fiscal_year: int,
        department_id: Optional[UUID] = None,
        min_available: float = 0.0
    ) -> ServiceResult[List[Dict[str, Any]]]:
        """
        Get projects with available budget for cross-utilization.

        Args:
            account_id: Account UUID
            workspace_id: Optional workspace UUID
            fiscal_year: Fiscal year to filter
            department_id: Optional department ID (if None, fetches from all departments)
            min_available: Minimum available budget threshold

        Returns:
            ServiceResult with list of projects with budget details
        """
        try:
            # Get projects using list_by_account (works for both specific department and all departments)
            # This ensures consistent relationship loading with list_projects
            projects = await self._project_repo.list_by_account(
                account_id=account_id,
                workspace_id=workspace_id,  # Optional - will fetch all if None
                dept_id=department_id,  # Filter by department if provided
                fiscal_year=fiscal_year,  # Filter by fiscal year
                limit=10000,  # Get all projects
                offset=0
            )

            logger.info(
                f"Found {len(projects)} projects for account {account_id}, "
                f"department={department_id or 'ALL'}, "
                f"workspace_id={workspace_id or 'ALL'}, fiscal_year={fiscal_year}"
            )

            # Get budget for each project and filter
            projects_with_budget = []
            projects_without_dept = 0
            projects_with_no_budget = 0

            for project in projects:
                # Determine which department to check for budget
                project_dept_id = department_id if department_id else project.department_id

                if not project_dept_id:
                    # Skip projects without department
                    projects_without_dept += 1
                    logger.debug(f"Skipping project {project.name} (ID: {project.id}) - no department assigned")
                    continue

                # TEMPORARY FOR DEMO: Show AOP project planned budgets
                # TODO: Long-term solution - query from budget_allocations table
                # See: docs/CROSS_UTIL_BUDGET_ALLOCATION_LONG_TERM_SOLUTION.md
                # Future: SELECT available_amount FROM budget_allocations
                #         WHERE entity_type='Project' AND entity_id=project.id

                # Get the project's available budget for the fiscal year
                # Use available_amount property which accounts for allocated/reserved/spent amounts
                project_planned = Decimal(0)
                project_available = Decimal(0)
                project_allocated = Decimal(0)
                project_reserved = Decimal(0)

                if hasattr(project, 'years') and project.years:
                    # Find the year allocation for this fiscal year
                    for year_alloc in project.years:
                        if year_alloc.fiscal_year == fiscal_year:
                            project_planned = year_alloc.planned or Decimal(0)
                            project_available = year_alloc.available_amount  # Calculated property
                            project_allocated = year_alloc.allocated_amount or Decimal(0)
                            project_reserved = year_alloc.reserved_amount or Decimal(0)
                            logger.info(
                                f"   ✓ Project '{project.name}' - FY{fiscal_year} | "
                                f"Planned: ₹{project_planned:,.0f} | "
                                f"Available: ₹{project_available:,.0f} | "
                                f"Allocated: ₹{project_allocated:,.0f} | "
                                f"Reserved: ₹{project_reserved:,.0f}"
                            )
                            break
                else:
                    logger.debug(f"   ✗ Project '{project.name}' - No year allocations found")

                # Only include projects with available budget > min_available
                if project_available < min_available:
                    projects_with_no_budget += 1
                    continue

                projects_with_budget.append({
                    "id": str(project.id),
                    "project_name": project.name,
                    "project_no": project.project_no,
                    "department_id": str(project_dept_id),
                    "department_name": project.department_entity.name if project.department_entity else None,
                    "department_code": project.department_entity.code if project.department_entity else None,
                    "available_budget": float(project_available),  # Actual available (planned - allocated - reserved - spent)
                    "allocated_budget": float(project_allocated),  # Amount already allocated to proposals
                    "reserved_budget": float(project_reserved)  # Amount reserved by pending proposals
                })

            logger.info(
                f"Projects for cross-utilization: "
                f"Total found: {len(projects)}, "
                f"Without department: {projects_without_dept}, "
                f"Available for allocation: {len(projects_with_budget)}"
            )

            return ServiceResult.success_result(
                data=projects_with_budget,
                message=f"Retrieved {len(projects_with_budget)} projects with available budget"
            )

        except Exception as e:
            logger.error(f"Failed to fetch projects with budget: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to fetch projects with budget: {str(e)}",
                errors=["FETCH_ERROR"]
            )

    async def _create_budget_allocation_for_project_year(
        self,
        project: AOPProject,
        year_entity: AOPProjectYear,
        user_id: UUID,
        selected_fiscal_year: Optional[int] = None
    ) -> None:
        """
        Create/update budget allocation for an AOP project year.

        **SYNCHRONIZATION**: This method ensures BudgetAllocation stays in sync with AOPProjectYear
        (source of truth) for historical tracking and audit purposes.

        This is called automatically when AOP is uploaded or updated.
        Creates/updates project-level budget allocations that can be used for cross-utilization.

        **Sync Logic**:
        - Reads allocated_amount and reserved_amount from AOPProjectYear (source of truth)
        - Converts from absolute rupees to account currency units
        - Updates BudgetAllocation to match AOPProjectYear
        - Creates BudgetMovement record for audit trail

        Args:
            project: The AOP project
            year_entity: The project year data with planned budget
            user_id: User uploading the AOP
            selected_fiscal_year: Kept for backward compatibility (no longer used)
        """
        from core_platform.entities.finance.budget_allocation import BudgetAllocation

        logger.info(
            f"  🆕 Auto-creating budget allocation for project year:\n"
            f"    Project: {project.name} ({project.project_no})\n"
            f"    Year: {year_entity.fiscal_year}\n"
            f"    Planned: ₹{year_entity.planned:,.2f}\n"
            f"    Approved: ₹{year_entity.approved:,.2f}"
        )

        # Always use planned as total_budget (matches sync_budget_allocation_from_aop).
        # allocated_amount and reserved_amount are synced from AOPProjectYear directly.
        total_budget_abs = year_entity.planned or Decimal(0)
        logger.info(
            f"    → Using planned (₹{total_budget_abs:,.2f} abs) as total_budget"
        )

        # One row per (aop_project_id, fiscal_year); do not reuse department-level rows.
        existing = await self._budget_repo.find_by_aop_project_and_year(
            aop_project_id=project.id,
            fiscal_year=year_entity.fiscal_year,
        )

        if not existing:
            from core_platform.utils.currency_utils import to_display

            currency_code = project.currency or "INR"
            currency_unit = "LACS" if currency_code.upper() == "INR" else currency_code

            total_budget = to_display(total_budget_abs, currency_unit)
            allocated_from_aop = to_display(
                Decimal(str(year_entity.allocated_amount or 0)),
                currency_unit,
            )
            reserved_from_aop = to_display(
                Decimal(str(year_entity.reserved_amount or 0)),
                currency_unit,
            )

            budget_alloc = BudgetAllocation(
                account_id=project.account_id,
                workspace_id=project.workspace_id,
                department_id=project.department_id,
                entity_type="Project",
                entity_id=project.id,
                fiscal_year=year_entity.fiscal_year,
                budget_type="capex",
                category="project_budget",
                total_budget=total_budget,
                allocated_amount=allocated_from_aop,
                reserved=reserved_from_aop,
                spent_amount=Decimal(0),
                currency=currency_unit,
                is_active=True,
                aop_project_id=project.id,
                description=f"Budget for AOP Project: {project.name} ({project.project_no})",
                created_by=user_id,
                updated_by=user_id,
            )

            try:
                async with self.session.begin_nested():
                    self.session.add(budget_alloc)
                    await self.session.flush()
            except IntegrityError as e:
                logger.warning(
                    "Budget allocation insert conflict (concurrent create); re-fetching: %s",
                    e,
                )
                existing = await self._budget_repo.find_by_aop_project_and_year(
                    aop_project_id=project.id,
                    fiscal_year=year_entity.fiscal_year,
                )
                if not existing:
                    logger.error(
                        "BudgetAllocation insert failed and row still missing for "
                        "project_id=%s fiscal_year=%s",
                        project.id,
                        year_entity.fiscal_year,
                    )
                    raise
            else:
                try:
                    from core_platform.services.audit.entity_audit_writers import (
                        write_budget_allocation_audit,
                    )

                    await write_budget_allocation_audit(
                        session=self.session,
                        allocation=budget_alloc,
                        action="create",
                        performed_by=user_id,
                    )
                except Exception as e:
                    logger.warning(
                        "Entity audit write failed (budget still created): %s",
                        e,
                        exc_info=True,
                    )

                from core_platform.entities.finance.capex.budget_movement import (
                    CapExBudgetMovement,
                )

                movement = CapExBudgetMovement(
                    id=uuid4(),
                    account_id=project.account_id,
                    proposal_id=None,
                    movement_type="sync_from_aop",
                    amount=Decimal(0),
                    currency=currency_unit,
                    budget_allocation_id=budget_alloc.id,
                    before_reserved=Decimal(0),
                    after_reserved=reserved_from_aop,
                    before_allocated=Decimal(0),
                    after_allocated=allocated_from_aop,
                    before_available=total_budget,
                    after_available=budget_alloc.available_budget,
                    fiscal_year=year_entity.fiscal_year,
                    performed_by=user_id,
                    performed_at=datetime.utcnow(),
                    reason=(
                        f"AOP creation: BudgetAllocation created from AOPProjectYear for "
                        f"{project.name} (FY{year_entity.fiscal_year})"
                    ),
                    context={
                        "before_total": "0",
                        "after_total": str(total_budget),
                        "aop_planned": str(year_entity.planned or 0),
                        "aop_allocated_abs": str(year_entity.allocated_amount or 0),
                        "aop_reserved_abs": str(year_entity.reserved_amount or 0),
                        "sync_source": "AOPProjectYear",
                    },
                )
                self.session.add(movement)

                logger.info(
                    f"    ✓ Created budget allocation (synced from AOPProjectYear):\n"
                    f"      ID: {budget_alloc.id}\n"
                    f"      Total: ₹{budget_alloc.total_budget:,.2f}\n"
                    f"      Allocated: ₹{budget_alloc.allocated_amount:,.2f} "
                    f"(from AOP: ₹{year_entity.allocated_amount or 0:,.2f} abs)\n"
                    f"      Reserved: ₹{budget_alloc.reserved:,.2f} "
                    f"(from AOP: ₹{year_entity.reserved_amount or 0:,.2f} abs)\n"
                    f"      Available: ₹{budget_alloc.available_budget:,.2f}\n"
                    f"      ✓ Created BudgetMovement record for audit trail"
                )
                return

        if existing:
            # Update existing allocation - SYNC from AOPProjectYear (source of truth)
            logger.info(f"    → Budget allocation already exists: {existing.id}")

            # Store before values for movement tracking
            before_total = existing.total_budget
            before_allocated = existing.allocated_amount
            before_reserved = existing.reserved
            before_available = existing.available_budget

            # Convert AOPProjectYear amounts (absolute rupees) to account currency units
            from core_platform.utils.currency_utils import to_display
            currency_code = existing.currency or "INR"
            currency_unit = "LACS" if currency_code.upper() == "INR" else currency_code

            total_budget = to_display(total_budget_abs, currency_unit)
            allocated_from_aop = to_display(
                Decimal(str(year_entity.allocated_amount or 0)),
                currency_unit
            )
            reserved_from_aop = to_display(
                Decimal(str(year_entity.reserved_amount or 0)),
                currency_unit
            )

            logger.info(f"      Current: total={before_total:,.2f}, allocated={before_allocated:,.2f}, reserved={before_reserved:,.2f} (lacs)")
            logger.info(f"      AOPProjectYear: allocated=₹{year_entity.allocated_amount or 0:,.2f} (abs), reserved=₹{year_entity.reserved_amount or 0:,.2f} (abs)")
            logger.info(f"      Syncing to: total={total_budget:,.2f}, allocated={allocated_from_aop:,.2f}, reserved={reserved_from_aop:,.2f} (lacs)")

            existing.total_budget = total_budget
            existing.allocated_amount = allocated_from_aop  # Sync from AOPProjectYear
            existing.reserved = reserved_from_aop  # Sync from AOPProjectYear
            existing.updated_by = user_id
            existing.updated_at = datetime.utcnow()

            # Create BudgetMovement record for audit trail if values changed
            if (before_total != total_budget or
                before_allocated != allocated_from_aop or
                before_reserved != reserved_from_aop):
                from core_platform.entities.finance.capex.budget_movement import CapExBudgetMovement

                movement = CapExBudgetMovement(
                    id=uuid4(),
                    account_id=project.account_id,
                    proposal_id=None,  # AOP sync, not proposal-driven
                    movement_type="sync_from_aop",
                    amount=Decimal(0),  # No amount change, just sync
                    currency=currency_unit,
                    budget_allocation_id=existing.id,
                    before_reserved=before_reserved,
                    after_reserved=reserved_from_aop,
                    before_allocated=before_allocated,
                    after_allocated=allocated_from_aop,
                    before_available=before_available,
                    after_available=existing.available_budget,
                    fiscal_year=year_entity.fiscal_year,
                    performed_by=user_id,
                    performed_at=datetime.utcnow(),
                    reason=f"AOP sync: BudgetAllocation synced from AOPProjectYear for {project.name} (FY{year_entity.fiscal_year})",
                    context={
                        "before_total": str(before_total),
                        "after_total": str(total_budget),
                        "aop_planned": str(year_entity.planned or 0),
                        "aop_allocated_abs": str(year_entity.allocated_amount or 0),
                        "aop_reserved_abs": str(year_entity.reserved_amount or 0),
                        "sync_source": "AOPProjectYear",
                    }
                )
                self.session.add(movement)
                logger.info(f"      ✓ Created BudgetMovement record for sync")

            logger.info(f"    ✓ Updated existing budget allocation (synced from AOPProjectYear)")

    async def _zero_budget_allocation_for_year(
        self,
        project: "AOPProject",
        year_entity: "AOPProjectYear",
        user_id: UUID,
    ) -> None:
        """
        Zero out an existing BudgetAllocation when AOPProjectYear.planned becomes 0.

        This handles the case where a project year's planned budget is zeroed
        (e.g. budget_type changed to unbudgeted) but the BudgetAllocation still
        has stale total_budget. If no BudgetAllocation exists, this is a no-op.
        """
        existing = await self._budget_repo.find_by_aop_project_and_year(
            aop_project_id=project.id,
            fiscal_year=year_entity.fiscal_year,
        )
        if not existing:
            return

        if existing.total_budget == Decimal("0"):
            return

        from core_platform.utils.currency_utils import to_display

        currency_code = existing.currency or "INR"
        currency_unit = "LACS" if currency_code.upper() == "INR" else currency_code

        before_total = existing.total_budget
        before_allocated = existing.allocated_amount
        before_reserved = existing.reserved
        before_available = existing.available_budget

        allocated_from_aop = to_display(
            Decimal(str(year_entity.allocated_amount or 0)), currency_unit
        )
        reserved_from_aop = to_display(
            Decimal(str(year_entity.reserved_amount or 0)), currency_unit
        )

        existing.total_budget = Decimal("0")
        existing.allocated_amount = allocated_from_aop
        existing.reserved = reserved_from_aop
        existing.updated_by = user_id
        existing.updated_at = datetime.utcnow()

        from core_platform.entities.finance.capex.budget_movement import CapExBudgetMovement
        movement = CapExBudgetMovement(
            id=uuid4(),
            account_id=project.account_id,
            proposal_id=None,
            movement_type="sync_from_aop",
            amount=Decimal(0),
            currency=currency_unit,
            budget_allocation_id=existing.id,
            before_reserved=before_reserved,
            after_reserved=reserved_from_aop,
            before_allocated=before_allocated,
            after_allocated=allocated_from_aop,
            before_available=before_available,
            after_available=existing.available_budget,
            fiscal_year=year_entity.fiscal_year,
            performed_by=user_id,
            performed_at=datetime.utcnow(),
            reason=f"AOP sync: planned zeroed for {project.name} (FY{year_entity.fiscal_year})",
            context={
                "before_total": str(before_total),
                "after_total": "0",
                "sync_source": "AOPProjectYear",
            },
        )
        self.session.add(movement)

        logger.info(
            f"    Zeroed BudgetAllocation {existing.id} for {project.name} "
            f"FY{year_entity.fiscal_year} (planned=0)"
        )

    async def get_project_with_details(
        self,
        project_id: UUID,
        account_id: UUID,
        include_linked_proposals: bool = True,
        include_budget_summary: bool = True
    ) -> ServiceResult:
        """
        Get AOP project with comprehensive details.

        Returns:
        - Project details with year allocations
        - Budget summary (Total, Approved, Pending, Available)
        - Linked proposals (proposals using this project's budget)

        Args:
            project_id: AOP Project ID
            account_id: Account ID
            include_linked_proposals: Include linked proposals
            include_budget_summary: Include budget summary

        Returns:
            ServiceResult with comprehensive project data
        """
        from core_platform.entities.finance.budget_allocation import BudgetAllocation
        from core_platform.entities.finance.capex.capex_proposal import CapExProposal
        from core_platform.entities.finance.capex.cross_utilization_allocation import CrossUtilizationAllocation

        try:
            # Get project with years (use find_by_id which has eager loading)
            project = await self._project_repo.find_by_id(project_id)

            if not project:
                return ServiceResult.error_result(
                    message=f"AOP Project {project_id} not found",
                    errors=["PROJECT_NOT_FOUND"]
                )

            dept = getattr(project, "department_entity", None)

            # Build response with ALL fields from Excel
            response = {
                "id": str(project.id),
                "project_no": project.project_no,
                "name": project.name,
                "description": project.description,
                "department_id": str(project.department_id) if project.department_id else None,
                "department_name": dept.name if dept is not None else None,
                "department_code": dept.code if dept is not None else None,
                "type": project.type,
                "nature": project.nature,
                "priority": project.priority,
                "status": project.status,
                "fiscal_year": project.fiscal_year,
                # 🆕 Additional fields for complete display
                "category": project.category,
                "location": project.location,
                "io_wbs_issued": project.io_wbs_issued,
                "wbs_number": project.wbs_number,
                "covered_in_mytp": project.covered_in_mytp,
                "currency": project.currency,
                "budget_type": getattr(project, 'budget_type', None) or 'budgeted',
                "created_at": project.created_at.isoformat() if project.created_at else None,
                "updated_at": project.updated_at.isoformat() if project.updated_at else None,
                "years": []
            }

            # Excel reference project cost (same semantics as list/search — not total planned budget)
            if project.project_cost is not None:
                response["project_cost"] = float(project.project_cost)
                display_unit = normalize_unit("Lacs")
                cost_fields = AOPMapper.build_amount_fields(
                    "project_cost",
                    amount_abs=Decimal(str(project.project_cost)),
                    currency_unit=display_unit,
                )
                display_value = cost_fields.get("project_cost_display_value")
                curr = project.currency or "INR"
                response["project_cost_display"] = (
                    AOPMapper.format_currency(
                        float(display_value), currency=curr, value_is_display_unit=True
                    )
                    if display_value is not None
                    else AOPMapper.format_currency(0.0, currency=curr, value_is_display_unit=True)
                )
            else:
                response["project_cost"] = None
                response["project_cost_display"] = None

            # Add year allocations with available_budget
            if project.years:
                for year in project.years:
                    # Get budget allocation for this year
                    # Get budget allocation for this year (use repository)
                    budget_alloc = await self._budget_repo.find_by_aop_project_and_year(
                        aop_project_id=project.id,
                        fiscal_year=year.fiscal_year
                    )

                    year_data = {
                        "fiscal_year": year.fiscal_year,
                        "planned": float(year.planned),
                        "actuals_till_date": float(year.actuals_till_date),
                        "likely": float(year.likely),
                        "approved": float(year.approved),
                        "balance": float(year.balance),
                        "upload_unit": year.upload_unit if hasattr(year, 'upload_unit') else 'L',
                        "available_budget": float(budget_alloc.available_budget) if budget_alloc else 0.0,
                        "allocated_amount": float(budget_alloc.allocated_amount) if budget_alloc else 0.0,
                        "reserved": float(budget_alloc.reserved) if budget_alloc else 0.0,
                        # AOP year values are absolute rupees → use _format_inr
                        "planned_display": self._format_inr(Decimal(str(year.planned))),
                        "actuals_till_date_display": self._format_inr(Decimal(str(year.actuals_till_date))),
                        "likely_display": self._format_inr(Decimal(str(year.likely))),
                        "approved_display": self._format_inr(Decimal(str(year.approved))),
                        # BudgetAllocation values are in display units (lacs)
                        "available_budget_display": format_currency(float(budget_alloc.available_budget), "INR", value_is_display_unit=True) if budget_alloc else "₹0",
                    }
                    response["years"].append(year_data)

            # 🆕 Enhancement 4: Budget Summary
            if include_budget_summary:
                # Get total budget allocation for this project (use repository)
                budget_allocs = await self._budget_repo.find_all_by_aop_project(project.id)

                total_budget = sum(ba.total_budget for ba in budget_allocs)
                approved_budget = sum(ba.allocated_amount for ba in budget_allocs)
                pending_budget = sum(ba.reserved for ba in budget_allocs)
                available_budget = total_budget - approved_budget - pending_budget

                response["budget_summary"] = {
                    "total_budget": float(total_budget),
                    "approved_budget": float(approved_budget),
                    "pending_budget": float(pending_budget),
                    "available_budget": float(available_budget),
                    # BudgetAllocation values are in display units (lacs)
                    "total_budget_display": format_currency(float(total_budget), "INR", value_is_display_unit=True),
                    "approved_budget_display": format_currency(float(approved_budget), "INR", value_is_display_unit=True),
                    "pending_budget_display": format_currency(float(pending_budget), "INR", value_is_display_unit=True),
                    "available_budget_display": format_currency(float(available_budget), "INR", value_is_display_unit=True),
                }

            # 🆕 Enhancement 3: Linked Proposals
            if include_linked_proposals:
                # Get proposals linked to this project
                # 1. Direct link (aop_project_id)
                # 2. Cross-util donor (budget taken from this project)
                # 3. Cross-util receiver (budget given to this project)

                linked_proposals = []

                # Direct proposals (use repository)
                from core_platform.repositories.finance.capex import CapExProposalRepository
                proposal_repo = CapExProposalRepository(self.session)
                direct_proposals = await proposal_repo.find_by_aop_project(project.id)

                for prop in direct_proposals:
                    linked_proposals.append({
                        "proposal_id": str(prop.id),
                        "proposal_no": prop.proposal_no,
                        "name": prop.name,
                        "amount": float(prop.amount),
                        "amount_display": self._format_inr(prop.amount),
                        "status": prop.status,
                        "link_type": "primary",
                        "created_at": prop.created_at.isoformat() if prop.created_at else None
                    })

                # TODO: Cross-util allocations (as donor)
                # Need to create CrossUtilizationAllocationRepository first
                # Temporarily disabled to fix architectural violations
                # Will be re-enabled after creating proper repository

                # For now, cross-util proposals are not included in linked proposals

                response["linked_proposals"] = linked_proposals
                response["linked_proposals_count"] = len(linked_proposals)

            return ServiceResult.success_result(
                message="AOP project details retrieved successfully",
                data=response
            )

        except Exception as e:
            logger.error(f"Error getting project details: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to get project details: {str(e)}",
                errors=["GET_DETAILS_ERROR"]
            )

    def _format_inr(self, amount: Decimal) -> str:
        """Format amount in INR with L/Cr notation"""
        if amount >= 10000000:  # 1 crore
            return f"₹{amount/10000000:.2f} Cr"
        elif amount >= 100000:  # 1 lakh
            return f"₹{amount/100000:.2f} L"
        else:
            return f"₹{amount:,.2f}"
