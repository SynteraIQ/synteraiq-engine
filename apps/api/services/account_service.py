from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_, desc, func
from uuid import UUID
import uuid
import re
import logging

from apps.api.schemas.account import (
    AccountCreate, AccountUpdate, AccountResponse,
    AccountSignupRequestCreate, AccountSignupRequestUpdate, AccountSignupRequestResponse,
    AccountAdminCreate, AccountAdminResponse,
    AccountInvitationCreate, AccountInvitationResponse,
    AccountListResponse, AccountSignupRequestListResponse, AccountAdminListResponse, AccountInvitationListResponse
)
from apps.api.db.database import get_db
from apps.api.models.account import Account, AccountStatus, SignupRequestStatus, AccountAdmin, AccountSignupRequest, AccountInvitation
from apps.api.models.organization import Organization
from apps.api.models.user import User
from apps.api.utils.auth import get_password_hash


class PricingTiers:
    """Static pricing and tier definitions"""
    FREE = {
        "name": "Free",
        "price": 0,
        "currency": "USD",
        "renewal_period": "monthly",
        "features": [
            "basic_uploads", "basic_ai_processing"
        ],
        "limits": {
            # Free tier limits
            "organizations": 1,
            "users": 5,
            "assistants": 1,
            "storage_gb": 1,
            "uploads_per_month": 10
        }
    }
    PROFESSIONAL = {
        "name": "Professional",
        "price": 4900,  # $49.00
        "currency": "USD",
        "renewal_period": "monthly",
        "features": [
            "advanced_uploads", "full_ai_processing", "collaboration"
        ],
        "limits": {
            # Professional tier limits
            "organizations": 3,
            "users": 25,
            "assistants": 5,
            "storage_gb": 10,
            "uploads_per_month": 100
        }
    }
    ENTERPRISE = {
        "name": "Enterprise",
        "price": 29900,  # $299.00
        "currency": "USD",
        "renewal_period": "monthly",
        "features": [
            "unlimited_uploads", "advanced_ai_processing", "team_collaboration", "priority_support"
        ],
        "limits": {
            # Enterprise tier limits
            "organizations": None,  # Unlimited
            "users": None,  # Unlimited
            "assistants": None,  # Unlimited
            "storage_gb": None,  # Unlimited
            "uploads_per_month": None  # Unlimited
        }
    }
    TIERS = {
        "free": FREE,
        "professional": PROFESSIONAL,
        "enterprise": ENTERPRISE
    }

class AccountService:
    """Service for managing accounts and signup requests"""
    
    def __init__(self, db: Session):
        self.db = db
    
    # ============================================================================
    # ACCOUNT MANAGEMENT
    # ============================================================================
    
    def create_account(self, account_data: AccountCreate, created_by: Optional[UUID] = None) -> Account:
        """Create a new account"""
        # Generate slug if not provided
        if not account_data.slug:
            account_data.slug = self._generate_slug(account_data.name)
        
        # Check if slug already exists
        if self.db.query(Account).filter(Account.slug == account_data.slug).first():
            raise ValueError(f"Account with slug '{account_data.slug}' already exists")
        
        account = Account(
            **account_data.dict(),
            created_by=created_by
        )
        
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
    
    def update_account(self, account_id: UUID, account_data: AccountUpdate) -> Optional[Account]:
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
    
    def list_accounts(self, skip: int = 0, limit: int = 100, status: Optional[AccountStatus] = None) -> AccountListResponse:
        """List accounts with pagination and filtering"""
        query = self.db.query(Account)
        
        if status:
            query = query.filter(Account.status == status)
        
        total = query.count()
        accounts = query.offset(skip).limit(limit).all()
        
        return AccountListResponse(
            accounts=accounts,
            total=total,
            skip=skip,
            limit=limit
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
    # SIGNUP REQUEST MANAGEMENT
    # ============================================================================
    
    def create_signup_request(self, request_data: AccountSignupRequestCreate) -> AccountSignupRequest:
        """Create a new signup request"""
        # Check if email already has a pending request
        existing_request = self.db.query(AccountSignupRequest).filter(
            and_(
                AccountSignupRequest.contact_email == request_data.contact_email,
                AccountSignupRequest.status.in_([SignupRequestStatus.PENDING, SignupRequestStatus.UNDER_REVIEW])
            )
        ).first()
        
        if existing_request:
            raise ValueError(f"Signup request already exists for email {request_data.contact_email}")
        
        # Set expiration date (30 days from now)
        expires_at = datetime.utcnow() + timedelta(days=30)
        
        signup_request = AccountSignupRequest(
            **request_data.dict(),
            expires_at=expires_at
        )
        
        self.db.add(signup_request)
        self.db.commit()
        self.db.refresh(signup_request)
        return signup_request
    
    def get_signup_request(self, request_id: UUID) -> Optional[AccountSignupRequest]:
        """Get signup request by ID"""
        return self.db.query(AccountSignupRequest).filter(AccountSignupRequest.id == request_id).first()
    
    def update_signup_request(self, request_id: UUID, request_data: AccountSignupRequestUpdate, reviewed_by: Optional[UUID] = None) -> Optional[AccountSignupRequest]:
        """Update signup request (admin only)"""
        signup_request = self.get_signup_request(request_id)
        if not signup_request:
            return None
        
        update_data = request_data.dict(exclude_unset=True)
        
        # If status is being updated, set review timestamp
        if 'status' in update_data:
            signup_request.reviewed_by = reviewed_by
            signup_request.reviewed_at = datetime.utcnow()
        
        for field, value in update_data.items():
            setattr(signup_request, field, value)
        
        self.db.commit()
        self.db.refresh(signup_request)
        return signup_request
    
    def list_signup_requests(self, skip: int = 0, limit: int = 100, status: Optional[SignupRequestStatus] = None) -> AccountSignupRequestListResponse:
        """List signup requests with pagination and filtering"""
        query = self.db.query(AccountSignupRequest)
        
        if status:
            query = query.filter(AccountSignupRequest.status == status)
        
        total = query.count()
        requests = query.order_by(desc(AccountSignupRequest.submitted_at)).offset(skip).limit(limit).all()
        
        return AccountSignupRequestListResponse(
            requests=requests,
            total=total,
            skip=skip,
            limit=limit
        )
    
    def approve_signup_request(self, request_id: UUID, reviewed_by: UUID, review_notes: Optional[str] = None) -> Optional[AccountSignupRequest]:
        """Approve a signup request"""
        signup_request = self.get_signup_request(request_id)
        if not signup_request:
            return None
        
        if signup_request.status != SignupRequestStatus.PENDING:
            raise ValueError(f"Cannot approve request with status {signup_request.status}")
        
        signup_request.status = SignupRequestStatus.APPROVED
        signup_request.reviewed_by = reviewed_by
        signup_request.reviewed_at = datetime.utcnow()
        signup_request.review_notes = review_notes
        
        self.db.commit()
        self.db.refresh(signup_request)
        return signup_request
    
    def reject_signup_request(self, request_id: UUID, reviewed_by: UUID, rejection_reason: str, review_notes: Optional[str] = None) -> Optional[AccountSignupRequest]:
        """Reject a signup request"""
        signup_request = self.get_signup_request(request_id)
        if not signup_request:
            return None
        
        if signup_request.status != SignupRequestStatus.PENDING:
            raise ValueError(f"Cannot reject request with status {signup_request.status}")
        
        signup_request.status = SignupRequestStatus.REJECTED
        signup_request.reviewed_by = reviewed_by
        signup_request.reviewed_at = datetime.utcnow()
        signup_request.rejection_reason = rejection_reason
        signup_request.review_notes = review_notes
        
        self.db.commit()
        self.db.refresh(signup_request)
        return signup_request
    
    def provision_account_from_request(self, request_id: UUID, provisioned_by: UUID) -> Optional[Account]:
        """Provision an account from a signup request"""
        signup_request = self.get_signup_request(request_id)
        if not signup_request:
            return None
        
        if signup_request.status != SignupRequestStatus.APPROVED:
            raise ValueError(f"Cannot provision account from request with status {signup_request.status}")
        
        # Generate account slug from organization name
        account_slug = self._generate_slug(signup_request.organization_name)
        
        # Create the account
        account_data = AccountCreate(
            name=signup_request.organization_name,
            slug=account_slug,
            email=signup_request.contact_email,
            description=f"Account provisioned from signup request {request_id}",
            status=AccountStatus.ACTIVE
        )
        
        account = self.create_account(account_data, created_by=provisioned_by)
        self.db.commit()
        self.db.refresh(account)
        self.db.flush()
        self.db.expire_all()
        logging.info(f"[Provision] Created account: id={account.id}, status={account.status}")
        # Now create the organization...
        
        # Create a default organization for the account
        from apps.api.services.organization_service import OrganizationService
        from apps.api.schemas.organization import OrganizationCreate
        from apps.api.models.organization import OrganizationStatus
        
        org_service = OrganizationService(self.db)
        org_slug = self._generate_slug(signup_request.organization_name)
        
        # Log the account query in organization creation
        queried_account = self.db.query(Account).filter(Account.id == account.id).first()
        logging.info(f"[Provision] Queried account for org creation: id={account.id}, found={queried_account is not None}, status={getattr(queried_account, 'status', None)}")
        
        org_data = OrganizationCreate(
            account_id=account.id,
            name=signup_request.organization_name,
            slug=org_slug,
            description=f"Default organization for {signup_request.organization_name}",
            email=signup_request.contact_email,
            status=models.organization.OrganizationStatus.ACTIVE
        )
        
        default_org = org_service.create_organization(org_data, created_by=provisioned_by)
        
        # Activate the organization immediately
        org_service.activate_organization(default_org.id, account.id)
        
        # Create an admin user for the account
        from apps.api.services.user_service import UserService
        from apps.api.models.user import User
        from apps.api.utils.auth import get_password_hash
        import uuid
        
        user_service = UserService(self.db)
        
        # Generate a temporary password
        import secrets
        import string
        temp_password = ''.join(secrets.choice(string.ascii_letters + string.digits + '!@#$%^&*') for _ in range(12))
        
        # Extract first and last name from contact_name
        contact_parts = signup_request.contact_name.strip().split()
        first_name = contact_parts[0] if contact_parts else "Admin"
        last_name = contact_parts[-1] if len(contact_parts) > 1 else "User"
        
        # Create user data
        user_data = {
            "id": uuid.uuid4(),
            "account_id": account.id,
            "organization_id": default_org.id,
            "first_name": first_name,
            "last_name": last_name,
            "email": signup_request.contact_email,
            "password_hash": get_password_hash(temp_password),
            "is_active": True,
            "is_verified": True,
            "created_by": provisioned_by
        }
        
        admin_user = user_service.create_user(user_data)
        
        # Create account admin role
        admin_data = AccountAdminCreate(
            user_id=admin_user.id,
            can_manage_organizations=True,
            can_manage_billing=True,
            can_view_analytics=True
        )
        
        self.create_account_admin(admin_data, account.id, created_by=provisioned_by)
        
        # Update signup request with provisioning info and temp password
        signup_request.status = SignupRequestStatus.PROVISIONED
        signup_request.provisioned_account_id = account.id
        signup_request.provisioned_at = datetime.utcnow()
        signup_request.extra_metadata = {
            "temp_password": temp_password,
            "default_organization_id": str(default_org.id),
            "admin_user_id": str(admin_user.id)
        }
        
        self.db.commit()
        self.db.refresh(signup_request)
        
        return account
    
    # ============================================================================
    # ACCOUNT ADMIN MANAGEMENT
    # ============================================================================
    
    def create_account_admin(self, admin_data: AccountAdminCreate, account_id: UUID, created_by: Optional[UUID] = None) -> AccountAdmin:
        """Create an account admin"""
        admin = AccountAdmin(
            **admin_data.dict(),
            account_id=account_id,
            created_by=created_by
        )
        
        self.db.add(admin)
        self.db.commit()
        self.db.refresh(admin)
        return admin
    
    def get_account_admin(self, admin_id: UUID) -> Optional[AccountAdmin]:
        """Get account admin by ID"""
        return self.db.query(AccountAdmin).filter(AccountAdmin.id == admin_id).first()
    
    def list_account_admins(self, account_id: UUID, skip: int = 0, limit: int = 100) -> AccountAdminListResponse:
        """List account admins"""
        query = self.db.query(AccountAdmin).filter(AccountAdmin.account_id == account_id)
        
        total = query.count()
        admins = query.offset(skip).limit(limit).all()
        
        return AccountAdminListResponse(
            admins=admins,
            total=total,
            skip=skip,
            limit=limit
        )
    
    # ============================================================================
    # ACCOUNT INVITATION MANAGEMENT
    # ============================================================================
    
    def create_account_invitation(self, invitation_data: AccountInvitationCreate, account_id: UUID, created_by: Optional[UUID] = None) -> AccountInvitation:
        """Create an account invitation"""
        invitation = AccountInvitation(
            **invitation_data.dict(),
            account_id=account_id,
            created_by=created_by
        )
        
        self.db.add(invitation)
        self.db.commit()
        self.db.refresh(invitation)
        return invitation
    
    def get_account_invitation(self, invitation_id: UUID) -> Optional[AccountInvitation]:
        """Get account invitation by ID"""
        return self.db.query(AccountInvitation).filter(AccountInvitation.id == invitation_id).first()
    
    def list_account_invitations(self, account_id: UUID, skip: int = 0, limit: int = 100) -> AccountInvitationListResponse:
        """List account invitations"""
        query = self.db.query(AccountInvitation).filter(AccountInvitation.account_id == account_id)
        
        total = query.count()
        invitations = query.offset(skip).limit(limit).all()
        
        return AccountInvitationListResponse(
            invitations=invitations,
            total=total,
            skip=skip,
            limit=limit
        )
    
    # ============================================================================
    # UTILITY METHODS
    # ============================================================================
    
    def _generate_slug(self, name: str) -> str:
        """Generate a URL-friendly slug from a name"""
        # Convert to lowercase and replace spaces/special chars with hyphens
        slug = re.sub(r'[^a-zA-Z0-9\s-]', '', name.lower())
        slug = re.sub(r'\s+', '-', slug)
        slug = re.sub(r'-+', '-', slug)
        slug = slug.strip('-')
        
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
        org_count = self.db.query(func.count(account.organizations)).scalar()
        
        # Count users
        user_count = self.db.query(func.count(account.users)).scalar()
        
        # Count admins
        admin_count = self.db.query(func.count(account.account_admins)).scalar()
        
        return {
            "account_id": account_id,
            "organizations_count": org_count,
            "users_count": user_count,
            "admins_count": admin_count,
            "status": account.status.value,
            "created_at": account.created_at,
            "updated_at": account.updated_at
        } 

    def get_tier(self, account: Account) -> Dict[str, Any]:
        tier_key = (account.tier or "free").lower()
        return PricingTiers.TIERS.get(tier_key, PricingTiers.FREE)

    def has_feature(self, account: Account, feature: str) -> bool:
        tier = self.get_tier(account)
        return feature in tier["features"]

    def get_limit(self, account: Account, limit_key: str) -> Optional[int]:
        tier = self.get_tier(account)
        return tier["limits"].get(limit_key)

    def check_limit(self, account: Account, limit_key: str, current_value: int) -> bool:
        limit = self.get_limit(account, limit_key)
        if limit is None:
            return True  # Unlimited
        return current_value < limit

    def upgrade_tier(self, account: Account, new_tier: str, plan_name: Optional[str] = None):
        tier = PricingTiers.TIERS.get(new_tier)
        if not tier:
            raise ValueError(f"Invalid tier: {new_tier}")
        account.tier = new_tier
        account.plan_name = plan_name or tier["name"]
        account.plan_price = tier["price"]
        account.plan_currency = tier["currency"]
        account.plan_renewal_period = tier["renewal_period"]
        account.plan_features = tier["features"]
        account.plan_limits = tier["limits"]
        account.plan_status = "active"
        account.plan_started_at = datetime.utcnow()
        account.plan_expires_at = None
        account.plan_trial_ends_at = None
        account.plan_last_payment_at = None
        account.plan_next_payment_at = None
        self.db.commit()
        self.db.refresh(account)
        return account

    def is_within_limit(self, account: Account, limit_key: str, current_value: int) -> bool:
        return self.check_limit(account, limit_key, current_value) 