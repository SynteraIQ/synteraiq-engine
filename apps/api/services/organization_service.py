from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_
from uuid import UUID
import uuid
from datetime import datetime, timedelta

from apps.api.models.account import Account, AccountStatus
from apps.api.models.organization import Organization, OrganizationStatus, OrganizationAdmin, OrganizationInvitation
from apps.api.models.user import User
from apps.api.schemas.organization import (
    OrganizationCreate, OrganizationUpdate, OrganizationResponse,
    OrganizationAdminCreate, OrganizationAdminUpdate, OrganizationAdminResponse,
    OrganizationInvitationCreate, OrganizationInvitationResponse
)


class OrganizationService:
    """Service class for organization management operations"""
    
    def __init__(self, db: Session):
        self.db = db
    
    # Organization CRUD Operations
    def create_organization(self, organization_data: OrganizationCreate, created_by: Optional[UUID] = None) -> Organization:
        """Create a new organization within an account"""
        # Validate account exists and is active
        account = self.db.query(Account).filter(
            and_(
                Account.id == organization_data.account_id,
                Account.status == AccountStatus.ACTIVE
            )
        ).first()
        
        if not account:
            raise ValueError(f"Account {organization_data.account_id} not found or not active")
        
        # Check account limits
        existing_orgs = self.db.query(Organization).filter(
            Organization.account_id == organization_data.account_id
        ).count()
        
        if existing_orgs >= account.max_organizations:
            raise ValueError(f"Account has reached maximum number of organizations ({account.max_organizations})")
        
        # Check if organization with same slug already exists in the account
        existing_organization = self.db.query(Organization).filter(
            and_(
                Organization.account_id == organization_data.account_id,
                Organization.slug == organization_data.slug
            )
        ).first()
        
        if existing_organization:
            raise ValueError(f"Organization with slug '{organization_data.slug}' already exists in this account")
        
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
            created_by=created_by
        )
        
        self.db.add(db_organization)
        self.db.commit()
        self.db.refresh(db_organization)
        
        return db_organization
    
    def get_organization_by_id(self, organization_id: UUID, account_id: UUID) -> Optional[Organization]:
        """Get organization by ID within account scope"""
        return self.db.query(Organization).filter(
            and_(
                Organization.id == organization_id,
                Organization.account_id == account_id
            )
        ).first()
    
    def get_organization_by_slug(self, slug: str, account_id: UUID) -> Optional[Organization]:
        """Get organization by slug within account scope"""
        return self.db.query(Organization).filter(
            and_(
                Organization.slug == slug,
                Organization.account_id == account_id
            )
        ).first()
    
    def get_organizations(
        self, 
        account_id: UUID,
        status: Optional[OrganizationStatus] = None,
        skip: int = 0, 
        limit: int = 100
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
        updated_by: Optional[UUID] = None
    ) -> Optional[Organization]:
        """Update an existing organization"""
        db_organization = self.get_organization_by_id(organization_id, account_id)
        
        if not db_organization:
            return None
        
        # Check for unique constraints if updating slug
        if organization_data.slug and organization_data.slug != db_organization.slug:
            existing_slug = self.db.query(Organization).filter(
                and_(
                    Organization.slug == organization_data.slug,
                    Organization.account_id == account_id,
                    Organization.id != organization_id
                )
            ).first()
            if existing_slug:
                raise ValueError(f"Organization with slug '{organization_data.slug}' already exists in this account")
        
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
    
    def activate_organization(self, organization_id: UUID, account_id: UUID) -> Optional[Organization]:
        """Activate an organization"""
        db_organization = self.get_organization_by_id(organization_id, account_id)
        
        if not db_organization:
            return None
        
        db_organization.status = OrganizationStatus.ACTIVE
        db_organization.updated_at = datetime.utcnow()
        
        self.db.commit()
        self.db.refresh(db_organization)
        
        return db_organization
    
    def suspend_organization(self, organization_id: UUID, account_id: UUID) -> Optional[Organization]:
        """Suspend an organization"""
        db_organization = self.get_organization_by_id(organization_id, account_id)
        
        if not db_organization:
            return None
        
        db_organization.status = OrganizationStatus.SUSPENDED
        db_organization.updated_at = datetime.utcnow()
        
        self.db.commit()
        self.db.refresh(db_organization)
        
        return db_organization
    
    # Organization Admin Management
    def add_organization_admin(
        self, 
        admin_data: OrganizationAdminCreate,
        created_by: Optional[UUID] = None
    ) -> OrganizationAdmin:
        """Add an organization admin"""
        # Validate organization exists and is active
        organization = self.get_organization_by_id(admin_data.organization_id, admin_data.account_id)
        if not organization or organization.status != OrganizationStatus.ACTIVE:
            raise ValueError("Organization not found or not active")
        
        # Check if user exists and belongs to the organization
        user = self.db.query(User).filter(
            and_(
                User.id == admin_data.user_id,
                User.account_id == admin_data.account_id,
                User.organization_id == admin_data.organization_id
            )
        ).first()
        
        if not user:
            raise ValueError("User not found or does not belong to the organization")
        
        # Check if admin already exists
        existing_admin = self.db.query(OrganizationAdmin).filter(
            and_(
                OrganizationAdmin.account_id == admin_data.account_id,
                OrganizationAdmin.organization_id == admin_data.organization_id,
                OrganizationAdmin.user_id == admin_data.user_id
            )
        ).first()
        
        if existing_admin:
            raise ValueError("User is already an admin of this organization")
        
        # Create organization admin
        db_admin = OrganizationAdmin(
            id=uuid.uuid4(),
            account_id=admin_data.account_id,
            organization_id=admin_data.organization_id,
            user_id=admin_data.user_id,
            can_manage_users=admin_data.can_manage_users,
            can_manage_settings=admin_data.can_manage_settings,
            can_view_analytics=admin_data.can_view_analytics,
            created_by=created_by
        )
        
        self.db.add(db_admin)
        self.db.commit()
        self.db.refresh(db_admin)
        
        return db_admin
    
    def get_organization_admins(self, account_id: UUID, organization_id: UUID) -> List[OrganizationAdmin]:
        """Get all admins for an organization"""
        return self.db.query(OrganizationAdmin).filter(
            and_(
                OrganizationAdmin.account_id == account_id,
                OrganizationAdmin.organization_id == organization_id
            )
        ).all()
    
    def update_organization_admin(
        self,
        admin_id: UUID,
        account_id: UUID,
        organization_id: UUID,
        admin_data: OrganizationAdminUpdate
    ) -> Optional[OrganizationAdmin]:
        """Update organization admin permissions"""
        db_admin = self.db.query(OrganizationAdmin).filter(
            and_(
                OrganizationAdmin.id == admin_id,
                OrganizationAdmin.account_id == account_id,
                OrganizationAdmin.organization_id == organization_id
            )
        ).first()
        
        if not db_admin:
            return None
        
        # Update fields
        update_data = admin_data.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(db_admin, field, value)
        
        self.db.commit()
        self.db.refresh(db_admin)
        
        return db_admin
    
    def remove_organization_admin(self, admin_id: UUID, account_id: UUID, organization_id: UUID) -> bool:
        """Remove an organization admin"""
        db_admin = self.db.query(OrganizationAdmin).filter(
            and_(
                OrganizationAdmin.id == admin_id,
                OrganizationAdmin.account_id == account_id,
                OrganizationAdmin.organization_id == organization_id
            )
        ).first()
        
        if not db_admin:
            return False
        
        self.db.delete(db_admin)
        self.db.commit()
        
        return True
    
    # Organization Invitation Management
    def create_organization_invitation(
        self,
        invitation_data: OrganizationInvitationCreate,
        created_by: Optional[UUID] = None
    ) -> OrganizationInvitation:
        """Create an invitation to join an organization"""
        # Validate organization exists and is active
        organization = self.get_organization_by_id(invitation_data.organization_id, invitation_data.account_id)
        if not organization or organization.status != OrganizationStatus.ACTIVE:
            raise ValueError("Organization not found or not active")
        
        # Check if user already exists in the organization
        existing_user = self.db.query(User).filter(
            and_(
                User.email == invitation_data.email,
                User.account_id == invitation_data.account_id,
                User.organization_id == invitation_data.organization_id
            )
        ).first()
        
        if existing_user:
            raise ValueError("User already exists in this organization")
        
        # Check if invitation already exists
        existing_invitation = self.db.query(OrganizationInvitation).filter(
            and_(
                OrganizationInvitation.email == invitation_data.email,
                OrganizationInvitation.organization_id == invitation_data.organization_id,
                OrganizationInvitation.is_accepted == False
            )
        ).first()
        
        if existing_invitation:
            raise ValueError("Invitation already exists for this email")
        
        # Create invitation
        db_invitation = OrganizationInvitation(
            id=uuid.uuid4(),
            account_id=invitation_data.account_id,
            organization_id=invitation_data.organization_id,
            email=invitation_data.email,
            role=invitation_data.role,
            message=invitation_data.message,
            expires_at=datetime.utcnow() + timedelta(days=7),  # 7 days expiry
            created_by=created_by
        )
        
        self.db.add(db_invitation)
        self.db.commit()
        self.db.refresh(db_invitation)
        
        return db_invitation
    
    def get_organization_invitations(
        self, 
        account_id: UUID, 
        organization_id: UUID,
        is_accepted: Optional[bool] = None
    ) -> List[OrganizationInvitation]:
        """Get invitations for an organization"""
        query = self.db.query(OrganizationInvitation).filter(
            and_(
                OrganizationInvitation.account_id == account_id,
                OrganizationInvitation.organization_id == organization_id
            )
        )
        
        if is_accepted is not None:
            query = query.filter(OrganizationInvitation.is_accepted == is_accepted)
        
        return query.all()
    
    def accept_organization_invitation(self, invitation_id: UUID, user_id: UUID) -> bool:
        """Accept an organization invitation"""
        invitation = self.db.query(OrganizationInvitation).filter(
            and_(
                OrganizationInvitation.id == invitation_id,
                OrganizationInvitation.is_accepted == False,
                OrganizationInvitation.expires_at > datetime.utcnow()
            )
        ).first()
        
        if not invitation:
            return False
        
        # Update invitation status
        invitation.is_accepted = True
        invitation.accepted_at = datetime.utcnow()
        invitation.accepted_by = user_id
        
        # Update user's organization
        user = self.db.query(User).filter(User.id == user_id).first()
        if user:
            user.organization_id = invitation.organization_id
            user.account_id = invitation.account_id
        
        self.db.commit()
        
        return True
    
    def decline_organization_invitation(self, invitation_id: UUID) -> bool:
        """Decline an organization invitation"""
        invitation = self.db.query(OrganizationInvitation).filter(
            and_(
                OrganizationInvitation.id == invitation_id,
                OrganizationInvitation.is_accepted == False
            )
        ).first()
        
        if not invitation:
            return False
        
        invitation.is_accepted = False
        invitation.updated_at = datetime.utcnow()
        
        self.db.commit()
        
        return True
    
    # Statistics and Analytics
    def get_organization_stats(self, account_id: UUID, organization_id: UUID) -> Dict[str, Any]:
        """Get organization statistics"""
        organization = self.get_organization_by_id(organization_id, account_id)
        
        if not organization:
            return {}
        
        # Count users
        user_count = self.db.query(User).filter(
            and_(
                User.account_id == account_id,
                User.organization_id == organization_id
            )
        ).count()
        
        # Count active users
        active_user_count = self.db.query(User).filter(
            and_(
                User.account_id == account_id,
                User.organization_id == organization_id,
                User.is_active == True
            )
        ).count()
        
        # Count admins
        admin_count = self.db.query(OrganizationAdmin).filter(
            and_(
                OrganizationAdmin.account_id == account_id,
                OrganizationAdmin.organization_id == organization_id
            )
        ).count()
        
        # Count pending invitations
        pending_invitations = self.db.query(OrganizationInvitation).filter(
            and_(
                OrganizationInvitation.account_id == account_id,
                OrganizationInvitation.organization_id == organization_id,
                OrganizationInvitation.is_accepted == False,
                OrganizationInvitation.expires_at > datetime.utcnow()
            )
        ).count()
        
        return {
            "organization_id": organization_id,
            "account_id": account_id,
            "total_users": user_count,
            "active_users": active_user_count,
            "inactive_users": user_count - active_user_count,
            "admin_count": admin_count,
            "pending_invitations": pending_invitations,
            "max_users": organization.max_users,
            "user_limit_reached": user_count >= organization.max_users,
            "status": organization.status.value
        }
    
    def check_organization_limits(self, account_id: UUID, organization_id: UUID) -> Dict[str, Any]:
        """Check if organization has reached its limits"""
        stats = self.get_organization_stats(account_id, organization_id)
        
        if not stats:
            return {}
        
        return {
            "users_at_limit": stats["total_users"] >= stats["max_users"],
            "can_add_users": stats["total_users"] < stats["max_users"],
            "available_user_slots": stats["max_users"] - stats["total_users"]
        }
    
    def search_organizations(self, account_id: UUID, search_term: str, limit: int = 50) -> List[Organization]:
        """Search organizations by name, slug, or email"""
        search_filter = or_(
            Organization.name.ilike(f"%{search_term}%"),
            Organization.slug.ilike(f"%{search_term}%"),
            Organization.email.ilike(f"%{search_term}%")
        )
        
        return self.db.query(Organization).filter(
            and_(
                Organization.account_id == account_id,
                search_filter
            )
        ).limit(limit).all()
    
    def get_organizations_by_status(self, account_id: UUID, status: OrganizationStatus) -> List[Organization]:
        """Get all organizations with a specific status"""
        return self.db.query(Organization).filter(
            and_(
                Organization.account_id == account_id,
                Organization.status == status
            )
        ).all() 