"""
Examples showing how to migrate existing repositories to use BaseRepository.

These examples demonstrate real migrations from the codebase.
"""

from typing import Optional, List, Dict, Any
from uuid import UUID
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, func

from core_platform.repositories.base_repository import BaseRepository
from core_platform.utils.query_builder import QueryBuilder
from core_platform.utils.transaction import transactional
from core_platform.entities.core import Account, User, Workspace, WorkspaceMembership
from core_platform.exceptions.business import ResourceNotFoundException, DuplicateResourceException


# ============================================================================
# EXAMPLE 1: Migrating AccountRepository
# ============================================================================

# BEFORE: Manual implementation with lots of boilerplate
class OldAccountRepository:
    """Original AccountRepository with manual CRUD."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create(self, name: str, slug: str, status: str = "ACTIVE") -> Account:
        """Create a new account."""
        account = Account(name=name, slug=slug, status=status)
        self.session.add(account)
        await self.session.flush()
        return account
    
    async def get_by_id(self, account_id: UUID) -> Optional[Account]:
        """Get account by ID."""
        stmt = select(Account).where(Account.id == account_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_by_slug(self, slug: str) -> Optional[Account]:
        """Get account by slug."""
        stmt = select(Account).where(Account.slug == slug)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_all(self, include_inactive: bool = False) -> List[Account]:
        """Get all accounts."""
        stmt = select(Account)
        if not include_inactive:
            stmt = stmt.where(Account.status == "ACTIVE")
        result = await self.session.execute(stmt)
        return result.scalars().all()
    
    async def update(self, account_id: UUID, **updates) -> Optional[Account]:
        """Update account."""
        account = await self.get_by_id(account_id)
        if not account:
            return None
        
        for key, value in updates.items():
            if hasattr(account, key):
                setattr(account, key, value)
        
        await self.session.flush()
        return account
    
    async def delete(self, account_id: UUID) -> bool:
        """Delete account."""
        account = await self.get_by_id(account_id)
        if not account:
            return False
        
        # Soft delete
        account.deleted_at = datetime.utcnow()
        await self.session.flush()
        return True
    
    async def exists(self, slug: str) -> bool:
        """Check if account exists by slug."""
        stmt = select(func.count()).select_from(Account).where(Account.slug == slug)
        result = await self.session.execute(stmt)
        count = result.scalar()
        return count > 0


# AFTER: Using BaseRepository - much cleaner!
class NewAccountRepository(BaseRepository[Account]):
    """Migrated AccountRepository using BaseRepository."""
    
    def __init__(self, session: AsyncSession):
        super().__init__(Account, session)
    
    # Only keep domain-specific methods
    async def get_by_slug(self, slug: str) -> Optional[Account]:
        """Get account by slug."""
        return await self.find_one(slug=slug)
    
    async def get_active_accounts(self) -> List[Account]:
        """Get all active accounts."""
        return await self.find_many(
            filters={"status": "ACTIVE"},
            order_by=["-created_at"]  # Use list with '-' prefix for DESC
        )
    
    async def exists_by_slug(self, slug: str) -> bool:
        """Check if account exists by slug."""
        return await self.exists(slug=slug)
    
    # All standard CRUD operations are inherited from BaseRepository!
    # create(), get_by_id(), update(), delete(), etc.


# ============================================================================
# EXAMPLE 2: Migrating UserRepository with Complex Queries
# ============================================================================

# BEFORE: Complex manual implementation
class OldUserRepository:
    """Original UserRepository with complex queries."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create(self, email: str, first_name: str, last_name: str, 
                    account_id: UUID) -> User:
        """Create user."""
        user = User(
            email=email,
            first_name=first_name,
            last_name=last_name,
            account_id=account_id
        )
        self.session.add(user)
        await self.session.flush()
        return user
    
    async def get_by_email(self, email: str, account_id: UUID) -> Optional[User]:
        """Get user by email within account."""
        stmt = select(User).where(
            and_(
                User.email == email,
                User.account_id == account_id,
                User.deleted_at.is_(None)
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_users_by_account(
        self,
        account_id: UUID,
        status: Optional[str] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[User]:
        """Get users for account with filtering."""
        stmt = select(User).where(
            and_(
                User.account_id == account_id,
                User.deleted_at.is_(None)
            )
        )
        
        if status:
            stmt = stmt.where(User.status == status)
        
        stmt = stmt.order_by(User.created_at.desc())
        stmt = stmt.limit(limit).offset(offset)
        
        result = await self.session.execute(stmt)
        return result.scalars().all()
    
    async def search_users(
        self,
        account_id: UUID,
        search_term: str
    ) -> List[User]:
        """Search users by name or email."""
        stmt = select(User).where(
            and_(
                User.account_id == account_id,
                User.deleted_at.is_(None),
                or_(
                    User.email.ilike(f"%{search_term}%"),
                    User.first_name.ilike(f"%{search_term}%"),
                    User.last_name.ilike(f"%{search_term}%")
                )
            )
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()
    
    async def count_by_account(self, account_id: UUID) -> int:
        """Count users in account."""
        stmt = select(func.count()).select_from(User).where(
            and_(
                User.account_id == account_id,
                User.deleted_at.is_(None)
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar() or 0


# AFTER: Clean implementation with BaseRepository
class NewUserRepository(BaseRepository[User]):
    """Migrated UserRepository using BaseRepository."""
    
    def __init__(self, session: AsyncSession):
        super().__init__(User, session)
    
    async def get_by_email(self, email: str, account_id: UUID) -> Optional[User]:
        """Get user by email within account."""
        return await self.find_one(email=email, account_id=account_id)
    
    async def get_users_by_account(
        self,
        account_id: UUID,
        status: Optional[str] = None,
        page: int = 1,
        page_size: int = 100
    ) -> tuple[List[User], int, int]:
        """Get paginated users for account."""
        filters = {"account_id": account_id}
        if status:
            filters["status"] = status
        
        return await self.find_with_pagination(
            page=page,
            page_size=page_size,
            filters=filters,
            order_by=["-created_at"]
        )
    
    async def search_users(
        self,
        account_id: UUID,
        search_term: str
    ) -> List[User]:
        """Search users using QueryBuilder."""
        query = (QueryBuilder(User)
            .filter(account_id=account_id)
            .filter_soft_delete()
            .filter_or(
                User.email.ilike(f"%{search_term}%"),
                User.first_name.ilike(f"%{search_term}%"),
                User.last_name.ilike(f"%{search_term}%")
            )
            .order_by("created_at", "desc")
            .build())
        
        result = await self.session.execute(query)
        return result.scalars().all()
    
    async def count_by_account(self, account_id: UUID) -> int:
        """Count users in account."""
        return await self.count(account_id=account_id)


# ============================================================================
# EXAMPLE 3: Migrating WorkspaceRepository with Relations
# ============================================================================

# BEFORE: Manual eager loading
class OldWorkspaceRepository:
    """Original WorkspaceRepository with manual relation loading."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def get_with_members(self, workspace_id: UUID) -> Optional[Workspace]:
        """Get workspace with members loaded."""
        from sqlalchemy.orm import selectinload
        
        stmt = (
            select(Workspace)
            .where(Workspace.id == workspace_id)
            .options(selectinload(Workspace.members))
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_user_workspaces(self, user_id: UUID) -> List[Workspace]:
        """Get all workspaces for a user."""
        stmt = (
            select(Workspace)
            .join(WorkspaceMembership)
            .where(WorkspaceMembership.user_id == user_id)
            .order_by(Workspace.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()


# AFTER: Using BaseRepository with relations
class NewWorkspaceRepository(BaseRepository[Workspace]):
    """Migrated WorkspaceRepository with relation support."""
    
    def __init__(self, session: AsyncSession):
        super().__init__(Workspace, session)
    
    async def get_with_members(self, workspace_id: UUID) -> Optional[Workspace]:
        """Get workspace with members eagerly loaded."""
        return await self.get_by_id(
            workspace_id,
            load_relations=["members", "account"]
        )
    
    async def get_user_workspaces(self, user_id: UUID) -> List[Workspace]:
        """Get all workspaces for a user."""
        # Use raw query for complex join
        stmt = (
            select(Workspace)
            .join(WorkspaceMembership)
            .where(WorkspaceMembership.user_id == user_id)
            .order_by(Workspace.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()


# ============================================================================
# EXAMPLE 4: Service Layer Using New Repositories
# ============================================================================

class AccountService:
    """Service using migrated repositories."""
    
    def __init__(self, session: AsyncSession):
        self.account_repo = NewAccountRepository(session)
        self.user_repo = NewUserRepository(session)
        self.workspace_repo = NewWorkspaceRepository(session)
        self.session = session
    
    @transactional()
    async def create_account_with_admin(
        self,
        account_data: Dict[str, Any],
        admin_data: Dict[str, Any]
    ) -> tuple[Account, User, Workspace]:
        """Create account with admin user and default workspace."""
        
        # Check if account exists
        if await self.account_repo.exists_by_slug(account_data["slug"]):
            raise DuplicateResourceException(f"Account {account_data['slug']} exists")
        
        # Create account using inherited create()
        account = await self.account_repo.create(**account_data)
        
        # Create admin user
        admin_data["account_id"] = account.id
        admin_data["is_admin"] = True
        admin = await self.user_repo.create(**admin_data)
        
        # Create default workspace
        workspace = await self.workspace_repo.create(
            account_id=account.id,
            name="Default",
            is_default=True,
            created_by=admin.id
        )
        
        return account, admin, workspace
    
    async def get_account_stats(self, account_id: UUID) -> Dict[str, Any]:
        """Get account statistics."""
        account = await self.account_repo.get_by_id(account_id)
        if not account:
            raise ResourceNotFoundException(f"Account {account_id} not found")
        
        user_count = await self.user_repo.count(account_id=account_id)
        workspace_count = await self.workspace_repo.count(account_id=account_id)
        
        # Get paginated active users
        active_users, total_active, _ = await self.user_repo.find_with_pagination(
            page=1,
            page_size=10,
            filters={"account_id": account_id, "status": "ACTIVE"},
            order_by=["-last_login"]
        )
        
        return {
            "account": account,
            "user_count": user_count,
            "workspace_count": workspace_count,
            "active_user_count": total_active,
            "recent_active_users": active_users
        }


# ============================================================================
# EXAMPLE 5: Testing with New Repositories
# ============================================================================

import pytest

@pytest.fixture
async def repos(session):
    """Create repository instances for testing."""
    return {
        "account": NewAccountRepository(session),
        "user": NewUserRepository(session),
        "workspace": NewWorkspaceRepository(session)
    }


@pytest.mark.asyncio
async def test_account_crud(repos):
    """Test account CRUD operations."""
    # Create - using inherited method
    account = await repos["account"].create(
        name="Test Corp",
        slug="test-corp",
        status="ACTIVE"
    )
    assert account.id is not None
    
    # Read - using inherited method
    found = await repos["account"].get_by_id(account.id)
    assert found.name == "Test Corp"
    
    # Read by slug - custom method
    by_slug = await repos["account"].get_by_slug("test-corp")
    assert by_slug.id == account.id
    
    # Update - using inherited method
    updated = await repos["account"].update(account, name="Updated Corp")
    assert updated.name == "Updated Corp"
    
    # Soft delete - using inherited method
    await repos["account"].delete(account)
    
    # Verify soft deleted
    not_found = await repos["account"].get_by_id(account.id)
    assert not_found is None
    
    # Find with deleted
    with_deleted = await repos["account"].get_by_id(account.id, include_deleted=True)
    assert with_deleted is not None
    assert with_deleted.deleted_at is not None
    
    # Restore
    restored = await repos["account"].restore(account.id)
    assert restored.deleted_at is None


@pytest.mark.asyncio
async def test_user_search_and_pagination(repos):
    """Test user search and pagination."""
    # Create test account
    account = await repos["account"].create(
        name="Test Corp",
        slug="test-corp"
    )
    
    # Create test users
    users = await repos["user"].create_many([
        {
            "email": f"user{i}@example.com",
            "first_name": f"User",
            "last_name": f"{i}",
            "account_id": account.id,
            "status": "ACTIVE" if i % 2 == 0 else "PENDING"
        }
        for i in range(25)
    ])
    
    # Test pagination
    page1, total, pages = await repos["user"].find_with_pagination(
        page=1,
        page_size=10,
        filters={"account_id": account.id},
        order_by=["created_at"]
    )
    assert len(page1) == 10
    assert total == 25
    assert pages == 3
    
    # Test search
    results = await repos["user"].search_users(account.id, "user1")
    assert len(results) > 0
    assert all("user1" in u.email for u in results)
    
    # Test filtering
    active_users = await repos["user"].find_many(
        filters={"account_id": account.id, "status": "ACTIVE"}
    )
    assert len(active_users) == 13  # Even numbered users + user 0


# ============================================================================
# Migration Steps Summary
# ============================================================================

"""
MIGRATION CHECKLIST:

1. Extend BaseRepository[EntityType]
   - class NewRepo(BaseRepository[Entity]):

2. Call super().__init__(Entity, session) in constructor

3. Remove these methods (now inherited):
   - create()
   - get_by_id() 
   - get_all()
   - update()
   - delete()
   - exists()
   - count()

4. Keep only domain-specific methods:
   - get_by_slug()
   - search_users()
   - Complex queries with joins

5. Update method signatures:
   - Use find_one() instead of custom single-result queries
   - Use find_many() instead of custom list queries
   - Use paginate() for paginated results
   - Use count() for counting

6. Update services to use new repository methods

7. Update tests to use new repository API

8. Consider adding caching if frequently accessed:
   - class CachedRepo(CachedRepository[Entity]):

BENEFITS AFTER MIGRATION:
- 70% less code in repositories
- Consistent API across all repositories
- Built-in pagination, filtering, soft delete
- Type safety with generics
- Easier to test
- Less bugs from manual SQL
"""