"""
Seed CapEx Workflow Definitions

Creates the 3 standard CapEx workflows in the database.
Run this script to set up default workflows for testing/production.

Usage:
    python scripts/seed_capex_workflows.py --account-id <uuid>
"""

import asyncio
import json
import sys
from pathlib import Path
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from core_platform.db.async_session import get_async_session_context
from core_platform.repositories.workflow import WorkflowDefinitionRepository
from core_platform.entities.workflow.definition import WorkflowDefinition
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


async def load_workflow_json(filename: str) -> dict:
    """Load workflow JSON from docs/sample_workflows/"""
    file_path = Path(__file__).parent.parent / "docs" / "sample_workflows" / filename

    with open(file_path, 'r') as f:
        return json.load(f)


async def create_workflow_definition(
    session: AsyncSession,
    workflow_data: dict,
    account_id: UUID,
    workspace_id: UUID = None,
    playbook_id: UUID = None,
    created_by: UUID = None
) -> WorkflowDefinition:
    """Create a workflow definition from JSON"""

    repo = WorkflowDefinitionRepository(session)

    # Check if already exists
    existing = await repo.find_by_name_and_account(
        name=workflow_data["name"],
        account_id=account_id
    )

    if existing:
        logger.info(f"Workflow '{workflow_data['name']}' already exists, skipping")
        return existing

    # Create new workflow
    workflow = WorkflowDefinition(
        account_id=account_id,
        workspace_id=workspace_id,
        playbook_id=playbook_id,
        name=workflow_data["name"],
        description=workflow_data["description"],
        workflow_type=workflow_data["workflow_type"],
        workflow_flavor="executable",
        is_active=workflow_data["is_active"],
        definition=workflow_data,  # Store entire definition as JSON
        react_flow_data=None,  # No visual representation yet
        settings={},
        created_by=created_by
    )

    created = await repo.create(workflow)
    await session.commit()

    logger.info(f"✅ Created workflow: {workflow.name} (ID: {workflow.id})")

    return created


async def seed_capex_workflows(account_id: UUID):
    """Seed all 3 CapEx workflows"""

    logger.info("=" * 80)
    logger.info("SEEDING CAPEX WORKFLOWS")
    logger.info("=" * 80)
    logger.info(f"Account ID: {account_id}")
    logger.info("")

    async with get_async_session_context() as session:
        # Workflow 1: Standard Approval
        logger.info("1. Creating 'CapEx Standard Approval' workflow...")
        workflow1_data = await load_workflow_json("capex_standard_approval.json")
        workflow1 = await create_workflow_definition(
            session,
            workflow1_data,
            account_id
        )

        # Workflow 2: Internal Cross-Util
        logger.info("2. Creating 'CapEx Internal Cross-Util' workflow...")
        workflow2_data = await load_workflow_json("capex_internal_crossutil.json")
        workflow2 = await create_workflow_definition(
            session,
            workflow2_data,
            account_id
        )

        # Workflow 3: External Cross-Util
        logger.info("3. Creating 'CapEx External Cross-Util' workflow...")
        workflow3_data = await load_workflow_json("capex_external_crossutil.json")
        workflow3 = await create_workflow_definition(
            session,
            workflow3_data,
            account_id
        )

        logger.info("")
        logger.info("=" * 80)
        logger.info("✅ ALL WORKFLOWS SEEDED SUCCESSFULLY")
        logger.info("=" * 80)
        logger.info(f"1. {workflow1.name} (ID: {workflow1.id})")
        logger.info(f"2. {workflow2.name} (ID: {workflow2.id})")
        logger.info(f"3. {workflow3.name} (ID: {workflow3.id})")
        logger.info("")
        logger.info("Ready to test automatic workflow routing!")
        logger.info("Create a proposal and submit to see workflows auto-start.")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Seed CapEx workflow definitions")
    parser.add_argument(
        "--account-id",
        required=True,
        help="Account UUID to create workflows for"
    )

    args = parser.parse_args()

    try:
        account_id = UUID(args.account_id)
        asyncio.run(seed_capex_workflows(account_id))
    except ValueError:
        print(f"❌ Invalid account ID: {args.account_id}")
        sys.exit(1)
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        sys.exit(1)

