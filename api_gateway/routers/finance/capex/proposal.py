"""
CapEx Proposal Router - Clean Version

Simplified CapEx proposal management endpoints.
"""

import logging
from typing import Optional, List
from uuid import UUID
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status, Request, File, UploadFile, Form
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from core_platform.services.finance.capex import CapExProposalService
from api_gateway.dependencies.auth import get_current_user, CurrentUser
from core_platform.services.core.rbac_service import RbacService
from api_gateway.mappers.finance.capex.proposal_mapper import CapExProposalMapper

# Import contracts
from api_gateway.contracts.v1.finance.capex.proposal import (
    CreateProposalRequest,
    UpdateProposalRequest,
    ProposalResponse,
    ProposalListResponse,
    DashboardMetricsResponse
)



logger = logging.getLogger(__name__)
router = APIRouter(prefix="/proposals", tags=["proposals"])

# ============================================================================
# Endpoints
# ============================================================================

@router.get(
    "", 
    response_model=ProposalListResponse,
    summary="List Proposals",
    description="List proposals. Shows department-specific data based on user role."
)
async def list_proposals(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Optional[str] = None,
    category: Optional[str] = None,
    priority: Optional[str] = None,
    workspace_id: Optional[UUID] = None,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """List proposals with filters and pagination."""
    # Check permission
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, role_names, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="proposal.read"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied. {message}"
        )
    
    service = CapExProposalService(session)

    # Status and category are now string literals
    proposal_status = status
    proposal_category = category

    # Calculate offset from page
    offset = (page - 1) * page_size

    # Use provided workspace_id or current user's workspace
    ws_id = workspace_id if workspace_id else current_user.workspace_id
    if not ws_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Workspace ID is required"
        )
    
    # Get complete data from service
    result = await service.list_proposals(
        workspace_id=ws_id,
        status=proposal_status,
        category=proposal_category,
        limit=page_size,
        offset=offset
    )
    
    # Import response models
    from api_gateway.contracts.v1.finance.capex.proposal import ProposalListResponse, ProposalListItemResponse
    
    # Map data to response items using mapper
    items = []
    for proposal_data in result['proposals']:
        items.append(CapExProposalMapper.to_list_item_response(proposal_data))
    
    # Calculate pagination
    total_items = result['total_count']
    total_pages = (total_items + page_size - 1) // page_size if total_items > 0 else 1

    return ProposalListResponse(
        items=items,
        total=total_items,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        has_next=page < total_pages,
        has_prev=page > 1
    )

@router.get("/validate-aop/{aop_project_id}")
async def validate_aop_project(
    aop_project_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Validate if an AOP project exists and is accessible."""
    from core_platform.repositories.finance.capex.aop_project import AOPProjectRepository
    
    aop_repo = AOPProjectRepository(session)
    aop_project = await aop_repo.get_by_id(aop_project_id)
    
    if not aop_project:
        return {
            "valid": False,
            "message": "AOP Project not found",
            "code": "NOT_FOUND"
        }
    
    # Check if it belongs to the user's workspace
    if aop_project.workspace_id != current_user.workspace_id:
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
            "budget_available": float(aop_project.budget_allocated - aop_project.budget_utilized) if aop_project.budget_allocated and aop_project.budget_utilized else float(aop_project.budget_allocated) if aop_project.budget_allocated else 0
        }
    }

@router.get("/dashboard", response_model=DashboardMetricsResponse)
async def get_dashboard_metrics(
    workspace_id: Optional[UUID] = None,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Get dashboard metrics for proposals."""
    # Check permission
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, role_names, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="proposal.read"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied. {message}"
        )
    
    service = CapExProposalService(session)
    metrics = await service.get_dashboard_metrics(current_user.account_id, workspace_id)
    # Direct conversion from metrics to response
    return DashboardMetricsResponse(**metrics)

@router.get("/{proposal_id}", response_model=ProposalResponse)
async def get_proposal(
    proposal_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Get a specific proposal by ID."""
    # Check permission
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, role_names, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="proposal.read"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied. {message}"
        )
    
    service = CapExProposalService(session)
    proposal = await service.get_proposal(proposal_id, current_user.workspace_id)

    if not proposal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proposal not found"
        )

    # Direct conversion from entity to response
    return ProposalResponse.from_entity(proposal)

@router.post("", response_model=ProposalResponse, status_code=status.HTTP_201_CREATED)
async def create_proposal(
    request_body: Request,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Create a new proposal.
    
    This endpoint accepts either:
    1. JSON body directly (Content-Type: application/json)
    2. Multipart form data with 'data' field containing JSON and optional 'files' (Content-Type: multipart/form-data)
    """
    # Check permission
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, role_names, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="proposal.create"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied. {message}"
        )
    
    try:
        import json
        from fastapi import Form, File
        
        # Check content type to determine how to parse the request
        content_type = request_body.headers.get("content-type", "")
        
        files = []
        
        if "multipart/form-data" in content_type:
            # Parse multipart form data
            form_data = await request_body.form()
            
            # Get the JSON data from form field
            data = form_data.get("data")
            if not data:
                # If no data field, try to construct from individual form fields
                # This allows backward compatibility with form-based submissions
                proposal_data = {}
                for key, value in form_data.items():
                    if key != "files" and not hasattr(value, "read"):  # Skip file fields
                        proposal_data[key] = value
                if not proposal_data:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="No proposal data provided"
                    )
            else:
                # Parse JSON from data field
                try:
                    proposal_data = json.loads(data)
                except json.JSONDecodeError as e:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Invalid JSON data: {str(e)}"
                    )
            
            # Get files if any
            for key, value in form_data.items():
                if hasattr(value, "read"):  # It's a file
                    files.append(value)
        else:
            # Parse JSON body directly
            try:
                body = await request_body.body()
                proposal_data = json.loads(body)
            except json.JSONDecodeError as e:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid JSON data: {str(e)}"
                )
        
        # Validate the data using Pydantic model
        try:
            request = CreateProposalRequest(**proposal_data)
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Validation error: {str(e)}"
            )
        
        # Extract values from request object (now validated)
        name = request.name
        description = request.description
        justification = request.justification
        payback_roi = request.payback_roi
        notes_for_approval = request.notes_for_approval
        category = request.category
        aop_project_id = request.aop_project_id
        workspace_id = request.workspace_id
        amount = request.amount
        cost_breakdown = getattr(request, 'cost_breakdown', None)
        priority = request.priority
        expected_completion_date = request.expected_completion_date
        proposal_no = request.proposal_no  # Include proposal_no if provided
        
        # aop_project_id should already be a UUID or None from the contract
        aop_project_uuid = aop_project_id
        
        # workspace_id should already be a UUID or None from the contract
        workspace_uuid = workspace_id if workspace_id else current_user.workspace_id
        
        # expected_completion_date should already be a datetime or None from the contract
        completion_date = expected_completion_date
        
        service = CapExProposalService(session)
        
        # Validate AOP project exists if this is a budgeted proposal
        if category == "budgeted" and aop_project_uuid:
            from core_platform.repositories.finance.capex.aop_project import AOPProjectRepository
            aop_repo = AOPProjectRepository(session)
            aop_project = await aop_repo.get_by_id(aop_project_uuid)
            if not aop_project:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "message": f"AOP Project with ID {aop_project_uuid} not found",
                        "code": "INVALID_AOP_PROJECT",
                        "field": "aop_project_id"
                    }
                )

        # Direct call to service with validated fields
        proposal = await service.create_proposal(
            session=session,
            proposal_no=proposal_no,  # Include proposal_no if provided
            name=name,  # Entity field is 'name' not 'title'
            description=description,
            requested_amount=amount,
            category=category,
            priority=priority,
            justification=justification,
            workspace_id=workspace_uuid,
            created_by=current_user.id,
            aop_project_id=aop_project_uuid,
            payback_roi=payback_roi,
            notes_for_approval=notes_for_approval, 
            expected_completion_date=completion_date,
            cost_breakdown=cost_breakdown  # Include cost_breakdown
        )
        
        # Commit the proposal to ensure it's saved and we have the ID
        await session.commit()
        logger.info(f"Proposal created and committed with ID: {proposal.id}")
        
        # Handle file uploads if provided
        if files and len(files) > 0:
            # Handle both single file and multiple files
            file_list = [files] if not isinstance(files, list) else files
            valid_files = [f for f in file_list if f and f.filename and f.size and f.size > 0]
            
            if valid_files:
                logger.info(f"Processing {len(valid_files)} file uploads")
                # Extract context from the request data if available
                context = proposal_data.get('context', 'Uploaded with proposal creation')
                
                try:
                    # Import attachment service
                    from core_platform.services.finance.capex.attachment_service import AttachmentService
                    attachment_service = AttachmentService(session)
                    
                    uploaded_attachments = []
                    for file in valid_files:
                        try:
                            logger.info(f"Uploading file: {file.filename} ({file.size} bytes)")
                            
                            # Upload the file with context
                            attachment = await attachment_service.upload_attachment(
                                file=file,
                                proposal_id=proposal.id,
                                uploaded_by=current_user.id,
                                account_id=current_user.account_id,
                                workspace_id=current_user.workspace_id,
                                description=context or f"Uploaded with proposal creation",
                                attachment_type="proposal_document"
                            )
                            
                            uploaded_attachments.append(attachment)
                            logger.info(f"File uploaded successfully: {attachment.file_name}")
                            logger.info(f"Attachment ID: {attachment.id}")
                            
                        except Exception as e:
                            logger.error(f"Failed to upload file {file.filename}: {e}")
                            # Continue with other files, don't fail the entire proposal creation
                    
                    # Commit all attachments
                    if uploaded_attachments:
                        await session.commit()
                        logger.info(f"All {len(uploaded_attachments)} attachments committed successfully")
                    
                except Exception as e:
                    logger.error(f"Failed to initialize attachment service: {e}")
                    logger.warning("Proposal created but file uploads failed")
                    # Don't fail the entire proposal creation if attachment service fails
            else:
                logger.info("No valid files to upload")
        else:
            logger.info("No files provided for upload")
        
        # Return the proposal response
        return ProposalResponse.from_entity(proposal)
    except HTTPException:
        # Re-raise HTTP exceptions as-is
        raise
    except Exception as e:
        logger.error(f"Error creating proposal: {str(e)}", exc_info=True)
        
        # Handle specific database errors
        error_str = str(e).lower()
        
        # Foreign key violations
        if "foreign key" in error_str:
            if "aop_project" in error_str:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "message": "The specified AOP Project does not exist",
                        "code": "INVALID_AOP_PROJECT",
                        "field": "aop_project_id",
                        "suggestion": "Please select a valid AOP project or change category to 'unbudgeted'"
                    }
                )
            elif "workspace" in error_str:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "message": "The specified workspace does not exist",
                        "code": "INVALID_WORKSPACE",
                        "field": "workspace_id"
                    }
                )
        
        # Unique constraint violations
        if "unique" in error_str or "duplicate" in error_str:
            if "proposal_no" in error_str:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "message": f"Proposal number '{proposal_no}' already exists",
                        "code": "DUPLICATE_PROPOSAL_NO",
                        "field": "proposal_no",
                        "suggestion": "Leave blank to auto-generate or use a different number"
                    }
                )
        
        # Data type errors
        if "invalid input" in error_str or "data type" in error_str:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": "Invalid data format in one or more fields",
                    "code": "INVALID_DATA_FORMAT",
                    "details": str(e)
                }
            )
        
        # Generic database error
        if "database" in error_str or "sql" in error_str:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={
                    "message": "Database operation failed. Please try again.",
                    "code": "DATABASE_ERROR"
                }
            )
        
        # Fallback for unexpected errors
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to create proposal. Please check your input and try again.",
                "code": "PROPOSAL_CREATION_FAILED",
                "error": str(e) if logger.isEnabledFor(logging.DEBUG) else None
            }
        )

@router.put("/{proposal_id}", response_model=ProposalResponse)
async def update_proposal(
    proposal_id: UUID,
    request: UpdateProposalRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Update an existing proposal (only unlocked draft proposals can be updated)."""
    # Check permission
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, role_names, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="proposal.update"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied. {message}"
        )
    
    service = CapExProposalService(session)

    # Check proposal exists and belongs to workspace
    existing = await service.get_proposal(proposal_id, current_user.workspace_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proposal not found"
        )
    
    # Check if proposal is editable (not locked and in draft status)
    if existing.is_locked:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Proposal is locked and cannot be modified. It may be in approval workflow."
        )
    
    if existing.status not in ['draft', 'returned']:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot update proposal in {existing.status} status. Only draft or returned proposals can be edited."
        )

    # Direct update with request fields
    update_data = {}
    if request.name is not None:
        update_data['name'] = request.name  # Entity field is 'name' not 'title'
    if request.description is not None:
        update_data['description'] = request.description
    if request.amount is not None:
        update_data['amount'] = request.amount  # Entity field is 'amount'
    if request.category is not None:
        update_data['category'] = request.category
    if request.priority is not None:
        update_data['priority'] = request.priority
    if request.justification is not None:
        update_data['justification'] = request.justification
    if request.expected_completion_date is not None:
        update_data['expected_completion_date'] = request.expected_completion_date
    if request.aop_project_id is not None:
        update_data['aop_project_id'] = request.aop_project_id
    if request.department_id is not None:
        update_data['department_id'] = request.department_id

    proposal = await service.update_proposal(
        session=session,
        proposal_id=proposal_id,
        updated_by=current_user.id,
        **update_data
    )

    return ProposalResponse.from_entity(proposal)

@router.delete("/{proposal_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_proposal(
    proposal_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Delete a proposal."""
    # Check permission
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, role_names, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="proposal.delete"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied. {message}"
        )
    
    service = CapExProposalService(session)

    # Check proposal exists and belongs to workspace
    existing = await service.get_proposal(proposal_id, current_user.workspace_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proposal not found"
        )

    # Soft delete or hard delete based on status
    if existing.status != 'draft':
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only draft proposals can be deleted"
        )
    
    # Update status to deleted
    await service.update_proposal(
        session=session,
        proposal_id=proposal_id,
        updated_by=current_user.id,
        status='deleted'
    )

@router.get("/{proposal_id}/is-editable", response_model=dict)
async def check_proposal_editable(
    proposal_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Check if a proposal can be edited."""
    # Check permission
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, role_names, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="proposal.read"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied. {message}"
        )
    
    service = CapExProposalService(session)
    
    # Get the proposal
    proposal = await service.get_proposal(proposal_id, current_user.workspace_id)
    if not proposal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proposal not found"
        )
    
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

@router.post("/{proposal_id}/submit", response_model=ProposalResponse)
async def submit_proposal(
    proposal_id: UUID,
    notes: Optional[str] = None,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Submit a proposal for approval."""
    # Check permission
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, role_names, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="proposal.submit"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied. {message}"
        )
    
    logger.info("="*80)
    logger.info(f"WORKFLOW SUBMISSION START - Proposal: {proposal_id}")
    logger.info(f"User: {current_user.email} (ID: {current_user.id})")
    logger.info(f"Workspace ID: {current_user.workspace_id}")
    logger.info(f"Account ID: {current_user.account_id}")
    logger.info(f"Submission notes: {notes}")
    logger.info("="*80)
    
    service = CapExProposalService(session)

    # Check proposal exists and belongs to workspace
    logger.info(f"[1/6] Fetching proposal {proposal_id}...")
    existing = await service.get_proposal(proposal_id, current_user.workspace_id, session=session)
    if not existing:
        logger.error(f"Proposal {proposal_id} not found for workspace {current_user.workspace_id}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proposal not found"
        )
    
    logger.info(f"✓ Found proposal: {existing.proposal_no}")
    logger.info(f"  - Name: {existing.name}")
    logger.info(f"  - Current status: {existing.status}")
    logger.info(f"  - Amount: {existing.amount}")
    logger.info(f"  - Category: {existing.category}")
    logger.info(f"  - Priority: {existing.priority}")

    # Import required modules
    from flow.flows.finance.capex.capex_default_builder import get_default_capex_workflow
    from uuid import uuid4
    from datetime import datetime, timezone
    from sqlalchemy import select
    from core_platform.entities.workflow import WorkflowDefinition
    from core_platform.entities.workflow.workflow_run import WorkflowRun
    
    # Check if a workflow definition already exists for this workspace
    logger.info(f"[2/6] Checking for existing workflow definition...")
    
    # Determine workflow category based on proposal
    workflow_category = "unbudgeted" if existing.aop_project_id is None else "budgeted"
    logger.info(f"  Proposal has aop_project_id={existing.aop_project_id}, using category: {workflow_category}")
    
    # Check for existing workflow definition with the specific category
    # Using JSONB operator for PostgreSQL
    from sqlalchemy import text
    stmt = select(WorkflowDefinition).where(
        WorkflowDefinition.workspace_id == current_user.workspace_id,
        WorkflowDefinition.workflow_type == 'capex_approval',
        text(f"definition->>'category' = '{workflow_category}'"),
        WorkflowDefinition.is_active == True,
        WorkflowDefinition.deleted_at.is_(None)
    )
    logger.info(f"  Query: workspace_id={current_user.workspace_id}, type=capex_approval, category={workflow_category}, is_active=True")
    result = await session.execute(stmt)
    workflow_def = result.scalar_one_or_none()
    
    if not workflow_def:
        logger.info(f"  No existing workflow definition found. Creating new one...")
        
        # Get the default CapEx workflow schema
        workflow_schema = get_default_capex_workflow(account_id=current_user.account_id)
        logger.info(f"  Generated default workflow schema with {len(workflow_schema.get('steps', []))} steps")
        
        # Create workflow definition
        workflow_def_id = uuid4()
        logger.info(f"  Creating WorkflowDefinition with ID: {workflow_def_id}")
        workflow_def = WorkflowDefinition(
            id=workflow_def_id,
            workspace_id=current_user.workspace_id,
            account_id=current_user.account_id,
            name="CapEx Approval Workflow",
            description="Standard CapEx proposal approval workflow",
            workflow_type="capex_approval",
            definition=workflow_schema,
            settings={
                "auto_approve_threshold": 50000,
                "require_cfo_above": 1000000,
                "sla_days": 10
            },
            created_by=current_user.id,
            is_active=True
        )
        session.add(workflow_def)
        await session.flush()
        logger.info(f"✓ Created workflow definition: {workflow_def.id}")
        logger.info(f"  - Name: {workflow_def.name}")
        logger.info(f"  - Type: {workflow_def.workflow_type}")
    else:
        logger.info(f"✓ Found existing workflow definition: {workflow_def.id}")
        logger.info(f"  - Name: {workflow_def.name}")
        logger.info(f"  - Created at: {workflow_def.created_at}")

    # Create workflow run for this proposal
    logger.info(f"[3/6] Creating WorkflowRun...")
    workflow_run_id = uuid4()
    run_number = f"WF-{proposal_id.hex[:8]}-{datetime.now().strftime('%Y%m%d%H%M%S')}"
    
    logger.info(f"  WorkflowRun ID: {workflow_run_id}")
    logger.info(f"  Run Number: {run_number}")
    logger.info(f"  Entity Type: capex_proposal")
    logger.info(f"  Entity ID: {proposal_id}")
    
    context_data = {
        "proposal_id": str(proposal_id),
        "proposal_no": existing.proposal_no,
        "proposal_name": existing.name,
        "amount": float(str(existing.amount)),
        "approval_amount": float(str(existing.amount)),  # Same as amount, in Lacs
        "category": existing.category,
        "priority": existing.priority,
        "submitter_id": str(current_user.id),
        "submitter_name": current_user.email,
        "submission_notes": notes
    }
    logger.info(f"  Context: {context_data}")
    
    workflow_run = WorkflowRun(
        id=workflow_run_id,
        workflow_definition_id=workflow_def.id,
        workspace_id=current_user.workspace_id,
        account_id=current_user.account_id,
        run_number=run_number,
        entity_type="capex_proposal",
        entity_id=proposal_id,
        current_step=None,
        status="running",
        started_at=datetime.now(timezone.utc).replace(tzinfo=None),
        started_by=current_user.id,
        created_by=current_user.id,
        context=context_data
    )
    session.add(workflow_run)
    await session.flush()
    logger.info(f"✓ Created WorkflowRun: {workflow_run.id}")

    # Create StepRuns based on workflow definition
    from core_platform.entities.workflow.step_run import StepRun
    
    # Generate steps dynamically from approval matrix based on amount
    logger.info(f"[4/6] Processing workflow steps...")
    
    # First check for pre-defined steps (backward compatibility)
    workflow_steps = workflow_def.definition.get('steps', []) if isinstance(workflow_def.definition, dict) else []
    
    # If no pre-defined steps, generate from approval matrix
    if not workflow_steps:
        logger.info(f"  No pre-defined steps found, generating from approval matrix...")
        from core_platform.services.workflow.workflow_definition_service import WorkflowDefinitionService
        
        # Get the approval levels based on amount
        workflow_service = WorkflowDefinitionService(session)
        approval_levels = workflow_service.extract_approval_levels(workflow_def, existing.amount)
        logger.info(f"  Amount: {existing.amount} Lacs, found {len(approval_levels)} approval levels")
        
        # Convert approval levels to step format
        workflow_steps = []
        for idx, level in enumerate(approval_levels):
            workflow_steps.append({
                'id': f"approval_{level['role'].lower()}",
                'name': f"{level['name']} Approval",
                'type': 'approval',
                'role': level['role'],
                'level': level['level'],
                'timeout_hours': level.get('timeout_hours', 48),
                'required': True,
                'sequence': idx + 1
            })
            logger.info(f"    Level {idx+1}: {level['name']} ({level['role']})")
    
    logger.info(f"  Total steps to create: {len(workflow_steps)}")
    
    if workflow_steps and isinstance(workflow_steps, list):
        logger.info(f"  Creating StepRun entities...")
        created_steps = []
        
        for idx, step in enumerate(workflow_steps):
            step_run_id = uuid4()
            step_id = step.get('id', f'step_{idx}')
            step_name = step.get('name', f'Step {idx+1}')
            original_type = step.get('type', 'approval')
            
            # Map step types to valid database values
            step_type = original_type
            if step_type == 'validation':
                step_type = 'action'  # Map validation to action
                logger.info(f"    Step {idx+1}: Mapping type 'validation' to 'action'")
            elif step_type not in ['approval', 'notification', 'action', 'condition', 'parallel', 'sequential']:
                logger.warning(f"    Step {idx+1}: Unknown type '{step_type}', defaulting to 'action'")
                step_type = 'action'
            
            logger.info(f"    Step {idx+1}/{len(workflow_steps)}:")
            logger.info(f"      - ID: {step_run_id}")
            logger.info(f"      - Step ID: {step_id}")
            logger.info(f"      - Name: {step_name}")
            logger.info(f"      - Type: {original_type} -> {step_type}")
            logger.info(f"      - Status: pending")
            
            step_run = StepRun(
                id=step_run_id,
                workflow_run_id=workflow_run.id,
                workspace_id=current_user.workspace_id,
                account_id=current_user.account_id,
                step_id=step_id,
                step_name=step_name,
                step_type=step_type,
                status='pending',
                context={
                    'step_config': step,
                    'proposal_id': str(proposal_id),
                    'amount': float(str(existing.amount)),
                    'original_type': original_type  # Store original type for reference
                },
                created_by=current_user.id
            )
            session.add(step_run)
            created_steps.append(step_name)
        
        await session.flush()
        logger.info(f"✓ Created {len(workflow_steps)} StepRuns successfully")
        logger.info(f"  Steps: {', '.join(created_steps)}")
    
    # Update proposal status and lock it atomically
    logger.info(f"[5/6] Updating proposal status and locking...")
    logger.info(f"  Current proposal state:")
    logger.info(f"    - Status: {existing.status}")
    logger.info(f"    - is_locked: {existing.is_locked}")
    logger.info(f"  Target state:")
    logger.info(f"    - Status: pending_approval")
    logger.info(f"    - is_locked: True")
    logger.info(f"    - workflow_definition_id: {workflow_def.id}")
    logger.info(f"    - workflow_run_id: {workflow_run.id}")
    
    try:
        # Change status to pending_approval and lock in one operation
        # (database constraint requires non-draft status to be locked)
        logger.info(f"  [DB] Calling service.update_proposal()...")
        proposal = await service.update_proposal(
            session=session,
            proposal_id=proposal_id,
            updated_by=current_user.id,
            status='pending_approval',  # Change status first
            is_locked=True,  # Lock the proposal
            locked_at=datetime.now(timezone.utc).replace(tzinfo=None),  # Set lock timestamp
            locked_by=current_user.id,  # Set who locked it
            lock_reason='submitted_for_approval',  # Set reason for locking
            workflow_definition_id=workflow_def.id,
            workflow_run_id=workflow_run.id,
            workflow_state={
                'workflow_run_id': str(workflow_run.id), 
                'run_number': workflow_run.run_number,
                'submitted_at': datetime.now(timezone.utc).isoformat()
            },
            submitted_by=current_user.id,
            submitted_at=datetime.now(timezone.utc).replace(tzinfo=None),
            notes_for_approval=notes
        )
        
        if not proposal:
            logger.error(f"  [ERROR] service.update_proposal returned None")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to submit proposal"
            )
        
        logger.info(f"  [DB] Update successful, verifying state:")
        logger.info(f"    - Status: {proposal.status}")
        logger.info(f"    - is_locked: {proposal.is_locked}")
        logger.info(f"    - locked_at: {proposal.locked_at if hasattr(proposal, 'locked_at') else 'N/A'}")
        logger.info(f"    - locked_by: {proposal.locked_by if hasattr(proposal, 'locked_by') else 'N/A'}")
        logger.info(f"    - lock_reason: {proposal.lock_reason if hasattr(proposal, 'lock_reason') else 'N/A'}")
        logger.info(f"    - workflow_run_id: {proposal.workflow_run_id}")
        
        # Query the database directly to verify the lock was persisted
        logger.info(f"  [DB] Verifying lock in database...")
        from sqlalchemy import text
        verify_stmt = text("""
            SELECT is_locked, locked_at, locked_by, lock_reason, status, workflow_run_id 
            FROM capex_proposals 
            WHERE id = :proposal_id
        """)
        verify_result = await session.execute(verify_stmt, {"proposal_id": proposal_id})
        verify_row = verify_result.fetchone()
        if verify_row:
            logger.info(f"    [DB VERIFICATION] Direct query results:")
            logger.info(f"      - is_locked: {verify_row[0]}")
            logger.info(f"      - locked_at: {verify_row[1]}")
            logger.info(f"      - locked_by: {verify_row[2]}")
            logger.info(f"      - lock_reason: {verify_row[3]}")
            logger.info(f"      - status: {verify_row[4]}")
            logger.info(f"      - workflow_run_id: {verify_row[5]}")
        
        logger.info(f"✓ Proposal status changed and locked successfully")
        
        # Update workflow run status to confirm it's running
        logger.info(f"  [DB] Setting workflow run status to 'running'...")
        workflow_run.status = "running"
        await session.flush()
        logger.info(f"  [DB] Workflow run status updated")
        
    except Exception as e:
        logger.error(f"Failed to update proposal: {e}")
        # If anything fails, unlock the proposal
        try:
            await service.update_proposal(
                session=session,
                proposal_id=proposal_id,
                updated_by=current_user.id,
                is_locked=False,
                workflow_definition_id=None,
                workflow_run_id=None,
                workflow_state={}
            )
        except:
            pass
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to submit proposal: {str(e)}"
        )
    
    if proposal:
        logger.info(f"✓ Proposal updated successfully")
        logger.info(f"  New status: {proposal.status}")
        logger.info(f"  Workflow linked: {proposal.workflow_definition_id}")
    else:
        logger.error(f"Failed to update proposal {proposal_id}")

    logger.info(f"[6/6] Workflow submission complete!")
    
    # Final verification query to ensure everything is persisted
    logger.info(f"[FINAL VERIFICATION] Querying database for final state...")
    from sqlalchemy import text
    final_verify_stmt = text("""
        SELECT 
            status, is_locked, locked_at, locked_by, lock_reason,
            workflow_run_id, workflow_definition_id, submitted_by, submitted_at
        FROM capex_proposals 
        WHERE id = :proposal_id
    """)
    final_result = await session.execute(final_verify_stmt, {"proposal_id": proposal_id})
    final_row = final_result.fetchone()
    
    if final_row:
        logger.info(f"  Final database state:")
        logger.info(f"    - status: {final_row[0]}")
        logger.info(f"    - is_locked: {final_row[1]}")
        logger.info(f"    - locked_at: {final_row[2]}")
        logger.info(f"    - locked_by: {final_row[3]}")
        logger.info(f"    - lock_reason: {final_row[4]}")
        logger.info(f"    - workflow_run_id: {final_row[5]}")
        logger.info(f"    - workflow_definition_id: {final_row[6]}")
        logger.info(f"    - submitted_by: {final_row[7]}")
        logger.info(f"    - submitted_at: {final_row[8]}")
        
        # Check if locking worked correctly
        if not final_row[1]:  # is_locked is False
            logger.error(f"  [WARNING] Proposal is NOT locked after submission!")
            logger.error(f"    This may allow unintended modifications during approval")
    else:
        logger.error(f"  [ERROR] Could not verify final state - proposal not found!")
    
    logger.info("="*80)
    logger.info(f"WORKFLOW SUBMISSION SUMMARY")
    logger.info(f"  Proposal: {existing.proposal_no}")
    logger.info(f"  Workflow Definition: {workflow_def.id}")
    logger.info(f"  Workflow Run: {workflow_run.id}")
    logger.info(f"  Run Number: {workflow_run.run_number}")
    logger.info(f"  Steps Created: {len(workflow_steps)}")
    logger.info(f"  Status: {proposal.status}")
    logger.info(f"  Is Locked: {proposal.is_locked}")
    logger.info("="*80)
    
    return ProposalResponse.from_entity(proposal)

@router.post("/{proposal_id}/approve", response_model=ProposalResponse)
async def approve_proposal(
    proposal_id: UUID,
    comments: Optional[str] = None,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Approve a proposal."""
    service = CapExProposalService(session)

    # Check proposal exists and belongs to workspace
    existing = await service.get_proposal(proposal_id, current_user.workspace_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proposal not found"
        )

    # Update proposal status to approved
    from datetime import datetime, timezone
    proposal = await service.update_proposal(
        session=session,
        proposal_id=proposal_id,
        updated_by=current_user.id,
        status='approved',
        approved_by=current_user.id,
        approved_at=datetime.now(timezone.utc),
        approval_notes=comments
    )

    return ProposalResponse.from_entity(proposal)

@router.post("/{proposal_id}/reject", response_model=ProposalResponse)
async def reject_proposal(
    proposal_id: UUID,
    reason: str,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Reject a proposal."""
    service = CapExProposalService(session)

    # Check proposal exists and belongs to workspace
    existing = await service.get_proposal(proposal_id, current_user.workspace_id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Proposal not found"
        )

    # Update proposal status to rejected
    from datetime import datetime, timezone
    proposal = await service.update_proposal(
        session=session,
        proposal_id=proposal_id,
        updated_by=current_user.id,
        status='rejected',
        rejection_reason=reason,
        approved_by=current_user.id,  # Track who rejected
        approved_at=datetime.now(timezone.utc)  # Track when rejected
    )

    return ProposalResponse.from_entity(proposal)
