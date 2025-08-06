"""
Account Repository

Handles all database operations for Account entities and their configurations.
"""
from typing import Optional, List, Dict, Any
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy import select, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.exc import IntegrityError

from ...entities.core import (
    Account, 
    AccountStatus, 
    AccountType,
    AccountAIConfig,
    AccountSecurityConfig,
    AccountIntegrationConfig,
    AccountComplianceConfig,
    AccountWorkflowConfig
)


class AccountRepository:
    """Repository for Account entity operations"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create(self, 
                     name: str,
                     slug: str,
                     display_name: str,
                     account_type: AccountType = AccountType.BUSINESS,
                     **kwargs) -> Account:
        """
        Create account with all default configurations.
        
        Args:
            name: Legal/system name
            slug: URL-friendly unique identifier
            display_name: Display name for UI
            account_type: Type of account (INDIVIDUAL, BUSINESS, ENTERPRISE)
            **kwargs: Additional account fields
            
        Returns:
            Created account with configurations
            
        Raises:
            IntegrityError: If slug already exists
        """
        try:
            # Create account
            account = Account(
                name=name,
                slug=slug,
                display_name=display_name,
                type=account_type,
                status=AccountStatus.ACTIVE,
                **kwargs
            )
            
            self.session.add(account)
            self.session.flush()  # Get the account ID
            
            # Create default configurations
            self._create_default_configs(account.id)
            
            # Commit transaction
            self.session.commit()
            
            # Refresh to get all relationships
            self.session.refresh(account)
            
            return account
            
        except IntegrityError as e:
            self.session.rollback()
            if "slug" in str(e):
                raise ValueError(f"Account with slug '{slug}' already exists")
            raise
    
    async def get_by_id(self, account_id: UUID, include_configs: bool = True) -> Optional[Account]:
        """
        Get account by ID with optional eager-loaded configurations.
        
        Args:
            account_id: Account UUID
            include_configs: Whether to load configuration relationships
            
        Returns:
            Account if found, None otherwise
        """
        query = select(Account).where(
            and_(
                Account.id == account_id,
                Account.deleted_at.is_(None)
            )
        )
        
        if include_configs:
            query = query.options(
                selectinload(Account.ai_config),
                selectinload(Account.security_config),
                selectinload(Account.integration_config),
                selectinload(Account.compliance_config),
                selectinload(Account.workflow_config),
                selectinload(Account.workspaces)
            )
        
        result = self.session.execute(query)
        return result.scalar_one_or_none()
    
    async def get_by_slug(self, slug: str, include_configs: bool = False) -> Optional[Account]:
        """
        Get account by unique slug.
        
        Args:
            slug: Account slug
            include_configs: Whether to load configuration relationships
            
        Returns:
            Account if found, None otherwise
        """
        query = select(Account).where(
            and_(
                Account.slug == slug,
                Account.deleted_at.is_(None)
            )
        )
        
        if include_configs:
            query = query.options(
                selectinload(Account.ai_config),
                selectinload(Account.security_config),
                selectinload(Account.integration_config),
                selectinload(Account.compliance_config),
                selectinload(Account.workflow_config)
            )
        
        result = self.session.execute(query)
        return result.scalar_one_or_none()
    
    async def update(self, account_id: UUID, **kwargs) -> Optional[Account]:
        """
        Update account fields.
        
        Args:
            account_id: Account UUID
            **kwargs: Fields to update
            
        Returns:
            Updated account or None if not found
        """
        account = await self.get_by_id(account_id, include_configs=False)
        if not account:
            return None
        
        # Update allowed fields
        allowed_fields = {
            'display_name', 'primary_email', 'primary_phone',
            'tax_id', 'industry', 'company_size', 'regulatory_region',
            'country', 'currency', 'timezone', 'language',
            'subscription_tier', 'max_workspaces', 'max_users',
            'ui_labels', 'settings', 'meta_data'
        }
        
        for field, value in kwargs.items():
            if field in allowed_fields and hasattr(account, field):
                setattr(account, field, value)
        
        account.updated_at = datetime.now(timezone.utc)
        
        self.session.commit()
        self.session.refresh(account)
        
        return account
    
    async def update_status(self, account_id: UUID, status: AccountStatus, reason: str = None) -> Optional[Account]:
        """
        Update account status with optional reason.
        
        Args:
            account_id: Account UUID
            status: New status
            reason: Optional reason for status change
            
        Returns:
            Updated account or None if not found
        """
        account = await self.get_by_id(account_id, include_configs=False)
        if not account:
            return None
        
        account.status = status
        
        # Track status change in metadata
        if not account.meta_data:
            account.meta_data = {}
        
        account.meta_data['status_history'] = account.meta_data.get('status_history', [])
        account.meta_data['status_history'].append({
            'status': status.value,
            'reason': reason,
            'changed_at': datetime.now(timezone.utc).isoformat()
        })
        
        self.session.commit()
        self.session.refresh(account)
        
        return account
    
    async def list_active(self, 
                         limit: int = 100, 
                         offset: int = 0,
                         filters: Dict[str, Any] = None) -> List[Account]:
        """
        List active accounts with pagination and filters.
        
        Args:
            limit: Maximum number of results
            offset: Number of results to skip
            filters: Optional filters (type, subscription_tier, etc.)
            
        Returns:
            List of active accounts
        """
        query = select(Account).where(
            and_(
                Account.status == AccountStatus.ACTIVE,
                Account.deleted_at.is_(None)
            )
        )
        
        # Apply filters
        if filters:
            if 'type' in filters:
                query = query.where(Account.type == filters['type'])
            if 'subscription_tier' in filters:
                query = query.where(Account.subscription_tier == filters['subscription_tier'])
            if 'country' in filters:
                query = query.where(Account.country == filters['country'])
        
        # Order by created_at desc for consistency
        query = query.order_by(Account.created_at.desc())
        
        # Apply pagination
        query = query.limit(limit).offset(offset)
        
        result = self.session.execute(query)
        return result.scalars().all()
    
    async def count_active(self, filters: Dict[str, Any] = None) -> int:
        """Count active accounts with optional filters"""
        query = select(func.count(Account.id)).where(
            and_(
                Account.status == AccountStatus.ACTIVE,
                Account.deleted_at.is_(None)
            )
        )
        
        if filters:
            if 'type' in filters:
                query = query.where(Account.type == filters['type'])
            if 'subscription_tier' in filters:
                query = query.where(Account.subscription_tier == filters['subscription_tier'])
        
        result = self.session.execute(query)
        return result.scalar()
    
    async def soft_delete(self, account_id: UUID) -> bool:
        """
        Soft delete an account.
        
        Args:
            account_id: Account UUID
            
        Returns:
            True if deleted, False if not found
        """
        account = await self.get_by_id(account_id, include_configs=False)
        if not account:
            return False
        
        account.soft_delete()
        account.status = AccountStatus.CANCELLED
        
        self.session.commit()
        return True
    
    async def search(self, 
                    search_term: str, 
                    limit: int = 50) -> List[Account]:
        """
        Search accounts by name, display_name, or slug.
        
        Args:
            search_term: Search string
            limit: Maximum results
            
        Returns:
            List of matching accounts
        """
        search_pattern = f"%{search_term}%"
        
        query = select(Account).where(
            and_(
                Account.deleted_at.is_(None),
                or_(
                    Account.name.ilike(search_pattern),
                    Account.display_name.ilike(search_pattern),
                    Account.slug.ilike(search_pattern)
                )
            )
        ).limit(limit)
        
        result = self.session.execute(query)
        return result.scalars().all()
    
    # Configuration update methods
    
    async def update_ai_config(self, account_id: UUID, **kwargs) -> Optional[AccountAIConfig]:
        """Update AI configuration for account"""
        config = self.session.query(AccountAIConfig).filter(
            AccountAIConfig.account_id == account_id
        ).first()
        
        if not config:
            return None
        
        for field, value in kwargs.items():
            if hasattr(config, field):
                setattr(config, field, value)
        
        config.updated_at = datetime.now(timezone.utc)
        self.session.commit()
        
        return config
    
    async def update_security_config(self, account_id: UUID, **kwargs) -> Optional[AccountSecurityConfig]:
        """Update security configuration for account"""
        config = self.session.query(AccountSecurityConfig).filter(
            AccountSecurityConfig.account_id == account_id
        ).first()
        
        if not config:
            return None
        
        for field, value in kwargs.items():
            if hasattr(config, field):
                setattr(config, field, value)
        
        config.updated_at = datetime.now(timezone.utc)
        self.session.commit()
        
        return config
    
    # Private methods
    
    def _create_default_configs(self, account_id: UUID):
        """Create default configuration records for new account"""
        
        # AI Config
        ai_config = AccountAIConfig(
            account_id=account_id,
            enabled_assistants=['capex'],  # Start with CapEx assistant
            ai_approval_suggestions=True,
            auto_categorization=True,
            smart_notifications=True,
            language_style='formal',
            response_detail='balanced'
        )
        self.session.add(ai_config)
        
        # Security Config
        security_config = AccountSecurityConfig(
            account_id=account_id,
            sso_enabled=False,
            mfa_required=False,
            session_timeout_minutes=30,
            password_policy={
                'min_length': 8,
                'require_uppercase': True,
                'require_lowercase': True,
                'require_numbers': True,
                'require_special': True
            }
        )
        self.session.add(security_config)
        
        # Integration Config
        integration_config = AccountIntegrationConfig(
            account_id=account_id,
            api_keys={},
            webhook_endpoints={}
        )
        self.session.add(integration_config)
        
        # Compliance Config
        compliance_config = AccountComplianceConfig(
            account_id=account_id,
            sox_compliant=False,
            gdpr_enabled=False,
            hipaa_compliant=False,
            data_retention_days=2555,  # 7 years
            audit_log_enabled=True
        )
        self.session.add(compliance_config)
        
        # Workflow Config
        workflow_config = AccountWorkflowConfig(
            account_id=account_id,
            approval_hierarchy={},
            notification_channels=['email', 'in-app'],
            workflow_templates={},
            business_rules={}
        )
        self.session.add(workflow_config)