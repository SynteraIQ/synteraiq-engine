"""
CapEx Proposal Service

Service for managing Capital Expenditure proposals.
"""

from typing import Dict, Any, Optional, List
from uuid import UUID
from decimal import Decimal
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_

from core_platform.entities.finance.capex.capex_proposal import CapExProposal
from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.utils.transaction import transactional
from core_platform.utils.logging import get_logger, log_timing
from core_platform.exceptions.business import (
    ValidationException,
    ResourceNotFoundException,
    DuplicateResourceException
)

logger = get_logger(__name__)


class CapExProposalService(BaseService):
    """
    Service for managing CapEx proposals.
    
    Handles creation, updates, approvals, and workflow integration
    for Capital Expenditure proposals.
    """
    
    def __init__(self, session: AsyncSession):
        super().__init__(session)
    
    def get_service_name(self) -> str:
        """Get service name for logging and identification."""
        return "CapExProposalService"
    
    # ========================================================================
    # Clean Architecture Methods with ServiceResult
    # ========================================================================
    
    @log_timing("create_proposal_clean")
    @transactional()
    async def create_proposal_v2(self, data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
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
            if not data.get('name'):
                raise ValidationException("Proposal name is required")
            if not data.get('workspace_id'):
                raise ValidationException("Workspace ID is required")
            if not data.get('amount') or data['amount'] <= 0:
                raise ValidationException("Valid amount is required")
            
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
    
    @log_timing("get_proposal_clean")
    async def get_proposal_v2(self, proposal_id: UUID, workspace_id: Optional[UUID] = None) -> ServiceResult[Dict[str, Any]]:
        """
        Get a proposal by ID using clean architecture patterns.
        
        Args:
            proposal_id: Proposal UUID
            workspace_id: Optional workspace ID for validation
            
        Returns:
            ServiceResult with proposal data
        """
        logger.info(f"Retrieving proposal: {proposal_id}")
        
        try:
            proposal = await self.get_proposal(proposal_id, workspace_id)
            
            if not proposal:
                raise ResourceNotFoundException(f"Proposal {proposal_id} not found")
            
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
                    "justification": proposal.justification,
                    "department_id": str(proposal.department_id) if proposal.department_id else None,
                    "aop_project_id": str(proposal.aop_project_id) if proposal.aop_project_id else None,
                    "workspace_id": str(proposal.workspace_id),
                    "workflow_run_id": str(proposal.workflow_run_id) if proposal.workflow_run_id else None,
                    "created_at": proposal.created_at.isoformat() if proposal.created_at else None,
                    "created_by": str(proposal.created_by),
                    "updated_at": proposal.updated_at.isoformat() if proposal.updated_at else None
                }
            }
            
            return ServiceResult.success_result(
                message="Proposal retrieved successfully",
                data=result_data,
                metadata={"proposal_id": str(proposal_id)}
            )
            
        except ResourceNotFoundException as e:
            logger.info(f"Proposal not found: {proposal_id}")
            return ServiceResult.error_result(
                message=str(e),
                errors=["PROPOSAL_NOT_FOUND"],
                metadata={"proposal_id": str(proposal_id)}
            )
            
        except Exception as e:
            logger.error(f"Error retrieving proposal {proposal_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve proposal",
                errors=["SYSTEM_ERROR"],
                metadata={"proposal_id": str(proposal_id), "error_type": type(e).__name__}
            )
    
    @log_timing("list_proposals_clean")
    async def list_proposals_v2(self, filters: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
        """
        List proposals with filters using clean architecture patterns.
        
        Args:
            filters: Filter criteria (workspace_id, status, category, etc.)
            
        Returns:
            ServiceResult with proposals list
        """
        logger.info(
            "Listing proposals",
            extra={'filters': filters}
        )
        
        try:
            # Validate required filters
            if not filters.get('workspace_id'):
                raise ValidationException("Workspace ID is required")
            
            # Call existing list_proposals method
            result = await self.list_proposals(
                workspace_id=filters['workspace_id'],
                status=filters.get('status'),
                category=filters.get('category'),
                created_by=filters.get('created_by'),
                limit=filters.get('limit', 50),
                offset=filters.get('offset', 0)
            )
            
            return ServiceResult.success_result(
                message="Proposals retrieved successfully",
                data=result,
                metadata={
                    "total_count": result.get('total_count', 0),
                    "filters_applied": list(filters.keys())
                }
            )
            
        except ValidationException as e:
            logger.warning(f"Validation error listing proposals: {e}")
            return ServiceResult.error_result(
                message=str(e),
                errors=[str(e)],
                metadata={"validation_error": True}
            )
            
        except Exception as e:
            logger.error(f"Error listing proposals: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to list proposals",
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
        """Create a new CapEx proposal"""
        
        # Generate proposal number if not provided
        import datetime
        proposal_no = additional_data.get('proposal_no')
        if not proposal_no:
            # Simple generation: CPX-YYYY-MM-XXXX
            now = datetime.datetime.now()
            proposal_no = f"CPX-{now.year}-{now.month:02d}-{now.microsecond % 10000:04d}"
        
        # Filter out fields that don't exist in the entity
        filtered_additional = {k: v for k, v in additional_data.items() 
                             if k not in ['proposal_no', 'expected_completion_date', 'department_id']}
        
        # Get account_id from workspace
        from sqlalchemy import select
        from core_platform.entities.core.workspace import Workspace
        
        stmt = select(Workspace.account_id).where(Workspace.id == workspace_id)
        result = await session.execute(stmt)
        account_id = result.scalar_one()
        
        # Smart department resolution
        resolved_department_id = await self.resolve_department_id(
            session=session,
            account_id=account_id,
            user_id=created_by,
            department_id=department_id,
            department_name=department_name,
            category=category,
            aop_project_id=aop_project_id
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
            fiscal_year=datetime.datetime.now().year,  # Current year for MVP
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
        """Get a CapEx proposal by ID"""
        
        # Use provided session or fall back to instance session
        db_session = session if session else self.session
        
        stmt = select(CapExProposal).where(CapExProposal.id == proposal_id)
        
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
        workspace_id: UUID,
        status: Optional[str] = None,
        category: Optional[str] = None,
        created_by: Optional[UUID] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[CapExProposal]:
        """Internal method to get proposals with eager loading"""
        from sqlalchemy.orm import selectinload, joinedload
        
        stmt = select(CapExProposal).where(
            CapExProposal.workspace_id == workspace_id
        )
        
        if status:
            stmt = stmt.where(CapExProposal.status == status)
        if category:
            stmt = stmt.where(CapExProposal.category == category)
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
    
    async def list_proposals(
        self,
        workspace_id: UUID,
        status: Optional[str] = None,
        category: Optional[str] = None,
        created_by: Optional[UUID] = None,
        limit: int = 50,
        offset: int = 0
    ) -> Dict[str, Any]:
        """List CapEx proposals with complete data including workflow progress"""
        from sqlalchemy import select, func
        from sqlalchemy.orm import selectinload, joinedload
        from core_platform.entities.workflow.step_run import StepRun
        from core_platform.entities.workflow.workflow_run import WorkflowRun
        from core_platform.entities.core.user import User
        from core_platform.entities.core.workspace import Workspace
        from datetime import datetime, timezone
        
        # Get proposals with eager loading
        proposals = await self._get_proposals_base(
            workspace_id=workspace_id,
            status=status,
            category=category,
            created_by=created_by,
            limit=limit,
            offset=offset
        )
        
        # Get workspace info
        ws_stmt = select(Workspace).where(Workspace.id == workspace_id)
        ws_result = await self.session.execute(ws_stmt)
        workspace = ws_result.scalar_one_or_none()
        
        # Enrich each proposal with additional data
        enriched_proposals = []
        for proposal in proposals:
            # Get department name - from proposal directly or from AOP project
            department_name = None
            if proposal.department:
                department_name = proposal.department.name
            elif proposal.aop_project and hasattr(proposal.aop_project, 'department_entity'):
                department_name = proposal.aop_project.department_entity.name if proposal.aop_project.department_entity else None
            
            enriched = {
                'proposal': proposal,
                'workspace_name': workspace.name if workspace else None,
                'department_name': department_name,
                'aop_project_name': proposal.aop_project.name if proposal.aop_project else None,
                'submitter_name': None,
                'requester_name': None,
                'approver_name': None,
                'workflow_progress': None,
                'tat_days': None,
                'capex_amount': proposal.amount,  # Default to full amount
                'opex_amount': 0,
                'attachment_count': 0,
                'has_sow': False
            }
            
            # Get submitter name
            if proposal.submitter:
                enriched['submitter_name'] = (
                    proposal.submitter.full_name 
                    if hasattr(proposal.submitter, 'full_name') and proposal.submitter.full_name
                    else proposal.submitter.email
                )
            
            # Get requester (created_by) name
            if proposal.created_by:
                user_stmt = select(User).where(User.id == proposal.created_by)
                user_result = await self.session.execute(user_stmt)
                user = user_result.scalar_one_or_none()
                if user:
                    enriched['requester_name'] = (
                        user.full_name if hasattr(user, 'full_name') and user.full_name
                        else user.email
                    )
            
            # Get approver name if approved
            if hasattr(proposal, 'approved_by') and proposal.approved_by:
                approver_stmt = select(User).where(User.id == proposal.approved_by)
                approver_result = await self.session.execute(approver_stmt)
                approver = approver_result.scalar_one_or_none()
                if approver:
                    enriched['approver_name'] = (
                        approver.full_name if hasattr(approver, 'full_name') and approver.full_name
                        else approver.email
                    )
            
            # Calculate workflow progress
            if proposal.workflow_run_id:
                from sqlalchemy import case
                workflow_stmt = select(
                    WorkflowRun,
                    func.count(StepRun.id).label('total_steps'),
                    func.sum(
                        case(
                            (StepRun.status.in_(['completed', 'skipped']), 1),
                            else_=0
                        )
                    ).label('completed_steps')
                ).outerjoin(
                    StepRun, StepRun.workflow_run_id == WorkflowRun.id
                ).where(
                    WorkflowRun.id == proposal.workflow_run_id
                ).group_by(WorkflowRun.id)
                
                workflow_result = await self.session.execute(workflow_stmt)
                workflow_data = workflow_result.first()
                if workflow_data:
                    total_steps = workflow_data.total_steps or 0
                    completed_steps = workflow_data.completed_steps or 0
                    current_step = completed_steps + 1 if completed_steps < total_steps else total_steps
                    enriched['workflow_progress'] = {
                        'current_step': current_step,
                        'total_steps': total_steps
                    }
            
            # Calculate TAT (Turn Around Time)
            if proposal.submitted_at:
                time_diff = datetime.now(timezone.utc) - proposal.submitted_at.replace(tzinfo=timezone.utc)
                enriched['tat_days'] = time_diff.days
            
            # Parse cost breakdown
            if hasattr(proposal, 'cost_breakdown') and proposal.cost_breakdown:
                if isinstance(proposal.cost_breakdown, dict):
                    capex_data = proposal.cost_breakdown.get('capex', {})
                    opex_data = proposal.cost_breakdown.get('opex', {})
                    if isinstance(capex_data, dict):
                        enriched['capex_amount'] = sum(
                            float(v) for v in capex_data.values() 
                            if isinstance(v, (int, float))
                        ) or proposal.amount
                    if isinstance(opex_data, dict):
                        enriched['opex_amount'] = sum(
                            float(v) for v in opex_data.values() 
                            if isinstance(v, (int, float))
                        )
            
            # Check attachments
            if hasattr(proposal, 'attachments') and proposal.attachments:
                enriched['attachment_count'] = len(proposal.attachments)
                # Check for SOW
                for attachment in proposal.attachments:
                    if hasattr(attachment, 'attachment_type'):
                        attachment_type = attachment.attachment_type.lower()
                        if 'sow' in attachment_type or 'statement' in attachment_type:
                            enriched['has_sow'] = True
                            break
            
            enriched_proposals.append(enriched)
        
        # Get total count for pagination
        count_stmt = select(func.count()).select_from(CapExProposal).where(
            CapExProposal.workspace_id == workspace_id
        )
        if status:
            count_stmt = count_stmt.where(CapExProposal.status == status)
        if category:
            count_stmt = count_stmt.where(CapExProposal.category == category)
        if created_by:
            count_stmt = count_stmt.where(CapExProposal.created_by == created_by)
        
        count_result = await self.session.execute(count_stmt)
        total_count = count_result.scalar() or 0
        
        return {
            'proposals': enriched_proposals,
            'total_count': total_count,
            'workspace': workspace
        }
    
    @transactional()
    async def update_proposal(
        self,
        session: AsyncSession,
        proposal_id: UUID,
        updated_by: UUID,
        **updates
    ) -> Optional[CapExProposal]:
        """Update a CapEx proposal"""
        
        import logging
        logger = logging.getLogger(__name__)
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
    
    @transactional()
    async def submit_for_approval(
        self,
        session: AsyncSession,
        proposal_id: UUID,
        submitted_by: UUID
    ) -> Optional[CapExProposal]:
        """Submit a proposal for approval workflow"""
        
        stmt = select(CapExProposal).where(CapExProposal.id == proposal_id)
        result = await session.execute(stmt)
        proposal = result.scalar_one_or_none()
        
        if not proposal:
            return None
        
        if proposal.status != "draft":
            raise ValueError(f"Can only submit draft proposals. Current status: {proposal.status}")
        
        # Validate required fields
        if not all([proposal.title, proposal.description, proposal.requested_amount]):
            raise ValueError("Missing required fields for submission")
        
        proposal.status = "submitted"
        proposal.submitted_at = None  # Will be set by database trigger
        proposal.updated_by = submitted_by
        
        return proposal
    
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
        """Reject a CapEx proposal"""
        
        stmt = select(CapExProposal).where(CapExProposal.id == proposal_id)
        result = await session.execute(stmt)
        proposal = result.scalar_one_or_none()
        
        if not proposal:
            return None
        
        if proposal.status not in ["submitted", "under_review"]:
            raise ValueError(f"Cannot reject proposal in {proposal.status} status")
        
        proposal.status = "rejected"
        proposal.rejection_reason = rejection_reason
        proposal.rejected_at = None  # Will be set by database trigger
        proposal.updated_by = rejected_by
        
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
        from core_platform.repositories.finance.capex.aop_project import AOPProjectRepository
        
        aop_repo = AOPProjectRepository(self.session)
        aop_project = await aop_repo.get_by_id(aop_project_id)
        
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
                "budget_allocated": float(aop_project.budget_allocated) if aop_project.budget_allocated else 0,
                "budget_utilized": float(aop_project.budget_utilized) if aop_project.budget_utilized else 0,
                "budget_available": float(aop_project.budget_allocated - aop_project.budget_utilized) 
                    if aop_project.budget_allocated and aop_project.budget_utilized 
                    else float(aop_project.budget_allocated) if aop_project.budget_allocated else 0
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
        
        Args:
            proposal_id: Proposal ID
            
        Returns:
            CapExProposal entity or None
        """
        stmt = select(CapExProposal).where(
            CapExProposal.id == proposal_id,
            CapExProposal.deleted_at.is_(None)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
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
        proposal = await self.get_proposal_by_id(proposal_id)
        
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
        
        await self.session.commit()
        return True