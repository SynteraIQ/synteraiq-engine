"""
Account Router

FastAPI endpoints for account management.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID, uuid4
from datetime import datetime
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.account_service import AccountService
from core_platform.db.async_session import get_async_db
from core_platform.entities.core import (
    AccountStatus, AccountType, Account,
    User, Role, Permission, UserRole,
    WorkflowTemplate, Workspace
)
from core_platform.auth.password import hash_password
from core_platform.services.workflow_template_loader import WorkflowTemplateLoader
from sqlalchemy import select

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/accounts", tags=["accounts"])


# Simple response model that matches Account entity
class AccountResponse(BaseModel):
    id: UUID
    name: str
    slug: str
    display_name: str
    type: AccountType
    status: AccountStatus
    description: Optional[str] = None
    timezone: Optional[str] = None
    currency: Optional[str] = None
    country: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


# ============================================================================
# Request/Response Models for Provisioning
# ============================================================================

class ProvisionAccountRequest(BaseModel):
    """Complete account provisioning request."""
    # Account details
    name: str = Field(..., description="Company legal name")
    slug: str = Field(..., pattern="^[a-z0-9-]+$", description="URL-safe identifier")
    display_name: str = Field(..., description="Display name for UI")
    account_type: AccountType = Field(AccountType.BUSINESS, description="Account tier")
    
    # Regional settings
    country: str = Field("IND", description="ISO 3166-1 alpha-3 country code")
    currency: str = Field("INR", description="ISO 4217 currency code")
    timezone: str = Field("Asia/Kolkata", description="Timezone")
    language: str = Field("en-IN", description="Language preference")
    
    # Primary admin user
    admin_email: str = Field(..., description="Admin user email")
    admin_password: str = Field(..., min_length=8, description="Admin password")
    admin_first_name: str = Field(..., description="Admin first name")
    admin_last_name: str = Field(..., description="Admin last name")
    
    # Optional business details
    tax_id: Optional[str] = Field(None, description="GST/VAT/Tax ID")
    industry: Optional[str] = Field(None, description="Industry sector")
    company_size: Optional[str] = Field(None, description="Company size category")
    

class ProvisionAccountResponse(BaseModel):
    """Response after successful provisioning."""
    account: Dict[str, Any]  # Will contain account data
    admin_user: Dict[str, Any]
    workspaces: List[Dict[str, Any]]
    roles_created: List[str]
    message: str
    

class TestDataRequest(BaseModel):
    """Request to seed test data."""
    create_test_users: bool = Field(True, description="Create test users")
    create_sample_projects: bool = Field(True, description="Create sample AOP projects")
    create_sample_proposals: bool = Field(True, description="Create sample CapEx proposals")
    create_workflow_templates: bool = Field(True, description="Create workflow templates")
    num_test_users: int = Field(5, ge=1, le=20, description="Number of test users")


def get_account_service(db: AsyncSession = Depends(get_async_db)) -> AccountService:
    """Dependency to get account service."""
    return AccountService(db)


@router.post("/provision", response_model=ProvisionAccountResponse, status_code=201)
async def provision_account(
    request: ProvisionAccountRequest,
    db: AsyncSession = Depends(get_async_db),
) -> ProvisionAccountResponse:
    """
    Create account with basic setup.
    
    This endpoint:
    1. Creates the account with all configurations
    2. Creates default workspaces based on account type
    3. Creates default roles (Admin, Manager, User, Viewer)
    4. Creates the primary admin user
    5. Assigns admin role to the user
    
    For additional setup use:
    - POST /accounts/{id}/seed-data - to create test data
    - POST /accounts/{id}/load-templates - to load workflow templates
    
    Returns complete provisioning details.
    """
    try:
        # Start transaction
        async with db.begin():
            # 1. Create account with service (includes default workspaces)
            account_service = AccountService(db)
            meta_data = {
                "provisioned_at": datetime.utcnow().isoformat(),
                "industry": request.industry or "general",
                "company_size": request.company_size or "medium"
            }
            account = await account_service.create_account(
                name=request.name,
                slug=request.slug,
                display_name=request.display_name,
                account_type=request.account_type,
                description=f"{request.display_name} account",
                meta_data=meta_data
            )
            account_id = account.id
            
            # Update account with regional settings
            account = await db.get(Account, account_id)
            account.country = request.country
            account.currency = request.currency
            account.timezone = request.timezone
            account.language = request.language
            account.tax_id = request.tax_id
            account.industry = request.industry
            account.company_size = request.company_size
            account.primary_email = request.admin_email
            
            # 2. Create default roles
            roles_created = []
            default_roles = [
                {"name": "Admin", "description": "Full system access", "permissions": ["*"]},
                {"name": "Manager", "description": "Department manager access", "permissions": ["read", "write", "approve"]},
                {"name": "User", "description": "Standard user access", "permissions": ["read", "write"]},
                {"name": "Viewer", "description": "Read-only access", "permissions": ["read"]}
            ]
            
            admin_role = None
            for role_data in default_roles:
                role = Role(
                    id=uuid4(),
                    account_id=account_id,
                    name=role_data["name"],
                    description=role_data["description"],
                    permissions=role_data["permissions"],
                    is_system=False
                )
                db.add(role)
                roles_created.append(role.name)
                if role.name == "Admin":
                    admin_role = role
            
            # 3. Create admin user
            admin_user = User(
                id=uuid4(),
                email=request.admin_email,
                username=request.admin_email.split('@')[0],
                password_hash=hash_password(request.admin_password),
                first_name=request.admin_first_name,
                last_name=request.admin_last_name,
                display_name=f"{request.admin_first_name} {request.admin_last_name}",
                status="active",
                email_verified=True,
                metadata={
                    "is_primary_admin": True,
                    "provisioned_at": datetime.utcnow().isoformat()
                }
            )
            db.add(admin_user)
            
            # 4. Assign admin role to user
            if admin_role:
                user_role = UserRole(
                    id=uuid4(),
                    user_id=admin_user.id,
                    role_id=admin_role.id,
                    account_id=account_id,
                    granted_by=admin_user.id
                )
                db.add(user_role)
            
            # Get created workspaces
            workspaces = []
            for ws in account.workspaces:
                workspaces.append({
                    "id": str(ws.id),
                    "name": ws.name,
                    "slug": ws.slug,
                    "type": ws.type.value
                })
            
            await db.commit()
            
            return ProvisionAccountResponse(
                account={
                    "id": str(account.id),
                    "name": account.name,
                    "slug": account.slug,
                    "display_name": account.display_name,
                    "type": account.type.value,
                    "status": account.status.value
                },
                admin_user={
                    "id": str(admin_user.id),
                    "email": admin_user.email,
                    "username": admin_user.username,
                    "display_name": admin_user.display_name,
                    "role": "Admin"
                },
                workspaces=workspaces,
                roles_created=roles_created,
                message=f"Successfully provisioned {request.account_type.value} account '{request.name}' with {len(workspaces)} workspaces"
            )
            
    except Exception as e:
        logger.error(f"Account provisioning failed: {e}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Provisioning failed: {str(e)}"
        )


class AccountCreateRequest(BaseModel):
    """Account creation request."""
    name: str = Field(..., description="Company legal name")
    slug: str = Field(..., pattern="^[a-z0-9-]+$", description="URL-safe identifier")
    display_name: str = Field(..., description="Display name for UI")
    account_type: AccountType = Field(AccountType.BUSINESS, description="Account tier")
    description: Optional[str] = Field(None, description="Account description")


@router.post("", response_model=AccountResponse, status_code=201)
@router.post("/", response_model=AccountResponse, status_code=201)
async def create_account(
    request: AccountCreateRequest,
    service: AccountService = Depends(get_account_service),
) -> AccountResponse:
    """
    Create a new account (simple version).
    
    Creates an account with default configurations for:
    - Notification settings
    - Integration settings
    - Billing settings
    - Feature flags
    - Compliance settings
    """
    account = await service.create_account(
        name=request.name,
        slug=request.slug,
        display_name=request.display_name,
        account_type=request.account_type,
        description=request.description
    )
    return AccountResponse.model_validate(account)


@router.get("/{account_id}", response_model=AccountResponse)
async def get_account(
    account_id: UUID,
    service: AccountService = Depends(get_account_service),
) -> AccountResponse:
    """Get account by ID."""
    account = await service.get_account(account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    return AccountResponse.model_validate(account)


class AccountUpdateRequest(BaseModel):
    """Account update request."""
    name: Optional[str] = None
    display_name: Optional[str] = None
    description: Optional[str] = None
    timezone: Optional[str] = None
    currency: Optional[str] = None
    country: Optional[str] = None


@router.patch("/{account_id}", response_model=AccountResponse)
async def update_account(
    account_id: UUID,
    request: AccountUpdateRequest,
    service: AccountService = Depends(get_account_service),
) -> AccountResponse:
    """Update account details."""
    account = await service.update_account(
        account_id=account_id,
        name=request.name,
        display_name=request.display_name,
        description=request.description,
        timezone=request.timezone,
        currency=request.currency,
        country=request.country
    )
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    return AccountResponse.model_validate(account)


@router.get("", response_model=List[AccountResponse])
@router.get("/", response_model=List[AccountResponse])
async def list_accounts(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    status: Optional[AccountStatus] = None,
    service: AccountService = Depends(get_account_service),
) -> List[AccountResponse]:
    """
    List accounts with pagination.
    
    Args:
        skip: Number of records to skip
        limit: Maximum records to return (max 1000)
        status: Filter by account status
    """
    accounts = await service.list_accounts(skip=skip, limit=limit, status=status)
    return [AccountResponse.model_validate(acc) for acc in accounts]


@router.get("/search", response_model=List[AccountResponse])
async def search_accounts(
    q: str = Query(..., min_length=1),
    limit: int = Query(50, ge=1, le=200),
    service: AccountService = Depends(get_account_service),
) -> List[AccountResponse]:
    """
    Search accounts by name or slug.
    
    Args:
        q: Search query (searches in name and slug)
        limit: Maximum results to return
    """
    accounts = await service.search_accounts(q, limit=limit)
    return [AccountResponse.model_validate(acc) for acc in accounts]


@router.post("/{account_id}/deactivate", response_model=AccountResponse)
async def deactivate_account(
    account_id: UUID,
    service: AccountService = Depends(get_account_service),
) -> AccountResponse:
    """Deactivate an account."""
    account = await service.update_account_status(
        account_id=account_id,
        status=AccountStatus.INACTIVE,
        reason="Deactivated via API"
    )
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    return AccountResponse.model_validate(account)


@router.post("/{account_id}/reactivate", response_model=AccountResponse)
async def reactivate_account(
    account_id: UUID,
    service: AccountService = Depends(get_account_service),
) -> AccountResponse:
    """Reactivate an account."""
    account = await service.update_account_status(
        account_id=account_id,
        status=AccountStatus.ACTIVE,
        reason="Reactivated via API"
    )
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    return AccountResponse.model_validate(account)


@router.post("/{account_id}/seed-test-data", status_code=201)
async def seed_test_data(
    account_id: UUID,
    request: TestDataRequest,
    db: AsyncSession = Depends(get_async_db),
) -> Dict[str, Any]:
    """
    Seed test data for an account.
    
    WARNING: This endpoint should be disabled in production!
    Only use for development and testing.
    
    Creates:
    - Test users with different roles
    - Sample AOP projects
    - Sample CapEx proposals
    - Workflow templates and instances
    """
    try:
        # Verify account exists
        account = await db.get(Account, account_id)
        if not account:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Account not found"
            )
        
        # Check if this is test account (safety check)
        if account.slug not in ["example-corp", "test-company", "demo-account"]:
            logger.warning(f"Attempt to seed test data for non-test account: {account.slug}")
            # In production, you should reject this
            # raise HTTPException(status_code=403, detail="Test data can only be seeded for test accounts")
        
        results = {
            "account_id": str(account_id),
            "account_slug": account.slug,
            "data_created": {}
        }
        
        async with db.begin():
            # 1. Create test users
            if request.create_test_users:
                from core_platform.entities.core import User, UserRole, Role
                
                # Get existing roles
                roles_stmt = select(Role).where(Role.account_id == account_id)
                roles_result = await db.execute(roles_stmt)
                roles = {r.name: r for r in roles_result.scalars()}
                
                test_users = []
                user_templates = [
                    {"email": "manager@example.com", "first": "John", "last": "Manager", "role": "Manager"},
                    {"email": "approver@example.com", "first": "Jane", "last": "Approver", "role": "Manager"},
                    {"email": "finance@example.com", "first": "Bob", "last": "Finance", "role": "Admin"},
                    {"email": "user1@example.com", "first": "Alice", "last": "User", "role": "User"},
                    {"email": "viewer@example.com", "first": "Charlie", "last": "Viewer", "role": "Viewer"},
                ]
                
                for i, user_data in enumerate(user_templates[:request.num_test_users]):
                    user = User(
                        id=uuid4(),
                        email=user_data["email"],
                        username=user_data["email"].split('@')[0],
                        password_hash=hash_password("Test@123"),  # Default password for all test users
                        first_name=user_data["first"],
                        last_name=user_data["last"],
                        display_name=f"{user_data['first']} {user_data['last']}",
                        status="active",
                        email_verified=True,
                        metadata={"is_test_user": True}
                    )
                    db.add(user)
                    
                    # Assign role
                    if user_data["role"] in roles:
                        user_role = UserRole(
                            id=uuid4(),
                            user_id=user.id,
                            role_id=roles[user_data["role"]].id,
                            account_id=account_id,
                            granted_by=user.id
                        )
                        db.add(user_role)
                    
                    test_users.append({"email": user.email, "role": user_data["role"]})
                
                results["data_created"]["test_users"] = test_users
            
            # 2. Create sample AOP projects
            if request.create_sample_projects:
                from core_platform.entities.finance import AOPProject, AOPProjectYear
                
                # Get Finance workspace
                ws_stmt = select(Workspace).where(
                    Workspace.account_id == account_id,
                    Workspace.slug == "finance"
                )
                ws_result = await db.execute(ws_stmt)
                finance_workspace = ws_result.scalar_one_or_none()
                
                workspace_id = finance_workspace.id if finance_workspace else None
                
                projects = []
                project_templates = [
                    {"code": "IT-2024-001", "name": "Infrastructure Upgrade", "budget": 5000000, "dept": "IT"},
                    {"code": "MKT-2024-001", "name": "Marketing Campaign", "budget": 2000000, "dept": "Marketing"},
                    {"code": "OPS-2024-001", "name": "Operations Excellence", "budget": 3000000, "dept": "Operations"},
                    {"code": "HR-2024-001", "name": "Talent Development", "budget": 1000000, "dept": "HR"},
                    {"code": "ENG-2024-001", "name": "R&D Initiative", "budget": 8000000, "dept": "Engineering"},
                ]
                
                for proj_data in project_templates:
                    project = AOPProject(
                        id=uuid4(),
                        account_id=account_id,
                        workspace_id=workspace_id,
                        project_code=proj_data["code"],
                        project_name=proj_data["name"],
                        description=f"Test project for {proj_data['dept']}",
                        department=proj_data["dept"],
                        total_budget=proj_data["budget"],
                        budget_currency=account.currency,
                        status="active",
                        metadata={"is_test_data": True}
                    )
                    db.add(project)
                    
                    # Add project year
                    project_year = AOPProjectYear(
                        id=uuid4(),
                        project_id=project.id,
                        fiscal_year=2024,
                        allocated_budget=proj_data["budget"],
                        available_budget=proj_data["budget"] * 0.8,  # 80% available
                        budget_currency=account.currency
                    )
                    db.add(project_year)
                    
                    projects.append({"code": project.project_code, "name": project.project_name})
                
                results["data_created"]["aop_projects"] = projects
            
            # 3. Create sample CapEx proposals
            if request.create_sample_proposals:
                from core_platform.entities.finance import CapExProposal, ProposalStatus
                
                proposals = []
                proposal_templates = [
                    {"no": "CPX-2024-001", "title": "New Servers", "amount": 150000, "status": ProposalStatus.DRAFT},
                    {"no": "CPX-2024-002", "title": "Software Licenses", "amount": 50000, "status": ProposalStatus.SUBMITTED},
                    {"no": "CPX-2024-003", "title": "Security Upgrade", "amount": 75000, "status": ProposalStatus.PENDING_APPROVAL},
                    {"no": "CPX-2024-004", "title": "Office Renovation", "amount": 200000, "status": ProposalStatus.APPROVED},
                    {"no": "CPX-2024-005", "title": "Vehicle Fleet", "amount": 300000, "status": ProposalStatus.DRAFT},
                ]
                
                # Get workflow template if exists
                wf_stmt = select(WorkflowTemplate).where(
                    WorkflowTemplate.account_id == account_id,
                    WorkflowTemplate.slug == "capex-approval-template"
                )
                wf_result = await db.execute(wf_stmt)
                workflow_template = wf_result.scalar_one_or_none()
                
                for prop_data in proposal_templates:
                    proposal = CapExProposal(
                        id=uuid4(),
                        account_id=account_id,
                        workspace_id=workspace_id if 'workspace_id' in locals() else None,
                        proposal_no=prop_data["no"],
                        name=prop_data["title"],
                        description=f"Test proposal for {prop_data['title']}",
                        justification="Business need for testing",
                        budget_requested=prop_data["amount"],
                        currency=account.currency,
                        budget_base=prop_data["amount"],  # Same as requested for simplicity
                        status=prop_data["status"],
                        workflow_template_id=workflow_template.id if workflow_template else None,
                        metadata={"is_test_data": True}
                    )
                    db.add(proposal)
                    
                    proposals.append({"no": proposal.proposal_no, "title": proposal.name, "status": proposal.status.value})
                
                results["data_created"]["capex_proposals"] = proposals
            
            # 4. Create additional workflow templates
            if request.create_workflow_templates:
                templates = []
                template_data = [
                    {"slug": "purchase-approval", "name": "Purchase Order Approval", "domain": "procurement"},
                    {"slug": "expense-reimbursement", "name": "Expense Reimbursement", "domain": "finance"},
                    {"slug": "leave-request", "name": "Leave Request", "domain": "hr"},
                ]
                
                for tmpl in template_data:
                    existing = await db.execute(
                        select(WorkflowTemplate).where(
                            WorkflowTemplate.account_id == account_id,
                            WorkflowTemplate.slug == tmpl["slug"]
                        )
                    )
                    if not existing.scalar_one_or_none():
                        template = WorkflowTemplate(
                            id=uuid4(),
                            account_id=account_id,
                            slug=tmpl["slug"],
                            name=tmpl["name"],
                            domain=tmpl["domain"],
                            template_schema={"steps": [], "customizable": True},
                            created_by=uuid4()  # System created
                        )
                        db.add(template)
                        templates.append({"slug": template.slug, "name": template.name})
                
                results["data_created"]["workflow_templates"] = templates
            
            await db.commit()
            
            results["message"] = "Test data seeded successfully"
            results["warning"] = "Remember to disable this endpoint in production!"
            
            return results
            
    except Exception as e:
        logger.error(f"Test data seeding failed: {e}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Test data seeding failed: {str(e)}"
        )


@router.post("/{account_id}/load-templates", status_code=201)
async def load_workflow_templates(
    account_id: UUID,
    domains: Optional[List[str]] = Query(None, description="Specific domains to load (None = all)"),
    db: AsyncSession = Depends(get_async_db),
) -> Dict[str, Any]:
    """
    Load workflow templates from files for an account.
    
    This endpoint:
    - Loads workflow templates from JSON files in the workflow_templates directory
    - Can be filtered by domain (finance, hr, procurement, general, etc.)
    - Skips templates that already exist for the account
    - Templates are loaded based on account type if no domains specified
    
    Args:
        account_id: The account to load templates for
        domains: Optional list of domains to load (None = based on account type)
    
    Returns:
        Summary of loaded templates by domain
    """
    try:
        # Verify account exists
        account = await db.get(Account, account_id)
        if not account:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Account not found"
            )
        
        # Get the admin user for created_by
        admin_stmt = select(User).where(
            User.email == account.primary_email
        )
        admin_result = await db.execute(admin_stmt)
        admin_user = admin_result.scalar_one_or_none()
        
        if not admin_user:
            # Get any admin user for this account
            admin_role_stmt = select(UserRole).join(Role).where(
                Role.account_id == account_id,
                Role.name == "Admin"
            ).limit(1)
            admin_role_result = await db.execute(admin_role_stmt)
            admin_role = admin_role_result.scalar_one_or_none()
            
            if admin_role:
                admin_user_stmt = select(User).where(User.id == admin_role.user_id)
                admin_user_result = await db.execute(admin_user_stmt)
                admin_user = admin_user_result.scalar_one_or_none()
        
        if not admin_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No admin user found for this account"
            )
        
        async with db.begin():
            # Load templates using the service
            template_loader = WorkflowTemplateLoader(db)
            
            if domains:
                # Load specific domains
                templates_loaded = await template_loader.load_all_templates(
                    account_id=account_id,
                    created_by=admin_user.id,
                    domains=domains
                )
            else:
                # Load based on account type
                templates_loaded = await template_loader.provision_default_templates(
                    account_id=account_id,
                    account_type=account.type.value,
                    created_by=admin_user.id
                )
            
            await db.commit()
            
            # Prepare response
            total_templates = sum(len(templates) for templates in templates_loaded.values())
            
            response = {
                "account_id": str(account_id),
                "account_slug": account.slug,
                "account_type": account.type.value,
                "total_templates_loaded": total_templates,
                "templates_by_domain": {}
            }
            
            for domain, templates in templates_loaded.items():
                response["templates_by_domain"][domain] = [
                    {
                        "id": str(t.id),
                        "slug": t.slug,
                        "name": t.name,
                        "version": t.version
                    }
                    for t in templates
                ]
            
            response["message"] = f"Successfully loaded {total_templates} workflow templates"
            
            return response
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Template loading failed: {e}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Template loading failed: {str(e)}"
        )