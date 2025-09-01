"""
CapEx Proposal Service

Service for managing Capital Expenditure proposals.
"""

from typing import Dict, Any, Optional, List, Union
from uuid import UUID
from decimal import Decimal
from datetime import datetime, timezone, timedelta
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, func
from sqlalchemy.orm import selectinload, joinedload

from core_platform.entities.finance.capex.capex_proposal import CapExProposal
from core_platform.entities.finance.capex import AOPProject
from core_platform.entities.core.user import User
from core_platform.entities.core.workspace import Workspace
from core_platform.entities.workflow.workflow_run import WorkflowRun
from core_platform.entities.workflow.step_run import StepRun

from core_platform.repositories.finance.capex.capex_proposal import CapExProposalRepository
from core_platform.repositories.finance.capex.aop_project import AOPProjectRepository
from core_platform.repositories.workflow import WorkflowRunRepository

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.utils.transaction import transactional
from core_platform.utils.logging import (
    get_logger, 
    log_timing,
    LogEvent,
    log_proposal_event,
    log_audit_trail,
    log_security_event,
    LogLevel
)
from core_platform.exceptions.business import (
    ValidationException,
    ResourceNotFoundException,
    DuplicateResourceException
)
from core_platform.exceptions.enhanced import (
    EnhancedException,
    ErrorContext,
    with_error_context,
    with_retry
)

logger = get_logger(__name__)


class CapExProposalBusinessEvents:
    """Standardized business events for CapEx proposals."""
    PROPOSAL_CREATED = LogEvent.PROPOSAL_CREATED
    PROPOSAL_SUBMITTED = LogEvent.PROPOSAL_SUBMITTED
    PROPOSAL_APPROVED = LogEvent.PROPOSAL_APPROVED
    PROPOSAL_REJECTED = LogEvent.PROPOSAL_REJECTED


# Configuration constants (should move to settings)
DEFAULT_SLA_HOURS = 72  # Default 3 days SLA
MAX_PROPOSAL_AMOUNT = Decimal('10000000')  # 10 million max
MIN_PROPOSAL_AMOUNT = Decimal('0.01')  # Minimum amount

class CapExProposalService(BaseService):
    """
    Service for managing CapEx proposals.
    
    Handles creation, updates, approvals, and workflow integration
    for Capital Expenditure proposals.
    """
    
    def __init__(self, session: AsyncSession):
        super().__init__(session)
        # Initialize repositories for clean architecture
        self._proposal_repo = CapExProposalRepository(session)
        self._aop_repo = AOPProjectRepository(session)
        self._workflow_repo = WorkflowRunRepository(session)
    
    def get_service_name(self) -> str:
        """Get service name for logging and identification."""
        return "CapExProposalService"
    
    # ========================================
    # Validation Methods
    # ========================================
    
    @with_error_context(
        operation="validate_proposal_amount",
        capture_input=True,
        capture_performance=True
    )
    async def _validate_proposal_amount(
        self,
        amount: Decimal,
        category: str,
        aop_project_id: Optional[UUID] = None,
        user_id: Optional[UUID] = None
    ) -> None:
        """
        Validate proposal amount against business rules with comprehensive logging.
        
        Args:
            amount: Proposal amount
            category: Proposal category (budgeted/unbudgeted)
            aop_project_id: Optional AOP project for budgeted proposals
            user_id: User performing the validation (for logging)
            
        Raises:
            ValidationException: If amount validation fails
        """
        # Log validation attempt
        self.service_logger.logger.debug(
            f"Validating proposal amount: {amount} for category {category}",
            extra={
                'amount': float(amount),
                'category': category,
                'aop_project_id': str(aop_project_id) if aop_project_id else None,
                'user_id': str(user_id) if user_id else None
            }
        )
        
        # Basic amount validation
        if amount < MIN_PROPOSAL_AMOUNT:
            self.service_logger.log_validation_error(
                field='amount',
                value=amount,
                rule=f'minimum_amount_{MIN_PROPOSAL_AMOUNT}',
                entity_type='CapExProposal'
            )
            raise ValidationException(f"Amount must be at least {MIN_PROPOSAL_AMOUNT}", field='amount')
        
        if amount > MAX_PROPOSAL_AMOUNT:
            self.service_logger.log_validation_error(
                field='amount',
                value=amount,
                rule=f'maximum_amount_{MAX_PROPOSAL_AMOUNT}',
                entity_type='CapExProposal'
            )
            raise ValidationException(f"Amount exceeds maximum of {MAX_PROPOSAL_AMOUNT}", field='amount')
        
        # For budgeted proposals, check against AOP budget if available
        if category == "budgeted" and aop_project_id:
            try:
                aop_project = await self._aop_repo.get_by_id(aop_project_id)
                if aop_project and hasattr(aop_project, 'total_allocated'):
                    available_budget = aop_project.total_allocated - (aop_project.total_current_plan or 0)
                    
                    if amount > available_budget:
                        self.service_logger.log_business_rule_violation(
                            rule="aop_budget_limit",
                            entity_type="CapExProposal",
                            context={
                                'requested_amount': float(amount),
                                'available_budget': float(available_budget),
                                'aop_project_id': str(aop_project_id),
                                'total_allocated': float(aop_project.total_allocated),
                                'current_plan': float(aop_project.total_current_plan or 0)
                            }
                        )
                        raise ValidationException(
                            f"Amount exceeds available AOP budget of {available_budget}",
                            field='amount'
                        )
                    
                    # Log successful budget validation
                    self.service_logger.logger.info(
                        f"AOP budget validation passed: {amount} <= {available_budget}",
                        extra={
                            'aop_project_id': str(aop_project_id),
                            'requested_amount': float(amount),
                            'available_budget': float(available_budget)
                        }
                    )
                    
            except Exception as e:
                # Log AOP validation error but don't fail the entire validation
                self.service_logger.logger.error(
                    f"Failed to validate against AOP budget: {str(e)}",
                    extra={
                        'aop_project_id': str(aop_project_id),
                        'error_type': type(e).__name__
                    }
                )
                # Continue without AOP validation for now
        
        # Log successful validation
        self.service_logger.logger.debug(
            f"Proposal amount validation successful: {amount}",
            extra={
                'amount': float(amount),
                'category': category,
                'validation_passed': True
            }
        )
    
    async def _validate_proposal_number_unique(
        self,
        proposal_no: str,
        workspace_id: UUID,
        exclude_id: Optional[UUID] = None
    ) -> None:
        """
        Validate that proposal number is unique within workspace.
        
        Args:
            proposal_no: Proposal number to check
            workspace_id: Workspace to check within
            exclude_id: Proposal ID to exclude (for updates)
            
        Raises:
            DuplicateResourceException: If proposal number exists
        """
        stmt = select(CapExProposal).where(
            and_(
                CapExProposal.proposal_no == proposal_no,
                CapExProposal.workspace_id == workspace_id,
                CapExProposal.deleted_at.is_(None)
            )
        )
        
        if exclude_id:
            stmt = stmt.where(CapExProposal.id != exclude_id)
        
        result = await self.session.execute(stmt)
        existing = result.scalar_one_or_none()
        
        if existing:
            raise DuplicateResourceException(
                f"Proposal number {proposal_no} already exists in this workspace"
            )
    
    async def _validate_required_fields(
        self,
        data: Dict[str, Any],
        for_submission: bool = False
    ) -> None:
        """
        Validate required fields for proposal.
        
        Args:
            data: Proposal data
            for_submission: If True, validates for submission requirements
            
        Raises:
            ValidationException: If required fields are missing
        """
        # Basic required fields
        required = ['name', 'amount']
        
        if for_submission:
            # Additional fields required for submission
            required.extend(['description', 'justification', 'category', 'priority'])
        
        missing_fields = [field for field in required if not data.get(field)]
        
        if missing_fields:
            raise ValidationException(
                f"Missing required fields: {', '.join(missing_fields)}"
            )
    
    @log_timing("create_proposal_clean")
    async def create_proposal_data(self, data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
        """
        Create a new CapEx proposal using clean architecture patterns.
        
        Args:
            data: Validated proposal data from router/contract
            
        Returns:
            ServiceResult with created proposal data
        """
        logger.info(
            "Creating new CapEx proposal",
            extra={
                'proposal_name': data.get('name'),
                'workspace_id': str(data.get('workspace_id')),
                'category': data.get('category'),
                'amount': data.get('amount')
            }
        )
        
        try:
            # Validate required fields
            await self._validate_required_fields(data)
            
            if not data.get('workspace_id'):
                raise ValidationException("Workspace ID is required")
            
            # Validate amount
            await self._validate_proposal_amount(
                amount=Decimal(str(data['amount'])),
                category=data.get('category', 'unbudgeted'),
                aop_project_id=data.get('aop_project_id')
            )
            
            # Call existing create_proposal method
            proposal = await self.create_proposal(
                session=self.session,
                name=data['name'],
                description=data.get('description', ''),
                requested_amount=data['amount'],
                category=data.get('category', 'unbudgeted'),
                priority=data.get('priority', 'medium'),
                justification=data.get('justification', ''),
                workspace_id=data['workspace_id'],
                created_by=data['created_by'],
                aop_project_id=data.get('aop_project_id'),
                department_id=data.get('department_id'),
                department_name=data.get('department_name'),
                **{k: v for k, v in data.items() if k not in [
                    'name', 'description', 'amount', 'category', 'priority',
                    'justification', 'workspace_id', 'created_by', 
                    'aop_project_id', 'department_id', 'department_name'
                ]}
            )
            
            # Prepare response data
            result_data = {
                "proposal": {
                    "id": str(proposal.id),
                    "proposal_no": proposal.proposal_no,
                    "name": proposal.name,
                    "description": proposal.description,
                    "amount": float(proposal.amount),
                    "category": proposal.category,
                    "priority": proposal.priority,
                    "status": proposal.status,
                    "department_id": str(proposal.department_id) if proposal.department_id else None,
                    "aop_project_id": str(proposal.aop_project_id) if proposal.aop_project_id else None,
                    "workspace_id": str(proposal.workspace_id),
                    "created_at": proposal.created_at.isoformat() if proposal.created_at else None,
                    "created_by": str(proposal.created_by)
                }
            }
            
            return ServiceResult.success_result(
                message="Proposal created successfully",
                data=result_data,
                metadata={
                    "proposal_no": proposal.proposal_no,
                    "status": proposal.status
                }
            )
            
        except ValidationException as e:
            logger.warning(f"Validation error creating proposal: {e}")
            return ServiceResult.error_result(
                message=str(e),
                errors=[str(e)],
                metadata={"validation_error": True}
            )
            
        except Exception as e:
            logger.error(f"Error creating proposal: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to create proposal",
                errors=["SYSTEM_ERROR"],
                metadata={"error_type": type(e).__name__}
            )
    
    async def resolve_department_id(
        self,
        session: AsyncSession,
        account_id: UUID,
        user_id: UUID,
        department_id: Optional[UUID] = None,
        department_name: Optional[str] = None,
        category: str = "unbudgeted",
        aop_project_id: Optional[UUID] = None
    ) -> Optional[UUID]:
        """
        Smart department resolution with fallback strategies:
        
        1. If department_id provided -> use it
        2. If department_name provided -> find or create department
        3. If budgeted with AOP -> use AOP's department
        4. If user manages department(s) -> use first one
        5. Create "General" department as fallback
        6. Allow None for maximum flexibility
        """
        from core_platform.services.core.department_service import DepartmentService
        
        self.logger.info(f"Resolving department for user {user_id}: dept_id={department_id}, dept_name='{department_name}', category={category}")
        
        # Strategy 1: Direct department_id provided
        if department_id:
            self.logger.info(f"Using provided department_id: {department_id}")
            return department_id
        
        # Strategy 2: Department name provided - find or create
        if department_name and department_name.strip():
            dept_service = DepartmentService(session)
            try:
                department = await dept_service.get_or_create_by_name(
                    account_id=account_id,
                    department_name=department_name.strip(),
                    user_id=user_id
                )
                self.logger.info(f"Resolved department by name '{department_name}': {department.id}")
                return department.id
            except Exception as e:
                self.logger.warning(f"Failed to resolve department by name '{department_name}': {e}")
        
        # Strategy 3: Budgeted proposal - inherit from AOP project
        if category == "budgeted" and aop_project_id:
            try:
                from core_platform.entities.finance.capex import AOPProject
                aop_stmt = select(AOPProject.department_id).where(AOPProject.id == aop_project_id)
                aop_result = await session.execute(aop_stmt)
                aop_dept_id = aop_result.scalar_one_or_none()
                if aop_dept_id:
                    self.logger.info(f"Using department from AOP project {aop_project_id}: {aop_dept_id}")
                    return aop_dept_id
            except Exception as e:
                self.logger.warning(f"Failed to get department from AOP project {aop_project_id}: {e}")
        
        # Strategy 4: Check if user manages any departments
        try:
            from core_platform.entities.core.department import Department
            dept_stmt = select(Department.id).where(
                and_(
                    Department.account_id == account_id,
                    Department.manager_id == user_id,
                    Department.is_active == True,
                    Department.deleted_at.is_(None)
                )
            ).limit(1)
            dept_result = await session.execute(dept_stmt)
            managed_dept_id = dept_result.scalar_one_or_none()
            if managed_dept_id:
                self.logger.info(f"Using user's managed department: {managed_dept_id}")
                return managed_dept_id
        except Exception as e:
            self.logger.warning(f"Failed to find user's managed departments: {e}")
        
        # Strategy 5: Create/use "General" department as fallback
        try:
            dept_service = DepartmentService(session)
            general_dept = await dept_service.get_or_create_by_name(
                account_id=account_id,
                department_name="General",
                user_id=user_id
            )
            self.logger.info(f"Using General department as fallback: {general_dept.id}")
            return general_dept.id
        except Exception as e:
            self.logger.error(f"Failed to create General department fallback: {e}")
        
        # Strategy 6: Allow None (most flexible - let business logic decide)
        self.logger.info("No department resolved, allowing None for maximum flexibility")
        return None

    @transactional()
    async def create_proposal(
        self,
        session: AsyncSession,
        name: str,  # Entity field is 'name' not 'title'
        description: str,
        requested_amount: Decimal,
        category: str,
        priority: str,
        justification: str,
        workspace_id: UUID,
        created_by: UUID,
        aop_project_id: Optional[UUID] = None,
        department_id: Optional[UUID] = None,
        department_name: Optional[str] = None,
        **additional_data
    ) -> CapExProposal:
        """Create a new CapEx proposal with comprehensive logging and error handling."""
        
        # Generate proposal number if not provided
        proposal_no = additional_data.get('proposal_no')
        if not proposal_no:
            # Simple generation: CPX-YYYY-MM-XXXX
            now = datetime.now()
            proposal_no = f"CPX-{now.year}-{now.month:02d}-{now.microsecond % 10000:04d}"
            
            self.service_logger.logger.debug(
                f"Generated proposal number: {proposal_no}",
                extra={
                    'generated_proposal_no': proposal_no,
                    'workspace_id': str(workspace_id),
                    'created_by': str(created_by)
                }
            )
        
        # Filter out fields that don't exist in the entity or are passed explicitly
        invalid_fields = {
            'alternatives_considered', 'risk_assessment', 'currency', 'expected_completion_date'
        }
        explicit_fields = {
            'name', 'description', 'amount', 'category', 'priority', 'justification',
            'account_id', 'workspace_id', 'aop_project_id', 'department_id', 
            'status', 'proposal_no', 'fiscal_year', 'created_by'
        }
        filtered_additional = {k: v for k, v in additional_data.items() 
                             if k not in invalid_fields and k not in explicit_fields}
        
        # Get account_id from workspace
        from sqlalchemy import select
        from core_platform.entities.core.workspace import Workspace
        
        stmt = select(Workspace.account_id).where(Workspace.id == workspace_id)
        result = await session.execute(stmt)
        account_id = result.scalar_one()
        
        # Smart department resolution with logging
        self.service_logger.logger.debug(
            "Resolving department for proposal",
            extra={
                'provided_department_id': str(department_id) if department_id else None,
                'provided_department_name': department_name,
                'category': category,
                'aop_project_id': str(aop_project_id) if aop_project_id else None
            }
        )
        
        resolved_department_id = await self.resolve_department_id(
            session=session,
            account_id=account_id,
            user_id=created_by,
            department_id=department_id,
            department_name=department_name,
            category=category,
            aop_project_id=aop_project_id
        )
        
        if resolved_department_id != department_id:
            self.service_logger.logger.info(
                f"Department resolution: {department_id} -> {resolved_department_id}",
                extra={
                    'original_department_id': str(department_id) if department_id else None,
                    'resolved_department_id': str(resolved_department_id) if resolved_department_id else None,
                    'resolution_method': 'smart_resolution'
                }
            )
        
        proposal = CapExProposal(
            name=name,  # Correct field name
            description=description,
            amount=requested_amount,  # Entity field is 'amount'
            category=category,
            priority=priority,
            justification=justification,
            account_id=account_id,  # Add account_id
            workspace_id=workspace_id,
            aop_project_id=aop_project_id,
            department_id=resolved_department_id,  # Use smart-resolved department_id
            status="draft",
            proposal_no=proposal_no,
            fiscal_year=datetime.now().year,  # Current year for MVP
            created_by=created_by,
            **filtered_additional
        )
        
        session.add(proposal)
        await session.flush()  # Flush to get id and created_at
        return proposal
    
    async def get_proposal(
        self,
        proposal_id: UUID,
        workspace_id: Optional[UUID] = None,
        session: Optional[AsyncSession] = None
    ) -> Optional[CapExProposal]:
        """
        Get a CapEx proposal by ID.
        
        This is the main method for getting proposals. 
        The get_proposal_by_id method is kept for backward compatibility.
        
        Args:
            proposal_id: Proposal ID
            workspace_id: Optional workspace filter for security
            session: Optional session override
            
        Returns:
            CapExProposal entity or None
        """
        # Use provided session or fall back to instance session
        db_session = session if session else self.session
        
        # Use repository pattern when no custom session
        if not session:
            proposal = await self._proposal_repo.get_by_id(proposal_id)
            if proposal and workspace_id and proposal.workspace_id != workspace_id:
                return None  # Security check
            return proposal
        
        # Fallback for custom session
        stmt = select(CapExProposal).where(
            CapExProposal.id == proposal_id,
            CapExProposal.deleted_at.is_(None)
        )
        
        if workspace_id:
            stmt = stmt.where(CapExProposal.workspace_id == workspace_id)
        
        result = await db_session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def list_proposals_by_account(
        self,
        account_id: UUID,
        status: Optional[str] = None,
        category: Optional[str] = None,
        created_by: Optional[UUID] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[CapExProposal]:
        """List CapEx proposals by account with filters (for approvals across all workspaces)"""
        from sqlalchemy.orm import selectinload, joinedload
        
        stmt = select(CapExProposal).where(
            CapExProposal.account_id == account_id
        )
        
        if status:
            stmt = stmt.where(CapExProposal.status == status)
        
        if category:
            stmt = stmt.where(CapExProposal.category == category)
            
        if created_by:
            stmt = stmt.where(CapExProposal.created_by == created_by)
        
        # Eager load relationships for approval details
        stmt = stmt.options(
            joinedload(CapExProposal.department),
            joinedload(CapExProposal.aop_project),
            selectinload(CapExProposal.attachments)
        )
        
        stmt = stmt.order_by(CapExProposal.created_at.desc())
        stmt = stmt.offset(offset).limit(limit)
        
        result = await self.session.execute(stmt)
        return result.scalars().unique().all()  # Use unique() due to joinedload

    async def _get_proposals_base(
        self,
        account_id: UUID,
        workspace_id: UUID,
        status: Optional[str] = None,
        category: Optional[str] = None,
        priority: Optional[str] = None,
        created_by: Optional[UUID] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[CapExProposal]:
        """Internal method to get proposals with eager loading"""
        from sqlalchemy.orm import selectinload, joinedload
        
        logger.info(f"_get_proposals_base: Querying with account_id={account_id}, workspace_id={workspace_id}")
        
        stmt = select(CapExProposal).where(
            CapExProposal.account_id == account_id,  # CRITICAL: Tenant isolation
            CapExProposal.workspace_id == workspace_id,
            CapExProposal.deleted_at.is_(None)  # Exclude soft-deleted proposals
        )
        
        if status:
            stmt = stmt.where(CapExProposal.status == status)
        if category:
            stmt = stmt.where(CapExProposal.category == category)
        if priority:
            stmt = stmt.where(CapExProposal.priority == priority)
        if created_by:
            stmt = stmt.where(CapExProposal.created_by == created_by)
        
        # Eager load relationships
        from core_platform.entities.finance.capex import AOPProject
        stmt = stmt.options(
            joinedload(CapExProposal.department),
            joinedload(CapExProposal.aop_project).joinedload(AOPProject.department_entity),
            joinedload(CapExProposal.submitter),
            selectinload(CapExProposal.attachments)
        )
        
        stmt = stmt.limit(limit).offset(offset).order_by(CapExProposal.created_at.desc())
        
        result = await self.session.execute(stmt)
        return result.scalars().unique().all()  # Use unique() due to joinedload
    
    @log_timing("list_proposals")
    async def list_proposals(
        self,
        account_id: UUID,
        workspace_id: UUID,
        status: Optional[str] = None,
        category: Optional[str] = None,
        priority: Optional[str] = None,
        created_by: Optional[UUID] = None,
        limit: int = 50,
        offset: int = 0
    ) -> ServiceResult[Dict[str, Any]]:
        """List CapEx proposals with complete data including workflow progress"""
        logger.info(f"list_proposals called with account_id={account_id}, workspace_id={workspace_id}, status={status}, category={category}, priority={priority}, limit={limit}, offset={offset}")
        try:
            from sqlalchemy import select, func
            from sqlalchemy.orm import selectinload, joinedload
            from core_platform.entities.workflow.step_run import StepRun
            from core_platform.entities.workflow.workflow_run import WorkflowRun
            from core_platform.entities.core.user import User
            from core_platform.entities.core.workspace import Workspace
            from datetime import datetime, timezone
            
            # Get proposals with eager loading
            logger.info(f"Getting proposals base with account_id={account_id}, workspace_id={workspace_id}")
            proposals = await self._get_proposals_base(
                account_id=account_id,
                workspace_id=workspace_id,
                status=status,
                category=category,
                priority=priority,
                created_by=created_by,
                limit=limit,
                offset=offset
            )
            logger.info(f"_get_proposals_base returned {len(proposals)} proposals")
            
            # Get workspace info
            ws_stmt = select(Workspace).where(Workspace.id == workspace_id)
            ws_result = await self.session.execute(ws_stmt)
            workspace = ws_result.scalar_one_or_none()
            
            # Get workflow runs for all proposals at once for better performance
            proposal_ids = [p.id for p in proposals]
            workflow_runs_map = await self._get_workflow_runs_batch(proposal_ids) if proposal_ids else {}
            
            # Use batch enrichment for better performance
            logger.info(f"Starting batch enrichment for {len(proposals)} proposals")
            enriched_proposals = await self._enrich_proposals_batch(proposals, workspace)
            logger.info(f"Batch enrichment complete: {len(enriched_proposals)} proposals enriched")
            
            # Get total count for pagination
            count_stmt = select(func.count()).select_from(CapExProposal).where(
                CapExProposal.account_id == account_id,  # CRITICAL: Tenant isolation
                CapExProposal.workspace_id == workspace_id,
                CapExProposal.deleted_at.is_(None)  # Exclude soft-deleted proposals
            )
            if status:
                count_stmt = count_stmt.where(CapExProposal.status == status)
            if category:
                count_stmt = count_stmt.where(CapExProposal.category == category)
            if priority:
                count_stmt = count_stmt.where(CapExProposal.priority == priority)
            if created_by:
                count_stmt = count_stmt.where(CapExProposal.created_by == created_by)
            
            count_result = await self.session.execute(count_stmt)
            total_count = count_result.scalar() or 0
            
            result_data = {
                'items': enriched_proposals,
                'total': total_count,
                'workspace': workspace
            }
            
            logger.info(f"Preparing ServiceResult with {len(enriched_proposals)} proposals, total_count={total_count}")
            
            return ServiceResult.success_result(
                message="Proposals retrieved successfully",
                data=result_data,
                metadata={
                    "total_count": total_count,
                    "workspace_id": str(workspace_id)
                }
            )
        except Exception as e:
            logger.error(f"Error listing proposals: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to list proposals",
                errors=["SYSTEM_ERROR"],
                metadata={"error_type": type(e).__name__}
            )
    
    @transactional()
    async def update_proposal(
        self,
        session: AsyncSession,
        proposal_id: UUID,
        updated_by: UUID,
        **updates
    ) -> Optional[CapExProposal]:
        """Update a CapEx proposal"""
        logger.info("="*80)
        logger.info(f"[UPDATE_PROPOSAL] Starting update for proposal {proposal_id}")
        logger.info(f"Updated by: {updated_by}")
        logger.info(f"Updates requested: {list(updates.keys())}")
        logger.info("-"*40)
        
        # Log each update field
        for key, value in updates.items():
            if key == 'workflow_state':
                logger.info(f"  {key}: {value if value else '{}'}")
            else:
                logger.info(f"  {key}: {value}")
        logger.info("-"*40)
        
        stmt = select(CapExProposal).where(CapExProposal.id == proposal_id)
        result = await session.execute(stmt)
        proposal = result.scalar_one_or_none()
        
        if not proposal:
            logger.error(f"[ERROR] Proposal {proposal_id} not found in database")
            return None
        
        logger.info(f"[CURRENT STATE] Found proposal:")
        logger.info(f"  - Status: {proposal.status}")
        logger.info(f"  - is_locked: {proposal.is_locked}")
        logger.info(f"  - locked_at: {proposal.locked_at if hasattr(proposal, 'locked_at') else 'N/A'}")
        logger.info(f"  - locked_by: {proposal.locked_by if hasattr(proposal, 'locked_by') else 'N/A'}")
        logger.info(f"  - lock_reason: {proposal.lock_reason if hasattr(proposal, 'lock_reason') else 'N/A'}")
        
        # Check if this is a system update (includes is_locked, status, workflow fields)
        system_fields = {'is_locked', 'locked_at', 'locked_by', 'lock_reason',  # Lock fields
                        'status', 'workflow_definition_id', 'workflow_run_id', 
                        'workflow_state', 'submitted_by', 'submitted_at', 'approved_by', 
                        'approved_at', 'rejection_reason', 'notes_for_approval'}
        is_system_update = any(field in updates for field in system_fields)
        logger.info(f"[VALIDATION] Is system update: {is_system_update}")
        
        if is_system_update:
            logger.info(f"  System fields being updated: {[f for f in updates.keys() if f in system_fields]}")
        
        # If proposal is locked and this isn't a system update, reject the change
        if proposal.is_locked and not is_system_update:
            logger.warning(f"[LOCKED] Attempt to update locked proposal {proposal_id}")
            logger.warning(f"  Requested non-system updates: {[k for k in updates.keys() if k not in system_fields]}")
            raise ValueError(f"Proposal is locked and cannot be modified")
        
        # Only allow non-system updates if proposal is in draft or returned status
        if not is_system_update and proposal.status not in ["draft", "returned"]:
            logger.warning(f"[STATUS CHECK] Cannot update proposal in {proposal.status} status")
            raise ValueError(f"Cannot update proposal in {proposal.status} status")
        
        # Update fields
        logger.info("[UPDATING FIELDS]")
        for key, value in updates.items():
            if hasattr(proposal, key) and value is not None:
                old_value = getattr(proposal, key)
                setattr(proposal, key, value)
                new_value = getattr(proposal, key)
                
                # Log the change
                if key == 'workflow_state':
                    logger.info(f"  {key}: Updated")
                elif old_value != new_value:
                    logger.info(f"  {key}: {old_value} -> {new_value}")
                else:
                    logger.info(f"  {key}: No change ({new_value})")
        
        proposal.updated_by = updated_by
        logger.info(f"  updated_by: {updated_by}")
        
        # Log the final state before flush
        logger.info("[FINAL STATE BEFORE FLUSH]")
        logger.info(f"  - Status: {proposal.status}")
        logger.info(f"  - is_locked: {proposal.is_locked}")
        logger.info(f"  - workflow_run_id: {proposal.workflow_run_id}")
        
        # Force flush to ensure changes are persisted
        logger.info("[DATABASE] Flushing changes to database...")
        await session.flush()
        
        # Verify the changes after flush
        logger.info("[VERIFICATION AFTER FLUSH]")
        logger.info(f"  - Status: {proposal.status}")
        logger.info(f"  - is_locked: {proposal.is_locked}")
        logger.info(f"  - workflow_run_id: {proposal.workflow_run_id}")
        
        logger.info(f"[SUCCESS] Proposal {proposal_id} updated successfully")
        logger.info("="*80)
        
        return proposal
    
    async def submit_proposal(
        self,
        proposal_id: UUID,
        user_id: UUID,
        notes: Optional[str] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Submit a proposal for approval workflow with comprehensive logging.
        
        Args:
            proposal_id: UUID of the proposal to submit
            user_id: UUID of the user submitting the proposal
            notes: Optional submission notes
            
        Returns:
            ServiceResult with submission status and data
        """
        # Enhanced logging for proposal submission
        self.service_logger.logger.info(
            f"Submitting proposal {proposal_id} for approval",
            event=CapExProposalBusinessEvents.PROPOSAL_SUBMITTED,
            extra={
                'proposal_id': str(proposal_id),
                'user_id': str(user_id),
                'has_notes': bool(notes),
                'notes_length': len(notes) if notes else 0
            }
        )
        
        try:
            # Get the proposal
            proposal = await self.get_proposal(proposal_id)
            if not proposal:
                return ServiceResult.error_result(
                    message="Proposal not found",
                    errors=["PROPOSAL_NOT_FOUND"],
                    metadata={"proposal_id": str(proposal_id)}
                )
            
            # Validate proposal can be submitted with detailed logging
            if proposal.status != "draft":
                self.service_logger.log_business_rule_violation(
                    rule="proposal_must_be_draft_for_submission",
                    entity_type="CapExProposal",
                    entity_id=proposal_id,
                    context={
                        'current_status': proposal.status,
                        'expected_status': 'draft',
                        'user_id': str(user_id),
                        'submission_attempt_count': proposal.submission_count or 0
                    }
                )
                
                return ServiceResult.error_result(
                    message=f"Can only submit draft proposals. Current status: {proposal.status}",
                    errors=["INVALID_STATUS"],
                    metadata={
                        "current_status": proposal.status,
                        "proposal_id": str(proposal_id)
                    }
                )
            
            # Validate required fields for submission
            proposal_data = {
                'name': proposal.name,
                'description': proposal.description,
                'amount': proposal.amount,
                'justification': proposal.justification,
                'category': proposal.category,
                'priority': proposal.priority
            }
            
            try:
                await self._validate_required_fields(proposal_data, for_submission=True)
            except ValidationException as e:
                self.service_logger.log_validation_error(
                    field='required_fields_for_submission',
                    value=proposal_data,
                    rule='complete_submission_data',
                    entity_type='CapExProposal'
                )
                
                return ServiceResult.error_result(
                    message=str(e),
                    errors=["MISSING_REQUIRED_FIELDS"],
                    metadata={"proposal_id": str(proposal_id)}
                )
            
            # Capture original state for audit
            original_state = {
                'status': proposal.status,
                'is_locked': proposal.is_locked,
                'submission_count': proposal.submission_count or 0
            }
            
            # Update proposal status and submission details
            proposal.status = "pending_approval"
            proposal.submitted_by = user_id
            proposal.submitted_at = datetime.now()
            proposal.submission_count = (proposal.submission_count or 0) + 1
            proposal.updated_by = user_id
            
            # Add submission notes if provided
            if notes:
                proposal.notes_for_approval = notes
            
            # Lock the proposal to prevent edits during approval
            proposal.is_locked = True
            proposal.locked_by = user_id
            proposal.locked_at = datetime.now()
            proposal.lock_reason = "Submitted for approval"
            
            # Log state changes before flush
            self.service_logger.logger.info(
                f"Updating proposal status: {original_state['status']} -> pending_approval",
                extra={
                    'proposal_id': str(proposal_id),
                    'original_status': original_state['status'],
                    'new_status': 'pending_approval',
                    'submission_count': proposal.submission_count,
                    'locked': True
                }
            )
            
            await self.session.flush()
            
            # Log business event and audit trail
            log_proposal_event(
                event=CapExProposalBusinessEvents.PROPOSAL_SUBMITTED,
                message=f"Proposal {proposal.proposal_no} submitted for approval",
                proposal_id=proposal.id,
                user_id=user_id,
                extra={
                    'proposal_no': proposal.proposal_no,
                    'amount': float(proposal.amount),
                    'category': proposal.category,
                    'submission_count': proposal.submission_count,
                    'has_notes': bool(notes)
                }
            )
            
            log_audit_trail(
                action="SUBMIT",
                entity_type="CapExProposal",
                entity_id=proposal.id,
                user_id=user_id,
                changes={
                    'status': {'old': original_state['status'], 'new': 'pending_approval'},
                    'is_locked': {'old': original_state['is_locked'], 'new': True},
                    'submission_count': {'old': original_state['submission_count'], 'new': proposal.submission_count},
                    'submitted_at': {'old': None, 'new': proposal.submitted_at.isoformat()}
                },
                extra={
                    'submission_notes': bool(notes),
                    'lock_reason': proposal.lock_reason
                }
            )
            
            # Prepare response data
            result_data = {
                "proposal": {
                    "id": str(proposal.id),
                    "proposal_no": proposal.proposal_no,
                    "name": proposal.name,
                    "status": proposal.status,
                    "submitted_at": proposal.submitted_at.isoformat() if proposal.submitted_at else None,
                    "submission_count": proposal.submission_count,
                    "is_locked": proposal.is_locked
                }
            }
            
            # Final success logging
            self.service_logger.logger.info(
                f"Proposal submitted successfully: {proposal.proposal_no}",
                extra={
                    'proposal_id': str(proposal_id),
                    'proposal_no': proposal.proposal_no,
                    'status': proposal.status,
                    'submission_count': proposal.submission_count,
                    'is_locked': proposal.is_locked,
                    'operation_success': True
                }
            )
            
            return ServiceResult.success_result(
                message=f"Proposal {proposal.proposal_no} submitted for approval",
                data=result_data,
                metadata={
                    "proposal_no": proposal.proposal_no,
                    "status": proposal.status,
                    "submission_count": proposal.submission_count
                }
            )
            
        except Exception as e:
            # Enhanced error logging with context
            self.service_logger.logger.error(
                f"Error submitting proposal {proposal_id}: {str(e)}",
                extra={
                    'proposal_id': str(proposal_id),
                    'user_id': str(user_id),
                    'error_type': type(e).__name__,
                    'operation': 'submit_proposal',
                    'has_notes': bool(notes)
                }
            )
            logger.error(f"Error submitting proposal: {e}", exc_info=True)
            
            return ServiceResult.error_result(
                message="Failed to submit proposal",
                errors=["SYSTEM_ERROR"],
                metadata={
                    "error_type": type(e).__name__,
                    "proposal_id": str(proposal_id)
                }
            )
    
    @transactional()
    async def approve_proposal(
        self,
        session: AsyncSession,
        proposal_id: UUID,
        approved_amount: Optional[Decimal],
        comments: Optional[str],
        approved_by: UUID
    ) -> Optional[CapExProposal]:
        """Approve a CapEx proposal"""
        
        stmt = select(CapExProposal).where(CapExProposal.id == proposal_id)
        result = await session.execute(stmt)
        proposal = result.scalar_one_or_none()
        
        if not proposal:
            return None
        
        if proposal.status not in ["submitted", "under_review"]:
            raise ValueError(f"Cannot approve proposal in {proposal.status} status")
        
        proposal.status = "approved"
        proposal.approved_amount = approved_amount or proposal.requested_amount
        proposal.approval_comments = comments
        proposal.approved_at = None  # Will be set by database trigger
        proposal.updated_by = approved_by
        
        return proposal
    
    @transactional()
    async def reject_proposal(
        self,
        session: AsyncSession,
        proposal_id: UUID,
        rejection_reason: str,
        rejected_by: UUID
    ) -> Optional[CapExProposal]:
        """Reject a CapEx proposal with comprehensive logging and validation."""
        
        # Log rejection attempt
        self.service_logger.logger.info(
            f"Attempting to reject proposal {proposal_id}",
            extra={
                'proposal_id': str(proposal_id),
                'rejected_by': str(rejected_by),
                'rejection_reason_length': len(rejection_reason)
            }
        )
        
        stmt = select(CapExProposal).where(CapExProposal.id == proposal_id)
        result = await session.execute(stmt)
        proposal = result.scalar_one_or_none()
        
        if not proposal:
            self.service_logger.logger.warning(
                f"Rejection failed - proposal not found: {proposal_id}",
                extra={'proposal_id': str(proposal_id), 'rejected_by': str(rejected_by)}
            )
            return None
        
        # Validate proposal status
        if proposal.status not in ["submitted", "under_review"]:
            self.service_logger.log_business_rule_violation(
                rule="proposal_rejection_status_validation",
                entity_type="CapExProposal",
                entity_id=proposal_id,
                context={
                    'current_status': proposal.status,
                    'expected_statuses': ["submitted", "under_review"],
                    'rejected_by': str(rejected_by)
                }
            )
            raise ValueError(f"Cannot reject proposal in {proposal.status} status")
        
        # Capture original status for audit
        original_status = proposal.status
        
        # Update proposal with rejection details
        proposal.status = "rejected"
        proposal.rejection_reason = rejection_reason
        proposal.rejected_at = datetime.now(timezone.utc)
        proposal.rejected_by = rejected_by
        proposal.updated_by = rejected_by
        
        # Unlock the proposal
        proposal.is_locked = False
        proposal.locked_by = None
        proposal.locked_at = None
        proposal.lock_reason = None
        
        # Log business event
        log_proposal_event(
            event=CapExProposalBusinessEvents.PROPOSAL_REJECTED,
            message=f"Proposal {proposal.proposal_no} rejected",
            proposal_id=proposal.id,
            user_id=rejected_by,
            extra={
                'proposal_no': proposal.proposal_no,
                'amount': float(proposal.amount),
                'rejection_reason_length': len(rejection_reason)
            }
        )
        
        # Log audit trail
        log_audit_trail(
            action="REJECT",
            entity_type="CapExProposal",
            entity_id=proposal.id,
            user_id=rejected_by,
            changes={
                'status': {'old': original_status, 'new': 'rejected'},
                'is_locked': {'old': True, 'new': False},
                'rejected_at': {'old': None, 'new': proposal.rejected_at.isoformat()}
            },
            extra={
                'rejection_reason_provided': bool(rejection_reason),
                'rejection_reason_length': len(rejection_reason)
            }
        )
        
        self.service_logger.logger.info(
            f"Proposal {proposal.proposal_no} rejected successfully",
            extra={
                'proposal_id': str(proposal_id),
                'proposal_no': proposal.proposal_no,
                'rejected_by': str(rejected_by)
            }
        )
        
        return proposal
    
    async def validate_aop_project(
        self,
        aop_project_id: UUID,
        workspace_id: UUID
    ) -> Dict[str, Any]:
        """
        Validate if an AOP project exists and is accessible.
        
        Args:
            aop_project_id: AOP project ID to validate
            workspace_id: Current user's workspace ID
            
        Returns:
            Dictionary with validation result and project details
        """
        # Use the repository instance
        aop_project = await self._aop_repo.get_by_id(aop_project_id)
        
        if not aop_project:
            return {
                "valid": False,
                "message": "AOP Project not found",
                "code": "NOT_FOUND"
            }
        
        # Check if it belongs to the user's workspace
        if aop_project.workspace_id != workspace_id:
            return {
                "valid": False,
                "message": "AOP Project belongs to a different workspace",
                "code": "WRONG_WORKSPACE"
            }
        
        return {
            "valid": True,
            "message": "AOP Project is valid",
            "project": {
                "id": str(aop_project.id),
                "name": aop_project.name,
                "budget_total": float(aop_project.total_allocated) if hasattr(aop_project, 'total_allocated') and aop_project.total_allocated else 0,
                "budget_utilized": float(aop_project.total_current_plan) if hasattr(aop_project, 'total_current_plan') and aop_project.total_current_plan else 0,
                "budget_available": 0  # Will calculate from year allocations if needed
            }
        }
    
    async def get_dashboard_metrics(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None
    ) -> Dict[str, Any]:
        """
        Get dashboard metrics for proposals.
        
        Args:
            account_id: Account ID
            workspace_id: Optional workspace ID filter
            
        Returns:
            Dictionary with dashboard metrics
        """
        # This is a placeholder - implement actual metrics logic
        # based on your business requirements
        
        from sqlalchemy import func
        
        # Build base query
        query = select(
            CapExProposal.status,
            func.count(CapExProposal.id).label('count'),
            func.sum(CapExProposal.amount).label('total_amount')
        ).where(
            CapExProposal.account_id == account_id
        )
        
        if workspace_id:
            query = query.where(CapExProposal.workspace_id == workspace_id)
        
        query = query.group_by(CapExProposal.status)
        
        result = await self.session.execute(query)
        status_metrics = result.all()
        
        # Build metrics response
        metrics = {
            "total_proposals": 0,
            "pending_approval": 0,
            "approved": 0,
            "rejected": 0,
            "draft": 0,
            "total_amount": 0.0,
            "approved_amount": 0.0,
            "pending_amount": 0.0,
            "by_status": {}
        }
        
        for row in status_metrics:
            status = row.status
            count = row.count
            amount = float(row.total_amount) if row.total_amount else 0.0
            
            metrics["total_proposals"] += count
            metrics["total_amount"] += amount
            metrics["by_status"][status] = {
                "count": count,
                "amount": amount
            }
            
            if status == 'pending_approval':
                metrics["pending_approval"] = count
                metrics["pending_amount"] = amount
            elif status == 'approved':
                metrics["approved"] = count
                metrics["approved_amount"] = amount
            elif status == 'rejected':
                metrics["rejected"] = count
            elif status == 'draft':
                metrics["draft"] = count
        
        return metrics
    
    async def check_proposal_editable(
        self,
        proposal_id: UUID,
        workspace_id: UUID
    ) -> Dict[str, Any]:
        """
        Check if a proposal can be edited.
        
        Args:
            proposal_id: Proposal ID
            workspace_id: Workspace ID
            
        Returns:
            Dictionary with editability status and reason
        """
        proposal = await self.get_proposal(proposal_id, workspace_id)
        
        if not proposal:
            return {
                "is_editable": False,
                "status": None,
                "is_locked": None,
                "reason": "Proposal not found"
            }
        
        # Check editability - unlocked and in draft or returned status
        is_editable = not proposal.is_locked and proposal.status in ['draft', 'returned']
        
        return {
            "is_editable": is_editable,
            "status": proposal.status,
            "is_locked": proposal.is_locked,
            "reason": None if is_editable else (
                "Proposal is locked due to workflow submission" if proposal.is_locked 
                else f"Proposal is in {proposal.status} status and cannot be edited"
            )
        }
    
    async def get_proposal_by_id(self, proposal_id: UUID) -> Optional[CapExProposal]:
        """
        Get a proposal by ID.
        
        DEPRECATED: Use get_proposal() instead.
        Kept for backward compatibility.
        
        Args:
            proposal_id: Proposal ID
            
        Returns:
            CapExProposal entity or None
        """
        return await self.get_proposal(proposal_id)
    
    @transactional()
    async def update_proposal_status(
        self,
        proposal_id: UUID,
        status: str,
        approved_by: Optional[UUID] = None,
        approved_at: Optional[Any] = None,
        approval_notes: Optional[str] = None,
        rejection_reason: Optional[str] = None,
        workflow_state: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Update proposal status and related fields.
        
        Args:
            proposal_id: Proposal ID
            status: New status
            approved_by: User who approved (for approved status)
            approved_at: Approval timestamp
            approval_notes: Approval notes
            rejection_reason: Rejection reason (for rejected status)
            workflow_state: Workflow state updates
            
        Returns:
            True if updated successfully
        """
        proposal = await self.get_proposal(proposal_id)
        
        if not proposal:
            return False
        
        # Update status
        proposal.status = status
        
        # Update approval fields if approved
        if status == "approved" and approved_by:
            proposal.approved_by = approved_by
            proposal.approved_at = approved_at
            proposal.approval_notes = approval_notes
        
        # Update rejection fields if rejected
        if status == "rejected" and rejection_reason:
            proposal.rejection_reason = rejection_reason
            if workflow_state:
                proposal.workflow_state = proposal.workflow_state or {}
                proposal.workflow_state.update(workflow_state)
        
        await self.session.flush()  # Use flush instead of commit - let transaction decorator handle commit
        return True
    
    # ========================================
    # Batch Operations for Performance
    # ========================================
    
    async def _enrich_proposals_batch(
        self,
        proposals: List[CapExProposal],
        workspace: Optional[Workspace] = None
    ) -> List[Dict[str, Any]]:
        """
        Batch enrich proposals to avoid N+1 queries.
        
        Args:
            proposals: List of proposal entities
            workspace: Optional workspace entity
            
        Returns:
            List of enriched proposal dictionaries
        """
        if not proposals:
            return []
        
        # Collect all IDs for batch operations
        proposal_ids = [p.id for p in proposals]
        user_ids = set()
        for p in proposals:
            # Audit fields from BaseEntity
            if p.created_by:
                user_ids.add(p.created_by)
            if p.updated_by:
                user_ids.add(p.updated_by)
            
            # Proposal-specific user fields
            if p.submitted_by:
                user_ids.add(p.submitted_by)
            if p.approved_by:
                user_ids.add(p.approved_by)
        
        # ========================================
        # Collect Basic Enrichment Data
        # ========================================
        
        # Collect department IDs for batch lookup
        department_ids = set()
        aop_project_ids = set()
        for p in proposals:
            if p.department_id:
                department_ids.add(p.department_id)
            if p.aop_project_id:
                aop_project_ids.add(p.aop_project_id)
        
        # Additional IDs from attachments
        attachment_counts = {}
        sow_flags = {}
        for p in proposals:
            if p.attachments:
                attachment_counts[p.id] = len(p.attachments)
                sow_flags[p.id] = self._detect_sow_in_attachments(p.attachments)
            else:
                attachment_counts[p.id] = 0
                sow_flags[p.id] = False
        
        # Financial calculations
        financial_data = {}
        for p in proposals:
            capex_amount = p.amount if p.amount else 0
            opex_amount = getattr(p, 'opex_amount', 0) or 0
            total_cost = capex_amount + opex_amount
            
            financial_data[p.id] = {
                'capex_amount': capex_amount,
                'opex_amount': opex_amount,
                'total_cost': total_cost,
                'currency': getattr(p, 'currency', 'INR') or 'INR',
                'exchange_rate': getattr(p, 'exchange_rate', 1.0) or 1.0,
                'amount_inr': getattr(p, 'amount_inr', capex_amount) or capex_amount
            }
        
        # Business logic flags
        business_flags = {}
        for p in proposals:
            business_flags[p.id] = {
                'is_budgeted': p.category == 'budgeted',
                'is_draft': p.status == 'draft',
                'is_submitted': p.status in ['submitted', 'pending_approval'],
                'is_approved': p.status == 'approved',
                'is_rejected': p.status == 'rejected',
                'has_estimate': (p.amount and p.amount > 0),
                'priority_level': p.priority if p.priority else 'medium',
                'is_locked': getattr(p, 'is_locked', False),
                'fiscal_year': getattr(p, 'fiscal_year', None)
            }
        
        # ========================================
        # Batch fetch all required data
        # ========================================
        workflow_runs_map = await self._get_workflow_runs_batch(proposal_ids)
        users_map = await self._get_users_batch(list(user_ids)) if user_ids else {}
        
        # Process workflow progress for all runs
        workflow_progress_map = {}
        current_approvers_map = {}
        tat_days_map = {}
        
        for prop_id, workflow_run in workflow_runs_map.items():
            workflow_progress_map[prop_id] = await self._calculate_workflow_progress(workflow_run)
            current_approvers_map[prop_id] = await self._get_current_approver_name(workflow_run)
            tat_days_map[prop_id] = await self._calculate_tat_days(workflow_run)
        
        # Build enriched results without additional queries
        enriched_proposals = []
        for proposal in proposals:
            # Get pre-fetched data
            workflow_run = workflow_runs_map.get(proposal.id)
            
            # Get all relevant users
            creator = users_map.get(proposal.created_by) if proposal.created_by else None
            updater = users_map.get(proposal.updated_by) if proposal.updated_by else None
            submitter = users_map.get(proposal.submitted_by) if proposal.submitted_by else None
            approver = users_map.get(proposal.approved_by) if proposal.approved_by else None
            
            # Get department name
            department_name = None
            if proposal.department:
                department_name = proposal.department.name
            elif proposal.aop_project and hasattr(proposal.aop_project, 'department_entity'):
                department_name = proposal.aop_project.department_entity.name if proposal.aop_project.department_entity else None
            
            # Get pre-calculated data
            financial = financial_data[proposal.id]
            flags = business_flags[proposal.id]
            
            # Build enriched data using pre-calculated values
            enriched = {
                # Core entity
                'proposal': proposal,
                
                # Organization context
                'workspace_name': workspace.name if workspace else None,
                'department_name': department_name,
                'aop_project_name': proposal.aop_project.name if proposal.aop_project else None,
                
                # User names (properly mapped to actual entity fields)
                'creator_name': self._get_user_display_name(creator),           # created_by
                'updater_name': self._get_user_display_name(updater),           # updated_by  
                'submitter_name': self._get_user_display_name(submitter),       # submitted_by
                'requester_name': self._get_user_display_name(creator),         # Use creator as requester
                'approver_name': self._get_user_display_name(approver),         # approved_by (final approver)
                'current_approver_name': current_approvers_map.get(proposal.id), # Current workflow approver
                
                # Workflow data
                'workflow_progress': workflow_progress_map.get(proposal.id),
                'tat_days': tat_days_map.get(proposal.id),
                'is_overdue': self._is_proposal_overdue(workflow_run) if workflow_run else False,
                
                # Financial data (pre-calculated)
                **financial,
                
                # Business flags (pre-calculated)
                **flags,
                
                # Attachment data (pre-calculated)
                'attachment_count': attachment_counts[proposal.id],
                'has_sow': sow_flags[proposal.id],
                
                # Computed fields
                'display_status': self._get_display_status(proposal),
                'status_color': self._get_status_color(proposal.status),
                'urgency_score': self._calculate_urgency_score(proposal, workflow_run),
            }
            
            enriched_proposals.append(enriched)
        
        return enriched_proposals
    
    async def _get_users_batch(self, user_ids: List[UUID]) -> Dict[UUID, User]:
        """
        Batch fetch users by IDs.
        
        Args:
            user_ids: List of user IDs to fetch
            
        Returns:
            Dictionary mapping user ID to User entity
        """
        if not user_ids:
            return {}
        
        try:
            stmt = select(User).where(User.id.in_(user_ids))
            result = await self.session.execute(stmt)
            users = result.scalars().all()
            
            return {user.id: user for user in users}
            
        except Exception as e:
            logger.warning(f"Error fetching users batch: {e}")
            return {}
    
    # Helper methods for list_proposals enrichment
    
    async def _get_workflow_runs_batch(self, proposal_ids: List[UUID]) -> Dict[UUID, WorkflowRun]:
        """Get workflow runs for multiple proposals in a single query for performance."""
        if not proposal_ids:
            return {}
        
        try:
            from core_platform.entities.workflow.workflow_run import WorkflowRun
            from sqlalchemy.orm import selectinload
            
            stmt = select(WorkflowRun).where(
                WorkflowRun.entity_id.in_(proposal_ids),
                WorkflowRun.entity_type == 'capex_proposal'
            ).options(
                selectinload(WorkflowRun.steps)
            ).order_by(WorkflowRun.created_at.desc())
            
            result = await self.session.execute(stmt)
            workflow_runs = result.scalars().all()
            
            # Create map of proposal_id -> most recent workflow_run
            runs_map = {}
            for run in workflow_runs:
                if run.entity_id not in runs_map:
                    runs_map[run.entity_id] = run
            
            return runs_map
            
        except Exception as e:
            logger.warning(f"Error getting workflow runs batch: {e}")
            return {}
    
    async def _calculate_workflow_progress(self, workflow_run: Optional[WorkflowRun]) -> Optional[Dict[str, Any]]:
        """Calculate workflow progress percentage and current step."""
        if not workflow_run or not workflow_run.steps:
            return None
        
        try:
            total_steps = len(workflow_run.steps)
            completed_steps = len([s for s in workflow_run.steps if s.status == 'completed'])
            pending_steps = len([s for s in workflow_run.steps if s.status == 'pending'])
            in_progress_steps = len([s for s in workflow_run.steps if s.status == 'in_progress'])
            
            progress_percentage = (completed_steps / total_steps * 100) if total_steps > 0 else 0
            
            # Find current step
            current_step = None
            for step in workflow_run.steps:
                if step.status in ['in_progress', 'pending']:
                    current_step = {
                        'name': step.step_name,
                        'status': step.status,
                        'assignee': step.assigned_to_name if hasattr(step, 'assigned_to_name') else None
                    }
                    break
            
            return {
                'percentage': round(progress_percentage, 1),
                'completed_steps': completed_steps,
                'total_steps': total_steps,
                'current_step': current_step,
                'status': workflow_run.status,
                'in_progress_count': in_progress_steps,
                'pending_count': pending_steps
            }
            
        except Exception as e:
            logger.warning(f"Error calculating workflow progress: {e}")
            return None
    
    async def _get_current_approver_name(self, workflow_run: Optional[WorkflowRun]) -> Optional[str]:
        """Get the name of the current approver (person who needs to take action)."""
        if not workflow_run or not workflow_run.steps:
            return None
        
        try:
            # Find the first step that's in_progress or pending
            for step in workflow_run.steps:
                if step.status in ['in_progress', 'pending']:
                    if hasattr(step, 'assigned_to') and step.assigned_to:
                        # If we have user info, get the display name
                        if hasattr(step, 'assigned_user') and step.assigned_user:
                            return self._get_user_display_name(step.assigned_user)
                        else:
                            # Fallback to role or step name
                            return step.assigned_to_name if hasattr(step, 'assigned_to_name') else step.step_name
                    break
            
            return None
            
        except Exception as e:
            logger.warning(f"Error getting current approver: {e}")
            return None
    
    async def _calculate_tat_days(self, workflow_run: Optional[WorkflowRun]) -> Optional[int]:
        """Calculate Turn Around Time in days since submission."""
        if not workflow_run:
            return None
        
        try:
            from datetime import datetime, timezone
            
            start_date = workflow_run.created_at
            if workflow_run.status in ['completed', 'approved', 'rejected']:
                # Use completion date
                end_date = workflow_run.completed_at or workflow_run.updated_at
            else:
                # Use current date for in-progress workflows
                end_date = datetime.now(timezone.utc)
            
            if start_date and end_date:
                delta = end_date - start_date
                return delta.days
            
            return None
            
        except Exception as e:
            logger.warning(f"Error calculating TAT: {e}")
            return None
    
    def _detect_sow_in_attachments(self, attachments: Optional[List[Any]]) -> bool:
        """Detect if any attachment is likely a Statement of Work (SOW)."""
        if not attachments:
            return False
        
        try:
            sow_keywords = ['sow', 'statement of work', 'work statement', 'scope of work']
            
            for attachment in attachments:
                filename = attachment.filename.lower() if attachment.filename else ''
                description = attachment.description.lower() if hasattr(attachment, 'description') and attachment.description else ''
                
                # Check filename and description for SOW keywords
                for keyword in sow_keywords:
                    if keyword in filename or keyword in description:
                        return True
            
            return False
            
        except Exception as e:
            logger.warning(f"Error detecting SOW: {e}")
            return False
    
    def _get_user_display_name(self, user: Optional[User]) -> Optional[str]:
        """Get user display name (full name or email fallback)."""
        if not user:
            return None
        
        try:
            # Try full name first
            if hasattr(user, 'full_name') and user.full_name:
                return user.full_name
            
            # Try first + last name
            if hasattr(user, 'first_name') and hasattr(user, 'last_name'):
                if user.first_name and user.last_name:
                    return f"{user.first_name} {user.last_name}"
                elif user.first_name:
                    return user.first_name
            
            # Fallback to email
            if hasattr(user, 'email') and user.email:
                return user.email
            
            return None
            
        except Exception as e:
            logger.warning(f"Error getting user display name: {e}")
            return None
    
    def _is_proposal_overdue(self, workflow_run: Optional[WorkflowRun]) -> bool:
        """Check if proposal is overdue based on workflow SLA."""
        if not workflow_run:
            return False
        
        try:
            from datetime import datetime, timezone, timedelta
            
            # Define SLA based on proposal amount or status
            # TODO: Move to configuration or database settings
            sla_hours = DEFAULT_SLA_HOURS  # Use configuration constant
            
            if workflow_run.status in ['completed', 'approved', 'rejected']:
                return False  # Not overdue if completed
            
            if workflow_run.created_at:
                sla_deadline = workflow_run.created_at + timedelta(hours=sla_hours)
                return datetime.now(timezone.utc) > sla_deadline
            
            return False
            
        except Exception as e:
            logger.warning(f"Error checking if proposal is overdue: {e}")
            return False

    # ========================================
    # Lightweight Internal Methods for Service-to-Service Calls
    # ========================================
    
    async def _get_proposals_by_status_internal(
        self,
        workspace_id: UUID,
        statuses: List[str],
        limit: Optional[int] = None
    ) -> List[CapExProposal]:
        """
        Internal method: Get proposals by status(es) - lightweight for service calls.
        Returns basic proposal entities without heavy enrichment.

        Args:
            workspace_id: Workspace ID to filter by
            statuses: List of statuses to filter by
            limit: Optional limit on results

        Returns:
            List of CapExProposal entities (lightweight, no enrichment)
        """
        try:
            # Build conditions based on parameters
            conditions = [
                CapExProposal.workspace_id == workspace_id,
                CapExProposal.deleted_at.is_(None)
            ]
            
            # Add status filter only if statuses is provided
            if statuses:
                conditions.append(CapExProposal.status.in_(statuses))
                
            stmt = select(CapExProposal).where(and_(*conditions)).order_by(
                CapExProposal.created_at.desc()
            )
            
            if limit:
                stmt = stmt.limit(limit)
                
            result = await self.session.execute(stmt)
            return result.scalars().all()
            
        except Exception as e:
            logger.error(f"Failed to get proposals by status: {e}", exc_info=True)
            return []

    async def _get_proposals_for_approval_internal(
        self,
        workspace_id: UUID,
        category: Optional[str] = None,
        limit: Optional[int] = None
    ) -> List[CapExProposal]:
        """
        Internal method: Get proposals that need approval - lightweight for approval service.
        Returns basic proposal entities for approval workflow.

        Args:
            workspace_id: Workspace ID to filter by  
            category: Optional category filter
            limit: Optional limit on results

        Returns:
            List of CapExProposal entities that need approval
        """
        try:
            # Statuses that indicate approval is needed
            approval_statuses = ['submitted', 'pending_approval', 'under_review']
            
            conditions = [
                CapExProposal.workspace_id == workspace_id,
                CapExProposal.status.in_(approval_statuses),
                CapExProposal.deleted_at.is_(None)
            ]
            
            if category:
                conditions.append(CapExProposal.category == category)
                
            stmt = select(CapExProposal).where(and_(*conditions)).order_by(
                CapExProposal.created_at.desc()
            )
            
            if limit:
                stmt = stmt.limit(limit)
                
            result = await self.session.execute(stmt)
            return result.scalars().all()
            
        except Exception as e:
            logger.error(f"Failed to get proposals for approval: {e}", exc_info=True)
            return []
    
    # ========================================
    # UI Display Helper Methods
    # ========================================
    
    def _get_display_status(self, proposal: CapExProposal) -> str:
        """Get user-friendly display status."""
        status_map = {
            'draft': 'Draft',
            'submitted': 'Under Review',
            'pending_approval': 'Pending Approval',
            'approved': 'Approved',
            'rejected': 'Rejected',
            'on_hold': 'On Hold',
            'cancelled': 'Cancelled'
        }
        return status_map.get(proposal.status, proposal.status.title() if proposal.status else 'Unknown')
    
    def _get_status_color(self, status: Optional[str]) -> str:
        """Get color code for status display."""
        color_map = {
            'draft': 'gray',
            'submitted': 'blue',
            'pending_approval': 'orange', 
            'approved': 'green',
            'rejected': 'red',
            'on_hold': 'yellow',
            'cancelled': 'gray'
        }
        return color_map.get(status, 'gray')
    
    def _calculate_urgency_score(self, proposal: CapExProposal, workflow_run: Optional[WorkflowRun]) -> int:
        """Calculate urgency score (0-100) based on multiple factors."""
        try:
            score = 0
            
            # Priority weight (30 points max)
            priority_scores = {'low': 10, 'medium': 20, 'high': 25, 'critical': 30}
            score += priority_scores.get(proposal.priority, 15)
            
            # Amount weight (25 points max)
            if proposal.amount:
                if proposal.amount >= 10000000:  # 10M+
                    score += 25
                elif proposal.amount >= 5000000:  # 5M+
                    score += 20
                elif proposal.amount >= 1000000:  # 1M+
                    score += 15
                else:
                    score += 10
            
            # Time factor (25 points max)
            if workflow_run and workflow_run.created_at:
                from datetime import datetime, timezone
                age_days = (datetime.now(timezone.utc) - workflow_run.created_at).days
                if age_days >= 7:
                    score += 25  # Overdue
                elif age_days >= 5:
                    score += 20  # Near deadline
                elif age_days >= 3:
                    score += 15  # Some urgency
                else:
                    score += 10  # New
            
            # Status factor (20 points max)
            status_scores = {
                'pending_approval': 20,
                'submitted': 15,
                'draft': 5,
                'approved': 0,
                'rejected': 0,
                'cancelled': 0
            }
            score += status_scores.get(proposal.status, 10)
            
            return min(score, 100)  # Cap at 100
            
        except Exception as e:
            logger.warning(f"Error calculating urgency score: {e}")
            return 50  # Default medium urgency