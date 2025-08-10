# api/routers/capex.py
"""
API routes for CapEx proposal submission and management.
"""

import logging
from typing import Optional
from uuid import UUID
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from temporalio.client import Client as TemporalClient

from decimal import Decimal
from api.schemas.capex_schemas import (
    CreateProposalRequest,
    CreateProposalResponse
)
from api_gateway.dependencies import get_current_user, CurrentUser
from core_platform.database import get_async_session
from core_platform.entities.capex_proposal import ProposalStatus
from core_platform.entities.core.workflow_types import WorkflowRun
from core_platform.repositories.capex_repository import CapexRepository
from core_platform.repositories.workflow_repository import WorkflowRepository
from core_platform.repositories.workflow_definition_repository import WorkflowDefinitionRepository
from assistants.finance.capex.services.workflow_builder import CapexWorkflowBuilder
from flow.temporal.workflows.conductor_workflow import ConductorWorkflow
from flow.temporal.client_worker.client import get_temporal_client

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/capex", tags=["capex"])


@router.post("/proposals", response_model=CreateProposalResponse)
async def create_proposal(
    request: CreateProposalRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
    temporal_client: Optional[TemporalClient] = Depends(get_temporal_client)
) -> CreateProposalResponse:
    """
    Create a new CapEx proposal and start approval workflow.
    
    This endpoint:
    1. Creates the CapEx proposal
    2. Builds a dynamic workflow definition
    3. Creates a WorkflowRun with snapshot
    4. Seeds initial steps
    5. Starts Temporal workflow
    """
    capex_repo = CapexRepository(session)
    workflow_repo = WorkflowRepository(session)
    workflow_def_repo = WorkflowDefinitionRepository(session)
    
    try:
        # Check idempotency
        if request.idempotency_key:
            existing = await capex_repo.check_idempotency(
                account_id=current_user.account_id,
                idempotency_key=request.idempotency_key
            )
            if existing:
                # Get the latest workflow run for this proposal
                runs_query = select(WorkflowRun).where(
                    and_(
                        WorkflowRun.target_entity_type == "CapexProposal",
                        WorkflowRun.target_entity_id == existing.id
                    )
                ).order_by(WorkflowRun.created_at.desc())
                runs_result = await session.execute(runs_query)
                latest_run = runs_result.scalars().first()
                
                return CreateProposalResponse(
                    proposal_id=existing.id,
                    workflow_run_id=latest_run.id if latest_run else None,
                    status=existing.status.value,
                    message="Proposal already exists (idempotent)",
                    submitted_at=existing.submitted_at or existing.created_at
                )
        
        # Create proposal
        proposal = await capex_repo.create_proposal(
            account_id=current_user.account_id,
            workspace_id=current_user.workspace_id,
            title=request.title,
            description=request.description,
            amount=request.amount,
            currency=request.currency,
            department=request.department,
            requested_by=current_user.id,
            cost_center=request.cost_center,
            project_code=request.project_code,
            budget_year=request.budget_year,
            category=request.category.value if request.category else None,
            priority=request.priority.value if request.priority else "medium",
            roi_months=request.roi_months,
            recurring_cost=request.recurring_cost,
            sponsor_id=request.sponsor_id
        )
        
        # Get or create workflow definition based on thresholds
        # TODO: Fetch account settings from database
        auto_threshold = Decimal("10000")
        enterprise_threshold = Decimal("100000")
        board_threshold = Decimal("1000000")
        default_approvers = {
            'finance': ['finance.manager@example.com'],
            'cfo': ['cfo@example.com'],
            'board': ['board@example.com']
        }
        
        workflow_definition = await workflow_def_repo.create_or_get_capex_definition(
            account_id=current_user.account_id,
            workspace_id=current_user.workspace_id,
            auto_threshold=auto_threshold,
            enterprise_threshold=enterprise_threshold,
            board_threshold=board_threshold,
            default_approvers=default_approvers,
            created_by=current_user.id
        )
        
        # Update proposal with workflow definition
        proposal.workflow_definition_id = workflow_definition.id
        await session.flush()
        
        # Build dynamic workflow snapshot from definition and proposal
        account_settings = {
            'auto_threshold': float(workflow_definition.auto_threshold),
            'enterprise_threshold': float(workflow_definition.enterprise_threshold),
            'board_threshold': float(workflow_definition.board_threshold) if workflow_definition.board_threshold else 1000000,
            'cfo_email': workflow_definition.default_approvers.get('cfo', ['cfo@example.com'])[0],
            'default_finance_approvers': workflow_definition.default_approvers.get('finance', ['finance.manager@example.com'])
        }
        
        builder = CapexWorkflowBuilder()
        workflow_def = builder.build_from_proposal(proposal, account_settings)
        definition_snapshot = builder.to_dict(workflow_def)
        
        # Compose context
        context = {
            "workflow_run_hint": f"capex-{proposal.id}",
            "proposal_id": str(proposal.id),
            "account_id": str(current_user.account_id),
            "workspace_id": str(current_user.workspace_id) if current_user.workspace_id else None,
            "user_id": str(current_user.id),
            "amount": float(proposal.amount),
            "currency": proposal.currency,
            "department": proposal.department,
            "requested_by": str(proposal.requested_by)
        }
        
        # Create WorkflowRun with link to definition
        workflow_run = await workflow_repo.create_run_with_snapshot(
            target_entity_type="CapexProposal",
            target_entity_id=proposal.id,
            definition_snapshot=definition_snapshot,
            context=context,
            definition_id=workflow_definition.id,
            definition_version=workflow_definition.version
        )
        
        # Seed initial steps
        await workflow_repo.seed_initial_steps(
            run_id=workflow_run.id,
            definition_snapshot=definition_snapshot,
            only_first_group=True
        )
        
        # Update proposal status
        await capex_repo.update_status(
            proposal_id=proposal.id,
            status=ProposalStatus.PENDING_APPROVAL
        )
        
        # Start Temporal workflow
        if temporal_client:
            try:
                handle = await temporal_client.start_workflow(
                    ConductorWorkflow.run,
                    args=[
                        definition_snapshot,
                        {**context, "workflow_run_id": str(workflow_run.id)}
                    ],
                    id=context["workflow_run_hint"],
                    task_queue="capex-approval"
                )
                logger.info(f"Started Temporal workflow {handle.id} for proposal {proposal.id}")
            except Exception as e:
                logger.error(f"Failed to start Temporal workflow: {e}")
                # Continue anyway - workflow can be started manually
        else:
            logger.warning("Temporal client not available - workflow not started")
        
        await session.commit()
        
        return CreateProposalResponse(
            proposal_id=proposal.id,
            workflow_run_id=workflow_run.id,
            status="PENDING",
            message="Proposal submitted for approval",
            submitted_at=proposal.submitted_at or datetime.utcnow()
        )
        
    except HTTPException:
        await session.rollback()
        raise
    except Exception as e:
        await session.rollback()
        logger.error(f"Error creating proposal: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create proposal. Please try again."
        )