#!/usr/bin/env python3
"""
Initialize workflow definitions for the test account.
This ensures proper budgeted and unbudgeted workflows are created.
"""

import asyncio
import sys
from uuid import UUID
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy.ext.asyncio import AsyncSession
from core_platform.db.async_session import get_async_session
from core_platform.services.workflow.workflow_initialization_service import WorkflowInitializationService
from core_platform.repositories.core.account import AccountRepository
from core_platform.repositories.core.workspace import WorkspaceRepository
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


async def init_workflows():
    """Initialize workflow definitions for test account."""
    async for session in get_async_session():
        try:
            # Get test account
            account_repo = AccountRepository(session)
            account = await account_repo.get_by_slug("example-corp")
            
            if not account:
                logger.error("Test account 'example-corp' not found!")
                return False
            
            logger.info(f"Found account: {account.name} (ID: {account.id})")
            
            # Get workspaces
            from sqlalchemy import select
            from core_platform.entities.core.workspace import Workspace
            
            stmt = select(Workspace).where(Workspace.account_id == account.id)
            result = await session.execute(stmt)
            workspaces = result.scalars().all()
            
            if not workspaces:
                logger.error("No workspaces found for account!")
                return False
            
            workspace = workspaces[0]  # Use first workspace
            logger.info(f"Using workspace: {workspace.name} (ID: {workspace.id})")
            
            # Delete existing workflow definitions to start fresh
            from sqlalchemy import delete
            from core_platform.entities.workflow.workflow_definition import WorkflowDefinition
            
            stmt = delete(WorkflowDefinition).where(
                WorkflowDefinition.workspace_id == workspace.id
            )
            await session.execute(stmt)
            await session.commit()
            logger.info("Cleared existing workflow definitions")
            
            # Initialize workflows
            init_service = WorkflowInitializationService(session)
            
            # Initialize workflows for the workspace
            logger.info("Initializing workflows for workspace...")
            
            # Use system user as creator
            from uuid import UUID as UUID_TYPE
            system_user_id = UUID_TYPE("00000000-0000-0000-0000-000000000000")
            
            result = await init_service.initialize_workspace_workflows(
                account_id=account.id,
                workspace_id=workspace.id,
                created_by=system_user_id,
                workspace_type="default"
            )
            
            await session.commit()
            
            # Verify creation
            from sqlalchemy import select
            verify_stmt = select(WorkflowDefinition).where(
                WorkflowDefinition.workspace_id == workspace.id
            )
            result = await session.execute(verify_stmt)
            workflows = result.scalars().all()
            
            logger.info(f"Created {len(workflows)} workflow definitions:")
            for wf in workflows:
                category = wf.definition.get('category', 'unknown')
                logger.info(f"  - {wf.name} (Category: {category}, Type: {wf.workflow_type})")
            
            return True
            
        except Exception as e:
            logger.error(f"Error initializing workflows: {e}", exc_info=True)
            await session.rollback()
            return False
        finally:
            await session.close()


if __name__ == "__main__":
    success = asyncio.run(init_workflows())
    if success:
        print("✅ Workflow definitions initialized successfully!")
    else:
        print("❌ Failed to initialize workflow definitions")
        sys.exit(1)