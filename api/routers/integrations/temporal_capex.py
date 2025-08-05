import logging
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from api.db.database import get_db
from api.entities.core.enums import ProjectType
from api.entities.assistants.capex import RiskLevel
from api.entities.core.workflow import Workflow, WorkflowStatus
from api.schemas.domains.capex.capex import CapExProjectCreate
from api.services.domains.capex.capex_service import CapExService
from api.services.integrations.temporal_client import temporal_client

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/temporal", tags=["temporal-capex"])


class CapExApprovalRequest(BaseModel):
    project_name: str
    amount: float
    description: Optional[str] = None
    department: Optional[str] = None
    account_id: str
    organization_id: str


class CapExWorkflowResponse(BaseModel):
    workflow_id: str
    request_id: str
    status: str
    result: Optional[str] = None
    message: str


class CapExStatusUpdateRequest(BaseModel):
    request_id: str
    status: str
    workflow_id: str
    result: Optional[str] = None


class CapExApprovalDecisionRequest(BaseModel):
    request_id: str
    decision: str  # "APPROVED" or "REJECTED"
    approver: str
    comments: Optional[str] = None


class CapExProposalStatusUpdateRequest(BaseModel):
    proposal_id: str
    status: str


@router.post("/capex/approval", response_model=CapExWorkflowResponse)
async def trigger_capex_approval_workflow(
    request: CapExApprovalRequest, db: Session = Depends(get_db)
):
    """Trigger a CapEx approval workflow using Temporal"""
    try:
        # Generate unique request ID
        request_id = f"REQ-{uuid.uuid4().hex[:8].upper()}"

        # Create workflow record
        workflow = Workflow(
            id=uuid.uuid4(),
            account_id=uuid.UUID(request.account_id),
            organization_id=uuid.UUID(request.organization_id),
            name=request.project_name,
            workflow_type="capex_approval",
            reference_id=request_id,
            reference_type="capex_request",
            initiated_by_id=uuid.UUID(
                "395995a0-c5dd-4c7a-a062-3fbdab8486f2"
            ),  # TODO: Use actual user ID
            initiated_by_name="System",  # TODO: Use actual user name
            status=WorkflowStatus.PENDING,
            workflow_config={
                "description": request.description or "",
                "amount": float(request.amount),
                "currency": "USD",
                "department": request.department,
                "request_id": request_id,
            },
        )

        db.add(workflow)
        db.commit()
        db.refresh(workflow)

        # Create CapEx service
        capex_service = CapExService(db)

        # Create project data object
        project_data = CapExProjectCreate(
            account_id=uuid.UUID(request.account_id),
            organization_id=uuid.UUID(request.organization_id),
            project_name=request.project_name,
            project_description=request.description or "",
            project_category=ProjectType.OTHER,
            business_case=request.description or "",
            total_cost=Decimal(str(request.amount)),
            currency="USD",
            expected_roi=None,
            payback_period_months=None,
            annual_savings=None,
            start_date=None,
            end_date=None,
            timeline_months=None,
            risk_level=RiskLevel.MEDIUM,
            risk_assessment="",
            mitigation_strategy="",
            attachments={},
            metadata={"department": request.department},
        )

        # Store request in database
        capex_project = capex_service.create_capex_project(
            project_data=project_data, workflow_id=workflow.id
        )

        # Trigger Temporal workflow
        workflow_id = f"capex-approval-{uuid.uuid4().hex[:8]}"

        # Start workflow asynchronously (don't wait for completion)
        await temporal_client.connect()
        handle = await temporal_client.client.start_workflow(
            "CapExApprovalWorkflow",
            request_id,
            id=workflow_id,
            task_queue="CAPEX_TASK_QUEUE",
        )

        return CapExWorkflowResponse(
            workflow_id=workflow_id,
            request_id=request_id,
            status="STARTED",
            message=f"CapEx approval workflow started for project: {request.project_name}",
        )

    except Exception as e:
        logger.error(f"Failed to trigger workflow: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to trigger workflow: {str(e)}"
        )


@router.get("/capex/status/{workflow_id}", response_model=dict)
async def get_workflow_status(workflow_id: str):
    """Get the status of a CapEx approval workflow"""
    try:
        status = await temporal_client.get_workflow_status(workflow_id)
        return status
    except Exception as e:
        logger.error(f"Failed to get workflow status: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to get workflow status: {str(e)}"
        )


@router.post("/capex/update-status")
async def update_capex_status(
    request: CapExStatusUpdateRequest, db: Session = Depends(get_db)
):
    """Update CapEx request status when workflow completes"""
    try:
        capex_service = CapExService(db)

        # Update the project status based on workflow result
        if request.status.upper() == "APPROVED":
            status = "APPROVED"
        elif request.status.upper() == "REJECTED":
            status = "REJECTED"
        elif request.status.upper() == "AWAITING_APPROVAL":
            status = "PENDING"
        else:
            status = "PENDING"

        # Update the project status
        updated_project = capex_service.update_project_status(
            project_id=request.request_id, status=status
        )

        return {
            "message": "Status updated successfully",
            "request_id": request.request_id,
            "status": status,
            "workflow_id": request.workflow_id,
        }

    except Exception as e:
        logger.error(
            f"Error updating status for request {request.request_id}: {str(e)}"
        )
        raise HTTPException(
            status_code=500, detail=f"Failed to update status: {str(e)}"
        )


@router.post("/capex/update-proposal-status")
async def update_capex_proposal_status(
    request: CapExProposalStatusUpdateRequest, db: Session = Depends(get_db)
):
    """Update CapEx proposal status when workflow completes"""
    try:
        from api.entities.capex import ApprovalStatus, CapExProposal

        # Find the proposal
        proposal = (
            db.query(CapExProposal)
            .filter(CapExProposal.id == request.proposal_id)
            .first()
        )

        if not proposal:
            raise HTTPException(
                status_code=404,
                detail=f"CapEx proposal not found: {request.proposal_id}",
            )

        # Update the proposal status with simplified workflow
        try:
            new_status = ApprovalStatus[request.status.upper()]
            proposal.approval_status = new_status
            
            # Update timestamps based on status
            if new_status == ApprovalStatus.SUBMITTED:
                proposal.submitted_at = datetime.utcnow()
            elif new_status == ApprovalStatus.APPROVED:
                proposal.approved_at = datetime.utcnow()
            elif new_status == ApprovalStatus.REJECTED:
                proposal.rejected_at = datetime.utcnow()
            elif new_status == ApprovalStatus.HOLD:
                proposal.status_changed_at = datetime.utcnow()
                
            # Update workflow tracking if provided
            if hasattr(request, 'workflow_id'):
                proposal.workflow_id = request.workflow_id
            if hasattr(request, 'workflow_run_id'):
                proposal.workflow_run_id = request.workflow_run_id
            if hasattr(request, 'current_step'):
                proposal.current_step = request.current_step
            if hasattr(request, 'current_approver'):
                proposal.current_approver = request.current_approver
            if hasattr(request, 'hold_reason'):
                from api.entities.assistants.capex import HoldReason
                try:
                    proposal.hold_reason = HoldReason[request.hold_reason]
                except KeyError:
                    logger.warning(f"Invalid hold reason: {request.hold_reason}")
            if hasattr(request, 'hold_notes'):
                proposal.hold_notes = request.hold_notes
                
        except KeyError:
            logger.warning(f"Invalid status: {request.status}, defaulting to DRAFT")
            proposal.approval_status = ApprovalStatus.DRAFT

        db.commit()

        logger.info(
            f"Updated proposal {request.proposal_id} status to {request.status}"
        )

        return {
            "success": True,
            "message": f"Proposal status updated to {request.status}",
            "proposal_id": request.proposal_id,
            "status": request.status,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Error updating proposal status for {request.proposal_id}: {str(e)}"
        )
        raise HTTPException(
            status_code=500, detail=f"Failed to update proposal status: {str(e)}"
        )


@router.get("/capex/approval-status/{request_id}")
async def get_approval_status(request_id: str, db: Session = Depends(get_db)):
    """Get approval status for a specific request"""
    try:
        capex_service = CapExService(db)

        # Get the project status
        project = capex_service.get_project_by_id(request_id)
        if not project:
            return {"request_id": request_id, "decision": "", "status": "NOT_FOUND"}

        # Map status to decision
        status = project.status
        if status == "APPROVED":
            decision = "APPROVED"
        elif status == "REJECTED":
            decision = "REJECTED"
        else:
            decision = ""

        return {"request_id": request_id, "decision": decision, "status": status}

    except Exception as e:
        logger.error(
            f"Error getting approval status for request {request_id}: {str(e)}"
        )
        return {
            "request_id": request_id,
            "decision": "",
            "status": "ERROR",
            "error": str(e),
        }
