# from ... import  UserGroupMember
from ..schemas.approval import (
    ApprovalDecisionRequest,
    ApprovalDecisionResponse,
    ApprovalRequestResponse,
    ApprovalStatsResponse,
)

router = APIRouter(prefix="/approvals", tags=["approvals"])


@router.get("/requests", response_model=List[ApprovalRequestResponse])
async def get_approval_requests(
    request: Request,
    status: Optional[str] = Query(None, description="Filter by status"),
    priority: Optional[str] = Query(None, description="Filter by priority"),
    search: Optional[str] = Query(None, description="Search in title and description"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(10, ge=1, le=100, description="Page size"),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Get approval requests with filtering and pagination"""
    try:
        # Build query
        query = db.query(ApprovalRequest).filter(
            ApprovalRequest.account_id == current_user.account_id
        )
        # Apply filters
        if status and status != "all":
            query = query.filter(ApprovalRequest.status == status)

        if search:
            search_term = f"%{search}%"
            query = query.filter(
                ApprovalRequest.title.ilike(search_term)
                | ApprovalRequest.description.ilike(search_term)
            )

        # Apply priority filter (if implemented in the model)
        # if priority and priority != "all":
        #     query = query.filter(ApprovalRequest.priority == priority)

        # Get total count
        total = query.count()

        # Apply pagination
        offset = (page - 1) * page_size
        requests = query.offset(offset).limit(page_size).all()

        # Convert to response format
        response_data = []
        for req in requests:
            # Get workflow details
            workflow = (
                db.query(ApprovalWorkflow)
                .filter(ApprovalWorkflow.id == req.workflow_id)
                .first()
            )

            # Get current step details
            current_step = (
                db.query(ApprovalWorkflowStep)
                .filter(
                    and_(
                        ApprovalWorkflowStep.workflow_id == req.workflow_id,
                        ApprovalWorkflowStep.step_number == req.current_step,
                    )
                )
                .first()
            )

            # Get total steps
            total_steps = (
                db.query(ApprovalWorkflowStep)
                .filter(ApprovalWorkflowStep.workflow_id == req.workflow_id)
                .count()
            )

            # Get approvers for current step
            approvers = []
            if current_step and current_step.approver_group_id:
                group_members = db.query(  # UserGroupMember).filter(
                    and_(
                        # UserGroupMember.group_id == current_step.approver_group_id
                        # UserGroupMember.can_approve == True
                        # UserGroupMember.is_active == True
                    )
                ).all()

                for member in group_members:
                    approvers.append(
                        {
                            "name": f"User {member.user_id}",  # In real app, join with users table
                            "role": (
                                str(current_step.approval_level)
                                if current_step.approval_level
                                else "Approver"
                            ),
                        }
                    )

            response_data.append(
                {
                    "id": str(req.id),
                    "workflow_id": str(req.workflow_id),
                    "proposal_name": req.title,
                    "department": workflow.name if workflow else "Unknown",
                    "amount": 0,  # Not stored in approval request, would need to join with related data
                    "requester_name": f"User {req.requester_id}",  # In real app, join with users table
                    "requester_email": f"user{req.requester_id}@example.com",  # Mock data
                    "request_date": req.requested_at.isoformat(),
                    "due_date": req.expires_at.isoformat() if req.expires_at else None,
                    "priority": "medium",  # Not stored in approval request
                    "status": req.status,
                    "description": req.description,
                    "attachments": [],  # Not stored in approval request
                    "comments": [],  # Would need to join with approval decisions
                    "approval_level": (
                        str(current_step.approval_level) if current_step else "Unknown"
                    ),
                    "current_step": req.current_step,
                    "total_steps": total_steps,
                    "approvers": approvers,
                }
            )

        return response_data

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch approval requests: {str(e)}",
        )


@router.get("/stats", response_model=ApprovalStatsResponse)
async def get_approval_stats(
    request: Request,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Get approval statistics"""
    try:
        # Get total requests
        total = (
            db.query(ApprovalRequest)
            .filter(ApprovalRequest.account_id == current_user.account_id)
            .count()
        )

        # Get requests by status
        pending = (
            db.query(ApprovalRequest)
            .filter(
                and_(
                    ApprovalRequest.account_id == current_user.account_id,
                    ApprovalRequest.status == "pending",
                )
            )
            .count()
        )

        approved = (
            db.query(ApprovalRequest)
            .filter(
                and_(
                    ApprovalRequest.account_id == current_user.account_id,
                    ApprovalRequest.status == "approved",
                )
            )
            .count()
        )

        rejected = (
            db.query(ApprovalRequest)
            .filter(
                and_(
                    ApprovalRequest.account_id == current_user.account_id,
                    ApprovalRequest.status == "rejected",
                )
            )
            .count()
        )

        expired = (
            db.query(ApprovalRequest)
            .filter(
                and_(
                    ApprovalRequest.account_id == current_user.account_id,
                    ApprovalRequest.status == "expired",
                )
            )
            .count()
        )

        # Get my pending requests (where current user is an approver)
        my_pending = 0
        user_groups = db.query(  # UserGroupMember).filter(
            and_(
                # UserGroupMember.user_id == current_user.id
                # UserGroupMember.can_approve == True
                # UserGroupMember.is_active == True
            )
        ).all()

        for group_member in user_groups:
            # Find requests where this group is the current approver
            group_pending = (
                db.query(ApprovalRequest)
                .join(
                    ApprovalWorkflowStep,
                    and_(
                        ApprovalRequest.workflow_id == ApprovalWorkflowStep.workflow_id,
                        ApprovalRequest.current_step
                        == ApprovalWorkflowStep.step_number,
                        ApprovalWorkflowStep.approver_group_id == group_member.group_id,
                    ),
                )
                .filter(
                    and_(
                        ApprovalRequest.account_id == current_user.account_id,
                        ApprovalRequest.status == "pending",
                    )
                )
                .count()
            )

            my_pending += group_pending

        # Calculate average response time (for completed requests)
        completed_requests = (
            db.query(ApprovalRequest)
            .filter(
                and_(
                    ApprovalRequest.account_id == current_user.account_id,
                    ApprovalRequest.completed_at.isnot(None),
                )
            )
            .all()
        )

        total_response_time = 0
        completed_count = 0

        for req in completed_requests:
            if req.completed_at and req.requested_at:
                response_time = (
                    req.completed_at - req.requested_at
                ).total_seconds() / 3600  # hours
                total_response_time += response_time
                completed_count += 1

        avg_response_time = (
            total_response_time / completed_count if completed_count > 0 else 0
        )

        return {
            "total": total,
            "pending": pending,
            "approved": approved,
            "rejected": rejected,
            "expired": expired,
            "my_pending": my_pending,
            "avg_response_time": round(avg_response_time / 24, 1),  # Convert to days
        }

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch approval stats: {str(e)}",
        )


@router.post("/requests/{request_id}/approve", response_model=ApprovalDecisionResponse)
async def approve_request(
    request_id: str,
    request: Request,
    decision_request: ApprovalDecisionRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Approve an approval request"""
    try:
        # Get the approval request
        approval_request = (
            db.query(ApprovalRequest)
            .filter(
                and_(
                    ApprovalRequest.id == request_id,
                    ApprovalRequest.account_id == current_user.account_id,
                )
            )
            .first()
        )

        if not approval_request:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Approval request not found",
            )

        if approval_request.status != "pending":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot approve request with status {approval_request.status}",
            )

        # Get current workflow step
        current_step = (
            db.query(ApprovalWorkflowStep)
            .filter(
                and_(
                    ApprovalWorkflowStep.workflow_id == approval_request.workflow_id,
                    ApprovalWorkflowStep.step_number == approval_request.current_step,
                )
            )
            .first()
        )

        if not current_step:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Current workflow step not found",
            )

        # Validate approver permissions
        if current_step.approver_group_id:
            approver_member = db.query(  # UserGroupMember).filter(
                and_(
                    # UserGroupMember.user_id == current_user.id
                    # UserGroupMember.group_id == current_step.approver_group_id
                    # UserGroupMember.can_approve == True
                    # UserGroupMember.is_active == True
                )
            ).first()

            if not approver_member:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You do not have permission to approve this request",
                )

        # Create approval decision
        approval_decision = ApprovalDecision(
            id=uuid.uuid4(),
            request_id=request_id,
            step_number=approval_request.current_step,
            approval_level=current_step.approval_level,
            approver_id=current_user.id,
            approver_group_id=current_step.approver_group_id,
            decision="approved",
            comments=decision_request.comments,
        )

        db.add(approval_decision)

        # Check if this was the final step
        next_step = (
            db.query(ApprovalWorkflowStep)
            .filter(
                and_(
                    ApprovalWorkflowStep.workflow_id == approval_request.workflow_id,
                    ApprovalWorkflowStep.step_number
                    == approval_request.current_step + 1,
                )
            )
            .first()
        )

        if not next_step:
            # This was the final step
            approval_request.status = "approved"
            approval_request.completed_at = datetime.utcnow()
        else:
            # Move to next step
            approval_request.current_step += 1

        db.commit()
        db.refresh(approval_decision)

        return {
            "id": str(approval_decision.id),
            "request_id": str(approval_decision.request_id),
            "step_number": approval_decision.step_number,
            "approval_level": str(
                approval_decision.approval_level
            ),  # Convert to string instead of accessing .value
            "approver_id": str(approval_decision.approver_id),
            "decision": approval_decision.decision,
            "comments": approval_decision.comments,
            "decided_at": approval_decision.decided_at.isoformat(),
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to approve request: {str(e)}",
        )


@router.post("/requests/{request_id}/reject", response_model=ApprovalDecisionResponse)
async def reject_request(
    request_id: str,
    request: Request,
    decision_request: ApprovalDecisionRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Reject an approval request"""
    try:
        # Get the approval request
        approval_request = (
            db.query(ApprovalRequest)
            .filter(
                and_(
                    ApprovalRequest.id == request_id,
                    ApprovalRequest.account_id == current_user.account_id,
                )
            )
            .first()
        )

        if not approval_request:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Approval request not found",
            )

        if approval_request.status != "pending":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot reject request with status {approval_request.status}",
            )

        # Get current workflow step
        current_step = (
            db.query(ApprovalWorkflowStep)
            .filter(
                and_(
                    ApprovalWorkflowStep.workflow_id == approval_request.workflow_id,
                    ApprovalWorkflowStep.step_number == approval_request.current_step,
                )
            )
            .first()
        )

        if not current_step:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Current workflow step not found",
            )

        # Validate approver permissions
        if current_step.approver_group_id:
            approver_member = db.query(  # UserGroupMember).filter(
                and_(
                    # UserGroupMember.user_id == current_user.id
                    # UserGroupMember.group_id == current_step.approver_group_id
                    # UserGroupMember.can_approve == True
                    # UserGroupMember.is_active == True
                )
            ).first()

            if not approver_member:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You do not have permission to reject this request",
                )

        # Create approval decision
        approval_decision = ApprovalDecision(
            id=uuid.uuid4(),
            request_id=request_id,
            step_number=approval_request.current_step,
            approval_level=current_step.approval_level,
            approver_id=current_user.id,
            approver_group_id=current_step.approver_group_id,
            decision="rejected",
            comments=decision_request.comments,
        )

        db.add(approval_decision)

        # Update request status to rejected
        approval_request.status = "rejected"
        approval_request.completed_at = datetime.utcnow()

        db.commit()
        db.refresh(approval_decision)

        return {
            "id": str(approval_decision.id),
            "request_id": str(approval_decision.request_id),
            "step_number": approval_decision.step_number,
            "approval_level": str(
                approval_decision.approval_level
            ),  # Convert to string instead of accessing .value
            "approver_id": str(approval_decision.approver_id),
            "decision": approval_decision.decision,
            "comments": approval_decision.comments,
            "decided_at": approval_decision.decided_at.isoformat(),
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to reject request: {str(e)}",
        )
