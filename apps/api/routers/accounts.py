from fastapi import APIRouter, Depends, HTTPException, Query, status, Body
from sqlalchemy.orm import Session
from typing import List, Optional, Dict, Any
from uuid import UUID

from apps.api.db.database import get_db
from apps.api.services.account_service import AccountService
from apps.api.services.user_service import UserService
from apps.api.services.organization_service import OrganizationService
from apps.api.services.assistant_service import AssistantService
from apps.api.services.file_upload_service import FileUploadService
from apps.api.models.account import Account
from apps.api.schemas.account import (
    AccountCreate, AccountUpdate, AccountResponse,
    AccountSignupRequestCreate, AccountSignupRequestUpdate, AccountSignupRequestResponse,
    AccountAdminCreate, AccountAdminResponse,
    AccountInvitationCreate, AccountInvitationResponse,
    AccountListResponse, AccountSignupRequestListResponse, AccountAdminListResponse, AccountInvitationListResponse,
    AccountStatus, SignupRequestStatus
)
from apps.api.models.organization import Organization
from apps.api.utils.pagination import PaginationParams, PaginationResponse, PaginationFilters

router = APIRouter(tags=["accounts"])


# ============================================================================
# ACCOUNT MANAGEMENT ENDPOINTS
# ============================================================================

@router.post("/", response_model=AccountResponse, status_code=status.HTTP_201_CREATED)
async def create_account(
    account_data: AccountCreate,
    db: Session = Depends(get_db)
):
    """Create a new account"""
    service = AccountService(db)
    try:
        account = service.create_account(account_data)
        return account
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/", response_model=PaginationResponse[AccountResponse])
async def list_accounts(
    # Pagination parameters
    page: int = Query(default=1, ge=1, description="Page number (1-based)"),
    page_size: int = Query(default=20, ge=1, le=1000, description="Number of items per page"),
    
    # Filter parameters
    status: Optional[AccountStatus] = Query(None, description="Filter by account status"),
    
    # Search and sort parameters
    search: Optional[str] = Query(None, description="Search in account name, slug, and description"),
    sort_by: Optional[str] = Query(default="created_at", description="Sort field (name, slug, created_at, updated_at)"),
    sort_order: Optional[str] = Query(default="desc", description="Sort order (asc/desc)"),
    
    db: Session = Depends(get_db)
):
    """List accounts with pagination and filtering"""
    service = AccountService(db)
    
    # Convert pagination parameters
    skip = (page - 1) * page_size
    limit = page_size
    
    # Get accounts with pagination
    accounts_data = service.list_accounts(skip=skip, limit=limit, status=status)
    
    # Apply search if provided
    if search:
        # Filter accounts by search term
        filtered_accounts = []
        for account in accounts_data.accounts:
            if (search.lower() in account.name.lower() or 
                search.lower() in account.slug.lower() or 
                (account.description and search.lower() in account.description.lower())):
                filtered_accounts.append(account)
        accounts_data.accounts = filtered_accounts
    
    # Apply sorting
    if sort_by and sort_order:
        reverse = sort_order.lower() == "desc"
        if sort_by == "name":
            accounts_data.accounts.sort(key=lambda x: x.name, reverse=reverse)
        elif sort_by == "slug":
            accounts_data.accounts.sort(key=lambda x: x.slug, reverse=reverse)
        elif sort_by == "created_at":
            accounts_data.accounts.sort(key=lambda x: x.created_at, reverse=reverse)
        elif sort_by == "updated_at":
            accounts_data.accounts.sort(key=lambda x: x.updated_at, reverse=reverse)
    
    # Calculate total count (this would need to be implemented in the service)
    total = len(accounts_data.accounts)  # This is a simplified approach
    
    # Return paginated response
    return PaginationResponse.create(
        items=accounts_data.accounts,
        total=total,
        page=page,
        page_size=page_size
    )


@router.get("/{account_id}", response_model=AccountResponse)
async def get_account(account_id: UUID, db: Session = Depends(get_db)):
    """Get account by ID"""
    service = AccountService(db)
    account = service.get_account(account_id)
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return account


@router.get("/slug/{slug}", response_model=AccountResponse)
async def get_account_by_slug(slug: str, db: Session = Depends(get_db)):
    """Get account by slug"""
    service = AccountService(db)
    account = service.get_account_by_slug(slug)
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return account


@router.put("/{account_id}", response_model=AccountResponse)
async def update_account(
    account_id: UUID,
    account_data: AccountUpdate,
    db: Session = Depends(get_db)
):
    """Update account"""
    service = AccountService(db)
    account = service.update_account(account_id, account_data)
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return account


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(account_id: UUID, db: Session = Depends(get_db)):
    """Delete account"""
    service = AccountService(db)
    success = service.delete_account(account_id)
    if not success:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")


@router.post("/{account_id}/activate", response_model=AccountResponse)
async def activate_account(account_id: UUID, db: Session = Depends(get_db)):
    """Activate an account"""
    service = AccountService(db)
    account = service.activate_account(account_id)
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return account


@router.post("/{account_id}/suspend", response_model=AccountResponse)
async def suspend_account(account_id: UUID, db: Session = Depends(get_db)):
    """Suspend an account"""
    service = AccountService(db)
    account = service.suspend_account(account_id)
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return account


@router.get("/{account_id}/stats")
async def get_account_stats(account_id: UUID, db: Session = Depends(get_db)):
    """Get account statistics"""
    service = AccountService(db)
    stats = service.get_account_stats(account_id)
    if not stats:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return stats


# ============================================================================
# SIGNUP REQUEST ENDPOINTS
# ============================================================================

@router.post("/signup-requests", response_model=AccountSignupRequestResponse, status_code=status.HTTP_201_CREATED)
async def create_signup_request(
    request_data: AccountSignupRequestCreate,
    db: Session = Depends(get_db)
):
    """Create a new signup request (public endpoint)"""
    service = AccountService(db)
    try:
        signup_request = service.create_signup_request(request_data)
        return signup_request
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/signup-requests", response_model=PaginationResponse[AccountSignupRequestResponse])
async def list_signup_requests(
    # Pagination parameters
    page: int = Query(default=1, ge=1, description="Page number (1-based)"),
    page_size: int = Query(default=20, ge=1, le=1000, description="Number of items per page"),
    
    # Filter parameters
    status: Optional[SignupRequestStatus] = Query(None, description="Filter by signup request status"),
    
    # Search and sort parameters
    search: Optional[str] = Query(None, description="Search in company name, contact name, and email"),
    sort_by: Optional[str] = Query(default="created_at", description="Sort field (company_name, contact_name, email, created_at)"),
    sort_order: Optional[str] = Query(default="desc", description="Sort order (asc/desc)"),
    
    db: Session = Depends(get_db)
):
    """List signup requests with pagination and filtering (admin only)"""
    service = AccountService(db)
    
    # Convert pagination parameters
    skip = (page - 1) * page_size
    limit = page_size
    
    # Get signup requests with pagination
    requests_data = service.list_signup_requests(skip=skip, limit=limit, status=status)
    
    # Apply search if provided
    if search:
        # Filter requests by search term
        filtered_requests = []
        for request in requests_data.signup_requests:
            if (search.lower() in request.company_name.lower() or 
                search.lower() in request.contact_name.lower() or 
                search.lower() in request.contact_email.lower()):
                filtered_requests.append(request)
        requests_data.signup_requests = filtered_requests
    
    # Apply sorting
    if sort_by and sort_order:
        reverse = sort_order.lower() == "desc"
        if sort_by == "company_name":
            requests_data.signup_requests.sort(key=lambda x: x.company_name, reverse=reverse)
        elif sort_by == "contact_name":
            requests_data.signup_requests.sort(key=lambda x: x.contact_name, reverse=reverse)
        elif sort_by == "contact_email":
            requests_data.signup_requests.sort(key=lambda x: x.contact_email, reverse=reverse)
        elif sort_by == "created_at":
            requests_data.signup_requests.sort(key=lambda x: x.created_at, reverse=reverse)
    
    # Calculate total count
    total = len(requests_data.signup_requests)  # This is a simplified approach
    
    # Return paginated response
    return PaginationResponse.create(
        items=requests_data.signup_requests,
        total=total,
        page=page,
        page_size=page_size
    )


@router.get("/signup-requests/{request_id}", response_model=AccountSignupRequestResponse)
async def get_signup_request(request_id: UUID, db: Session = Depends(get_db)):
    """Get signup request by ID (admin only)"""
    service = AccountService(db)
    signup_request = service.get_signup_request(request_id)
    if not signup_request:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Signup request not found")
    return signup_request


@router.put("/signup-requests/{request_id}", response_model=AccountSignupRequestResponse)
async def update_signup_request(
    request_id: UUID,
    request_data: AccountSignupRequestUpdate,
    db: Session = Depends(get_db)
):
    """Update signup request (admin only)"""
    service = AccountService(db)
    signup_request = service.update_signup_request(request_id, request_data)
    if not signup_request:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Signup request not found")
    return signup_request


@router.post("/signup-requests/{request_id}/approve", response_model=AccountSignupRequestResponse)
async def approve_signup_request(
    request_id: UUID,
    review_notes: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Approve a signup request (admin only)"""
    service = AccountService(db)
    try:
        signup_request = service.approve_signup_request(request_id, reviewed_by=None, review_notes=review_notes)
        if not signup_request:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Signup request not found")
        return signup_request
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/signup-requests/{request_id}/reject", response_model=AccountSignupRequestResponse)
async def reject_signup_request(
    request_id: UUID,
    rejection_reason: str,
    review_notes: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Reject a signup request (admin only)"""
    service = AccountService(db)
    try:
        signup_request = service.reject_signup_request(request_id, reviewed_by=None, rejection_reason=rejection_reason, review_notes=review_notes)
        if not signup_request:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Signup request not found")
        return signup_request
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/signup-requests/{request_id}/provision", response_model=AccountResponse)
async def provision_account_from_request(
    request_id: UUID,
    db: Session = Depends(get_db)
):
    """Provision an account from an approved signup request (admin only)"""
    service = AccountService(db)
    try:
        account = service.provision_account_from_request(request_id, provisioned_by=None)
        if not account:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Signup request not found")
        return account
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ============================================================================
# ACCOUNT ADMIN ENDPOINTS
# ============================================================================

@router.post("/{account_id}/admins", response_model=AccountAdminResponse, status_code=status.HTTP_201_CREATED)
async def create_account_admin(
    account_id: UUID,
    admin_data: AccountAdminCreate,
    db: Session = Depends(get_db)
):
    """Create an account admin"""
    service = AccountService(db)
    admin = service.create_account_admin(admin_data, account_id)
    return admin


@router.get("/{account_id}/admins", response_model=PaginationResponse[AccountAdminResponse])
async def list_account_admins(
    account_id: UUID,
    # Pagination parameters
    page: int = Query(default=1, ge=1, description="Page number (1-based)"),
    page_size: int = Query(default=20, ge=1, le=1000, description="Number of items per page"),
    
    # Search and sort parameters
    search: Optional[str] = Query(None, description="Search in admin name and email"),
    sort_by: Optional[str] = Query(default="created_at", description="Sort field (name, email, created_at)"),
    sort_order: Optional[str] = Query(default="desc", description="Sort order (asc/desc)"),
    
    db: Session = Depends(get_db)
):
    """List account admins with pagination and filtering"""
    service = AccountService(db)
    
    # Convert pagination parameters
    skip = (page - 1) * page_size
    limit = page_size
    
    # Get admins with pagination
    admins_data = service.list_account_admins(account_id, skip=skip, limit=limit)
    
    # Apply search if provided
    if search:
        # Filter admins by search term
        filtered_admins = []
        for admin in admins_data.admins:
            if (search.lower() in admin.name.lower() or 
                search.lower() in admin.email.lower()):
                filtered_admins.append(admin)
        admins_data.admins = filtered_admins
    
    # Apply sorting
    if sort_by and sort_order:
        reverse = sort_order.lower() == "desc"
        if sort_by == "name":
            admins_data.admins.sort(key=lambda x: x.name, reverse=reverse)
        elif sort_by == "email":
            admins_data.admins.sort(key=lambda x: x.email, reverse=reverse)
        elif sort_by == "created_at":
            admins_data.admins.sort(key=lambda x: x.created_at, reverse=reverse)
    
    # Calculate total count
    total = len(admins_data.admins)  # This is a simplified approach
    
    # Return paginated response
    return PaginationResponse.create(
        items=admins_data.admins,
        total=total,
        page=page,
        page_size=page_size
    )


@router.get("/admins/{admin_id}", response_model=AccountAdminResponse)
async def get_account_admin(admin_id: UUID, db: Session = Depends(get_db)):
    """Get account admin by ID"""
    service = AccountService(db)
    admin = service.get_account_admin(admin_id)
    if not admin:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account admin not found")
    return admin


# ============================================================================
# ACCOUNT INVITATION ENDPOINTS
# ============================================================================

@router.post("/{account_id}/invitations", response_model=AccountInvitationResponse, status_code=status.HTTP_201_CREATED)
async def create_account_invitation(
    account_id: UUID,
    invitation_data: AccountInvitationCreate,
    db: Session = Depends(get_db)
):
    """Create an account invitation"""
    service = AccountService(db)
    invitation = service.create_account_invitation(invitation_data, account_id)
    return invitation


@router.get("/{account_id}/invitations", response_model=PaginationResponse[AccountInvitationResponse])
async def list_account_invitations(
    account_id: UUID,
    # Pagination parameters
    page: int = Query(default=1, ge=1, description="Page number (1-based)"),
    page_size: int = Query(default=20, ge=1, le=1000, description="Number of items per page"),
    
    # Search and sort parameters
    search: Optional[str] = Query(None, description="Search in invitee name and email"),
    sort_by: Optional[str] = Query(default="created_at", description="Sort field (invitee_name, invitee_email, created_at)"),
    sort_order: Optional[str] = Query(default="desc", description="Sort order (asc/desc)"),
    
    db: Session = Depends(get_db)
):
    """List account invitations with pagination and filtering"""
    service = AccountService(db)
    
    # Convert pagination parameters
    skip = (page - 1) * page_size
    limit = page_size
    
    # Get invitations with pagination
    invitations_data = service.list_account_invitations(account_id, skip=skip, limit=limit)
    
    # Apply search if provided
    if search:
        # Filter invitations by search term
        filtered_invitations = []
        for invitation in invitations_data.invitations:
            if (search.lower() in invitation.invitee_name.lower() or 
                search.lower() in invitation.invitee_email.lower()):
                filtered_invitations.append(invitation)
        invitations_data.invitations = filtered_invitations
    
    # Apply sorting
    if sort_by and sort_order:
        reverse = sort_order.lower() == "desc"
        if sort_by == "invitee_name":
            invitations_data.invitations.sort(key=lambda x: x.invitee_name, reverse=reverse)
        elif sort_by == "invitee_email":
            invitations_data.invitations.sort(key=lambda x: x.invitee_email, reverse=reverse)
        elif sort_by == "created_at":
            invitations_data.invitations.sort(key=lambda x: x.created_at, reverse=reverse)
    
    # Calculate total count
    total = len(invitations_data.invitations)  # This is a simplified approach
    
    # Return paginated response
    return PaginationResponse.create(
        items=invitations_data.invitations,
        total=total,
        page=page,
        page_size=page_size
    )


@router.get("/invitations/{invitation_id}", response_model=AccountInvitationResponse)
async def get_account_invitation(invitation_id: UUID, db: Session = Depends(get_db)):
    """Get account invitation by ID"""
    service = AccountService(db)
    invitation = service.get_account_invitation(invitation_id)
    if not invitation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account invitation not found")
    return invitation 

@router.get("/{account_id}/plan")
async def get_account_plan(account_id: UUID, db: Session = Depends(get_db)):
    """Get current plan, features, and limits for the account"""
    service = AccountService(db)
    account = service.get_account(account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    
    # Get tier information
    tier = service.get_tier(account)
    
    return {
        "account_id": str(account.id),
        "account_name": account.name,
        "account_slug": account.slug,
        "status": account.status.value,
        "max_organizations": account.max_organizations,
        "max_users_per_organization": account.max_users_per_organization,
        "tier_details": tier
    }

@router.get("/{account_id}/usage")
async def get_account_usage(account_id: UUID, db: Session = Depends(get_db)):
    """Get current usage for the account (assistants, users, storage, uploads)"""
    service = AccountService(db)
    account = service.get_account(account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    
    # Count assistants
    assistant_service = AssistantService(db)
    assistants = assistant_service.get_assistants_by_account(account_id)
    
    # Count users
    user_service = UserService(db)
    users = user_service.get_users_by_account(str(account_id))
    
    # Count file uploads
    file_upload_service = FileUploadService(db)
    uploads = file_upload_service.get_uploads_by_account(account_id)
    
    # Calculate storage (simplified - just count total file sizes)
    total_storage_bytes = sum(upload.file_size for upload in uploads)
    total_storage_gb = total_storage_bytes / (1024 * 1024 * 1024)  # Convert to GB
    
    return {
        "assistants": len(assistants),
        "users": len(users),
        "storage_gb": round(total_storage_gb, 2),
        "uploads_this_month": len(uploads)  # Simplified - just total uploads
    }

@router.get("/plans")
async def get_available_plans():
    """Get all available plans and their details"""
    from apps.api.services.account_service import PricingTiers
    return PricingTiers.TIERS

@router.post("/{account_id}/upgrade")
async def upgrade_account_plan(account_id: UUID, data: Dict[str, Any] = Body(...), db: Session = Depends(get_db)):
    """Upgrade the account to a new plan/tier"""
    service = AccountService(db)
    account = service.get_account(account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    new_tier = data.get("tier")
    if not new_tier:
        raise HTTPException(status_code=400, detail="Missing 'tier' in request body")
    account = service.upgrade_tier(account, new_tier)
    return {"success": True, "account": account.id, "tier": account.tier, "plan_name": account.plan_name} 