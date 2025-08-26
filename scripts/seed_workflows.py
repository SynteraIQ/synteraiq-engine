#!/usr/bin/env python3
"""
Seed Workflow Templates and Definitions

This script initializes workflow templates and definitions for:
1. New installations
2. Existing accounts that don't have workflows
3. Testing environments
"""

import asyncio
import logging
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Database configuration
DATABASE_URL = "postgresql+asyncpg://postgres:postgres@localhost:5432/synteraiq_engine"


async def seed_workflows_for_account(session: AsyncSession, account_id: UUID):
    """
    Seed workflows for a specific account.
    
    Args:
        session: Database session
        account_id: Account to seed workflows for
    """
    from core_platform.entities.core import Account, Workspace
    from core_platform.services.workflow.workflow_initialization_service import WorkflowInitializationService
    
    # Get account
    stmt = select(Account).where(Account.id == account_id)
    result = await session.execute(stmt)
    account = result.scalar_one_or_none()
    
    if not account:
        logger.error(f"Account {account_id} not found")
        return
    
    logger.info(f"Seeding workflows for account: {account.name}")
    
    # Initialize service
    init_service = WorkflowInitializationService(session)
    
    # Initialize account templates
    template_result = await init_service.initialize_account_workflows(
        account_id=account_id,
        created_by=account_id  # Use account ID as system user
    )
    
    logger.info(f"Created {template_result['templates_created']} templates for account {account.name}")
    
    # Get all workspaces for account
    stmt = select(Workspace).where(Workspace.account_id == account_id)
    result = await session.execute(stmt)
    workspaces = result.scalars().all()
    
    # Initialize definitions for each workspace
    for workspace in workspaces:
        logger.info(f"Seeding workflows for workspace: {workspace.name}")
        
        definition_result = await init_service.initialize_workspace_workflows(
            account_id=account_id,
            workspace_id=workspace.id,
            created_by=account_id,
            workspace_type="default"
        )
        
        logger.info(f"Created {definition_result['definitions_created']} definitions for workspace {workspace.name}")
        
        # Verify the workspace has all required workflows
        verification = await init_service.verify_workspace_workflows(workspace.id)
        
        if verification['has_all_required']:
            logger.info(f"✅ Workspace {workspace.name} has all required workflows")
        else:
            logger.warning(f"⚠️ Workspace {workspace.name} missing workflows: {verification['missing_workflows']}")


async def seed_all_accounts(session: AsyncSession):
    """
    Seed workflows for all accounts in the system.
    
    Args:
        session: Database session
    """
    from core_platform.entities.core import Account
    
    # Get all active accounts
    stmt = select(Account).where(Account.is_active == True)
    result = await session.execute(stmt)
    accounts = result.scalars().all()
    
    logger.info(f"Found {len(accounts)} active accounts to seed")
    
    for account in accounts:
        try:
            await seed_workflows_for_account(session, account.id)
            await session.commit()
        except Exception as e:
            logger.error(f"Failed to seed workflows for account {account.name}: {e}")
            await session.rollback()


async def verify_test_account(session: AsyncSession):
    """
    Verify that the test account has all required workflows.
    
    Args:
        session: Database session
    """
    from core_platform.entities.core import Account
    from core_platform.services.workflow.workflow_initialization_service import WorkflowInitializationService
    
    # Find test account
    stmt = select(Account).where(Account.slug == "example-corp")
    result = await session.execute(stmt)
    account = result.scalar_one_or_none()
    
    if not account:
        logger.warning("Test account 'example-corp' not found")
        return
    
    logger.info(f"Verifying workflows for test account: {account.name}")
    
    # Get default workspace
    from core_platform.entities.core import Workspace
    stmt = select(Workspace).where(
        Workspace.account_id == account.id,
        Workspace.is_default == True
    )
    result = await session.execute(stmt)
    workspace = result.scalar_one_or_none()
    
    if not workspace:
        logger.error("Default workspace not found for test account")
        return
    
    # Verify workflows
    init_service = WorkflowInitializationService(session)
    verification = await init_service.verify_workspace_workflows(workspace.id)
    
    logger.info("=" * 60)
    logger.info("WORKFLOW VERIFICATION RESULTS")
    logger.info("=" * 60)
    logger.info(f"Workspace: {workspace.name}")
    logger.info(f"Has all required: {verification['has_all_required']}")
    logger.info(f"Required count: {verification['required_count']}")
    logger.info(f"Existing count: {verification['existing_count']}")
    
    if verification['missing_workflows']:
        logger.warning(f"Missing workflows: {verification['missing_workflows']}")
    
    if verification['existing_workflows']:
        logger.info(f"Existing workflows: {verification['existing_workflows']}")
    
    logger.info("=" * 60)


async def main():
    """Main function to run the seeding process."""
    
    # Create engine and session
    engine = create_async_engine(DATABASE_URL, echo=False)
    AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    async with AsyncSessionLocal() as session:
        import sys
        
        if len(sys.argv) > 1:
            command = sys.argv[1]
            
            if command == "all":
                logger.info("Seeding workflows for all accounts...")
                await seed_all_accounts(session)
                
            elif command == "test":
                logger.info("Verifying test account workflows...")
                await verify_test_account(session)
                
            elif command == "account" and len(sys.argv) > 2:
                account_id = UUID(sys.argv[2])
                logger.info(f"Seeding workflows for account {account_id}...")
                await seed_workflows_for_account(session, account_id)
                await session.commit()
                
            else:
                print("Usage:")
                print("  python seed_workflows.py all          # Seed all accounts")
                print("  python seed_workflows.py test         # Verify test account")
                print("  python seed_workflows.py account <id> # Seed specific account")
        else:
            # Default: Verify test account
            await verify_test_account(session)
    
    await engine.dispose()
    logger.info("✅ Workflow seeding completed")


if __name__ == "__main__":
    asyncio.run(main())