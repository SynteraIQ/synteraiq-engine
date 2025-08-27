#!/usr/bin/env python3
"""
Initialize standard workflow definitions for the test account.
Creates both budgeted and unbudgeted CapEx approval workflows.
"""

import asyncio
import sys
from pathlib import Path
from uuid import UUID, uuid4

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete
from core_platform.db.async_session import get_async_session
from core_platform.services.workflow.workflow_definition_service import WorkflowDefinitionService
from core_platform.entities.core.account import Account
from core_platform.entities.core.workspace import Workspace
from core_platform.entities.workflow.workflow_definition import WorkflowDefinition
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


async def init_workflows():
    """Initialize standard workflow definitions for test account."""
    async for session in get_async_session():
        try:
            # Get test account
            stmt = select(Account).where(Account.slug == "example-corp")
            result = await session.execute(stmt)
            account = result.scalar_one_or_none()
            
            if not account:
                logger.error("Test account 'example-corp' not found!")
                return False
            
            logger.info(f"Found account: {account.name} (ID: {account.id})")
            
            # Get workspace
            stmt = select(Workspace).where(Workspace.account_id == account.id)
            result = await session.execute(stmt)
            workspace = result.scalars().first()
            
            if not workspace:
                logger.error("No workspace found for account!")
                return False
            
            logger.info(f"Using workspace: {workspace.name} (ID: {workspace.id})")
            
            # Clear existing workflow definitions
            stmt = delete(WorkflowDefinition).where(
                WorkflowDefinition.workspace_id == workspace.id
            )
            await session.execute(stmt)
            await session.commit()
            logger.info("Cleared existing workflow definitions")
            
            # Create WorkflowDefinitionService
            workflow_service = WorkflowDefinitionService(session)
            
            # Use system user as creator
            system_user_id = UUID("00000000-0000-0000-0000-000000000000")
            
            # Create Budgeted CapEx Workflow
            logger.info("Creating Budgeted CapEx Workflow...")
            budgeted_workflow = await workflow_service.create_budgeted_workflow(
                account_id=account.id,
                workspace_id=workspace.id,
                created_by=system_user_id
            )
            logger.info(f"Created Budgeted CapEx Workflow: {budgeted_workflow.id}")
            
            # Create Unbudgeted CapEx Workflow  
            logger.info("Creating Unbudgeted CapEx Workflow...")
            unbudgeted_workflow = await workflow_service.create_unbudgeted_workflow(
                account_id=account.id,
                workspace_id=workspace.id,
                created_by=system_user_id
            )
            logger.info(f"Created Unbudgeted CapEx Workflow: {unbudgeted_workflow.id}")
            
            # Create Cross-Utilization CapEx Workflow
            logger.info("Creating Cross-Utilization CapEx Workflow...")
            cross_workflow = await workflow_service.create_cross_utilization_workflow(
                account_id=account.id,
                workspace_id=workspace.id,
                created_by=system_user_id
            )
            logger.info(f"Created Cross-Utilization CapEx Workflow: {cross_workflow.id}")
            
            await session.commit()
            logger.info("All workflows committed successfully")
            
            # Verify creation
            stmt = select(WorkflowDefinition).where(
                WorkflowDefinition.workspace_id == workspace.id
            )
            result = await session.execute(stmt)
            workflows = result.scalars().all()
            
            logger.info(f"\n✅ Created {len(workflows)} workflow definitions:")
            for wf in workflows:
                category = wf.definition.get('category', 'unknown')
                version = wf.definition.get('version', 'unknown')
                logger.info(f"  - {wf.name}")
                logger.info(f"    Category: {category}, Version: {version}")
                logger.info(f"    Type: {wf.workflow_type}, Active: {wf.is_active}")
                
                # Show approval matrix
                matrix = wf.definition.get('approval_matrix', [])
                logger.info(f"    Approval Matrix ({len(matrix)} ranges):")
                for m in matrix:
                    min_amt = m.get('min_amount', 0)
                    max_amt = m.get('max_amount', 'No limit')
                    levels = m.get('levels', [])
                    logger.info(f"      {min_amt}L - {max_amt}L: {len(levels)} levels")
                    for level in levels:
                        logger.info(f"        Level {level['level']}: {level['name']} ({level['role']})")
            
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
        print("\n✅ Workflow definitions initialized successfully!")
        print("The system now has proper budgeted, unbudgeted, and cross-utilization workflows.")
        print("Test by creating proposals with different amounts and budget status.")
    else:
        print("\n❌ Failed to initialize workflow definitions")
        sys.exit(1)