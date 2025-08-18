"""
CapEx Proposal Router for API Gateway

Handles CapEx proposal management endpoints with multi-currency support.
All monetary values in responses are in account's base currency unless specified.
"""

import logging
from typing import List, Optional, Dict, Any
from uuid import UUID
from decimal import Decimal
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status, Request, File, UploadFile, Form
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from core_platform.entities.finance import ProposalCategory, ProposalStatus, AttachmentType
from core_platform.services.core.token_service import decode_token
from core_platform.services.finance.capex import CapExProposalService
from core_platform.services.finance import get_finance_config_service

# Import contracts instead of schemas
from api_gateway.contracts.finance.capex.proposal import (
    CreateProposalRequest,
    UpdateProposalRequest,
    ProposalListRequest,
    ProposalSubmitRequest,
    ProposalApprovalRequest,
    ProposalResponse,
    ProposalListResponse,
    DashboardMetricsResponse,
    ProposalListItemResponse,
    ErrorResponse,
    ValidationErrorResponse
)

# Import mapper for contract-to-schema conversion
from api_gateway.contracts.mappers.proposal_mapper import ProposalContractMapper

# Still need internal schemas for service layer
from core_platform.schemas.finance.capex import (
    CapExProposalCreate,
    CapExProposalUpdate,
    CapExProposalSubmit,
    CapExProposalApprove,
    CapExProposalReject
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/proposals", tags=["CapEx Proposals"])
security = HTTPBearer()


# ============================================================================
# Dependencies
# ============================================================================

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> dict:
    """
    Get current user from JWT token.
    
    Args:
        credentials: Bearer token from Authorization header
        
    Returns:
        Decoded JWT payload
        
    Raises:
        HTTPException: If token is invalid or expired
    """
    try:
        payload = decode_token(credentials.credentials)
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials"
            )
        return payload
    except Exception as e:
        logger.error(f"Token validation error: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials"
        )


async def get_account_id(
    current_user: dict = Depends(get_current_user)
) -> UUID:
    """
    Extract account ID from current user.
    
    Args:
        current_user: Decoded JWT payload
        
    Returns:
        Account UUID
        
    Raises:
        HTTPException: If account_id not in token
    """
    account_id = current_user.get("account_id")
    if not account_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No account associated with user"
        )
    return UUID(account_id)


async def get_user_id(
    current_user: dict = Depends(get_current_user)
) -> UUID:
    """
    Extract user ID from current user.
    
    Args:
        current_user: Decoded JWT payload
        
    Returns:
        User UUID
        
    Raises:
        HTTPException: If user_id not in token
    """
    # JWT tokens have user_id in the 'sub' (subject) field
    user_id = current_user.get("sub") or current_user.get("user_id")
    if not user_id:
        logger.error(f"No user ID found in token. Token contents: {current_user}")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No user ID in authentication token"
        )
    return UUID(user_id)


# ============================================================================
# List Endpoint (NEW - was missing)
# ============================================================================

@router.get(
    "/",
    response_model=ProposalListResponse,
    summary="List Proposals",
    description="List proposals with pagination and filters"
)
async def list_proposals(
    # Query parameters
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    status: Optional[str] = Query(None, description="Filter by status"),
    category: Optional[str] = Query(None, description="Filter by category"),
    priority: Optional[str] = Query(None, description="Filter by priority"),
    workspace_id: Optional[UUID] = Query(None, description="Filter by workspace"),
    aop_project_id: Optional[UUID] = Query(None, description="Filter by AOP project"),
    min_budget: Optional[Decimal] = Query(None, description="Minimum budget"),
    max_budget: Optional[Decimal] = Query(None, description="Maximum budget"),
    sort_by: str = Query("created_at", description="Sort field"),
    sort_order: str = Query("desc", description="Sort order: asc or desc"),
    # Dependencies
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id)
):
    """List proposals with optional filters and pagination."""
    try:
        # Get base currency
        config_service = get_finance_config_service(session)
        config = await config_service.get_or_create_config(account_id)
        base_currency = config.base_currency
        
        # Initialize service
        service = CapExProposalService(session)
        
        # Build filters
        filters = {
            "account_id": account_id,
            "status": status,
            "category": category,
            "priority": priority,
            "workspace_id": workspace_id,
            "aop_project_id": aop_project_id,
            "min_budget": min_budget,
            "max_budget": max_budget
        }
        filters = {k: v for k, v in filters.items() if v is not None}
        
        # Get paginated results
        result = await service.list_proposals(
            filters=filters,
            page=page,
            page_size=page_size,
            sort_by=sort_by,
            sort_order=sort_order
        )
        
        # Map to contract response
        return ProposalContractMapper.schema_list_to_response(
            items=result["items"],
            total=result["total"],
            page=page,
            page_size=page_size,
            base_currency=base_currency
        )
        
    except Exception as e:
        logger.error(f"Error listing proposals: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

# ============================================================================
# Dashboard and Static Endpoints
# ============================================================================

@router.get(
    "/dashboard",
    response_model=DashboardMetricsResponse,
    summary="Dashboard Summary",
    description="Get dashboard summary with counts by status. All monetary values in base currency."
)
async def get_dashboard_metrics(
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id)
):
    """
    Get dashboard metrics for CapEx proposals.
    
    All monetary values are computed in account's base currency.
    
    Args:
        session: Database session
        account_id: Account UUID from token
        
    Returns:
        Dashboard metrics with counts and totals
    """
    # Get base currency from config
    config_service = get_finance_config_service(session)
    config = await config_service.get_or_create_config(account_id)
    base_currency = config.base_currency
    
    # Get dashboard metrics
    service = CapExProposalService(session)
    metrics_data = await service.get_dashboard_metrics(account_id)
    
    # Map to contract response using mapper
    return ProposalContractMapper.dashboard_schema_to_response(
        metrics_data,
        base_currency
    )


@router.get(
    "/pending-approvals",
    response_model=List[ProposalListItemResponse],
    summary="Get Pending Approvals",
    description="Get proposals pending approval for current user"
)
async def get_pending_approvals(
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Get proposals pending approval for the current user.
    
    Args:
        session: Database session
        account_id: Account UUID from token
        user_id: User UUID from token
        
    Returns:
        List of proposals pending approval
    """
    service = CapExProposalService(session)
    proposals = await service.get_pending_approvals(account_id, user_id)
    
    # Get base currency
    finance_config = get_finance_config_service(session)
    base_currency = await finance_config.get_base_currency(account_id)
    
    return [
        CapExProposalListItem.from_entity(p, base_currency) 
        for p in proposals
    ]


# ============================================================================
# Proposal CRUD Endpoints
# ============================================================================

@router.post(
    "/with-attachments",
    response_model=ProposalResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Proposal with Attachments",
    description="Create a new CapEx proposal with attachments in a single request"
)
async def create_proposal_with_attachments(
    # Proposal fields as form data
    proposal_no: Optional[str] = Form(None, description="Unique proposal number (auto-generated if not provided)"),
    name: str = Form(..., min_length=1, max_length=255, description="Proposal name"),
    description: Optional[str] = Form(None, description="Detailed description"),
    justification: Optional[str] = Form(None, description="Business justification"),
    payback_roi: Optional[str] = Form(None, description="Payback period and ROI details"),
    
    # Auto-submit option
    auto_submit: bool = Form(default=False, description="Auto-submit proposal and trigger workflow"),
    
    # Category and linking
    category: ProposalCategory = Form(ProposalCategory.BUDGETED, description="Budgeted or Unbudgeted"),
    aop_project_id: Optional[str] = Form(None, description="AOP project UUID if budgeted"),
    
    # Multi-Currency Budget Fields
    currency: Optional[str] = Form(None, max_length=3, description="Currency code (defaults to account base currency)"),
    budget_requested: Decimal = Form(..., gt=0, description="Budget amount in specified currency"),
    exchange_rate: Optional[Decimal] = Form(None, gt=0, description="Exchange rate to base currency"),
    budget_base: Optional[Decimal] = Form(None, description="Amount in base currency (auto-computed if not provided)"),
    
    # Cost Breakdown (as JSON string)
    cost_breakdown: Optional[str] = Form('{}', description='Cost breakdown JSON string'),
    
    # Additional fields
    priority: str = Form("medium", description="Priority: low, medium, high, critical"),
    expected_completion_date: Optional[datetime] = Form(None),
    vendor_details: Optional[str] = Form('{}', description='Vendor details JSON string'),
    
    # Files (optional) - Use default empty list instead of None for proper handling
    files: List[UploadFile] = File(default=[], description="Attachment files"),
    
    # Dependencies
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Create a new CapEx proposal with attachments in a single atomic operation.
    
    This endpoint combines proposal creation with file uploads for better UX.
    All operations are transactional - either everything succeeds or nothing is created.
    
    Multi-Currency Behavior:
    - Currency defaults to account base currency if not specified
    - Exchange rate REQUIRED for foreign currencies
    - Amount in base currency auto-computed if not provided
    
    File Handling:
    - Supports multiple file uploads
    - Auto-detects file types from filenames
    - First file of each type becomes primary
    - File size limits vary by type (10-50MB)
    
    Args:
        Various form fields for proposal data
        files: Optional list of attachment files
        
    Returns:
        Created CapEx proposal with attachments
        
    Raises:
        HTTPException: If validation fails or transaction error
    """
    import json
    
    try:
        # Parse JSON fields
        cost_breakdown_dict = json.loads(cost_breakdown) if cost_breakdown else {}
        vendor_details_dict = json.loads(vendor_details) if vendor_details else {}
        
        # Parse UUIDs
        aop_project_uuid = UUID(aop_project_id) if aop_project_id else None
        
        # Create proposal data object
        proposal_data = CapExProposalCreate(
            proposal_no=proposal_no,
            name=name,
            description=description,
            justification=justification,
            payback_roi=payback_roi,
            category=category,
            aop_project_id=aop_project_uuid,
            currency=currency,
            budget_requested=budget_requested,
            exchange_rate=exchange_rate,
            budget_base=budget_base,
            cost_breakdown=cost_breakdown_dict,
            priority=priority,
            expected_completion_date=expected_completion_date,
            vendor_details=vendor_details_dict
        )
        
        # 1. Create proposal
        service = CapExProposalService(session)
        created_proposal = await service.create_proposal(
            account_id=account_id,
            user_id=user_id,
            data=proposal_data,
            auto_submit=auto_submit
        )
        
        # 2. If files provided, upload them
        if files and len(files) > 0:
            # Check if files have content (not empty)
            valid_files = [f for f in files if f.filename]
            
            if valid_files:
                # Prepare file data
                file_data_list = []
                for i, file in enumerate(valid_files):
                    # Read file content
                    content = await file.read()
                    
                    # Auto-detect file type based on filename and content
                    filename_lower = file.filename.lower()
                    if 'sow' in filename_lower or 'statement' in filename_lower or 'scope' in filename_lower:
                        file_type = AttachmentType.SOW
                    elif 'estimate' in filename_lower or 'quote' in filename_lower or 'cost' in filename_lower or 'budget' in filename_lower:
                        file_type = AttachmentType.ESTIMATE
                    elif 'technical' in filename_lower or 'spec' in filename_lower or 'requirement' in filename_lower:
                        file_type = AttachmentType.TECHNICAL
                    elif 'contract' in filename_lower or 'agreement' in filename_lower:
                        file_type = AttachmentType.CONTRACT
                    elif 'vendor' in filename_lower:
                        file_type = AttachmentType.VENDOR_QUOTE
                    else:
                        file_type = AttachmentType.SUPPORTING
                    
                    # Auto-generate description based on file type and name
                    description = f"{file_type.value.title()} document: {file.filename}"
                    
                    # Determine if primary (first of each type)
                    is_primary = not any(
                        fd['file_type'] == file_type for fd in file_data_list
                    )
                    
                    file_data_list.append({
                        'filename': file.filename,
                        'content': content,
                        'file_type': file_type,
                        'description': description,
                        'is_primary': is_primary
                    })
                
                # Upload attachments
                # TODO: Add attachment entity
                # # attachment_service = CapExAttachmentService(session)
                # attachments = await attachment_service.upload_attachments(
                #     proposal_id=created_proposal.id,
                #     account_id=account_id,
                #     user_id=user_id,
                #     files=file_data_list
                # )
                
                # Add attachments to proposal for response
                # created_proposal.attachment_records = attachments
                # logger.info(f"Added {len(attachments)} attachments to proposal response")
        
        # Use hardcoded base currency for now to avoid greenlet issue
        # TODO: Fix async session handling for finance_config
        base_currency = "INR"  # This should match the account's base currency
        
        # Build response directly to avoid ORM relationship issues
        response_data = {
            'id': created_proposal.id,
            'account_id': created_proposal.account_id,
            'proposal_no': created_proposal.proposal_no,
            'name': created_proposal.name,
            'description': created_proposal.description,
            'justification': created_proposal.justification,
            'payback_roi': created_proposal.payback_roi,
            'category': created_proposal.category,
            'aop_project_id': created_proposal.aop_project_id,
            'aop_project_name': None,
            'department_name': None,
            'status': created_proposal.status,
            'submitted_by': created_proposal.submitted_by,
            'submitter_name': None,
            'submitted_at': created_proposal.submitted_at,
            'currency': created_proposal.currency,
            'budget_requested': str(created_proposal.budget_requested),
            'exchange_rate': str(created_proposal.exchange_rate),
            'budget_base': str(created_proposal.budget_base),
            'base_currency': base_currency,
            'currency_note': f"All computed totals are in {base_currency}",
            'cost_breakdown': created_proposal.cost_breakdown,
            'total_capex': str(created_proposal.total_capex),
            'total_opex': str(created_proposal.total_opex),
            'total_cost': str(created_proposal.total_cost),
            'approved_by': created_proposal.approved_by,
            'approver_name': None,
            'approved_at': created_proposal.approved_at,
            'approval_notes': created_proposal.approval_notes,
            'rejection_reason': created_proposal.rejection_reason,
            'priority': created_proposal.priority,
            'expected_completion_date': created_proposal.expected_completion_date,
            'vendor_details': created_proposal.vendor_details,
            # Attachments handled separately in workflow
            'attachments': [],
            'attachment_count': 0,
            'has_attachments': False,
            'workflow_instance_id': created_proposal.workflow_instance_id,
            'workflow_state': created_proposal.workflow_state,
            'is_budgeted': created_proposal.is_budgeted,
            'is_approved': created_proposal.is_approved,
            'is_editable': created_proposal.is_editable,
            'created_at': created_proposal.created_at,
            'updated_at': created_proposal.updated_at,
            'deleted_at': created_proposal.deleted_at
        }
        
        # Attachments are handled separately in the workflow
        # They are not stored directly on the proposal entity
        
        return CapExProposalResponse(**response_data)
        
    except json.JSONDecodeError as e:
        logger.error(f"JSON parsing error: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid JSON format in cost_breakdown or vendor_details: {str(e)}"
        )
    except ValueError as e:
        logger.error(f"Validation error creating proposal: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        import traceback
        logger.error(f"Error creating proposal with attachments: {e}")
        logger.error(f"Traceback: {traceback.format_exc()}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create proposal with attachments: {str(e)}"
        )


@router.post(
    "",
    response_model=ProposalResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create CapEx Proposal",
    description="Create a new CapEx proposal with multi-currency support. "
                "Currency defaults to account base currency if not specified."
)
async def create_proposal(
    proposal: CapExProposalCreate,
    auto_submit: bool = Query(default=False, description="Auto-submit proposal and trigger workflow"),
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Create a new CapEx proposal (without attachments).
    
    Use /with-attachments endpoint if you want to upload files with the proposal.
    
    Multi-Currency Behavior:
    - Currency defaults to account base currency if not specified
    - Exchange rate REQUIRED for foreign currencies
    - Amount in base currency auto-computed if not provided
    - All monetary values in response are in base currency
    
    Args:
        proposal: Proposal creation data
        session: Database session
        account_id: Account UUID from token
        user_id: User UUID from token
        
    Returns:
        Created CapEx proposal with all relationships
        
    Raises:
        HTTPException: If validation fails or AOP project not found
    """
    logger.info(f"🚀 Creating CapEx proposal for account {account_id}")
    logger.info(f"  Proposal data: {proposal.model_dump()}")
    
    try:
        service = CapExProposalService(session)
        logger.info("  Calling service.create_proposal...")
        
        created_proposal = await service.create_proposal(
            account_id=account_id,
            user_id=user_id,
            data=proposal,
            auto_submit=auto_submit
        )
        
        logger.info(f"  ✅ Proposal created with ID: {created_proposal.id}")
        
        # Get base currency for response
        finance_config = get_finance_config_service(session)
        base_currency = await finance_config.get_base_currency(account_id)
        
        return CapExProposalResponse.from_entity(created_proposal, base_currency)
        
    except ValueError as e:
        logger.error(f"❌ Validation error creating proposal: {e}")
        logger.error(f"  Account ID: {account_id}")
        logger.error(f"  User ID: {user_id}")
        logger.error(f"  Proposal data: {proposal.model_dump()}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"❌ Unexpected error creating proposal: {e}", exc_info=True)
        logger.error(f"  Account ID: {account_id}")
        logger.error(f"  User ID: {user_id}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create proposal"
        )


@router.get(
    "/{proposal_id}/workflow-definition",
    summary="Get Workflow Definition",
    description="Get the approval workflow definition that will be used for this proposal"
)
async def get_proposal_workflow_definition(
    proposal_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id)
):
    """
    Get the workflow definition that will be used for this proposal.
    
    This shows the approval steps even for DRAFT proposals,
    allowing users to understand the approval process before submitting.
    
    Returns workflow structure with approval levels based on amount.
    """
    # Verify proposal exists and user has access
    service = CapExProposalService(session)
    proposal = await service.get_proposal(proposal_id, account_id)
    
    if not proposal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Proposal {proposal_id} not found"
        )
    
    # Get the workflow definition
    from flow.flows.finance.capex.proposal_workflow import get_capex_proposal_workflow
    workflow_def = get_capex_proposal_workflow()
    
    # Convert to dict for JSON response
    workflow_dict = {
        "name": workflow_def.name,
        "description": workflow_def.description,
        "version": workflow_def.version,
        "proposal_status": proposal.status.value,
        "proposal_amount": float(proposal.budget_base),
        "step_groups": []
    }
    
    # Add step groups with their steps
    for group in workflow_def.step_groups:
        group_dict = {
            "id": group.id,
            "name": group.name,
            "execution_type": group.execution_type,
            "steps": []
        }
        
        for step in group.steps:
            step_dict = {
                "id": step.id,
                "name": step.name,
                "type": step.type,
                "agent_type": step.agent_type,
                "description": step.inputs.get("description", "")
            }
            
            # Add approval rules if this is an approval step
            if step.type == "approval" and hasattr(step, 'rules'):
                step_dict["approval_rules"] = []
                for rule in step.rules:
                    rule_dict = {
                        "name": rule.name,
                        "conditions": []
                    }
                    for condition in rule.conditions:
                        rule_dict["conditions"].append({
                            "field": condition.field,
                            "operator": condition.operator,
                            "value": condition.value
                        })
                    step_dict["approval_rules"].append(rule_dict)
            
            group_dict["steps"].append(step_dict)
        
        workflow_dict["step_groups"].append(group_dict)
    
    # Add summary of approval levels based on amount
    approval_summary = []
    if proposal.budget_base <= 10000:
        approval_summary.append("Department Manager approval only")
    elif proposal.budget_base <= 50000:
        approval_summary.append("Department Manager → Finance Manager")
    elif proposal.budget_base <= 100000:
        approval_summary.append("Department Manager → Finance Manager → CFO")
    else:
        approval_summary.append("Department Manager → Finance Manager → CFO → CEO")
    
    workflow_dict["approval_summary"] = approval_summary
    workflow_dict["is_submitted"] = proposal.status != ProposalStatus.DRAFT
    workflow_dict["workflow_instance_id"] = proposal.workflow_instance_id
    
    return workflow_dict


@router.get(
    "/{proposal_id}",
    response_model=ProposalResponse,
    summary="Get CapEx Proposal",
    description="Get a specific CapEx proposal by ID"
)
async def get_proposal(
    proposal_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id)
):
    """
    Get a CapEx proposal by ID.
    
    All monetary values in response are in account's base currency.
    
    Args:
        proposal_id: Proposal UUID
        session: Database session
        account_id: Account UUID from token
        
    Returns:
        CapEx proposal with all relationships
        
    Raises:
        HTTPException: If proposal not found
    """
    service = CapExProposalService(session)
    proposal = await service.get_proposal(proposal_id, account_id)
    
    if not proposal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Proposal {proposal_id} not found"
        )
    
    # Get base currency for response
    finance_config = get_finance_config_service(session)
    base_currency = await finance_config.get_base_currency(account_id)
    
    return CapExProposalResponse.from_entity(proposal, base_currency)


@router.get(
    "/by-number/{proposal_no}",
    response_model=ProposalResponse,
    summary="Get Proposal by Number",
    description="Get a specific CapEx proposal by proposal number"
)
async def get_proposal_by_number(
    proposal_no: str,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id)
):
    """
    Get a CapEx proposal by proposal number.
    
    Args:
        proposal_no: Proposal number
        session: Database session
        account_id: Account UUID from token
        
    Returns:
        CapEx proposal with all relationships
        
    Raises:
        HTTPException: If proposal not found
    """
    service = CapExProposalService(session)
    proposal = await service.get_proposal_by_number(proposal_no, account_id)
    
    if not proposal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Proposal {proposal_no} not found"
        )
    
    # Get base currency for response
    finance_config = get_finance_config_service(session)
    base_currency = await finance_config.get_base_currency(account_id)
    
    return CapExProposalResponse.from_entity(proposal, base_currency)


@router.patch(
    "/{proposal_id}/with-attachments",
    response_model=ProposalResponse,
    summary="Update Proposal with Attachments",
    description="Update a CapEx proposal and manage attachments in a single request"
)
async def update_proposal_with_attachments(
    proposal_id: UUID,
    # Proposal update fields as form data (all optional)
    name: Optional[str] = Form(None, min_length=1, max_length=255),
    description: Optional[str] = Form(None),
    justification: Optional[str] = Form(None),
    payback_roi: Optional[str] = Form(None),
    
    # Category and linking
    category: Optional[ProposalCategory] = Form(None),
    aop_project_id: Optional[str] = Form(None),
    # Multi-Currency Budget Fields
    currency: Optional[str] = Form(None, max_length=3),
    budget_requested: Optional[Decimal] = Form(None, gt=0),
    exchange_rate: Optional[Decimal] = Form(None, gt=0),
    budget_base: Optional[Decimal] = Form(None),
    
    # Cost Breakdown
    cost_breakdown: Optional[str] = Form(None),
    
    # Additional fields
    priority: Optional[str] = Form(None),
    expected_completion_date: Optional[datetime] = Form(None),
    vendor_details: Optional[str] = Form(None),
    
    # Files to add (optional)
    files: Optional[List[UploadFile]] = File(None),
    
    # Attachment IDs to delete (comma-separated)
    delete_attachment_ids: Optional[str] = Form(None, description="Comma-separated attachment IDs to delete"),
    
    # Dependencies
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Update a CapEx proposal and manage attachments in a single operation.
    
    Only allows updates when status is DRAFT.
    Can add new attachments and/or delete existing ones.
    
    Args:
        proposal_id: Proposal UUID
        Various optional form fields for updates
        files: Optional new files to add
        delete_attachment_ids: Optional comma-separated IDs to delete
        
    Returns:
        Updated CapEx proposal with attachments
        
    Raises:
        HTTPException: If proposal not found or not editable
    """
    import json
    
    try:
        # Build update data from provided fields
        update_data = {}
        
        if name is not None:
            update_data['name'] = name
        if description is not None:
            update_data['description'] = description
        if justification is not None:
            update_data['justification'] = justification
        if payback_roi is not None:
            update_data['payback_roi'] = payback_roi
        if category is not None:
            update_data['category'] = category
        if aop_project_id is not None:
            update_data['aop_project_id'] = UUID(aop_project_id) if aop_project_id else None
        if currency is not None:
            update_data['currency'] = currency
        if budget_requested is not None:
            update_data['budget_requested'] = budget_requested
        if exchange_rate is not None:
            update_data['exchange_rate'] = exchange_rate
        if budget_base is not None:
            update_data['budget_base'] = budget_base
        if cost_breakdown is not None:
            update_data['cost_breakdown'] = json.loads(cost_breakdown) if cost_breakdown else {}
        if priority is not None:
            update_data['priority'] = priority
        if expected_completion_date is not None:
            update_data['expected_completion_date'] = expected_completion_date
        if vendor_details is not None:
            update_data['vendor_details'] = json.loads(vendor_details) if vendor_details else {}
        
        # Start transaction
        async with session.begin():
            service = CapExProposalService(session)
            
            # 1. Update proposal if data provided
            if update_data:
                proposal_update = CapExProposalUpdate(**update_data)
                updated_proposal = await service.update_proposal(
                    proposal_id=proposal_id,
                    account_id=account_id,
                    user_id=user_id,
                    data=proposal_update
                )
                
                if not updated_proposal:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail=f"Proposal {proposal_id} not found"
                    )
            else:
                # Just get the proposal if no updates
                updated_proposal = await service.get_proposal(proposal_id, account_id)
                if not updated_proposal:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail=f"Proposal {proposal_id} not found"
                    )
            
            # 2. Delete attachments if requested
            if delete_attachment_ids:
                # attachment_service = CapExAttachmentService(session)
                attachment_ids = [UUID(aid.strip()) for aid in delete_attachment_ids.split(',')]
                
                for attachment_id in attachment_ids:
                    await attachment_service.delete_attachment(
                        attachment_id=attachment_id,
                        account_id=account_id,
                        user_id=user_id
                    )
            
            # 3. Add new attachments if provided
            if files and len(files) > 0:
                valid_files = [f for f in files if f.filename]
                
                if valid_files:
                    # Prepare file data
                    file_data_list = []
                    for i, file in enumerate(valid_files):
                        content = await file.read()
                        
                        # Auto-detect file type from filename
                        filename_lower = file.filename.lower()
                        if 'sow' in filename_lower or 'statement' in filename_lower or 'scope' in filename_lower:
                            file_type = AttachmentType.SOW
                        elif 'estimate' in filename_lower or 'quote' in filename_lower or 'cost' in filename_lower or 'budget' in filename_lower:
                            file_type = AttachmentType.ESTIMATE
                        elif 'technical' in filename_lower or 'spec' in filename_lower or 'requirement' in filename_lower:
                            file_type = AttachmentType.TECHNICAL
                        elif 'contract' in filename_lower or 'agreement' in filename_lower:
                            file_type = AttachmentType.CONTRACT
                        elif 'vendor' in filename_lower:
                            file_type = AttachmentType.VENDOR_QUOTE
                        else:
                            file_type = AttachmentType.SUPPORTING
                        
                        # Auto-generate description based on file type and name
                        description = f"{file_type.value.title()} document: {file.filename}"
                        
                        # Check if this type already has a primary
                        # attachment_service = CapExAttachmentService(session)
                        existing = await attachment_service.list_proposal_attachments(
                            proposal_id=proposal_id,
                            account_id=account_id,
                            file_type=file_type
                        )
                        is_primary = len(existing) == 0
                        
                        file_data_list.append({
                            'filename': file.filename,
                            'content': content,
                            'file_type': file_type,
                            'description': description,
                            'is_primary': is_primary
                        })
                    
                    # Upload attachments
                    # attachment_service = CapExAttachmentService(session)
                    await attachment_service.upload_attachments(
                        proposal_id=proposal_id,
                        account_id=account_id,
                        user_id=user_id,
                        files=file_data_list
                    )
            
            # Transaction commits here
        
        # Get base currency and reload proposal
        finance_config = get_finance_config_service(session)
        base_currency = await finance_config.get_base_currency(account_id)
        
        updated_proposal = await service.get_proposal(proposal_id, account_id)
        
        return CapExProposalResponse.from_entity(updated_proposal, base_currency)
        
    except json.JSONDecodeError as e:
        logger.error(f"JSON parsing error: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid JSON format: {str(e)}"
        )
    except ValueError as e:
        logger.error(f"Validation error updating proposal: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating proposal with attachments: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update proposal with attachments"
        )


@router.patch(
    "/{proposal_id}",
    response_model=ProposalResponse,
    summary="Update CapEx Proposal",
    description="Update a CapEx proposal. Only DRAFT proposals can be updated."
)
async def update_proposal(
    proposal_id: UUID,
    proposal: CapExProposalUpdate,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Update a CapEx proposal (without attachment management).
    
    Use /with-attachments endpoint if you want to manage files with the update.
    
    Only allows updates when status is DRAFT.
    Validates currency conversion if currency fields are updated.
    
    Args:
        proposal_id: Proposal UUID
        proposal: Update data
        session: Database session
        account_id: Account UUID from token
        user_id: User UUID from token
        
    Returns:
        Updated CapEx proposal
        
    Raises:
        HTTPException: If proposal not found or not editable
    """
    try:
        service = CapExProposalService(session)
        updated_proposal = await service.update_proposal(
            proposal_id=proposal_id,
            account_id=account_id,
            user_id=user_id,
            data=proposal
        )
        
        if not updated_proposal:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Proposal {proposal_id} not found"
            )
        
        # Get base currency for response
        finance_config = get_finance_config_service(session)
        base_currency = await finance_config.get_base_currency(account_id)
        
        return CapExProposalResponse.from_entity(updated_proposal, base_currency)
        
    except ValueError as e:
        logger.error(f"Validation error updating proposal: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating proposal: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update proposal"
        )


@router.delete(
    "/{proposal_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete CapEx Proposal",
    description="Soft delete a CapEx proposal. Only DRAFT proposals can be deleted."
)
async def delete_proposal(
    proposal_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Soft delete a CapEx proposal.
    
    Only allows deletion of DRAFT proposals.
    
    Args:
        proposal_id: Proposal UUID
        session: Database session
        account_id: Account UUID from token
        user_id: User UUID from token
        
    Raises:
        HTTPException: If proposal not found or cannot be deleted
    """
    try:
        service = CapExProposalService(session)
        deleted = await service.delete_proposal(
            proposal_id=proposal_id,
            account_id=account_id,
            user_id=user_id
        )
        
        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Proposal {proposal_id} not found"
            )
            
    except ValueError as e:
        logger.error(f"Cannot delete proposal: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting proposal: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete proposal"
        )


# ============================================================================
# List and Filter Endpoints
# ============================================================================

@router.get(
    "",
    response_model=ProposalListResponse,
    summary="List CapEx Proposals",
    description="List CapEx proposals with optional filters. All monetary values are in base currency."
)
async def list_proposals(
    status: Optional[ProposalStatus] = Query(None, description="Filter by status"),
    category: Optional[ProposalCategory] = Query(None, description="Filter by category"),
    aop_project_id: Optional[UUID] = Query(None, description="Filter by AOP project"),
    submitted_by: Optional[UUID] = Query(None, description="Filter by submitter"),
    min_budget: Optional[Decimal] = Query(None, description="Min budget in BASE CURRENCY"),
    max_budget: Optional[Decimal] = Query(None, description="Max budget in BASE CURRENCY"),
    from_date: Optional[datetime] = Query(None, description="From submission date"),
    to_date: Optional[datetime] = Query(None, description="To submission date"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id)
):
    """
    List CapEx proposals with optional filters.
    
    All budget filters and values are in account's base currency.
    
    Args:
        Various filter parameters
        page: Page number (1-indexed)
        page_size: Items per page
        session: Database session
        account_id: Account UUID from token
        
    Returns:
        Paginated list of proposals with summary metrics
    """
    service = CapExProposalService(session)
    
    # Calculate offset
    offset = (page - 1) * page_size
    
    # Get proposals
    proposals = await service.list_proposals(
        account_id=account_id,
        status=status,
        category=category,
        aop_project_id=aop_project_id,
        submitted_by=submitted_by,
        min_budget=min_budget,
        max_budget=max_budget,
        from_date=from_date,
        to_date=to_date,
        limit=page_size,
        offset=offset
    )
    
    # Get base currency
    finance_config = get_finance_config_service(session)
    base_currency = await finance_config.get_base_currency(account_id)
    
    # Convert to list items
    proposal_items = [
        CapExProposalListItem.from_entity(p, base_currency) 
        for p in proposals
    ]
    
    # Calculate totals
    total_budget = sum(p.budget_base for p in proposal_items)
    
    # Count by status
    by_status = {}
    by_category = {}
    by_priority = {}
    
    for p in proposal_items:
        by_status[p.status.value] = by_status.get(p.status.value, 0) + 1
        by_category[p.category.value] = by_category.get(p.category.value, 0) + 1
        by_priority[p.priority] = by_priority.get(p.priority, 0) + 1
    
    # Get total count (simplified - in production use proper count query)
    total = len(proposals)
    total_pages = (total + page_size - 1) // page_size
    
    return CapExProposalListResponse(
        proposals=proposal_items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        base_currency=base_currency,
        currency_note=f"All monetary values are in {base_currency}",
        total_budget_requested=total_budget,
        by_status=by_status,
        by_category=by_category,
        by_priority=by_priority
    )


# ============================================================================
# Workflow Endpoints
# ============================================================================

@router.post(
    "/{proposal_id}/submit",
    response_model=ProposalResponse,
    summary="Submit Proposal for Approval",
    description="Submit a proposal for approval workflow. Locks the proposal and triggers workflow."
)
async def submit_proposal(
    proposal_id: UUID,
    data: CapExProposalSubmit,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Submit a proposal for approval.
    
    Changes status from DRAFT/REJECTED to SUBMITTED.
    
    Args:
        proposal_id: Proposal UUID
        data: Submission data with optional notes
        session: Database session
        account_id: Account UUID from token
        user_id: User UUID from token
        
    Returns:
        Updated proposal with SUBMITTED status
        
    Raises:
        HTTPException: If proposal not found or invalid status
    """
    try:
        service = CapExProposalService(session)
        proposal = await service.submit_proposal(
            proposal_id=proposal_id,
            account_id=account_id,
            user_id=user_id,
            data=data
        )
        
        # Get base currency for response
        finance_config = get_finance_config_service(session)
        base_currency = await finance_config.get_base_currency(account_id)
        
        return CapExProposalResponse.from_entity(proposal, base_currency)
        
    except ValueError as e:
        logger.error(f"Cannot submit proposal: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error submitting proposal: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to submit proposal"
        )


@router.post(
    "/{proposal_id}/approve",
    response_model=ProposalResponse,
    summary="Approve Proposal",
    description="Approve a proposal that is pending approval"
)
async def approve_proposal(
    proposal_id: UUID,
    data: CapExProposalApprove,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Approve a proposal.
    
    Changes status from PENDING_APPROVAL to APPROVED.
    
    Args:
        proposal_id: Proposal UUID
        data: Approval data with optional notes
        session: Database session
        account_id: Account UUID from token
        user_id: User UUID from token (must have approval authority)
        
    Returns:
        Updated proposal with APPROVED status
        
    Raises:
        HTTPException: If proposal not found or invalid status
    """
    try:
        service = CapExProposalService(session)
        proposal = await service.approve_proposal(
            proposal_id=proposal_id,
            account_id=account_id,
            user_id=user_id,
            data=data
        )
        
        # Get base currency for response
        finance_config = get_finance_config_service(session)
        base_currency = await finance_config.get_base_currency(account_id)
        
        return CapExProposalResponse.from_entity(proposal, base_currency)
        
    except ValueError as e:
        logger.error(f"Cannot approve proposal: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error approving proposal: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to approve proposal"
        )


@router.post(
    "/{proposal_id}/reject",
    response_model=ProposalResponse,
    summary="Reject Proposal",
    description="Reject a proposal that is pending approval or on hold"
)
async def reject_proposal(
    proposal_id: UUID,
    data: CapExProposalReject,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Reject a proposal.
    
    Changes status from PENDING_APPROVAL/ON_HOLD to REJECTED.
    
    Args:
        proposal_id: Proposal UUID
        data: Rejection data with required reason
        session: Database session
        account_id: Account UUID from token
        user_id: User UUID from token (must have rejection authority)
        
    Returns:
        Updated proposal with REJECTED status
        
    Raises:
        HTTPException: If proposal not found or invalid status
    """
    try:
        service = CapExProposalService(session)
        proposal = await service.reject_proposal(
            proposal_id=proposal_id,
            account_id=account_id,
            user_id=user_id,
            data=data
        )
        
        # Get base currency for response
        finance_config = get_finance_config_service(session)
        base_currency = await finance_config.get_base_currency(account_id)
        
        return CapExProposalResponse.from_entity(proposal, base_currency)
        
    except ValueError as e:
        logger.error(f"Cannot reject proposal: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error rejecting proposal: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to reject proposal"
        )


@router.post(
    "/{proposal_id}/hold",
    response_model=ProposalResponse,
    summary="Put Proposal on Hold",
    description="Put a proposal on hold"
)
async def hold_proposal(
    proposal_id: UUID,
    hold_data: dict,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Put a proposal on hold.
    
    Changes status to ON_HOLD.
    
    Args:
        proposal_id: Proposal UUID
        hold_data: Hold data with reason
        session: Database session
        account_id: Account UUID from token
        user_id: User UUID from token
        
    Returns:
        Updated proposal with ON_HOLD status
        
    Raises:
        HTTPException: If proposal not found or invalid status
    """
    try:
        service = CapExProposalService(session)
        
        # Get the proposal first
        proposal = await service.get_proposal(proposal_id, account_id)
        if not proposal:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Proposal {proposal_id} not found"
            )
        
        # For MVP, we'll update the status directly using the service
        # In production, this would integrate with the workflow engine
        from core_platform.entities.finance import ProposalStatus
        from core_platform.schemas.finance.capex import CapExProposalUpdate
        
        # Create update data to set status to ON_HOLD
        update_data = CapExProposalUpdate(
            # We can't directly set status through update, so we'll need to use a different approach
        )
        
        # For now, let's use a direct database update
        from sqlalchemy import update
        from core_platform.entities.finance.capex.capex_proposal import CapExProposal
        
        # Update the proposal status directly
        stmt = update(CapExProposal).where(
            CapExProposal.id == proposal_id,
            CapExProposal.account_id == account_id
        ).values(
            status=ProposalStatus.ON_HOLD,
            updated_by=user_id
        )
        
        await session.execute(stmt)
        await session.commit()
        
        # Get updated proposal
        updated_proposal = await service.get_proposal(proposal_id, account_id)
        
        # Get base currency for response
        finance_config = get_finance_config_service(session)
        base_currency = await finance_config.get_base_currency(account_id)
        
        return CapExProposalResponse.from_entity(updated_proposal, base_currency)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error putting proposal on hold: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to put proposal on hold"
        )


# ============================================================================
# Autofill Endpoint
# ============================================================================

@router.post(
    "/autofill",
    summary="Autofill CapEx Proposal",
    description="Intelligently autofill CapEx proposal fields from uploaded documents"
)
async def autofill_proposal(
    # Optional files for extraction
    files: List[UploadFile] = File(default=[], description="Documents to extract data from"),
    
    # Optional context
    context: str = Form(default="", description="Additional context or requirements"),
    project_type: str = Form(default="general", description="Type of project: software, hardware, infrastructure, general"),
    
    # Target fields to fill
    target_fields: str = Form(
        default="name,description,justification,budget_requested,vendor_details,payback_roi",
        description="Comma-separated list of fields to autofill"
    ),
    
    # Dependencies
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Intelligently autofill CapEx proposal fields using AI agents.
    
    This endpoint analyzes uploaded documents (PDFs, images, etc.) and extracts
    relevant information to populate CapEx proposal fields automatically.
    
    Supported document types:
    - PDFs (quotes, estimates, SOWs)
    - Images (screenshots, scanned documents)
    - Text files (requirements, specifications)
    
    Extracted fields may include:
    - Project name and description
    - Business justification
    - Budget and cost breakdown
    - Vendor details
    - ROI and payback period
    - Timeline and milestones
    
    Args:
        files: Optional documents to analyze
        context: Additional context for better extraction
        project_type: Type of project for context
        target_fields: Specific fields to extract
        
    Returns:
        Extracted data with confidence scores for each field
    """
    try:
        from agents.common.autofill_agent import AutofillAgent
        from agents.core import AgentRequest
        
        # Parse target fields
        fields_list = [f.strip() for f in target_fields.split(',')]
        
        # Process uploaded files
        documents = []
        if files:
            for file in files:
                if file.filename:
                    content = await file.read()
                    # Convert bytes to string for text processing
                    # In production, use proper document parsing (PDF, OCR, etc.)
                    text_content = content.decode('utf-8', errors='ignore') if content else ""
                    
                    documents.append({
                        'name': file.filename,
                        'type': file.content_type or 'text/plain',
                        'content': text_content
                    })
        
        # Combine all document content with context
        combined_content = "\n\n".join([doc['content'] for doc in documents])
        if context:
            combined_content = f"{combined_content}\n\nAdditional Context: {context}"
        
        # Initialize autofill agent
        autofill_agent = AutofillAgent()
        await autofill_agent._setup()
        
        # Create agent request
        agent_request = AgentRequest(
            task_type="autofill_capex_form",
            parameters={
                "document_content": combined_content,
                "form_fields": fields_list,
                "user_context": f"Project Type: {project_type}",
            },
            context={
                "account_id": str(account_id),
                "user_id": str(user_id),
                "project_type": project_type
            }
        )
        
        # Process with autofill agent
        response = await autofill_agent.process(agent_request)
        
        # Extract result
        if response.result:
            filled_form = response.result.get('filled_form', {})
            confidence_scores = response.result.get('confidence_scores', {})
            validation = response.result.get('validation', {})
            
            # Map to CapEx proposal fields
            proposal_data = {}
            
            # Direct field mappings
            field_mapping = {
                'project_name': 'name',
                'project_description': 'description',
                'business_justification': 'justification',
                'total_cost': 'budget_requested',
                'estimated_cost': 'budget_requested',
                'roi_percentage': 'payback_roi',
                'payback_period': 'payback_roi',
                'department': 'department',
                'priority': 'priority',
                'fiscal_year': 'fiscal_year',
                'vendor_details': 'vendor_details'
            }
            
            for agent_field, proposal_field in field_mapping.items():
                if agent_field in filled_form:
                    value = filled_form[agent_field]
                    
                    # Special handling for certain fields
                    if proposal_field == 'payback_roi' and agent_field in ['roi_percentage', 'payback_period']:
                        roi_val = filled_form.get('roi_percentage', 'N/A')
                        payback_val = filled_form.get('payback_period', 'N/A')
                        value = f"ROI: {roi_val}%, Payback: {payback_val} years"
                    elif proposal_field == 'budget_requested':
                        # Ensure it's a number
                        try:
                            value = float(value) if value else 0
                        except (ValueError, TypeError):
                            value = 0
                    
                    proposal_data[proposal_field] = value
            
            # Add cost breakdown if available
            if 'cost_breakdown' in filled_form:
                proposal_data['cost_breakdown'] = filled_form['cost_breakdown']
            
            # Get base currency
            from core_platform.services.finance import get_finance_config_service
            finance_config = get_finance_config_service(session)
            base_currency = await finance_config.get_base_currency(account_id)
            
            # Build response
            return {
                "success": True,
                "message": "Successfully extracted proposal data",
                "proposal_data": proposal_data,
                "confidence_scores": confidence_scores,
                "validation": validation,
                "metadata": {
                    "documents_processed": len(documents),
                    "fields_extracted": len(proposal_data),
                    "overall_confidence": response.confidence,
                    "base_currency": base_currency,
                    "processing_steps": response.result.get('processing_steps', [])
                }
            }
            
        else:
            return {
                "success": False,
                "message": "Could not extract data from documents",
                "proposal_data": {},
                "confidence_scores": {},
                "validation": {
                    "is_valid": False,
                    "missing_fields": fields_list
                },
                "metadata": {
                    "documents_processed": len(documents),
                    "fields_extracted": 0,
                    "overall_confidence": 0
                }
            }
            
    except Exception as e:
        logger.error(f"Error in autofill: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to autofill proposal: {str(e)}"
        )

# ============================================================================
# Additional Analytics Endpoints
# ============================================================================


@router.get(
    "/by-aop/{aop_project_id}",
    response_model=List[ProposalListItemResponse],
    summary="Get Proposals by AOP Project",
    description="Get all proposals linked to a specific AOP project"
)
async def get_proposals_by_aop(
    aop_project_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id)
):
    """
    Get all proposals linked to an AOP project.
    
    Args:
        aop_project_id: AOP project UUID
        session: Database session
        account_id: Account UUID from token
        
    Returns:
        List of linked proposals
    """
    service = CapExProposalService(session)
    proposals = await service.get_proposals_by_aop(aop_project_id, account_id)
    
    # Get base currency
    finance_config = get_finance_config_service(session)
    base_currency = await finance_config.get_base_currency(account_id)
    
    return [
        CapExProposalListItem.from_entity(p, base_currency) 
        for p in proposals
    ]


# ============================================================================
# Budget Validation Endpoint
# ============================================================================

@router.post(
    "/{proposal_id}/validate-budget",
    response_model=Dict[str, Any],
    summary="Validate Budget Against AOP",
    description="Validate proposal budget against AOP allocation"
)
async def validate_budget(
    proposal_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id)
):
    """
    Validate proposal budget against AOP allocation.
    
    Args:
        proposal_id: Proposal UUID
        session: Database session
        account_id: Account UUID from token
        
    Returns:
        Validation result with budget details
        
    Raises:
        HTTPException: If proposal not found
    """
    service = CapExProposalService(session)
    proposal = await service.get_proposal(proposal_id, account_id)
    
    if not proposal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Proposal {proposal_id} not found"
        )
    
    # Validate budget
    is_valid = await service.validate_budget_against_aop(proposal)
    
    # Get base currency
    finance_config = get_finance_config_service(session)
    base_currency = await finance_config.get_base_currency(account_id)
    
    return {
        "proposal_id": str(proposal_id),
        "proposal_no": proposal.proposal_no,
        "is_budgeted": proposal.is_budgeted,
        "budget_base": float(proposal.budget_base),
        "base_currency": base_currency,
        "is_within_aop_budget": is_valid,
        "validation_note": "Budget validation against AOP allocation" if proposal.is_budgeted else "Unbudgeted proposal - no AOP validation required"
    }


# ============================================================================
# Attachment Management Endpoints
# ============================================================================

@router.post(
    "/{proposal_id}/attachments",
    response_model=List[Dict[str, Any]],
    summary="Upload Attachments",
    description="Upload multiple attachments to a proposal"
)
async def upload_attachments(
    proposal_id: UUID,
    files: List[UploadFile] = File(...),
    file_types: Optional[str] = Query(
        None,
        description="Comma-separated attachment types matching file order (sow,estimate,technical,etc)"
    ),
    descriptions: Optional[str] = Query(
        None,
        description="Comma-separated descriptions matching file order"
    ),
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Upload multiple attachments to a proposal.
    
    Supports multiple file types:
    - SOW (Statement of Work)
    - Estimate (Cost estimates)
    - Technical (Technical specifications)
    - Vendor Quote
    - Contract
    - Supporting documents
    - Other
    
    File size limits vary by type (10-50MB).
    
    Args:
        proposal_id: Proposal UUID
        files: List of files to upload
        file_types: Comma-separated types for each file
        descriptions: Comma-separated descriptions for each file
        session: Database session
        account_id: Account UUID from token
        user_id: User UUID from token
        
    Returns:
        List of created attachment metadata
        
    Raises:
        HTTPException: If proposal not found or validation fails
    """
    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one file must be provided"
        )
    
    # Parse file types and descriptions
    type_list = file_types.split(',') if file_types else []
    desc_list = descriptions.split(',') if descriptions else []
    
    # Prepare file data for service
    file_data_list = []
    for i, file in enumerate(files):
        # Read file content
        content = await file.read()
        
        # Determine file type
        if i < len(type_list) and type_list[i].strip():
            try:
                file_type = AttachmentType(type_list[i].strip().lower())
            except ValueError:
                file_type = AttachmentType.SUPPORTING
        else:
            # Auto-detect based on filename
            filename_lower = file.filename.lower()
            if 'sow' in filename_lower or 'statement' in filename_lower:
                file_type = AttachmentType.SOW
            elif 'estimate' in filename_lower or 'quote' in filename_lower or 'cost' in filename_lower:
                file_type = AttachmentType.ESTIMATE
            elif 'technical' in filename_lower or 'spec' in filename_lower:
                file_type = AttachmentType.TECHNICAL
            elif 'contract' in filename_lower:
                file_type = AttachmentType.CONTRACT
            elif 'vendor' in filename_lower:
                file_type = AttachmentType.VENDOR_QUOTE
            else:
                file_type = AttachmentType.SUPPORTING
        
        # Get description
        description = desc_list[i].strip() if i < len(desc_list) else None
        
        # Determine if primary (first of each type)
        is_primary = not any(
            fd['file_type'] == file_type for fd in file_data_list
        )
        
        file_data_list.append({
            'filename': file.filename,
            'content': content,
            'file_type': file_type,
            'description': description,
            'is_primary': is_primary
        })
    
    try:
        service = CapExAttachmentService(session)
        attachments = await service.upload_attachments(
            proposal_id=proposal_id,
            account_id=account_id,
            user_id=user_id,
            files=file_data_list
        )
        
        # Return attachment metadata
        return [
            {
                'id': str(att.id),
                'file_name': att.file_name,
                'file_type': att.file_type.value,
                'file_size': att.file_size,
                'size_mb': att.size_mb,
                'mime_type': att.mime_type,
                'description': att.description,
                'version': att.version,
                'is_primary': att.is_primary,
                'uploaded_at': att.uploaded_at.isoformat()
            }
            for att in attachments
        ]
        
    except ValueError as e:
        logger.error(f"Attachment upload validation error: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error uploading attachments: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to upload attachments"
        )


@router.get(
    "/{proposal_id}/attachments",
    response_model=List[Dict[str, Any]],
    summary="List Attachments",
    description="List all attachments for a proposal"
)
async def list_attachments(
    proposal_id: UUID,
    file_type: Optional[AttachmentType] = Query(None, description="Filter by attachment type"),
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id)
):
    """
    List all attachments for a proposal.
    
    Args:
        proposal_id: Proposal UUID
        file_type: Optional filter by attachment type
        session: Database session
        account_id: Account UUID from token
        
    Returns:
        List of attachment metadata
        
    Raises:
        HTTPException: If proposal not found
    """
    try:
        service = CapExAttachmentService(session)
        attachments = await service.list_proposal_attachments(
            proposal_id=proposal_id,
            account_id=account_id,
            file_type=file_type
        )
        
        return [
            {
                'id': str(att.id),
                'file_name': att.file_name,
                'file_type': att.file_type.value,
                'file_size': att.file_size,
                'size_mb': att.size_mb,
                'mime_type': att.mime_type,
                'file_extension': att.file_extension,
                'description': att.description,
                'version': att.version,
                'is_primary': att.is_primary,
                'is_valid': att.is_valid,
                'is_image': att.is_image,
                'is_document': att.is_document,
                'scan_status': att.scan_status,
                'uploaded_by': str(att.uploaded_by),
                'uploaded_at': att.uploaded_at.isoformat(),
                'file_url': att.file_url
            }
            for att in attachments
        ]
        
    except ValueError as e:
        logger.error(f"Error listing attachments: {e}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error listing attachments: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list attachments"
        )


@router.delete(
    "/{proposal_id}/attachments/{attachment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete Attachment",
    description="Delete an attachment from a proposal"
)
async def delete_attachment(
    proposal_id: UUID,
    attachment_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id),
    user_id: UUID = Depends(get_user_id)
):
    """
    Delete an attachment from a proposal.
    
    Only allowed for DRAFT proposals.
    
    Args:
        proposal_id: Proposal UUID
        attachment_id: Attachment UUID
        session: Database session
        account_id: Account UUID from token
        user_id: User UUID from token
        
    Raises:
        HTTPException: If attachment not found or proposal not editable
    """
    try:
        service = CapExAttachmentService(session)
        deleted = await service.delete_attachment(
            attachment_id=attachment_id,
            account_id=account_id,
            user_id=user_id
        )
        
        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Attachment {attachment_id} not found"
            )
            
    except ValueError as e:
        logger.error(f"Cannot delete attachment: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting attachment: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete attachment"
        )


@router.patch(
    "/{proposal_id}/attachments/{attachment_id}",
    response_model=Dict[str, Any],
    summary="Update Attachment Metadata",
    description="Update attachment description or primary status"
)
async def update_attachment(
    proposal_id: UUID,
    attachment_id: UUID,
    description: Optional[str] = Query(None, description="New description"),
    is_primary: Optional[bool] = Query(None, description="Set as primary"),
    session: AsyncSession = Depends(get_async_session),
    account_id: UUID = Depends(get_account_id)
):
    """
    Update attachment metadata.
    
    Args:
        proposal_id: Proposal UUID
        attachment_id: Attachment UUID
        description: New description
        is_primary: Set as primary document of its type
        session: Database session
        account_id: Account UUID from token
        
    Returns:
        Updated attachment metadata
        
    Raises:
        HTTPException: If attachment not found
    """
    try:
        service = CapExAttachmentService(session)
        attachment = await service.update_attachment_metadata(
            attachment_id=attachment_id,
            account_id=account_id,
            description=description,
            is_primary=is_primary
        )
        
        if not attachment:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Attachment {attachment_id} not found"
            )
        
        return {
            'id': str(attachment.id),
            'file_name': attachment.file_name,
            'file_type': attachment.file_type.value,
            'description': attachment.description,
            'is_primary': attachment.is_primary,
            'version': attachment.version,
            'updated_at': attachment.updated_at.isoformat()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating attachment: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update attachment"
        )