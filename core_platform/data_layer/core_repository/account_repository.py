"""
Account Repository (Async)

Handles all async database operations for Account entities and their configurations.
"""
from typing import Optional, List, Dict, Any
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy import select, and_, or_, func, update, delete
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
            slug: URL-safe identifier
            display_name: Display name for UI
            account_type: Type of account
            **kwargs: Additional account fields
            
        Returns:
            Created account with configurations
        """
        try:
            # Create account
            account = Account(
                name=name,
                slug=slug,
                display_name=display_name,
                type=account_type,
                **kwargs
            )
            
            self.session.add(account)
            await self.session.flush()  # Get the account ID
            
            # Create default configurations
            await self._create_default_configurations(account.id)
            
            await self.session.commit()
            await self.session.refresh(account)
            
            # Load relationships
            return await self.get_by_id(account.id)
            
        except IntegrityError as e:
            await self.session.rollback()
            if 'slug' in str(e):
                raise ValueError(f"Account with slug '{slug}' already exists")
            elif 'tax_id' in str(e):
                raise ValueError(f"Account with tax ID already exists")
            raise
    
    async def get_by_id(self, account_id: UUID) -> Optional[Account]:
        """Get account by ID with all configurations loaded"""
        query = select(Account).where(
            Account.id == account_id
        ).options(
            selectinload(Account.security_config),
            selectinload(Account.integration_config),
            selectinload(Account.compliance_config),
            selectinload(Account.ai_config),
            selectinload(Account.workflow_config),
            selectinload(Account.workspaces),
            selectinload(Account.roles)
        )
        
        result = await self.session.execute(query)
        return result.scalar_one_or_none()
    
    async def get_by_slug(self, slug: str) -> Optional[Account]:
        """Get account by slug"""
        query = select(Account).where(
            Account.slug == slug
        ).options(
            selectinload(Account.security_config),
            selectinload(Account.integration_config),
            selectinload(Account.compliance_config),
            selectinload(Account.ai_config),
            selectinload(Account.workflow_config)
        )
        
        result = await self.session.execute(query)
        return result.scalar_one_or_none()
    
    async def list(self, 
                   skip: int = 0, 
                   limit: int = 100,
                   filters: Optional[Dict[str, Any]] = None) -> List[Account]:
        """
        List accounts with optional filters.
        
        Args:
            skip: Number of records to skip
            limit: Maximum records to return
            filters: Optional filters (status, type, etc.)
            
        Returns:
            List of accounts
        """
        query = select(Account)
        
        if filters:
            if 'status' in filters:
                query = query.where(Account.status == filters['status'])
            if 'type' in filters:
                query = query.where(Account.type == filters['type'])
            if 'country' in filters:
                query = query.where(Account.country == filters['country'])
                
        query = query.offset(skip).limit(limit).order_by(Account.created_at.desc())
        
        result = await self.session.execute(query)
        return list(result.scalars().all())
    
    async def update(self, account_id: UUID, **updates) -> Optional[Account]:
        """
        Update account fields.
        
        Args:
            account_id: Account ID
            **updates: Fields to update
            
        Returns:
            Updated account or None
        """
        # Remove fields that shouldn't be updated directly
        updates.pop('id', None)
        updates.pop('created_at', None)
        updates.pop('slug', None)  # Slug shouldn't change
        
        if not updates:
            return await self.get_by_id(account_id)
        
        # Handle status changes specially
        if 'status' in updates:
            return await self._update_status(account_id, updates.pop('status'), updates)
        
        # Regular update
        stmt = update(Account).where(
            Account.id == account_id
        ).values(
            **updates,
            updated_at=datetime.now(timezone.utc)
        )
        
        await self.session.execute(stmt)
        await self.session.commit()
        
        return await self.get_by_id(account_id)
    
    async def delete(self, account_id: UUID) -> bool:
        """
        Soft delete an account.
        
        Args:
            account_id: Account ID
            
        Returns:
            True if deleted, False if not found
        """
        stmt = update(Account).where(
            Account.id == account_id,
            Account.deleted_at.is_(None)
        ).values(
            deleted_at=datetime.now(timezone.utc),
            status=AccountStatus.CANCELLED
        )
        
        result = await self.session.execute(stmt)
        await self.session.commit()
        
        return result.rowcount > 0
    
    async def search(self, query: str, limit: int = 50) -> List[Account]:
        """
        Search accounts by name or slug.
        
        Args:
            query: Search query
            limit: Maximum results
            
        Returns:
            List of matching accounts
        """
        search_pattern = f"%{query}%"
        
        stmt = select(Account).where(
            or_(
                Account.name.ilike(search_pattern),
                Account.slug.ilike(search_pattern),
                Account.display_name.ilike(search_pattern)
            )
        ).limit(limit).order_by(Account.name)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def count(self, filters: Optional[Dict[str, Any]] = None) -> int:
        """Count accounts with optional filters"""
        query = select(func.count(Account.id))
        
        if filters:
            if 'status' in filters:
                query = query.where(Account.status == filters['status'])
            if 'type' in filters:
                query = query.where(Account.type == filters['type'])
                
        result = await self.session.execute(query)
        return result.scalar()
    
    # Configuration management methods
    async def update_ai_config(self, account_id: UUID, **updates) -> Optional[AccountAIConfig]:
        """Update AI configuration for account"""
        stmt = update(AccountAIConfig).where(
            AccountAIConfig.account_id == account_id
        ).values(**updates)
        
        await self.session.execute(stmt)
        await self.session.commit()
        
        # Get updated config
        query = select(AccountAIConfig).where(
            AccountAIConfig.account_id == account_id
        )
        result = await self.session.execute(query)
        return result.scalar_one_or_none()
    
    async def update_security_config(self, account_id: UUID, **updates) -> Optional[AccountSecurityConfig]:
        """Update security configuration for account"""
        stmt = update(AccountSecurityConfig).where(
            AccountSecurityConfig.account_id == account_id
        ).values(**updates)
        
        await self.session.execute(stmt)
        await self.session.commit()
        
        # Get updated config
        query = select(AccountSecurityConfig).where(
            AccountSecurityConfig.account_id == account_id
        )
        result = await self.session.execute(query)
        return result.scalar_one_or_none()
    
    # Private helper methods
    async def _create_default_configurations(self, account_id: UUID):
        """Create default configuration entities for account"""
        # AI Config
        ai_config = AccountAIConfig(account_id=account_id)
        self.session.add(ai_config)
        
        # Security Config
        security_config = AccountSecurityConfig(account_id=account_id)
        self.session.add(security_config)
        
        # Integration Config
        integration_config = AccountIntegrationConfig(account_id=account_id)
        self.session.add(integration_config)
        
        # Compliance Config
        compliance_config = AccountComplianceConfig(account_id=account_id)
        self.session.add(compliance_config)
        
        # Workflow Config
        workflow_config = AccountWorkflowConfig(account_id=account_id)
        self.session.add(workflow_config)
    
    async def _update_status(self, account_id: UUID, new_status: AccountStatus, 
                           other_updates: Dict[str, Any]) -> Optional[Account]:
        """Update account status with metadata tracking"""
        account = await self.get_by_id(account_id)
        if not account:
            return None
        
        # Track status change in metadata
        if not account.meta_data:
            account.meta_data = {}
        
        account.meta_data['status_history'] = account.meta_data.get('status_history', [])
        account.meta_data['status_history'].append({
            'from': account.status.value,
            'to': new_status.value,
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'user_id': other_updates.pop('updated_by', None)
        })
        
        # Update status and other fields
        stmt = update(Account).where(
            Account.id == account_id
        ).values(
            status=new_status,
            meta_data=account.meta_data,
            **other_updates,
            updated_at=datetime.now(timezone.utc)
        )
        
        await self.session.execute(stmt)
        await self.session.commit()
        
        return await self.get_by_id(account_id)