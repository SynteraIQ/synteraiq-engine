from datetime import datetime, timedelta
from typing import Any, Dict, Optional

from fastapi import HTTPException, status
from jose import JWTError, jwt
from sqlalchemy import and_
from sqlalchemy.orm import Session

from api.entities.core.account import Account
from api.entities.core.enums import UserRole
from api.entities.core.organization import Organization
from api.entities.core.user import User, UserRoleAssignment
from api.framework.auth.jwt import create_jwt_token, decode_jwt_token


class AuthService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def authenticate_user(self, email: str) -> Optional[Dict[str, Any]]:
        """
        Authenticate user by email and return tenant information
        """
        try:
            print(f"🔍 Authenticating user: {email}")
            # Find user by email
            user = self.db.query(User).filter(User.email == email).first()
            if not user:
                print(f"❌ User not found: {email}")
                return None

            print(f"✅ User found: {user.id}")
            # Check if user is active
            if not user.is_active:
                print(f"❌ User not active: {user.id}")
                return None

            print(f"✅ User is active: {user.id}")
            # Get account information
            account = (
                self.db.query(Account).filter(Account.id == user.account_id).first()
            )
            if not account:
                print(f"❌ Account not found: {user.account_id}")
                return None

            print(f"✅ Account found: {account.id}, status: {account.status.value}")

            if account.status.value.lower() != "active":
                print(f"❌ Account not active: {account.status.value}")
                return None

            print(f"✅ Account is active: {account.id}")
            # Get organization information (if applicable)
            organization = None
            if user.organization_id:
                organization = (
                    self.db.query(Organization)
                    .filter(Organization.id == user.organization_id)
                    .first()
                )
            # Get user roles
            user_roles = (
                self.db.query(UserRoleAssignment)
                .filter(
                    and_(
                        UserRoleAssignment.user_id == user.id,
                        UserRoleAssignment.account_id == user.account_id,
                    )
                )
                .all()
            )

            print(f"✅ Found {len(user_roles)} roles for user")
            # Prepare response
            auth_data = {
                "user": {
                    "id": str(user.id),
                    "email": user.email,
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "is_verified": user.is_verified,
                    "is_active": user.is_active,
                },
                "account": {
                    "id": str(account.id),
                    "name": account.name,
                    "slug": account.slug,
                    "status": account.status.value,
                },
                "organization": None,
                "roles": [role.role.value for role in user_roles],
            }

            if organization:
                auth_data["organization"] = {
                    "id": str(organization.id),
                    "name": organization.name,
                    "slug": organization.slug,
                }

            print(f"✅ Authentication successful for user: {user.id}")
            return auth_data

        except Exception as e:
            print(f"❌ Authentication error: {str(e)}")
            return None

    def resolve_tenant_context(self, user_id: str, account_id: str) -> Dict[str, Any]:
        """
        Resolve tenant context for a user
        """
        try:
            # Get user's primary organization
            user = (
                self.db.query(User)
                .filter(and_(User.id == user_id, User.account_id == account_id))
                .first()
            )

            if not user:
                return None
            # Get account
            account = self.db.query(Account).filter(Account.id == account_id).first()
            # Get organization (if user belongs to one)
            organization = None
            if user.organization_id:
                organization = (
                    self.db.query(Organization)
                    .filter(Organization.id == user.organization_id)
                    .first()
                )
            # Get user roles to determine context
            user_roles = (
                self.db.query(UserRoleAssignment)
                .filter(
                    and_(UserRoleAssignment.user_id == user_id, UserRoleAssignment.account_id == account_id)
                )
                .all()
            )
            # Determine context based on roles
            context = "general"
            if any(role.role.value == "capex_admin" for role in user_roles):
                context = "capex"
            elif any(role.role.value == "admin" for role in user_roles):
                context = "admin"

            return {
                "context": context,
                "account": {
                    "id": str(account.id),
                    "name": account.name,
                    "slug": account.slug,
                },
                "organization": (
                    {
                        "id": str(organization.id),
                        "name": organization.name,
                        "slug": organization.slug,
                    }
                    if organization
                    else None
                ),
                "roles": [role.role.value for role in user_roles],
            }

        except Exception as e:
            print(f"Tenant resolution error: {str(e)}")
            return None

    def update_last_login(self, user_id: str) -> bool:
        """
        Update user's last login timestamp
        """
        try:
            user = self.db.query(User).filter(User.id == user_id).first()
            if user:
                user.last_login_at = datetime.utcnow()
                self.db.commit()
                return True
            return False
        except Exception as e:
            print(f"Update last login error: {str(e)}")
            self.db.rollback()
            return False

    def validate_user_access(
        self, user_id: str, account_id: str, organization_id: Optional[str] = None
    ) -> bool:
        """
        Validate if user has access to the specified tenant
        """
        try:
            query = self.db.query(User).filter(
                and_(
                    User.id == user_id,
                    User.account_id == account_id,
                    User.is_active == True,
                )
            )

            if organization_id:
                query = query.filter(User.organization_id == organization_id)

            user = query.first()
            return user is not None

        except Exception as e:
            print(f"Access validation error: {str(e)}")
            return False
