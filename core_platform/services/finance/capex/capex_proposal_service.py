"""
CapEx Proposal Service

Business logic for CapEx proposal management with multi-currency support.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID, uuid4
from decimal import Decimal
from datetime import datetime
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.finance import (
    CapExProposal, ProposalCategory, ProposalStatus
)
from core_platform.repositories import (
    CapExProposalRepository, AOPProjectRepository, WorkspaceRepository
)
from core_platform.schemas.finance.capex import (
    CapExProposalCreate, CapExProposalUpdate,
    CapExProposalSubmit, CapExProposalApprove, CapExProposalReject
)
from ..finance_config_service import FinanceConfigService

logger = logging.getLogger(__name__)

# Import workflow service for triggering approvals
try:
    from flow.workflow_execution_engine import WorkflowService
    WORKFLOW_ENABLED = True  # Re-enabled workflow
except ImportError:
    logger.warning("Workflow service not available - workflows will not be triggered")
    WORKFLOW_ENABLED = False

class CapExProposalService:
    """
    Service for managing CapEx proposals with multi-currency support.
    
    Currency Behavior:
    - Automatically defaults to account's base currency if not specified
    - Requires exchange_rate for foreign currencies
    - Validates currency conversion accuracy
    - Computes amount_in_base automatically when not provided
    
    Workflow Integration:
    - Supports status transitions with validation
    - Ready for external workflow engine integration
    - Tracks approval chain and audit trail
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.proposal_repo = CapExProposalRepository(session)
        self.aop_repo = AOPProjectRepository(session)
        self.workspace_repo = WorkspaceRepository(session)
        self.finance_config = FinanceConfigService(session)
    
    async def create_proposal(
        self,
        account_id: UUID,
        user_id: UUID,
        data: CapExProposalCreate,
        auto_submit: bool = False
    ) -> CapExProposal:
        """
        Create a new CapEx proposal.
        
        Currency handling:
        - Defaults to account's base currency if not specified
        - Validates exchange_rate for foreign currencies
        - Auto-computes budget_base if not provided
        
        Args:
            account_id: Account UUID
            user_id: User creating the proposal
            data: Proposal creation data
            
        Returns:
            Created CapExProposal entity
            
        Raises:
            ValueError: If validation fails
        """
        logger.info(f"[PROPOSAL] Creating proposal: account={account_id}, user={user_id}, auto_submit={auto_submit}")
        
        # Get account base currency
        base_currency = await self.finance_config.get_base_currency(account_id)
        logger.info(f"[PROPOSAL] Base currency determined: {base_currency}")
        
        # Default currency to base if not specified
        if not data.currency:
            data.currency = base_currency
            data.exchange_rate = Decimal("1.0")
            logger.info(f"[PROPOSAL] ✓ Defaulted currency to base: {base_currency}")
        
        # Check if using foreign currency
        is_foreign = data.currency != base_currency
        
        # Validate exchange rate for foreign currency
        if is_foreign:
            logger.info(f"[PROPOSAL] Foreign currency detected: {data.currency} != {base_currency}")
            if not data.exchange_rate or data.exchange_rate <= 0:
                logger.error(f"[PROPOSAL] Missing exchange rate for foreign currency: {data.currency}")
                raise ValueError(
                    f"Exchange rate is required when using foreign currency {data.currency}. "
                    f"Account base currency is {base_currency}."
                )
            logger.info(f"[PROPOSAL] ✓ Exchange rate validated: {data.exchange_rate}")
        elif not data.exchange_rate:
            data.exchange_rate = Decimal("1.0")
        
        # Compute budget_base if not provided
        if not data.budget_base:
            data.budget_base = data.budget_requested * data.exchange_rate
            logger.info(f"[PROPOSAL] ✓ Computed budget_base: {data.budget_requested} * {data.exchange_rate} = {data.budget_base}")
        
        # Handle workspace_id - auto-determine if not provided
        # For now, just use workspace_id if provided, otherwise None (will be required later)
        workspace_id = data.workspace_id
        if not workspace_id:
            # Get first workspace for the account
            workspaces = await self.workspace_repo.get_by_account(account_id)
            if workspaces:
                workspace_id = workspaces[0].id
                logger.info(f"[PROPOSAL] ✓ Using first workspace: {workspace_id}")
            else:
                raise ValueError("No workspace found for this account")
        
        # if data.workspace_id:
        #     # Validate provided workspace_id belongs to the account
        #     workspace = await self.workspace_repo.get_by_id(data.workspace_id)
        #     
        #     if not workspace or workspace.account_id != account_id:
        #         raise ValueError(f"Workspace {data.workspace_id} not found or doesn't belong to this account")
        #     
        #     workspace_id = data.workspace_id
        #     logger.info(f"[PROPOSAL] ✓ Workspace validated: {workspace_id}")
        # else:
        #     # Auto-determine workspace_id
        #     # Option 1: If budgeted, get workspace from AOP project
        #     if data.category == ProposalCategory.BUDGETED and data.aop_project_id:
        #         aop_project = await self.aop_repo.find_by_id(data.aop_project_id, account_id)
        #         if aop_project and aop_project.workspace_id:
        #             workspace_id = aop_project.workspace_id
        #             logger.info(f"[PROPOSAL] ✓ Using workspace from AOP project: {workspace_id}")
        #         else:
        #             # Fall back to default workspace
        #             workspaces = await self.workspace_repo.get_by_account(account_id)
        #             
        #             if not workspaces:
        #                 raise ValueError("No workspace found for this account")
        #             
        #             # Use the first workspace as default
        #             workspace = workspaces[0]
        #             workspace_id = workspace.id
        #             logger.info(f"[PROPOSAL] ✓ Using default workspace (fallback): {workspace_id}")
        #     else:
        #         # Option 2: Use the account's default workspace
        #         workspaces = await self.workspace_repo.get_by_account(account_id)
        #         
        #         if not workspaces:
        #             raise ValueError("No workspace found for this account")
        #         
        #         # Use the first workspace as default
        #         workspace = workspaces[0]
        #         workspace_id = workspace.id
        #         logger.info(f"[PROPOSAL] ✓ Using default workspace: {workspace_id}")
        
        logger.info(f"[PROPOSAL] Final workspace determined: {workspace_id}")
        
        # Validate AOP project link if budgeted
        if data.category == ProposalCategory.BUDGETED:
            logger.info(f"[PROPOSAL] Validating budgeted proposal requirements")
            if not data.aop_project_id:
                logger.error(f"[PROPOSAL] Missing AOP project ID for budgeted proposal")
                raise ValueError("AOP project ID is required for budgeted proposals")
            
            # Verify AOP project exists and belongs to account
            aop_project = await self.aop_repo.find_by_id(data.aop_project_id, account_id)
            if not aop_project:
                logger.error(f"[PROPOSAL] AOP project not found: {data.aop_project_id}")
                raise ValueError(f"AOP project {data.aop_project_id} not found")
            
            logger.info(f"[PROPOSAL] ✓ AOP project validated: {aop_project.name} ({aop_project.project_no})")
            
            # Optional: Validate that AOP project is in the same workspace
            if aop_project.workspace_id != workspace_id:
                logger.warning(
                    f"[PROPOSAL] Workspace mismatch: proposal={workspace_id}, AOP project={aop_project.workspace_id}"
                )
        
        # Handle proposal number - use provided or generate
        if data.proposal_no:
            # Check if proposal number already exists
            existing = await self.proposal_repo.find_by_proposal_no(data.proposal_no, account_id)
            if existing:
                raise ValueError(f"Proposal number {data.proposal_no} already exists for this account")
            proposal_no = data.proposal_no
            logger.info(f"[PROPOSAL] ✓ Using provided proposal number: {proposal_no}")
        else:
            # Generate unique proposal number
            proposal_no = await self.proposal_repo.generate_proposal_no(account_id)
            logger.info(f"[PROPOSAL] ✓ Generated proposal number: {proposal_no}")
        
        # Create entity with determined workspace_id
        proposal = CapExProposal(
            id=uuid4(),
            account_id=account_id,
            workspace_id=workspace_id,  # Use determined workspace_id
            proposal_no=proposal_no,
            **data.model_dump(exclude={'id', 'account_id', 'workspace_id', 'proposal_no'})
        )
        
        # Save to database
        proposal = await self.proposal_repo.create(proposal)
        
        logger.info(f"[PROPOSAL] ✓ Proposal created in database: {proposal_no}, id={proposal.id}, budget={data.budget_requested} {data.currency}")
        
        # Reload with relationships
        proposal = await self.proposal_repo.find_by_id(proposal.id, account_id)
        
        # Auto-submit if requested (useful for testing and automated flows)
        if auto_submit:
            logger.info(f"[PROPOSAL] Auto-submitting proposal: {proposal.proposal_no}")
            from core_platform.schemas.finance.capex import CapExProposalSubmit
            submit_data = CapExProposalSubmit(notes="Auto-submitted on creation")
            proposal = await self.submit_proposal(
                proposal_id=proposal.id,
                account_id=account_id,
                user_id=user_id,
                data=submit_data
            )
            logger.info(f"[PROPOSAL] ✓ Auto-submission completed: {proposal.proposal_no}")
        
        return proposal
    
    async def get_proposal(
        self,
        proposal_id: UUID,
        account_id: UUID
    ) -> Optional[CapExProposal]:
        """
        Get a proposal by ID.
        
        Args:
            proposal_id: Proposal UUID
            account_id: Account UUID for security
            
        Returns:
            CapExProposal if found, None otherwise
        """
        logger.info(f"[PROPOSAL] Fetching proposal: id={proposal_id}, account={account_id}")
        proposal = await self.proposal_repo.find_by_id(proposal_id, account_id)
        if proposal:
            logger.info(f"[PROPOSAL] ✓ Proposal found: {proposal.proposal_no}, status={proposal.status}")
        else:
            logger.warning(f"[PROPOSAL] Proposal not found: {proposal_id}")
        return proposal
    
    async def get_proposal_by_number(
        self,
        proposal_no: str,
        account_id: UUID
    ) -> Optional[CapExProposal]:
        """
        Get a proposal by proposal number.
        
        Args:
            proposal_no: Proposal number
            account_id: Account UUID
            
        Returns:
            CapExProposal if found, None otherwise
        """
        logger.info(f"[PROPOSAL] Fetching proposal by number: {proposal_no}, account={account_id}")
        proposal = await self.proposal_repo.find_by_proposal_no(proposal_no, account_id)
        if proposal:
            logger.info(f"[PROPOSAL] ✓ Proposal found: {proposal_no}, id={proposal.id}, status={proposal.status}")
        else:
            logger.warning(f"[PROPOSAL] Proposal not found: {proposal_no}")
        return proposal
    
    async def list_proposals(
        self,
        account_id: UUID,
        status: Optional[ProposalStatus] = None,
        category: Optional[ProposalCategory] = None,
        aop_project_id: Optional[UUID] = None,
        submitted_by: Optional[UUID] = None,
        min_budget: Optional[Decimal] = None,
        max_budget: Optional[Decimal] = None,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[CapExProposal]:
        """
        List proposals with optional filters.
        
        All budget filters use base currency for consistency.
        
        Args:
            account_id: Account UUID
            status: Optional status filter
            category: Optional category filter
            aop_project_id: Optional AOP project filter
            submitted_by: Optional submitter filter
            min_budget: Minimum budget in base currency
            max_budget: Maximum budget in base currency
            from_date: From submission date
            to_date: To submission date
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of CapExProposal entities
        """
        return await self.proposal_repo.list_by_account(
            account_id=account_id,
            status=status,
            category=category,
            aop_project_id=aop_project_id,
            submitted_by=submitted_by,
            min_budget=min_budget,
            max_budget=max_budget,
            from_date=from_date,
            to_date=to_date,
            limit=limit,
            offset=offset
        )
    
    async def update_proposal(
        self,
        proposal_id: UUID,
        account_id: UUID,
        user_id: UUID,
        data: CapExProposalUpdate
    ) -> Optional[CapExProposal]:
        """
        Update a proposal.
        
        Only allows updates when status is DRAFT.
        Validates currency conversion if currency fields are updated.
        
        Args:
            proposal_id: Proposal UUID
            account_id: Account UUID for security
            user_id: User performing the update
            data: Update data
            
        Returns:
            Updated CapExProposal if found, None otherwise
            
        Raises:
            ValueError: If proposal is not editable or validation fails
        """
        # Get existing proposal
        proposal = await self.proposal_repo.find_by_id(proposal_id, account_id)
        if not proposal:
            return None
        
        # Check if editable (only DRAFT status)
        if proposal.status != ProposalStatus.DRAFT.value:
            raise ValueError(
                f"Proposal cannot be edited in status {proposal.status}. "
                f"Only DRAFT proposals can be edited."
            )
        
        # Get base currency for validation
        base_currency = await self.finance_config.get_base_currency(account_id)
        
        # Handle currency updates
        update_dict = data.model_dump(exclude_unset=True, exclude_none=True)
        
        if 'currency' in update_dict:
            currency = update_dict['currency']
            is_foreign = currency != base_currency
            
            if is_foreign and 'exchange_rate' in update_dict:
                if not update_dict['exchange_rate'] or update_dict['exchange_rate'] <= 0:
                    raise ValueError(
                        f"Valid exchange rate required for foreign currency {currency}. "
                        f"Base currency is {base_currency}."
                    )
        
        # Update the proposal
        if update_dict:
            await self.proposal_repo.update(proposal_id, update_dict)
        
        # Return updated proposal
        return await self.proposal_repo.find_by_id(proposal_id, account_id)
    
    async def submit_proposal(
        self,
        proposal_id: UUID,
        account_id: UUID,
        user_id: UUID,
        data: CapExProposalSubmit
    ) -> CapExProposal:
        """
        Submit a proposal for approval.
        
        Args:
            proposal_id: Proposal UUID
            account_id: Account UUID
            user_id: User submitting the proposal
            data: Submission data
            
        Returns:
            Updated CapExProposal
            
        Raises:
            ValueError: If proposal not found or invalid status
        """
        logger.info(f"[PROPOSAL] Submitting proposal: id={proposal_id}, account={account_id}, user={user_id}")
        
        proposal = await self.proposal_repo.find_by_id(proposal_id, account_id)
        if not proposal:
            logger.error(f"[PROPOSAL] Proposal not found for submission: {proposal_id}")
            raise ValueError(f"Proposal {proposal_id} not found")
        
        logger.info(f"[PROPOSAL] Found proposal for submission: {proposal.proposal_no}, current_status={proposal.status}")
        
        # Validate status transition
        valid_statuses = [ProposalStatus.DRAFT.value, ProposalStatus.REJECTED.value]
        if proposal.status not in valid_statuses:
            logger.error(f"[PROPOSAL] Invalid status for submission: {proposal.status}, valid={valid_statuses}")
            raise ValueError(
                f"Cannot submit proposal in status {proposal.status}. "
                f"Only DRAFT or REJECTED proposals can be submitted."
            )
        
        logger.info(f"[PROPOSAL] ✓ Status valid for submission: {proposal.status}")
        
        # Prepare initial submission data (but don't update status yet)
        submission_data = {
            'submitted_by': user_id,
            'submitted_at': datetime.utcnow()
        }
        
        if data.notes:
            submission_data['workflow_state'] = proposal.workflow_state or {}
            submission_data['workflow_state']['submission_notes'] = data.notes
        
        # Check if proposal has workspace_id
        if not proposal.workspace_id:
            logger.warning(f"Proposal {proposal.proposal_no} has no workspace_id, using default")
            # Get default workspace for the account
            from core_platform.services.workspace_service import WorkspaceService
            workspace_service = WorkspaceService(self.session)
            default_workspace = await workspace_service.get_default_workspace(account_id)
            if default_workspace:
                proposal.workspace_id = default_workspace.id
                await self.session.commit()
                logger.info(f"Set workspace_id to {default_workspace.id} for proposal {proposal.proposal_no}")
            else:
                logger.error(f"No default workspace found for account {account_id}")
        
        # Step 1: Create WorkflowDefinition in DRAFT status first
        workflow_instance_id = None
        workflow_definition_id = None
        workflow_success = False
        
        if WORKFLOW_ENABLED:
            try:
                workflow_service = WorkflowService(self.session)
                await workflow_service.initialize()
                
                # Build dynamic workflow based on proposal amount and workspace thresholds
                from core_platform.services.finance.approval_threshold_service import ApprovalThresholdService
                from flow.flows.finance.capex.dynamic_proposal_workflow import build_dynamic_capex_workflow
                from decimal import Decimal
                
                threshold_service = ApprovalThresholdService(self.session)
                
                # Check if workspace has thresholds, create defaults if not
                existing_thresholds = await threshold_service.get_thresholds_for_workspace(proposal.workspace_id)
                if not existing_thresholds:
                    logger.info(f"No approval thresholds found for workspace {proposal.workspace_id}, creating defaults")
                    await threshold_service.create_default_thresholds(proposal.workspace_id)
                
                # Build dynamic workflow
                workflow_def = await build_dynamic_capex_workflow(
                    threshold_service=threshold_service,
                    workspace_id=proposal.workspace_id,
                    amount=Decimal(str(proposal.budget_base)),
                    is_budgeted=(proposal.category == 'BUDGETED'),
                    proposal_context={
                        'proposal_id': str(proposal_id),
                        'proposal_no': proposal.proposal_no,
                        'project_name': proposal.name
                    }
                )
                
                # Prepare workflow context
                context = {
                    'account_id': str(account_id),
                    'workspace_id': str(proposal.workspace_id),
                    'user_id': str(user_id),
                    'proposal_id': str(proposal_id),
                    'proposal_no': proposal.proposal_no,
                    'project_name': proposal.name,
                    'amount': float(proposal.budget_base),  # Use base currency amount
                    'currency': proposal.currency,
                    'department': 'Finance',  # Default department
                    'justification': proposal.justification or '',
                    'category': proposal.category,
                    'priority': proposal.priority,
                    'requester_email': 'test@example.com'  # Should get from user profile
                }
                
                # Convert workflow definition to dict format
                # Handle different serialization methods
                step_groups_data = []
                for group in workflow_def.step_groups:
                    if hasattr(group, 'model_dump'):
                        step_groups_data.append(group.model_dump())
                    elif hasattr(group, 'dict'):
                        step_groups_data.append(group.dict())
                    elif hasattr(group, '__dict__'):
                        # Manual conversion for dataclass or regular class
                        group_dict = {
                            'id': group.id,
                            'name': group.name,
                            'execution_type': group.execution_type,
                            'steps': []
                        }
                        if hasattr(group, 'stop_on_failure'):
                            group_dict['stop_on_failure'] = group.stop_on_failure
                        
                        for step in group.steps:
                            step_dict = {
                                'id': step.id,
                                'name': step.name,
                                'type': step.type,
                                'agent_type': step.agent_type,
                                'inputs': step.inputs
                            }
                            if hasattr(step, 'rules') and step.rules:
                                step_dict['rules'] = [
                                    {
                                        'name': rule.name,
                                        'conditions': [
                                            {
                                                'field': cond.field,
                                                'operator': cond.operator,
                                                'value': cond.value
                                            } for cond in rule.conditions
                                        ],
                                        'action': rule.action,
                                        'reason': rule.reason
                                    } for rule in step.rules
                                ]
                            group_dict['steps'].append(step_dict)
                        step_groups_data.append(group_dict)
                    else:
                        logger.error(f"Cannot serialize step group: {group}")
                
                workflow_input = {
                    'name': workflow_def.name,
                    'description': workflow_def.description,
                    'step_groups': step_groups_data,  # Keep original structure
                    'steps': step_groups_data,  # Also include for entity compatibility
                    'metadata': workflow_def.metadata
                }
                
                # Start the workflow
                result = await workflow_service.start_workflow_run(
                    workflow_input=workflow_input,
                    context=context
                )
                
                workflow_instance_id = result.get('run_id')
                workflow_definition_id = result.get('definition_id')
                workflow_success = True
                
                logger.info(f"✅ Started workflow {workflow_instance_id} for proposal {proposal.proposal_no}")
                
            except Exception as e:
                logger.error(f"❌ Failed to start workflow for proposal {proposal.proposal_no}: {e}")
                logger.error(f"Full error traceback:", exc_info=True)
                # Check if it's a workspace issue
                if "workspace" in str(e).lower():
                    logger.error(f"Workspace issue detected. Proposal workspace_id: {proposal.workspace_id}")
                workflow_success = False
        else:
            logger.info(f"⚠️ Workflow disabled - proposal {proposal.proposal_no} submitted without workflow")
            workflow_success = True  # Allow submission even without workflow
        
        # Only update proposal status if workflow creation succeeded (or workflow is disabled)
        if workflow_success:
            # Update proposal with successful submission
            update_data = {
                **submission_data,
                'status': ProposalStatus.PENDING_APPROVAL.value
            }
            
            if workflow_instance_id:
                update_data['workflow_instance_id'] = workflow_instance_id
            if workflow_definition_id:
                update_data['workflow_definition_id'] = workflow_definition_id
            
            await self.proposal_repo.update(proposal_id, update_data)
            logger.info(f"✅ Proposal {proposal.proposal_no} successfully submitted by user {user_id}")
        else:
            # Workflow failed - proposal stays in DRAFT status
            logger.error(f"❌ Proposal {proposal.proposal_no} submission failed - staying in DRAFT status")
            raise ValueError(f"Failed to submit proposal {proposal.proposal_no} - workflow creation failed")
        
        logger.info(f"Proposal {proposal.proposal_no} submitted by user {user_id}")
        
        return await self.proposal_repo.find_by_id(proposal_id, account_id)
    
    async def approve_proposal(
        self,
        proposal_id: UUID,
        account_id: UUID,
        user_id: UUID,
        data: CapExProposalApprove
    ) -> CapExProposal:
        """
        Approve a proposal.
        
        Args:
            proposal_id: Proposal UUID
            account_id: Account UUID
            user_id: User approving the proposal
            data: Approval data
            
        Returns:
            Updated CapExProposal
            
        Raises:
            ValueError: If proposal not found or invalid status
        """
        proposal = await self.proposal_repo.find_by_id(proposal_id, account_id)
        if not proposal:
            raise ValueError(f"Proposal {proposal_id} not found")
        
        # Validate status
        if proposal.status != ProposalStatus.PENDING_APPROVAL.value:
            raise ValueError(
                f"Cannot approve proposal in status {proposal.status}. "
                f"Only PENDING_APPROVAL proposals can be approved."
            )
        
        # TODO: Validate user has approval authority
        
        # Update proposal
        update_data = {
            'status': ProposalStatus.APPROVED.value,
            'approved_by': user_id,
            'approved_at': datetime.utcnow(),
            'approval_notes': data.approval_notes
        }
        
        await self.proposal_repo.update(proposal_id, update_data)
        
        logger.info(f"Proposal {proposal.proposal_no} approved by user {user_id}")
        
        return await self.proposal_repo.find_by_id(proposal_id, account_id)
    
    async def reject_proposal(
        self,
        proposal_id: UUID,
        account_id: UUID,
        user_id: UUID,
        data: CapExProposalReject
    ) -> CapExProposal:
        """
        Reject a proposal.
        
        Args:
            proposal_id: Proposal UUID
            account_id: Account UUID
            user_id: User rejecting the proposal
            data: Rejection data
            
        Returns:
            Updated CapExProposal
            
        Raises:
            ValueError: If proposal not found or invalid status
        """
        proposal = await self.proposal_repo.find_by_id(proposal_id, account_id)
        if not proposal:
            raise ValueError(f"Proposal {proposal_id} not found")
        
        # Validate status
        valid_statuses = [ProposalStatus.PENDING_APPROVAL.value, ProposalStatus.ON_HOLD.value]
        if proposal.status not in valid_statuses:
            raise ValueError(
                f"Cannot reject proposal in status {proposal.status}. "
                f"Only PENDING_APPROVAL or ON_HOLD proposals can be rejected."
            )
        
        # TODO: Validate user has rejection authority
        
        # Update proposal
        update_data = {
            'status': ProposalStatus.REJECTED.value,
            'rejection_reason': data.rejection_reason,
            'workflow_state': proposal.workflow_state or {}
        }
        update_data['workflow_state']['rejected_by'] = str(user_id)
        update_data['workflow_state']['rejected_at'] = datetime.utcnow().isoformat()
        
        await self.proposal_repo.update(proposal_id, update_data)
        
        logger.info(f"Proposal {proposal.proposal_no} rejected by user {user_id}")
        
        return await self.proposal_repo.find_by_id(proposal_id, account_id)
    
    async def delete_proposal(
        self,
        proposal_id: UUID,
        account_id: UUID,
        user_id: UUID
    ) -> bool:
        """
        Soft delete a proposal.
        
        Only allows deletion of DRAFT proposals.
        
        Args:
            proposal_id: Proposal UUID
            account_id: Account UUID
            user_id: User deleting the proposal
            
        Returns:
            True if deleted, False if not found
            
        Raises:
            ValueError: If proposal cannot be deleted
        """
        proposal = await self.proposal_repo.find_by_id(proposal_id, account_id)
        if not proposal:
            return False
        
        # Only allow deletion of draft proposals
        if proposal.status != ProposalStatus.DRAFT.value:
            raise ValueError(
                f"Cannot delete proposal in status {proposal.status}. "
                f"Only DRAFT proposals can be deleted."
            )
        
        logger.info(f"Deleting proposal {proposal.proposal_no} by user {user_id}")
        
        return await self.proposal_repo.delete(proposal_id)
    
    async def get_proposal_statistics(
        self,
        account_id: UUID
    ) -> Dict[str, Any]:
        """
        Get statistics for proposals.
        
        All monetary values are in account's base currency.
        
        Args:
            account_id: Account UUID
            
        Returns:
            Dictionary with statistics
        """
        stats = await self.proposal_repo.get_statistics(account_id)
        
        # Add base currency information
        base_currency = await self.finance_config.get_base_currency(account_id)
        stats['base_currency'] = base_currency
        stats['currency_note'] = f"All monetary values are in {base_currency}"
        
        return stats
    
    async def get_pending_approvals(
        self,
        account_id: UUID,
        user_id: UUID
    ) -> List[CapExProposal]:
        """
        Get proposals pending approval for a user.
        
        Args:
            account_id: Account UUID
            user_id: User UUID
            
        Returns:
            List of proposals pending approval
        """
        # TODO: Implement approval authority logic
        return await self.proposal_repo.get_pending_approvals(account_id, user_id)
    
    async def get_proposals_by_aop(
        self,
        aop_project_id: UUID,
        account_id: UUID
    ) -> List[CapExProposal]:
        """
        Get all proposals linked to an AOP project.
        
        Args:
            aop_project_id: AOP project UUID
            account_id: Account UUID
            
        Returns:
            List of linked proposals
        """
        return await self.proposal_repo.get_proposals_by_aop_project(
            aop_project_id, account_id
        )
    
    async def validate_budget_against_aop(
        self,
        proposal: CapExProposal
    ) -> bool:
        """
        Validate proposal budget against AOP allocation.
        
        Args:
            proposal: CapExProposal entity
            
        Returns:
            True if within budget, False otherwise
        """
        if not proposal.is_budgeted:
            # Unbudgeted proposals don't need AOP validation
            return True
        
        # Get AOP project
        aop_project = await self.aop_repo.find_by_id(
            proposal.aop_project_id, proposal.account_id
        )
        
        if not aop_project:
            return False
        
        # Calculate total AOP budget
        total_aop_budget = Decimal("0")
        if hasattr(aop_project, 'years'):
            for year in aop_project.years:
                # Use amount_in_base for consistency
                if year.amount_in_base:
                    total_aop_budget += year.amount_in_base
                elif year.planned:
                    total_aop_budget += year.planned
        
        # Get all proposals for this AOP project
        all_proposals = await self.get_proposals_by_aop(
            proposal.aop_project_id, proposal.account_id
        )
        
        # Calculate total requested from all proposals
        total_requested = sum(
            p.budget_base for p in all_proposals
            if p.status != ProposalStatus.REJECTED.value
        )
        
        # Check if within budget
        return total_requested <= total_aop_budget