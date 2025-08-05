import logging
import re
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import and_, desc, func, or_
from sqlalchemy.orm import Session

from api.db.database import get_db
from api.entities.core.account import Account, AccountAdmin, AccountStatus
from api.entities.core.organization import Organization
from api.entities.core.user import User
from api.framework.auth.auth import get_password_hash
from api.schemas.core.account import (
    AccountAdminCreate,
    AccountAdminListResponse,
    AccountAdminResponse,
    AccountCreate,
    AccountListResponse,
    AccountResponse,
    AccountUpdate,
)


class AccountService:
    """Service for managing accounts"""

    def __init__(self, db: Session) -> None:
        self.db = db

    # ============================================================================
    # ACCOUNT MANAGEMENT
    # ============================================================================
    def create_account(
        self, account_data: AccountCreate, created_by: Optional[UUID] = None
    ) -> Account:
        """Create a new account"""
        # Generate slug if not provided
        if not account_data.slug:
            account_data.slug = self._generate_slug(account_data.name)

        # Check if slug already exists
        if self.db.query(Account).filter(Account.slug == account_data.slug).first():
            raise ValueError(f"Account with slug '{account_data.slug}' already exists")

        account = Account(**account_data.dict(), created_by=created_by)

        self.db.add(account)
        self.db.commit()
        self.db.refresh(account)
        return account

    def get_account(self, account_id: UUID) -> Optional[Account]:
        """Get account by ID"""
        return self.db.query(Account).filter(Account.id == account_id).first()

    def get_account_by_slug(self, slug: str) -> Optional[Account]:
        """Get account by slug"""
        return self.db.query(Account).filter(Account.slug == slug).first()

    def update_account(
        self, account_id: UUID, account_data: AccountUpdate
    ) -> Optional[Account]:
        """Update account"""
        account = self.get_account(account_id)
        if not account:
            return None

        update_data = account_data.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(account, field, value)

        account.updated_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(account)
        return account

    def delete_account(self, account_id: UUID) -> bool:
        """Delete account"""
        account = self.get_account(account_id)
        if not account:
            return False

        self.db.delete(account)
        self.db.commit()
        return True

    def list_accounts(
        self, skip: int = 0, limit: int = 100, status: Optional[AccountStatus] = None
    ) -> AccountListResponse:
        """List accounts with pagination and filtering"""
        query = self.db.query(Account)

        if status:
            query = query.filter(Account.status == status)

        total = query.count()
        accounts = query.offset(skip).limit(limit).all()

        return AccountListResponse(
            accounts=accounts, total=total, skip=skip, limit=limit
        )

    def activate_account(self, account_id: UUID) -> Optional[Account]:
        """Activate an account"""
        account = self.get_account(account_id)
        if not account:
            return None

        account.status = AccountStatus.ACTIVE
        account.updated_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(account)
        return account

    def suspend_account(self, account_id: UUID) -> Optional[Account]:
        """Suspend an account"""
        account = self.get_account(account_id)
        if not account:
            return None

        account.status = AccountStatus.SUSPENDED
        account.updated_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(account)
        return account

    # ============================================================================
    # ACCOUNT ADMIN MANAGEMENT
    # ============================================================================
    def create_account_admin(
        self,
        admin_data: AccountAdminCreate,
        account_id: UUID,
        created_by: Optional[UUID] = None,
    ) -> AccountAdmin:
        """Create an account admin"""
        admin = AccountAdmin(
            **admin_data.dict(), account_id=account_id, created_by=created_by
        )

        self.db.add(admin)
        self.db.commit()
        self.db.refresh(admin)
        return admin

    def get_account_admin(self, admin_id: UUID) -> Optional[AccountAdmin]:
        """Get account admin by ID"""
        return self.db.query(AccountAdmin).filter(AccountAdmin.id == admin_id).first()

    def list_account_admins(
        self, account_id: UUID, skip: int = 0, limit: int = 100
    ) -> AccountAdminListResponse:
        """List account admins"""
        query = self.db.query(AccountAdmin).filter(
            AccountAdmin.account_id == account_id
        )

        total = query.count()
        admins = query.offset(skip).limit(limit).all()

        return AccountAdminListResponse(
            admins=admins, total=total, skip=skip, limit=limit
        )

    # ============================================================================
    # UTILITY METHODS
    # ============================================================================
    def _generate_slug(self, name: str) -> str:
        """Generate a URL-friendly slug from a name"""
        # Convert to lowercase and replace spaces/special chars with hyphens
        slug = re.sub(r"[^a-zA-Z0-9\s-]", "", name.lower())
        slug = re.sub(r"\s+", "-", slug)
        slug = re.sub(r"-+", "-", slug)
        slug = slug.strip("-")

        # Ensure uniqueness by adding a suffix if needed
        base_slug = slug
        counter = 1
        while self.db.query(Account).filter(Account.slug == slug).first():
            slug = f"{base_slug}-{counter}"
            counter += 1

        return slug

    def get_account_stats(self, account_id: UUID) -> Dict[str, Any]:
        """Get account statistics"""
        account = self.get_account(account_id)
        if not account:
            return {}

        # Count organizations
        org_count = (
            self.db.query(func.count(Organization.id))
            .filter(Organization.account_id == account_id)
            .scalar()
            or 0
        )

        # Count users
        user_count = (
            self.db.query(func.count(User.id))
            .filter(User.account_id == account_id)
            .scalar()
            or 0
        )

        # Count admins
        admin_count = (
            self.db.query(func.count(AccountAdmin.id))
            .filter(AccountAdmin.account_id == account_id)
            .scalar()
            or 0
        )

        return {
            "account_id": str(account_id),
            "organizations_count": org_count,
            "users_count": user_count,
            "admins_count": admin_count,
            "status": account.status.value,
            "created_at": account.created_at,
            "updated_at": account.updated_at,
        }
