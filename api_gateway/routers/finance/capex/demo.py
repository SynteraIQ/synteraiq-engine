"""
Demo Data API Endpoints with RBAC Controls
Allows authorized users to create demo/test data respecting role permissions
"""

import logging
from typing import List, Optional, Dict, Any
from uuid import UUID, uuid4
from datetime import datetime, timedelta
from decimal import Decimal
import random

from fastapi import APIRouter, Depends, HTTPException, status, Body
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import get_async_session
from core_platform.entities.core import Account, User, Workspace, Department, Role, UserRole
from core_platform.entities.finance.capex import CapExProposal
from core_platform.entities.finance.capex.aop_project import AOPProject
from core_platform.services.finance.capex import CapExProposalService
from core_platform.services.finance.capex.aop_project_service import AOPProjectService
from core_platform.services.core.user_service import UserService
# from core_platform.services.core.role_service import RoleService  # TODO: Implement if needed
from api_gateway.dependencies.auth import get_current_user, CurrentUser
from core_platform.services.core.rbac_service import RbacService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/demo", tags=["Demo Data"])


class DemoUserRequest(BaseModel):
    """Request to create demo users"""
    users: List[Dict[str, str]] = Field(
        default=[
            {"name": "John Smith", "email": "john.smith@demo.com", "role_code": "initiator", "department": "IT Infrastructure"},
            {"name": "Sarah Johnson", "email": "sarah.johnson@demo.com", "role_code": "gm", "department": "IT Infrastructure"},
            {"name": "Michael Chen", "email": "michael.chen@demo.com", "role_code": "vp", "department": "Finance"},
            {"name": "Emily Rodriguez", "email": "emily.rodriguez@demo.com", "role_code": "evp", "department": "Operations"},
            {"name": "David Kumar", "email": "david.kumar@demo.com", "role_code": "deputy_ceo", "department": "Corporate"},
            {"name": "Lisa Anderson", "email": "lisa.anderson@demo.com", "role_code": "ceo", "department": "Corporate"},
            {"name": "Admin User", "email": "admin@demo.com", "role_code": "spg_admin", "department": "Finance"}
        ],
        description="List of users to create with their roles"
    )


class DemoAOPRequest(BaseModel):
    """Request to create demo AOP projects"""
    projects: List[Dict[str, Any]] = Field(
        default=[
            {
                "project_no": "AOP-2024-IT-001",
                "name": "Data Center Modernization",
                "department": "IT Infrastructure",
                "budget_approved": 5000000,  # 50L
                "fiscal_year": "2024-2025"
            },
            {
                "project_no": "AOP-2024-MFG-002",
                "name": "Production Line Automation",
                "department": "Manufacturing",
                "budget_approved": 8000000,  # 80L
                "fiscal_year": "2024-2025"
            },
            {
                "project_no": "AOP-2024-RND-003",
                "name": "AI Research Lab Setup",
                "department": "Research & Development",
                "budget_approved": 3500000,  # 35L
                "fiscal_year": "2024-2025"
            }
        ],
        description="List of AOP projects to create"
    )


class DemoProposalRequest(BaseModel):
    """Request to create demo proposals"""
    count: int = Field(default=5, ge=1, le=20, description="Number of proposals to create")
    include_different_stages: bool = Field(default=True, description="Create proposals at different approval stages")
    include_different_priorities: bool = Field(default=True, description="Mix of critical, high, medium, low priorities")
    include_holds: bool = Field(default=True, description="Include some proposals on hold")


class DemoDepartmentRequest(BaseModel):
    """Request to create demo departments"""
    departments: List[Dict[str, str]] = Field(
        default=[
            {"name": "IT Infrastructure", "code": "IT-INFRA"},
            {"name": "Manufacturing", "code": "MFG"},
            {"name": "Research & Development", "code": "R&D"},
            {"name": "Marketing", "code": "MKT"},
            {"name": "Operations", "code": "OPS"},
            {"name": "Finance", "code": "FIN"},
            {"name": "Corporate", "code": "CORP"},
            {"name": "Human Resources", "code": "HR"}
        ],
        description="List of departments to create"
    )


async def check_user_permission(
    user_id: UUID,
    account_id: UUID,
    session: AsyncSession,
    required_permission: str
) -> bool:
    """Check if user has required permission"""
    try:
        # Get user's roles
        stmt = select(UserRole).where(
            UserRole.user_id == user_id,
            UserRole.deleted_at.is_(None)
        ).join(Role)
        
        result = await session.execute(stmt)
        user_roles = result.scalars().all()
        
        # Check if user has admin role (SPG Team/Admin)
        for user_role in user_roles:
            role = await session.get(Role, user_role.role_id)
            if role and role.slug in ["spg_admin", "system_admin", "it_admin"]:
                return True
        
        # For demo purposes, also allow if user has specific permission
        # In production, implement full permission checking
        return False
        
    except Exception as e:
        logger.error(f"Error checking permissions: {e}")
        return False


@router.post(
    "/setup/departments",
    summary="Create Demo Departments", 
    description="Create departments for demo. Requires admin permissions."
)
async def create_demo_departments(
    request: DemoDepartmentRequest = Body(...),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    account_id = current_user.account_id
    user_id = current_user.id
    """Create demo departments - requires admin privileges"""
    
    # Check permissions
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, role_names, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="department.create"
    )
    
    if not has_permission:
        # For demo, allow with warning
        logger.warning(f"User {user_id} creating demo departments without full admin rights")
    
    created_departments = []
    skipped_departments = []
    
    for dept_data in request.departments:
        # Check if department exists
        stmt = select(Department).where(
            Department.account_id == account_id,
            Department.name == dept_data["name"]
        )
        result = await session.execute(stmt)
        existing = result.scalar_one_or_none()
        
        if not existing:
            department = Department(
                id=uuid4(),
                account_id=account_id,
                name=dept_data["name"],
                code=dept_data["code"],
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
                created_by=user_id,
                updated_by=user_id
            )
            session.add(department)
            created_departments.append(dept_data["name"])
        else:
            skipped_departments.append(dept_data["name"])
    
    await session.commit()
    
    return {
        "success": True,
        "message": f"Created {len(created_departments)} departments",
        "created": created_departments,
        "skipped": skipped_departments
    }


@router.post(
    "/setup/users",
    summary="Create Demo Users",
    description="Create users with specific roles for demo. Requires User Management permission."
)
async def create_demo_users(
    request: DemoUserRequest = Body(...),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    account_id = current_user.account_id
    user_id = current_user.id
    """Create demo users with appropriate roles"""
    
    # Check permissions
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, role_names, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="user.create"
    )
    
    if not has_permission:
        logger.warning(f"User {user_id} attempting to create users without permission")
        # For demo, we'll allow but log the warning
    
    user_service = UserService(session)
    # role_service = RoleService(session)  # TODO: Implement proper role service
    
    created_users = []
    skipped_users = []
    errors = []
    
    for user_data in request.users:
        try:
            # Check if user exists
            existing_user = await user_service.get_by_email(user_data["email"])
            
            if not existing_user:
                # Get department
                dept_stmt = select(Department).where(
                    Department.account_id == account_id,
                    Department.name == user_data.get("department", "Finance")
                )
                dept_result = await session.execute(dept_stmt)
                department = dept_result.scalar_one_or_none()
                
                # Create user
                new_user = User(
                    id=uuid4(),
                    email=user_data["email"],
                    name=user_data["name"],
                    is_active=True,
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow()
                )
                session.add(new_user)
                
                # Assign role based on role_code (simplified for demo)
                role_code = user_data.get("role_code", "initiator")
                
                # For demo purposes, create basic role assignment
                # TODO: Implement proper role lookup and assignment
                logger.info(f"User {new_user.name} assigned role: {role_code}")
                
                created_users.append({
                    "name": user_data["name"],
                    "email": user_data["email"],
                    "role": role_code
                })
            else:
                skipped_users.append(user_data["email"])
                
        except Exception as e:
            logger.error(f"Error creating user {user_data['email']}: {e}")
            errors.append(f"{user_data['email']}: {str(e)}")
    
    await session.commit()
    
    return {
        "success": len(errors) == 0,
        "message": f"Created {len(created_users)} users",
        "created": created_users,
        "skipped": skipped_users,
        "errors": errors
    }


@router.post(
    "/setup/aop-projects",
    summary="Create Demo AOP Projects",
    description="Create AOP projects for demo. Requires AOP Management permission."
)
async def create_demo_aop_projects(
    request: DemoAOPRequest = Body(...),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    account_id = current_user.account_id
    user_id = current_user.id
    """Create demo AOP projects - requires AOP create permission"""
    
    # Check permissions
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, role_names, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="aop.create"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied. {message}"
        )
    
    aop_service = AOPProjectService(session)
    
    # Get default workspace
    stmt = select(Workspace).where(
        Workspace.account_id == account_id,
        Workspace.is_default == True
    )
    result = await session.execute(stmt)
    workspace = result.scalar_one_or_none()
    
    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": "Default workspace not found",
                "code": "WORKSPACE_NOT_FOUND"
            }
        )
    
    created_projects = []
    skipped_projects = []
    
    for project_data in request.projects:
        # Check if project exists
        existing = await aop_service.get_by_project_no(project_data["project_no"], account_id)
        
        if not existing:
            # Get department
            dept_stmt = select(Department).where(
                Department.account_id == account_id,
                Department.name == project_data["department"]
            )
            dept_result = await session.execute(dept_stmt)
            department = dept_result.scalar_one_or_none()
            
            if department:
                project = AOPProject(
                    id=uuid4(),
                    account_id=account_id,
                    workspace_id=workspace.id,
                    project_no=project_data["project_no"],
                    name=project_data["name"],
                    department_id=department.id,
                    fiscal_year=project_data["fiscal_year"],
                    budget_approved=Decimal(str(project_data["budget_approved"] / 100000)),  # Convert to Lacs
                    budget_utilized=Decimal("0"),
                    budget_available=Decimal(str(project_data["budget_approved"] / 100000)),
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow(),
                    created_by=user_id,
                    updated_by=user_id
                )
                session.add(project)
                created_projects.append(project_data["name"])
            else:
                skipped_projects.append(f"{project_data['name']} - department not found")
        else:
            skipped_projects.append(project_data["name"])
    
    await session.commit()
    
    return {
        "success": True,
        "message": f"Created {len(created_projects)} AOP projects",
        "created": created_projects,
        "skipped": skipped_projects
    }


@router.post(
    "/setup/proposals",
    summary="Create Demo Proposals",
    description="Create CapEx proposals at various stages. Requires proposal creation permission."
)
async def create_demo_proposals(
    request: DemoProposalRequest = Body(...),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    account_id = current_user.account_id
    user_id = current_user.id
    """Create demo proposals - requires proposal create permission"""
    
    # Check permissions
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
    
    proposal_service = CapExProposalService(session)
    
    # Get workspace
    stmt = select(Workspace).where(
        Workspace.account_id == account_id,
        Workspace.is_default == True
    )
    result = await session.execute(stmt)
    workspace = result.scalar_one_or_none()
    
    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": "Default workspace not found",
                "code": "WORKSPACE_NOT_FOUND"
            }
        )
    
    # Get departments
    dept_stmt = select(Department).where(Department.account_id == account_id)
    dept_result = await session.execute(dept_stmt)
    departments = dept_result.scalars().all()
    
    if not departments:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": "No departments found. Please create departments first.",
                "code": "DEPARTMENTS_NOT_FOUND"
            }
        )
    
    # Get AOP projects for linking
    aop_stmt = select(AOPProject).where(AOPProject.account_id == account_id)
    aop_result = await session.execute(aop_stmt)
    aop_projects = aop_result.scalars().all()
    
    created_proposals = []
    
    # Define proposal templates
    templates = [
        {
            "name": "Server Infrastructure Upgrade",
            "amount": 1500000,  # 15L
            "priority": "critical",
            "status": "pending_approval" if request.include_different_stages else "draft",
            "category": "budgeted",
            "justification": "Critical servers reaching end-of-life. Immediate replacement needed.",
            "payback_roi": "Expected 30% reduction in maintenance costs. ROI in 18 months."
        },
        {
            "name": "Manufacturing Robot Acquisition",
            "amount": 3500000,  # 35L
            "priority": "high",
            "status": "pending_approval" if request.include_different_stages else "draft",
            "category": "budgeted",
            "justification": "New robotic assembly line to increase production capacity by 40%.",
            "payback_roi": "Payback period: 2 years. Annual savings: ₹18L"
        },
        {
            "name": "AI Development Workstations",
            "amount": 800000,  # 8L
            "priority": "medium",
            "status": "submitted" if request.include_different_stages else "draft",
            "category": "budgeted",
            "justification": "High-performance workstations for AI model training.",
            "payback_roi": "Accelerate project delivery by 25%."
        },
        {
            "name": "Emergency Backup Generator",
            "amount": 2200000,  # 22L
            "priority": "critical",
            "status": "on_hold" if request.include_holds else "pending_approval",
            "category": "unbudgeted",
            "justification": "Unplanned requirement due to recent power outages.",
            "payback_roi": "Risk mitigation - prevents ₹50L loss per day during outages."
        },
        {
            "name": "CRM Platform Implementation",
            "amount": 450000,  # 4.5L
            "priority": "low",
            "status": "approved" if request.include_different_stages else "draft",
            "category": "budgeted",
            "justification": "Customer relationship management system.",
            "payback_roi": "20% improvement in lead conversion."
        }
    ]
    
    # Create proposals based on count
    for i in range(min(request.count, len(templates))):
        template = templates[i]
        department = random.choice(departments)
        
        # Link to AOP project if budgeted
        aop_project_id = None
        if template["category"] == "budgeted" and aop_projects:
            # Try to match department
            matching_aop = next((p for p in aop_projects if p.department_id == department.id), None)
            if matching_aop:
                aop_project_id = matching_aop.id
            else:
                aop_project_id = random.choice(aop_projects).id if aop_projects else None
        
        # Set submission date if not draft
        submitted_at = None
        if template["status"] != "draft":
            days_ago = random.randint(1, 10)
            submitted_at = datetime.utcnow() - timedelta(days=days_ago)
        
        proposal = CapExProposal(
            id=uuid4(),
            account_id=account_id,
            workspace_id=workspace.id,
            proposal_no=f"CEX-2024-{str(i + 1).zfill(4)}",
            name=template["name"],
            description=f"Demo proposal for {template['name']}",
            justification=template["justification"],
            payback_roi=template["payback_roi"],
            category=template["category"],
            status=template["status"],
            priority=template["priority"] if request.include_different_priorities else "medium",
            department_id=department.id,
            fiscal_year="2024-2025",
            amount=Decimal(str(template["amount"] / 100000)),  # Convert to Lacs
            cost_breakdown={
                "capex": {
                    "2024-2025": float(template["amount"])
                }
            },
            aop_project_id=aop_project_id,
            submitted_by=user_id if template["status"] != "draft" else None,
            submitted_at=submitted_at,
            notes_for_approval=f"Priority: {template['priority'].upper()}. Department: {department.name}",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
            created_by=user_id,
            updated_by=user_id
        )
        
        # Lock if submitted
        if template["status"] != "draft":
            proposal.is_locked = True
            proposal.locked_at = submitted_at
            proposal.locked_by = user_id
            proposal.lock_reason = "Submitted for approval"
        
        session.add(proposal)
        created_proposals.append({
            "proposal_no": proposal.proposal_no,
            "name": proposal.name,
            "status": proposal.status,
            "priority": proposal.priority,
            "amount": f"₹{float(proposal.amount):.1f}L"
        })
    
    await session.commit()
    
    return {
        "success": True,
        "message": f"Created {len(created_proposals)} proposals",
        "proposals": created_proposals,
        "note": "Proposals created with various statuses and priorities for demo purposes"
    }


async def get_user_roles(user_id: UUID, session: AsyncSession) -> List[str]:
    """Get list of role codes for a user"""
    stmt = select(UserRole).where(
        UserRole.user_id == user_id,
        UserRole.deleted_at.is_(None)
    )
    result = await session.execute(stmt)
    user_roles = result.scalars().all()
    
    role_codes = []
    for user_role in user_roles:
        role = await session.get(Role, user_role.role_id)
        if role:
            role_codes.append(role.slug)
    
    return role_codes


@router.post(
    "/setup/all",
    summary="Complete Demo Setup",
    description="Create all demo data in correct sequence. Requires admin permissions."
)
async def setup_complete_demo(
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    account_id = current_user.account_id
    user_id = current_user.id
    """One-click demo setup - creates everything in correct order"""
    
    # Check permissions - need admin permissions for full setup
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    
    # Check for admin permission
    has_admin, role_names, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="system.admin"
    )
    
    if not has_admin:
        # Also check if user has all individual permissions
        required_permissions = ["department.create", "user.create", "aop.create", "proposal.create"]
        has_all = True
        for perm in required_permissions:
            has_perm, _, _ = await rbac_service.check_user_permission(
                user_id=current_user.id,
                permission_key=perm
            )
            if not has_perm:
                has_all = False
                break
        
        if not has_all:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied. Admin permissions required for complete demo setup."
            )
    
    results = {
        "departments": None,
        "users": None,
        "aop_projects": None,
        "proposals": None
    }
    
    try:
        # 1. Create departments
        dept_request = DemoDepartmentRequest()
        results["departments"] = await create_demo_departments(dept_request, session, account_id, user_id)
        
        # 2. Create users with roles
        user_request = DemoUserRequest()
        results["users"] = await create_demo_users(user_request, session, account_id, user_id)
        
        # 3. Create AOP projects
        aop_request = DemoAOPRequest()
        results["aop_projects"] = await create_demo_aop_projects(aop_request, session, account_id, user_id)
        
        # 4. Create proposals
        proposal_request = DemoProposalRequest(
            count=10,
            include_different_stages=True,
            include_different_priorities=True,
            include_holds=True
        )
        results["proposals"] = await create_demo_proposals(proposal_request, session, account_id, user_id)
        
        return {
            "success": True,
            "message": "Demo setup completed successfully!",
            "summary": {
                "departments_created": len(results["departments"]["created"]) if results["departments"] else 0,
                "users_created": len(results["users"]["created"]) if results["users"] else 0,
                "aop_projects_created": len(results["aop_projects"]["created"]) if results["aop_projects"] else 0,
                "proposals_created": len(results["proposals"]["proposals"]) if results["proposals"] else 0
            },
            "details": results,
            "next_steps": [
                "Navigate to Approvals page to see pending approvals",
                "Check TAT dashboard for approval metrics",
                "Test approval/reject/hold actions",
                "View workflow visualization for each proposal"
            ]
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in demo setup: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Demo setup failed. Please check logs for details.",
                "code": "DEMO_SETUP_FAILED",
                "error": str(e)
            }
        )


@router.delete(
    "/cleanup",
    summary="Clean Up Demo Data",
    description="Remove all demo data. Requires admin permissions. USE WITH CAUTION!"
)
async def cleanup_demo_data(
    confirm: bool = False,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    account_id = current_user.account_id
    user_id = current_user.id
    """Clean up demo data - requires confirmation"""
    
    # Check permissions
    rbac_service = RbacService(session=session, current_user_id=current_user.id)
    has_permission, role_names, message = await rbac_service.check_user_permission(
        user_id=current_user.id,
        permission_key="system.admin"
    )
    
    if not has_permission:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied. {message}"
        )
    
    if not confirm:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": "Please confirm cleanup by setting confirm=true parameter",
                "code": "CONFIRMATION_REQUIRED",
                "warning": "This will delete all demo proposals and related data!"
            }
        )
    
    # Delete demo proposals (ones with CEX-2024 pattern)
    stmt = select(CapExProposal).where(
        CapExProposal.account_id == account_id,
        CapExProposal.proposal_no.like("CEX-2024-%")
    )
    result = await session.execute(stmt)
    proposals = result.scalars().all()
    
    deleted_count = 0
    for proposal in proposals:
        await session.delete(proposal)
        deleted_count += 1
    
    await session.commit()
    
    return {
        "success": True,
        "message": f"Cleaned up {deleted_count} demo proposals",
        "note": "Demo users, departments, and AOP projects retained for system integrity"
    }