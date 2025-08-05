from functools import wraps
from typing import Any, Dict, Optional
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Request
from sqlalchemy import and_
from sqlalchemy.orm import Session

from api.db.database import get_db
from api.entities.core.account import Account
from api.entities.core.enums import UserRole
from api.entities.core.organization import Organization, OrganizationStatus
from api.entities.core.user import User


class MultiTenantMiddleware:
    """Middleware for handling multi-tenant context and permissions"""

    def __init__(self, secret_key: str):
        self.secret_key = secret_key

    def get_current_user_id(self, request: Request) -> Optional[UUID]:
        """Extract user ID from JWT token"""
        auth_header = request.headers.get("Authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            return None

        token = auth_header.split(" ")[1]
        try:
            payload = jwt.decode(token, self.secret_key, algorithms=["HS256"])
            return UUID(payload.get("user_id"))
        except (jwt.InvalidTokenError, ValueError):
            return None

    def get_user_context(self, request: Request, db: Session) -> Dict[str, Any]:
        """Get user context from request"""
        user_id = self.get_current_user_id(request)
        if not user_id:
            return {}

        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            return {}  # Get user roles
        user_roles = [role.role.value for role in user.user_roles]

        return {
            "user_id": user.id,
            "account_id": user.account_id,
            "organization_id": user.organization_id,
            "email": user.email,
            "is_active": user.is_active,
            "roles": user_roles,
        }

    def require_authentication(self, request: Request):
        """Require user authentication"""
        user_id = self.get_current_user_id(request)
        if not user_id:
            raise HTTPException(status_code=401, detail="Authentication required")
        return user_id

    def require_account_access(self, account_id: UUID):
        """Require access to specific account"""

        def decorator(func):
            @wraps(func)
            async def wrapper(
                request: Request, db: Session = Depends(get_db), *args, **kwargs
            ):
                user_id = self.require_authentication(request)

                # Validate account access
                user = (
                    db.query(User)
                    .filter(and_(User.id == user_id, User.account_id == account_id))
                    .first()
                )

                if not user:
                    raise HTTPException(
                        status_code=403, detail="Access denied to account"
                    )

                return await func(request, db, *args, **kwargs)

            return wrapper

        return decorator

    def require_organization_access(self, organization_id: UUID):
        """Require access to specific organization"""

        def decorator(func):
            @wraps(func)
            async def wrapper(
                request: Request, db: Session = Depends(get_db), *args, **kwargs
            ):
                user_id = self.require_authentication(request)

                # Validate organization access
                user = (
                    db.query(User)
                    .filter(
                        and_(
                            User.id == user_id, User.organization_id == organization_id
                        )
                    )
                    .first()
                )

                if not user:
                    raise HTTPException(
                        status_code=403, detail="Access denied to organization"
                    )

                return await func(request, db, *args, **kwargs)

            return wrapper

        return decorator

    def scope_by_user_context(self, include_cross_org: bool = False):
        """Scope data access by user context"""

        def decorator(func):
            @wraps(func)
            async def wrapper(
                request: Request, db: Session = Depends(get_db), *args, **kwargs
            ):
                user_id = self.require_authentication(request)

                # Add user context to request state
                request.state.user_context = self.get_user_context(request, db)
                request.state.include_cross_org = include_cross_org

                return await func(request, db, *args, **kwargs)

            return wrapper

        return decorator


def get_current_user_id(request: Request) -> Optional[UUID]:
    """Dependency to get current user ID"""
    return (
        request.state.user_context.get("user_id")
        if hasattr(request.state, "user_context")
        else None
    )


def get_current_account_id(request: Request) -> Optional[UUID]:
    """Dependency to get current account ID"""
    return (
        request.state.user_context.get("account_id")
        if hasattr(request.state, "user_context")
        else None
    )


def get_current_organization_id(request: Request) -> Optional[UUID]:
    """Dependency to get current organization ID"""
    return (
        request.state.user_context.get("organization_id")
        if hasattr(request.state, "user_context")
        else None
    )


def get_user_context(request: Request) -> Dict[str, Any]:
    """Dependency to get user context"""
    return request.state.user_context if hasattr(request.state, "user_context") else {}


def require_super_admin(request: Request):
    """Require super admin role"""
    user_context = getattr(request.state, "user_context", {})
    roles = user_context.get("roles", [])

    if "super_admin" not in roles:
        raise HTTPException(status_code=403, detail="Super admin access required")

    return True


def require_organization_admin(request: Request):
    """Require organization admin role"""
    user_context = getattr(request.state, "user_context", {})
    roles = user_context.get("roles", [])

    if "organization_admin" not in roles and "super_admin" not in roles:
        raise HTTPException(
            status_code=403, detail="Organization admin access required"
        )

    return True
