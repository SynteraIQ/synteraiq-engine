import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from api.entities.core.account import Account, AccountStatus
from api.entities.core.organization import Organization, OrganizationStatus
from api.entities.core.user import User
from api.schemas.core.organization import (
    OrganizationCreate,
    OrganizationResponse,
    OrganizationUpdate,
)


class OrganizationService:
    """Service class for organization management operations"""

    def __init__(self, db: Session) -> None:
        self.db = db

    # Organization CRUD Operations
    def create_organization(
        self, organization_data: OrganizationCreate, created_by: Optional[UUID] = None
    ) -> Organization:
        """Create a new organization within an account"""
        # Validate account exists and is active
        account = (
            self.db.query(Account)
            .filter(
                and_(
                    Account.id == organization_data.account_id,
                    Account.status == AccountStatus.ACTIVE,
                )
            )
            .first()
        )

        if not account:
            raise ValueError(
                f"Account {organization_data.account_id} not found or not active"
            )

        # Check account limits
        existing_orgs = (
            self.db.query(Organization)
            .filter(Organization.account_id == organization_data.account_id)
            .count()
        )

        if existing_orgs >= account.max_organizations:
            raise ValueError(
                f"Account has reached maximum number of organizations ({account.max_organizations})"
            )

        # Check if organization with same slug already exists in the account
        existing_organization = (
            self.db.query(Organization)
            .filter(
                and_(
                    Organization.account_id == organization_data.account_id,
                    Organization.slug == organization_data.slug,
                )
            )
            .first()
        )

        if existing_organization:
            raise ValueError(
                f"Organization with slug '{organization_data.slug}' already exists in this account"
            )

        # Create new organization
        db_organization = Organization(
            id=uuid.uuid4(),
            account_id=organization_data.account_id,
            name=organization_data.name,
            slug=organization_data.slug,
            description=organization_data.description,
            email=organization_data.email,
            phone=organization_data.phone,
            website=organization_data.website,
            address_line1=organization_data.address_line1,
            address_line2=organization_data.address_line2,
            city=organization_data.city,
            state=organization_data.state,
            postal_code=organization_data.postal_code,
            country=organization_data.country,
            max_users=organization_data.max_users,
            logo_url=organization_data.logo_url,
            primary_color=organization_data.primary_color,
            custom_domain=organization_data.custom_domain,
            status=OrganizationStatus.PENDING,
            created_by=created_by,
        )

        self.db.add(db_organization)
        self.db.commit()
        self.db.refresh(db_organization)

        return db_organization

    def get_organization_by_id(
        self, organization_id: UUID, account_id: UUID
    ) -> Optional[Organization]:
        """Get organization by ID within account scope"""
        return (
            self.db.query(Organization)
            .filter(
                and_(
                    Organization.id == organization_id,
                    Organization.account_id == account_id,
                )
            )
            .first()
        )

    def get_organization_by_slug(
        self, slug: str, account_id: UUID
    ) -> Optional[Organization]:
        """Get organization by slug within account scope"""
        return (
            self.db.query(Organization)
            .filter(
                and_(Organization.slug == slug, Organization.account_id == account_id)
            )
            .first()
        )

    def get_organizations(
        self,
        account_id: UUID,
        status: Optional[OrganizationStatus] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[Organization]:
        """Get organizations with optional filtering and pagination"""
        query = self.db.query(Organization).filter(
            Organization.account_id == account_id
        )

        # Apply status filter
        if status:
            query = query.filter(Organization.status == status)

        # Apply pagination
        query = query.offset(skip).limit(limit)

        return query.all()

    def update_organization(
        self,
        organization_id: UUID,
        account_id: UUID,
        organization_data: OrganizationUpdate,
        updated_by: Optional[UUID] = None,
    ) -> Optional[Organization]:
        """Update an existing organization"""
        db_organization = self.get_organization_by_id(organization_id, account_id)

        if not db_organization:
            return None

        # Check for unique constraints if updating slug
        if organization_data.slug and organization_data.slug != db_organization.slug:
            existing_slug = (
                self.db.query(Organization)
                .filter(
                    and_(
                        Organization.slug == organization_data.slug,
                        Organization.account_id == account_id,
                        Organization.id != organization_id,
                    )
                )
                .first()
            )
            if existing_slug:
                raise ValueError(
                    f"Organization with slug '{organization_data.slug}' already exists in this account"
                )

        # Update fields
        update_data = organization_data.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(db_organization, field, value)

        # Update timestamp
        db_organization.updated_at = datetime.utcnow()

        self.db.commit()
        self.db.refresh(db_organization)

        return db_organization

    def delete_organization(self, organization_id: UUID, account_id: UUID) -> bool:
        """Delete an organization"""
        db_organization = self.get_organization_by_id(organization_id, account_id)

        if not db_organization:
            return False

        self.db.delete(db_organization)
        self.db.commit()

        return True

    def activate_organization(
        self, organization_id: UUID, account_id: UUID
    ) -> Optional[Organization]:
        """Activate an organization"""
        db_organization = self.get_organization_by_id(organization_id, account_id)

        if not db_organization:
            return None

        db_organization.status = OrganizationStatus.ACTIVE
        db_organization.updated_at = datetime.utcnow()

        self.db.commit()
        self.db.refresh(db_organization)

        return db_organization

    def suspend_organization(
        self, organization_id: UUID, account_id: UUID
    ) -> Optional[Organization]:
        """Suspend an organization"""
        db_organization = self.get_organization_by_id(organization_id, account_id)

        if not db_organization:
            return None

        db_organization.status = OrganizationStatus.SUSPENDED
        db_organization.updated_at = datetime.utcnow()

        self.db.commit()
        self.db.refresh(db_organization)

        return db_organization

    # Statistics and Analytics
    def get_organization_stats(
        self, account_id: UUID, organization_id: UUID
    ) -> Dict[str, Any]:
        """Get organization statistics"""
        organization = self.get_organization_by_id(organization_id, account_id)

        if not organization:
            return {}

        # Count users
        user_count = (
            self.db.query(User)
            .filter(
                and_(
                    User.account_id == account_id,
                    User.organization_id == organization_id,
                )
            )
            .count()
        )

        # Count active users
        active_user_count = (
            self.db.query(User)
            .filter(
                and_(
                    User.account_id == account_id,
                    User.organization_id == organization_id,
                    User.is_active == True,
                )
            )
            .count()
        )

        return {
            "organization_id": organization_id,
            "account_id": account_id,
            "total_users": user_count,
            "active_users": active_user_count,
            "inactive_users": user_count - active_user_count,
            "max_users": organization.max_users,
            "user_limit_reached": user_count >= organization.max_users,
            "status": organization.status.value,
        }

    def check_organization_limits(
        self, account_id: UUID, organization_id: UUID
    ) -> Dict[str, Any]:
        """Check if organization has reached its limits"""
        stats = self.get_organization_stats(account_id, organization_id)

        if not stats:
            return {}

        return {
            "users_at_limit": stats["total_users"] >= stats["max_users"],
            "can_add_users": stats["total_users"] < stats["max_users"],
            "available_user_slots": stats["max_users"] - stats["total_users"],
        }

    def search_organizations(
        self, account_id: UUID, search_term: str, limit: int = 50
    ) -> List[Organization]:
        """Search organizations by name, slug, or email"""
        search_filter = or_(
            Organization.name.ilike(f"%{search_term}%"),
            Organization.slug.ilike(f"%{search_term}%"),
            Organization.email.ilike(f"%{search_term}%"),
        )

        return (
            self.db.query(Organization)
            .filter(and_(Organization.account_id == account_id, search_filter))
            .limit(limit)
            .all()
        )

    def get_organizations_by_status(
        self, account_id: UUID, status: OrganizationStatus
    ) -> List[Organization]:
        """Get all organizations with a specific status"""
        return (
            self.db.query(Organization)
            .filter(
                and_(
                    Organization.account_id == account_id, Organization.status == status
                )
            )
            .all()
        )
