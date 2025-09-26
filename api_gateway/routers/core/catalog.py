"""
Catalog API endpoints for retrieving system information
"""

from typing import Dict, Any, List, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload, subqueryload

from core_platform.db.async_session import get_async_session
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from core_platform.entities.core.workspace import Workspace
from core_platform.entities.core.department import Department
from core_platform.entities.core.memberships import WorkspaceMembership
from core_platform.entities.core.rbac import Role, RolePermission, Permission
from core_platform.services.core.permission_registry import PermissionRegistry
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)

router = APIRouter(
    prefix="/catalog",
    tags=["Catalog"],
    responses={404: {"description": "Not found"}},
)


# ================================================================================
# MODULE CATALOG ENDPOINTS
# ================================================================================

@router.get(
    "/modules",
    summary="Get available modules",
    description="Get list of all available platform and product modules"
)
async def get_modules_catalog(
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get catalog of all available modules with their features and permissions.

    Returns:
        Categorized list of platform and product modules
    """

    modules_catalog = {
        "platform": [
            {
                "id": "core",
                "name": "Core",
                "display_name": "Core Platform",
                "description": "User management, workspace management, and authentication",
                "category": "platform",
                "required": True,
                "icon": "users",
                "features": [
                    "User Management",
                    "Role & Permission Management",
                    "Workspace Management",
                    "Department Management",
                    "Authentication & SSO",
                    "Audit Logging"
                ],
                "permissions": [
                    "user.read", "user.create", "user.update", "user.delete",
                    "role.read", "role.create", "role.update", "role.delete",
                    "workspace.read", "workspace.create", "workspace.update", "workspace.delete",
                    "department.read", "department.create", "department.update", "department.delete"
                ]
            }
        ],
        "product": [
            {
                "id": "capex",
                "name": "CapEx",
                "display_name": "Capital Expenditure",
                "description": "Manage capital expenditure proposals and approvals",
                "category": "product",
                "required": False,
                "icon": "dollar-sign",
                "features": [
                    "Proposal Creation & Management",
                    "Multi-level Approval Workflows",
                    "Budget Impact Analysis",
                    "ROI Calculations",
                    "Document Attachments",
                    "Audit Trail",
                    "Reporting & Analytics"
                ],
                "permissions": [
                    "capex.proposal.read",
                    "capex.proposal.create",
                    "capex.proposal.update",
                    "capex.proposal.delete",
                    "capex.proposal.submit",
                    "capex.proposal.approve",
                    "capex.proposal.reject"
                ],
                "pricing": {
                    "model": "per_user",
                    "trial_available": True,
                    "trial_days": 30
                }
            },
            {
                "id": "aop",
                "name": "AOP",
                "display_name": "Annual Operating Plan",
                "description": "Annual planning and budgeting system",
                "category": "product",
                "required": False,
                "icon": "calendar",
                "features": [
                    "Annual Budget Planning",
                    "Department Budget Allocation",
                    "Variance Analysis",
                    "Forecast Management",
                    "Period Close Management",
                    "Consolidated Reporting",
                    "What-if Scenarios"
                ],
                "permissions": [
                    "aop.project.read",
                    "aop.project.create",
                    "aop.project.update",
                    "aop.budget.allocate",
                    "aop.budget.approve",
                    "aop.report.generate"
                ],
                "pricing": {
                    "model": "per_user",
                    "trial_available": True,
                    "trial_days": 30
                }
            },
            {
                "id": "field",
                "name": "Field",
                "display_name": "Field Operations",
                "description": "Field service and operations management",
                "category": "product",
                "required": False,
                "icon": "map-pin",
                "features": [
                    "Field Service Management",
                    "Work Order Management",
                    "Asset Tracking",
                    "Maintenance Scheduling",
                    "Mobile Field App",
                    "GPS Tracking",
                    "Inventory Management"
                ],
                "permissions": [
                    "field.workorder.read",
                    "field.workorder.create",
                    "field.workorder.update",
                    "field.asset.manage",
                    "field.inventory.manage"
                ],
                "pricing": {
                    "model": "per_user",
                    "trial_available": True,
                    "trial_days": 14
                }
            }
        ]
    }

    return {
        "success": True,
        "data": {
            "modules": modules_catalog,
            "total_platform": len(modules_catalog["platform"]),
            "total_product": len(modules_catalog["product"])
        }
    }


# ================================================================================
# WORKSPACE CATALOG ENDPOINTS
# ================================================================================

@router.get(
    "/workspaces",
    summary="Get user's workspaces with details",
    description="Get all workspaces accessible to the user with module information"
)
async def get_workspaces_catalog(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get detailed workspace information for the current user.

    Returns:
        List of workspaces with enabled modules and member counts
    """
    try:
        # Get user's workspace memberships with workspace details
        stmt = (
            select(WorkspaceMembership)
            .options(selectinload(WorkspaceMembership.workspace))
            .where(
                WorkspaceMembership.user_id == current_user.id,
                WorkspaceMembership.status == 'active'
            )
        )

        result = await session.execute(stmt)
        memberships = result.scalars().all()

        workspaces = []
        for membership in memberships:
            workspace = membership.workspace
            if workspace and not workspace.deleted_at:
                # Count members in this workspace
                member_count_stmt = select(WorkspaceMembership).where(
                    WorkspaceMembership.workspace_id == workspace.id,
                    WorkspaceMembership.status == 'active'
                )
                member_result = await session.execute(member_count_stmt)
                member_count = len(member_result.scalars().all())

                workspaces.append({
                    "id": str(workspace.id),
                    "name": workspace.name,
                    "slug": workspace.slug,
                    "description": workspace.description,
                    "is_default": workspace.settings.get("is_default", False) if workspace.settings else False,
                    "enabled_modules": workspace.settings.get("enabled_modules", []) if workspace.settings else [],
                    "settings": {
                        "default_currency": workspace.settings.get("default_currency", "USD") if workspace.settings else "USD",
                        "timezone": workspace.settings.get("timezone", "UTC") if workspace.settings else "UTC"
                    },
                    "member_count": member_count,
                    "joined_at": membership.joined_at.isoformat() if membership.joined_at else None,
                    "role": membership.role if hasattr(membership, 'role') else "member"
                })

        # Sort workspaces: default first, then alphabetically
        workspaces.sort(key=lambda w: (not w["is_default"], w["name"]))

        # Identify current workspace
        current_workspace_id = str(current_user.workspace_id) if current_user.workspace_id else None

        return {
            "success": True,
            "data": {
                "current_workspace_id": current_workspace_id,
                "workspaces": workspaces,
                "total": len(workspaces)
            }
        }

    except Exception as e:
        logger.error(f"Error getting workspace catalog: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to retrieve workspace catalog",
                "code": "WORKSPACE_CATALOG_ERROR"
            }
        )


# ================================================================================
# DEPARTMENT CATALOG ENDPOINTS
# ================================================================================

@router.get(
    "/departments",
    summary="Get account departments",
    description="Get all departments in the user's account"
)
async def get_departments_catalog(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get all departments in the user's account.

    Returns:
        Hierarchical list of departments
    """
    try:
        # Get all departments for the account
        stmt = (
            select(Department)
            .where(
                Department.account_id == current_user.account_id,
                Department.deleted_at.is_(None)
            )
            .order_by(Department.name)
        )

        result = await session.execute(stmt)
        departments = result.scalars().all()

        # Build department hierarchy
        dept_list = []
        dept_map = {}

        # First pass: create all department objects
        for dept in departments:
            dept_obj = {
                "id": str(dept.id),
                "name": dept.name,
                "code": dept.code,
                "description": dept.description,
                "parent_id": str(dept.parent_id) if dept.parent_id else None,
                "head_user_id": str(dept.head_user_id) if dept.head_user_id else None,
                "status": dept.status,
                "settings": dept.settings or {},
                "children": []
            }
            dept_map[str(dept.id)] = dept_obj

            # Add to root level if no parent
            if not dept.parent_id:
                dept_list.append(dept_obj)

        # Second pass: build hierarchy
        for dept_id, dept_obj in dept_map.items():
            if dept_obj["parent_id"] and dept_obj["parent_id"] in dept_map:
                parent = dept_map[dept_obj["parent_id"]]
                parent["children"].append(dept_obj)

        return {
            "success": True,
            "data": {
                "departments": dept_list,
                "total": len(departments),
                "hierarchy_depth": _calculate_hierarchy_depth(dept_list)
            }
        }

    except Exception as e:
        logger.error(f"Error getting department catalog: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to retrieve department catalog",
                "code": "DEPARTMENT_CATALOG_ERROR"
            }
        )


# ================================================================================
# PERMISSIONS CATALOG ENDPOINTS
# ================================================================================

@router.get(
    "/permissions",
    summary="Get available permissions",
    description="Get list of all available permissions in the system"
)
async def get_permissions_catalog(
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get catalog of all available permissions grouped by module.

    Returns:
        Categorized list of permissions
    """

    # Get permissions from the registry
    registry = PermissionRegistry()
    all_permissions = registry.get_all()

    # Group permissions by module
    permissions_by_module = {}
    for perm_key, perm_data in all_permissions.items():
        module = perm_key.split('.')[0]
        if module not in permissions_by_module:
            permissions_by_module[module] = []

        permissions_by_module[module].append({
            "key": perm_key,
            "display_name": perm_data.name,
            "description": perm_data.description,
            "category": perm_data.category
        })

    return {
        "success": True,
        "data": {
            "permissions": permissions_by_module,
            "total": len(all_permissions),
            "modules": list(permissions_by_module.keys())
        }
    }


# ================================================================================
# ROLES CATALOG ENDPOINTS
# ================================================================================

@router.get(
    "/roles",
    summary="Get available roles",
    description="Get list of all available roles in the account"
)
async def get_roles_catalog(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get catalog of all available roles in the user's account.

    Returns:
        List of roles with their permissions
    """
    try:
        # Get all roles for the account with role_permissions and nested permission relationship
        stmt = (
            select(Role)
            .options(
                selectinload(Role.role_permissions).selectinload(RolePermission.permission)
            )
            .where(
                Role.account_id == current_user.account_id,
                Role.deleted_at.is_(None)
            )
            .order_by(Role.name)
        )

        result = await session.execute(stmt)
        roles = result.scalars().unique().all()

        role_list = []
        for role in roles:
            # Extract permission keys from role_permissions
            permission_keys = []
            if role.role_permissions:
                for rp in role.role_permissions:
                    if hasattr(rp, 'permission') and rp.permission:
                        permission_keys.append(rp.permission.key)

            role_list.append({
                "id": str(role.id),
                "name": role.slug if hasattr(role, 'slug') else role.name,
                "display_name": role.name,
                "description": role.description,
                "type": role.role_level if hasattr(role, 'role_level') else "custom",
                "is_system": role.is_system if hasattr(role, 'is_system') else False,
                "permissions": permission_keys,
                "permission_count": len(permission_keys),
                "created_at": role.created_at.isoformat() if role.created_at else None
            })

        return {
            "success": True,
            "data": {
                "roles": role_list,
                "total": len(roles)
            }
        }

    except Exception as e:
        logger.error(f"Error getting roles catalog: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Failed to retrieve roles catalog",
                "code": "ROLES_CATALOG_ERROR"
            }
        )


# ================================================================================
# COMBINED CATALOG ENDPOINT
# ================================================================================

@router.get(
    "/all",
    summary="Get complete catalog",
    description="Get all catalog information in one call"
)
async def get_complete_catalog(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get complete catalog information including modules, workspaces, departments, and roles.

    Returns:
        Complete catalog data
    """

    # Get all catalog data
    modules = await get_modules_catalog(current_user)
    workspaces = await get_workspaces_catalog(current_user, session)
    departments = await get_departments_catalog(current_user, session)
    roles = await get_roles_catalog(current_user, session)
    permissions = await get_permissions_catalog(current_user)

    return {
        "success": True,
        "data": {
            "modules": modules["data"],
            "workspaces": workspaces["data"],
            "departments": departments["data"],
            "roles": roles["data"],
            "permissions": permissions["data"],
            "user_context": {
                "user_id": str(current_user.id),
                "account_id": str(current_user.account_id),
                "current_workspace_id": str(current_user.workspace_id) if current_user.workspace_id else None,
                "current_roles": current_user.roles,
                "current_permissions": current_user.permissions
            }
        }
    }


# ================================================================================
# HELPER FUNCTIONS
# ================================================================================

def _calculate_hierarchy_depth(departments: List[Dict], depth: int = 0) -> int:
    """Calculate the maximum depth of department hierarchy."""
    if not departments:
        return depth

    max_depth = depth
    for dept in departments:
        if dept.get("children"):
            child_depth = _calculate_hierarchy_depth(dept["children"], depth + 1)
            max_depth = max(max_depth, child_depth)

    return max_depth