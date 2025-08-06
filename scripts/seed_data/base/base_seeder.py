"""
Base seeder class for all seed data operations.

Provides common functionality for seeding data across different environments.
"""

import logging
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Any, TypeVar, Type
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from core_platform.entities.core import (
    Account, AccountStatus, AccountType,
    User, UserStatus,
    Role, Permission,
    UserRole, RoleScope,
    Workspace, WorkspaceType,
)
from core_platform.data_layer.core_repository import AccountRepository
from core_platform.auth.password import hash_password

logger = logging.getLogger(__name__)

T = TypeVar('T')


class BaseSeeder(ABC):
    """Abstract base class for environment-specific seeders."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.created_entities: Dict[str, Dict[str, UUID]] = {
            'permissions': {},
            'roles': {},
            'users': {},
            'accounts': {},
            'workspaces': {}
        }
    
    @abstractmethod
    def get_environment_name(self) -> str:
        """Return the environment name (development, staging, production)."""
        pass
    
    @abstractmethod
    def get_system_roles(self) -> Dict[str, Dict[str, Any]]:
        """Return system roles configuration for this environment."""
        pass
    
    @abstractmethod
    def get_accounts(self) -> List[Dict[str, Any]]:
        """Return accounts to create for this environment."""
        pass
    
    @abstractmethod
    def get_users(self) -> List[Dict[str, Any]]:
        """Return users to create for this environment."""
        pass
    
    @abstractmethod
    def get_workspaces(self) -> List[Dict[str, Any]]:
        """Return workspaces to create for this environment."""
        pass
    
    @abstractmethod
    def get_user_role_assignments(self) -> List[Dict[str, Any]]:
        """Return user-role assignments for this environment."""
        pass
    
    async def seed(self):
        """Execute the seeding process."""
        try:
            logger.info(f"Starting seed process for {self.get_environment_name()} environment...")
            
            # Create in dependency order
            await self._create_permissions()
            await self._create_roles()
            await self._create_users()
            await self._create_accounts()
            await self._create_workspaces()
            await self._assign_user_roles()
            
            await self.session.commit()
            logger.info(f"Seed data for {self.get_environment_name()} environment completed successfully!")
            
            return self.created_entities
            
        except Exception as e:
            logger.error(f"Error seeding {self.get_environment_name()} data: {e}")
            await self.session.rollback()
            raise
    
    async def _find_or_create(
        self, 
        entity_class: Type[T], 
        lookup_field: str, 
        lookup_value: Any,
        **create_kwargs
    ) -> T:
        """Find existing entity or create new one."""
        stmt = select(entity_class).where(
            getattr(entity_class, lookup_field) == lookup_value
        )
        result = await self.session.execute(stmt)
        entity = result.scalar_one_or_none()
        
        if not entity:
            entity = entity_class(**create_kwargs)
            self.session.add(entity)
            await self.session.flush()
            logger.debug(f"Created new {entity_class.__name__}: {lookup_value}")
        else:
            logger.debug(f"Found existing {entity_class.__name__}: {lookup_value}")
        
        return entity
    
    async def _create_permissions(self):
        """Create system permissions."""
        # Standard permission patterns
        permission_patterns = [
            # Account permissions
            "account:create", "account:read", "account:update", "account:delete",
            # Workspace permissions
            "workspace:create", "workspace:read", "workspace:update", "workspace:delete",
            # User permissions
            "user:create", "user:read", "user:update", "user:delete", "user:invite",
            # Role permissions
            "role:create", "role:read", "role:update", "role:delete", "role:assign",
            # Project permissions
            "project:create", "project:read", "project:update", "project:delete",
            # Capex permissions
            "capex:create", "capex:read", "capex:update", "capex:delete", "capex:approve",
            # Workflow permissions
            "workflow:create", "workflow:read", "workflow:update", "workflow:execute",
            # Settings permissions
            "settings:read", "settings:update",
            # Wildcard
            "*"
        ]
        
        for pattern in permission_patterns:
            permission = await self._find_or_create(
                Permission,
                'name',
                pattern,
                name=pattern,
                description=f"Permission for {pattern.replace(':', ' ').replace('*', 'all operations')}"
            )
            self.created_entities['permissions'][pattern] = permission.id
    
    async def _create_roles(self):
        """Create system roles."""
        roles_config = self.get_system_roles()
        
        for role_key, role_data in roles_config.items():
            role = await self._find_or_create(
                Role,
                'name',
                role_data['name'],
                name=role_data['name'],
                description=role_data['description'],
                account_id=None  # System roles don't belong to specific accounts
            )
            self.created_entities['roles'][role_key] = role.id
            
            # TODO: Add role-permission mappings when RolePermission table is available
            # For now, storing permission patterns in role metadata
            if not role.meta_data:
                role.meta_data = {}
            role.meta_data['permissions'] = role_data['permissions']
    
    async def _create_users(self):
        """Create users."""
        users_data = self.get_users()
        
        for user_data in users_data:
            # Skip if user exists
            stmt = select(User).where(User.email == user_data['email'])
            result = await self.session.execute(stmt)
            existing_user = result.scalar_one_or_none()
            
            if existing_user:
                logger.debug(f"User already exists: {user_data['email']}")
                self.created_entities['users'][user_data['username']] = existing_user.id
                continue
            
            # Create new user
            user = User(
                email=user_data['email'],
                username=user_data['username'],
                display_name=user_data['display_name'],
                password_hash=hash_password(user_data['password']),
                status=UserStatus.ACTIVE,
                email_verified=user_data.get('email_verified', True),
                phone=user_data.get('phone'),
                meta_data=user_data.get('meta_data', {})
            )
            
            self.session.add(user)
            await self.session.flush()
            
            self.created_entities['users'][user_data['username']] = user.id
            logger.info(f"Created user: {user_data['username']}")
    
    async def _create_accounts(self):
        """Create accounts with all configurations."""
        accounts_data = self.get_accounts()
        account_repo = AccountRepository(self.session)
        
        for account_data in accounts_data:
            # Check if account exists
            existing = await account_repo.get_by_slug(account_data['slug'])
            
            if existing:
                logger.debug(f"Account already exists: {account_data['slug']}")
                self.created_entities['accounts'][account_data['slug']] = existing.id
                continue
            
            # Create new account with repository (handles configurations)
            account = await account_repo.create(
                name=account_data['name'],
                slug=account_data['slug'],
                display_name=account_data['display_name'],
                account_type=account_data['type'],
                country=account_data.get('country', 'USA'),
                currency=account_data.get('currency', 'USD'),
                timezone=account_data.get('timezone', 'UTC'),
                subscription_tier=account_data.get('subscription_tier', 'free'),
                primary_email=account_data.get('primary_email'),
                primary_phone=account_data.get('primary_phone'),
                tax_id=account_data.get('tax_id'),
                industry=account_data.get('industry'),
                company_size=account_data.get('company_size'),
                max_workspaces=account_data.get('max_workspaces', 10),
                max_users=account_data.get('max_users', 100),
                settings=account_data.get('settings', {}),
                meta_data=account_data.get('meta_data', {})
            )
            
            self.created_entities['accounts'][account_data['slug']] = account.id
            logger.info(f"Created account: {account_data['slug']}")
    
    async def _create_workspaces(self):
        """Create workspaces."""
        workspaces_data = self.get_workspaces()
        
        for ws_data in workspaces_data:
            # Resolve account reference
            account_id = self._resolve_reference(
                ws_data['account_ref'], 
                'accounts'
            )
            
            if not account_id:
                logger.warning(f"Account not found for workspace: {ws_data['name']}")
                continue
            
            # Check if workspace exists
            stmt = select(Workspace).where(
                Workspace.account_id == account_id,
                Workspace.slug == ws_data['slug']
            )
            result = await self.session.execute(stmt)
            existing = result.scalar_one_or_none()
            
            if existing:
                logger.debug(f"Workspace already exists: {ws_data['slug']}")
                self.created_entities['workspaces'][ws_data['slug']] = existing.id
                continue
            
            # Create new workspace
            workspace = Workspace(
                account_id=account_id,
                name=ws_data['name'],
                slug=ws_data['slug'],
                type=ws_data.get('type', WorkspaceType.DEPARTMENT),
                description=ws_data.get('description'),
                is_active=ws_data.get('is_active', True),
                settings=ws_data.get('settings', {}),
                meta_data=ws_data.get('meta_data', {})
            )
            
            self.session.add(workspace)
            await self.session.flush()
            
            self.created_entities['workspaces'][ws_data['slug']] = workspace.id
            logger.info(f"Created workspace: {ws_data['slug']}")
    
    async def _assign_user_roles(self):
        """Assign roles to users."""
        assignments = self.get_user_role_assignments()
        
        for assignment in assignments:
            # Resolve references
            user_id = self._resolve_reference(assignment['user_ref'], 'users')
            role_id = self._resolve_reference(assignment['role_ref'], 'roles')
            
            if not user_id or not role_id:
                logger.warning(f"Could not resolve user/role for assignment: {assignment}")
                continue
            
            # Resolve optional account/workspace references
            account_id = None
            workspace_id = None
            
            if 'account_ref' in assignment:
                account_id = self._resolve_reference(assignment['account_ref'], 'accounts')
            
            if 'workspace_ref' in assignment:
                workspace_id = self._resolve_reference(assignment['workspace_ref'], 'workspaces')
            
            # Check if assignment exists
            stmt = select(UserRole).where(
                UserRole.user_id == user_id,
                UserRole.role_id == role_id,
                UserRole.scope == assignment['scope']
            )
            
            if account_id:
                stmt = stmt.where(UserRole.account_id == account_id)
            if workspace_id:
                stmt = stmt.where(UserRole.workspace_id == workspace_id)
            
            result = await self.session.execute(stmt)
            existing = result.scalar_one_or_none()
            
            if existing:
                logger.debug(f"User role assignment already exists")
                continue
            
            # Create new assignment
            user_role = UserRole(
                user_id=user_id,
                role_id=role_id,
                scope=assignment['scope'],
                account_id=account_id,
                workspace_id=workspace_id,
                assigned_by=user_id,  # Self-assigned for seed data
                expires_at=assignment.get('expires_at')
            )
            
            self.session.add(user_role)
            logger.info(f"Assigned role to user")
    
    def _resolve_reference(self, ref_key: str, entity_type: str) -> Optional[UUID]:
        """Resolve a reference key to an entity ID."""
        return self.created_entities.get(entity_type, {}).get(ref_key)