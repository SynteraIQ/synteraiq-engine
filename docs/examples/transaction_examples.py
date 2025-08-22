"""
Examples of using the transaction framework in different scenarios.

These examples demonstrate best practices for transaction handling.
"""

from typing import Optional, Dict, Any
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from core_platform.utils.transaction import (
    transactional,
    transaction,
    savepoint,
    Transactional,
    TransactionMode,
    UnitOfWork,
    requires_transaction,
    execute_in_transaction
)
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


# ============================================================================
# EXAMPLE 1: Simple decorator usage
# ============================================================================

@transactional()
async def create_user_simple(session: AsyncSession, email: str, name: str):
    """
    Simple creation with automatic transaction.
    
    The @transactional decorator:
    - Starts a transaction if not in one
    - Commits on success
    - Rolls back on error
    """
    from core_platform.entities.user import User
    
    user = User(email=email, first_name=name, last_name="User")
    session.add(user)
    
    logger.info(f"User created: {user.id}")
    return user
    # Transaction auto-commits here


@transactional(mode=TransactionMode.READ_ONLY)
async def get_users_count(session: AsyncSession) -> int:
    """
    Read-only operation with optimized transaction.
    
    READ_ONLY mode:
    - Optimizes for read operations
    - Prevents accidental writes
    - Better performance for queries
    """
    from core_platform.entities.user import User
    
    result = await session.execute(
        select(User).count()
    )
    return result.scalar()


# ============================================================================
# EXAMPLE 2: Context manager usage
# ============================================================================

async def create_account_with_context(session: AsyncSession, data: Dict[str, Any]):
    """
    Using transaction context manager for more control.
    
    Benefits:
    - Clear transaction boundaries
    - Can add custom logic before commit
    - Better for complex operations
    """
    from core_platform.entities.account import Account
    from core_platform.entities.workspace import Workspace
    
    async with transaction(session, "create_account"):
        # Create account
        account = Account(**data)
        session.add(account)
        await session.flush()  # Get ID without committing
        
        # Create default workspace
        workspace = Workspace(
            account_id=account.id,
            name="Default",
            is_default=True
        )
        session.add(workspace)
        
        logger.info(f"Created account {account.id} with workspace {workspace.id}")
        # Auto-commits here
    
    return account, workspace


# ============================================================================
# EXAMPLE 3: Nested transactions with savepoints
# ============================================================================

async def create_account_with_optional_features(
    session: AsyncSession,
    account_data: Dict[str, Any],
    enable_premium: bool = False
):
    """
    Main transaction with optional nested operations.
    
    Savepoints allow:
    - Partial rollback
    - Optional operations that can fail
    - Complex transaction logic
    """
    from core_platform.entities.account import Account
    
    async with transaction(session, "main_account_creation"):
        # Main transaction - must succeed
        account = Account(**account_data)
        session.add(account)
        await session.flush()
        
        if enable_premium:
            try:
                async with savepoint(session, "premium_features"):
                    # This can fail without affecting main transaction
                    await _setup_premium_features(session, account.id)
                    logger.info("Premium features enabled")
            except Exception as e:
                logger.warning(f"Premium setup failed: {e}, continuing without premium")
        
        # Main transaction still commits even if premium setup failed
        logger.info(f"Account {account.id} created")
    
    return account


async def _setup_premium_features(session: AsyncSession, account_id: UUID):
    """Helper function that might fail."""
    # Simulate some operation that could fail
    pass


# ============================================================================
# EXAMPLE 4: Unit of Work pattern
# ============================================================================

async def complex_business_operation(session_factory):
    """
    Coordinate multiple repositories with Unit of Work.
    
    Benefits:
    - Single transaction across repositories
    - Lazy repository loading
    - Clean separation of concerns
    """
    async with UnitOfWork(session_factory) as uow:
        # All operations share same session/transaction
        account = await uow.accounts.create({
            "name": "Test Corp",
            "status": "ACTIVE"
        })
        
        user = await uow.users.create({
            "email": "admin@test.com",
            "account_id": account.id
        })
        
        workspace = await uow.workspaces.create({
            "account_id": account.id,
            "name": "Default"
        })
        
        # Explicit commit for clarity
        await uow.commit()
        
        logger.info(f"Created account {account.id} with user {user.id}")
        return account, user, workspace


# ============================================================================
# EXAMPLE 5: Class-based service with transactions
# ============================================================================

class UserService:
    """Service using transaction decorators."""
    
    def __init__(self, session_factory):
        self.session_factory = session_factory
    
    @transactional()
    async def create_user(self, session: AsyncSession, email: str, password: str):
        """Create user with automatic transaction."""
        from core_platform.entities.user import User
        
        # Check duplicate
        existing = await session.execute(
            select(User).where(User.email == email)
        )
        if existing.scalar_one_or_none():
            raise ValueError(f"User {email} already exists")
        
        # Create user
        user = User(email=email)
        user.set_password(password)
        session.add(user)
        
        logger.info(f"User {email} created")
        return user
    
    @transactional(mode=TransactionMode.READ_ONLY)
    async def get_user(self, session: AsyncSession, user_id: UUID):
        """Get user with read-only transaction."""
        from core_platform.entities.user import User
        
        result = await session.execute(
            select(User).where(User.id == user_id)
        )
        return result.scalar_one_or_none()


# ============================================================================
# EXAMPLE 6: Explicit transaction control
# ============================================================================

async def batch_operation_with_checkpoints(session: AsyncSession, items: list):
    """
    Batch operation with periodic commits.
    
    For large batches:
    - Commit every N items
    - Track progress
    - Resume on failure
    """
    BATCH_SIZE = 100
    
    for i in range(0, len(items), BATCH_SIZE):
        batch = items[i:i + BATCH_SIZE]
        
        async with transaction(session, f"batch_{i}_{i+BATCH_SIZE}"):
            for item in batch:
                await process_item(session, item)
            
            logger.info(f"Processed batch {i//BATCH_SIZE + 1}")
            # Commits every BATCH_SIZE items
    
    logger.info(f"Completed {len(items)} items")


async def process_item(session: AsyncSession, item: Any):
    """Process single item."""
    pass


# ============================================================================
# EXAMPLE 7: Transaction with retry logic
# ============================================================================

async def create_with_retry(session_factory, data: Dict[str, Any], max_attempts: int = 3):
    """
    Operation with retry on transient failures.
    
    Handles:
    - Deadlocks
    - Connection issues
    - Transient errors
    """
    from sqlalchemy.exc import OperationalError
    import asyncio
    
    for attempt in range(max_attempts):
        try:
            async with session_factory() as session:
                async with transaction(session, f"attempt_{attempt + 1}"):
                    result = await create_entity(session, data)
                    return result
                    
        except OperationalError as e:
            if "deadlock" in str(e).lower() and attempt < max_attempts - 1:
                wait_time = 0.1 * (2 ** attempt)  # Exponential backoff
                logger.warning(f"Deadlock detected, retrying in {wait_time}s")
                await asyncio.sleep(wait_time)
                continue
            raise
    
    raise RuntimeError(f"Failed after {max_attempts} attempts")


async def create_entity(session: AsyncSession, data: Dict[str, Any]):
    """Create some entity."""
    pass


# ============================================================================
# EXAMPLE 8: Ensuring transaction requirement
# ============================================================================

@requires_transaction
async def critical_update(session: AsyncSession, entity_id: UUID, changes: Dict[str, Any]):
    """
    Operation that MUST be in a transaction.
    
    @requires_transaction ensures:
    - Function is called within transaction
    - Raises error if not in transaction
    - Prevents accidental non-transactional updates
    """
    from core_platform.entities.account import Account
    
    result = await session.execute(
        select(Account).where(Account.id == entity_id)
    )
    account = result.scalar_one()
    
    for key, value in changes.items():
        setattr(account, key, value)
    
    logger.info(f"Updated account {entity_id}")
    # Relies on outer transaction to commit


# ============================================================================
# EXAMPLE 9: Mixed read/write operations
# ============================================================================

async def report_and_update(session_factory):
    """
    Read data, process, then update.
    
    Shows:
    - Read-only for queries
    - Read-write for updates
    - Separation of concerns
    """
    # Step 1: Read data (optimized)
    async with session_factory() as session:
        async with Transactional(session, mode=TransactionMode.READ_ONLY):
            data = await gather_report_data(session)
    
    # Step 2: Process (no DB needed)
    processed = process_data(data)
    
    # Step 3: Update based on results
    async with session_factory() as session:
        async with transaction(session, "update_from_report"):
            await apply_updates(session, processed)
    
    logger.info("Report and update completed")


async def gather_report_data(session: AsyncSession):
    """Gather data for report."""
    pass


def process_data(data):
    """Process report data."""
    return data


async def apply_updates(session: AsyncSession, data):
    """Apply updates from report."""
    pass


# ============================================================================
# EXAMPLE 10: Error handling patterns
# ============================================================================

async def robust_operation(session: AsyncSession, data: Dict[str, Any]):
    """
    Comprehensive error handling with transactions.
    
    Shows:
    - Specific error handling
    - Proper logging
    - Resource cleanup
    """
    from sqlalchemy.exc import IntegrityError
    from core_platform.exceptions.business import DuplicateResourceException
    
    try:
        async with transaction(session, "robust_operation"):
            result = await perform_operation(session, data)
            
            # Validate before commit
            if not await validate_result(session, result):
                raise ValueError("Validation failed")
            
            logger.info(f"Operation successful: {result}")
            return result
            
    except IntegrityError as e:
        if "unique constraint" in str(e).lower():
            logger.warning(f"Duplicate detected: {e}")
            raise DuplicateResourceException("Resource already exists")
        logger.error(f"Database constraint violated: {e}")
        raise
        
    except ValueError as e:
        logger.warning(f"Validation error: {e}")
        raise
        
    except Exception as e:
        logger.error(f"Unexpected error in robust_operation: {e}")
        raise


async def perform_operation(session: AsyncSession, data: Dict[str, Any]):
    """Perform the actual operation."""
    pass


async def validate_result(session: AsyncSession, result):
    """Validate operation result."""
    return True


# ============================================================================
# Usage in Practice
# ============================================================================

async def main_example():
    """
    Example of using these patterns in practice.
    """
    from core_platform.db.async_session import AsyncSessionLocal
    
    # Simple usage
    async with AsyncSessionLocal() as session:
        user = await create_user_simple(session, "test@example.com", "Test")
        print(f"Created user: {user.id}")
    
    # Complex operation
    account, workspace = await create_account_with_context(
        session,
        {"name": "Test Corp", "status": "ACTIVE"}
    )
    print(f"Created account {account.id} with workspace {workspace.id}")
    
    # Unit of Work
    account, user, workspace = await complex_business_operation(AsyncSessionLocal)
    print(f"Complex operation completed")


if __name__ == "__main__":
    import asyncio
    asyncio.run(main_example())