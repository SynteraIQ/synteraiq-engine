"""
Happy-path tests for workflow authoring and execution services.

Demonstrates the complete flow from authoring to execution with
proper snapshot creation and Temporal integration.
"""

import pytest
from uuid import uuid4
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.workflow_authoring_service import WorkflowAuthoringService
from core_platform.services.workflow_execution_service import WorkflowExecutionService
from core_platform.entities.core.workflow_types import WorkflowStatus as WorkflowDefinitionStatus


@pytest.mark.asyncio
async def test_workflow_authoring_happy_path(session: AsyncSession):
    """Test creating, updating, and publishing a workflow definition."""
    
    # Setup
    service = WorkflowAuthoringService(session)
    account_id = uuid4()
    workspace_id = uuid4()
    user_id = uuid4()
    
    # Test data - CapEx approval workflow
    schema_json = {
        "name": "CapEx Approval Workflow",
        "version": "1.0.0",
        "steps": [
            {
                "id": "validate",
                "name": "Validate Proposal",
                "type": "validation",
                "agent_type": "validation",
                "inputs": {
                    "required_fields": ["project_name", "amount", "currency", "department"]
                }
            },
            {
                "id": "manager_approval",
                "name": "Manager Approval",
                "type": "approval",
                "agent_type": "approval",
                "inputs": {
                    "level": "L1",
                    "auto_approve_below": 10000
                }
            },
            {
                "id": "director_approval",
                "name": "Director Approval",
                "type": "approval",
                "agent_type": "approval",
                "inputs": {
                    "level": "L2",
                    "required_above": 50000
                }
            }
        ],
        "step_groups": [
            {
                "id": "validation_group",
                "name": "Validation",
                "execution_type": "parallel",
                "steps": [
                    {"$ref": "#/steps/0"}  # Reference to validate step
                ]
            },
            {
                "id": "approval_group",
                "name": "Approvals",
                "execution_type": "sequential",
                "steps": [
                    {"$ref": "#/steps/1"},  # Manager approval
                    {"$ref": "#/steps/2"}   # Director approval
                ]
            }
        ],
        "metadata": {
            "compliance": ["SOX", "ISO27001"],
            "risk_level": "high"
        }
    }
    
    # 1. Create workflow definition
    definition, warnings = await service.create_workflow(
        account_id=account_id,
        workspace_id=workspace_id,
        name="CapEx Approval Workflow",
        description="Multi-level approval workflow for capital expenditures",
        schema_json=schema_json,
        created_by=user_id,
        category="finance",
        tags=["capex", "approval", "finance"],
        requires_dop="L3",
        sla_days=5,
        tat_hours=24,
        approval_matrix={
            "thresholds": {
                "L1": 10000,
                "L2": 50000,
                "L3": 100000,
                "Board": 1000000
            }
        }
    )
    
    assert definition is not None
    assert definition.status == WorkflowDefinitionStatus.DRAFT.value
    assert definition.slug == "capex-approval-workflow"
    assert len(warnings) == 0
    
    # 2. Update the workflow
    updated_schema = schema_json.copy()
    updated_schema["steps"].append({
        "id": "cfo_approval",
        "name": "CFO Approval",
        "type": "approval",
        "agent_type": "approval",
        "inputs": {
            "level": "L3",
            "required_above": 100000
        }
    })
    
    updated_def, warnings = await service.update_workflow(
        definition_id=definition.id,
        schema_json=updated_schema,
        description="Updated with CFO approval step",
        updated_by=user_id
    )
    
    assert updated_def is not None
    assert len(updated_def.schema_json["steps"]) == 4
    
    # 3. Publish the workflow
    published_def = await service.publish_workflow(
        definition_id=definition.id,
        published_by=user_id,
        publish_message="Initial release for production",
        force=False
    )
    
    assert published_def.status == WorkflowDefinitionStatus.PUBLISHED.value
    assert published_def.published_by == user_id
    assert published_def.published_at is not None
    
    # 4. Verify retrieval
    retrieved = await service.get_workflow(
        account_id=account_id,
        slug="capex-approval-workflow",
        version=None,  # Get latest published
        workspace_id=workspace_id
    )
    
    assert retrieved is not None
    assert retrieved.id == published_def.id
    assert retrieved.status == WorkflowDefinitionStatus.PUBLISHED.value


@pytest.mark.asyncio
async def test_workflow_execution_happy_path(session: AsyncSession):
    """Test starting a workflow run with snapshot and context."""
    
    # Setup - First create and publish a workflow
    authoring_service = WorkflowAuthoringService(session)
    execution_service = WorkflowExecutionService(session, temporal_client=None)
    
    account_id = uuid4()
    workspace_id = uuid4()
    user_id = uuid4()
    proposal_id = uuid4()
    
    # Create and publish workflow
    schema_json = {
        "name": "CapEx Fast Track",
        "version": "1.0.0",
        "steps": [
            {
                "id": "quick_validate",
                "name": "Quick Validation",
                "type": "validation",
                "agent_type": "validation",
                "timeout_seconds": 60
            },
            {
                "id": "auto_approve",
                "name": "Auto Approval",
                "type": "approval",
                "agent_type": "approval",
                "inputs": {
                    "auto_approve_below": 25000
                }
            }
        ],
        "step_groups": [],
        "metadata": {"fast_track": True}
    }
    
    definition, _ = await authoring_service.create_workflow(
        account_id=account_id,
        workspace_id=workspace_id,
        name="CapEx Fast Track",
        description="Fast track approval for small amounts",
        schema_json=schema_json,
        created_by=user_id,
        category="finance",
        tags=["capex", "fast-track"],
        sla_days=1,
        tat_hours=4
    )
    
    published_def = await authoring_service.publish_workflow(
        definition_id=definition.id,
        published_by=user_id,
        publish_message="Fast track workflow ready"
    )
    
    # Test execution context
    context = {
        "proposal_id": str(proposal_id),
        "amount": 15000,
        "currency": "USD",
        "department": "IT",
        "project_name": "Cloud Migration Phase 1",
        "user_id": str(user_id),
        "account_id": str(account_id),
        "workspace_id": str(workspace_id),
        "requester_email": "john.doe@example.com",
        "cost_center": "CC-IT-001",
        "budget_code": "BUD-2024-IT-CLOUD"
    }
    
    # Start workflow run
    workflow_run, temporal_id = await execution_service.start_workflow_run(
        account_id=account_id,
        workspace_id=workspace_id,
        definition_id=published_def.id,
        target_entity_type="CapExProposal",
        target_entity_id=proposal_id,
        context=context
    )
    
    # Assertions
    assert workflow_run is not None
    assert workflow_run.definition_id == published_def.id
    assert workflow_run.definition_version == "1.0.0"
    assert workflow_run.definition_snapshot is not None
    assert workflow_run.context == context
    assert workflow_run.target_entity_id == proposal_id
    assert temporal_id == f"workflow-run-{workflow_run.id}"
    
    # Verify snapshot contains metadata
    snapshot = workflow_run.definition_snapshot
    assert "_metadata" in snapshot
    assert snapshot["_metadata"]["definition_id"] == str(published_def.id)
    assert snapshot["_metadata"]["definition_version"] == "1.0.0"
    
    # Verify SLA info in snapshot
    assert "_sla" in snapshot
    assert snapshot["_sla"]["sla_days"] == 1
    assert snapshot["_sla"]["tat_hours"] == 4


@pytest.mark.asyncio
async def test_workflow_resubmission(session: AsyncSession):
    """Test resubmitting a workflow with updated context."""
    
    # Setup - Create initial run
    execution_service = WorkflowExecutionService(session, temporal_client=None)
    
    # Assume we have an existing run (would be created as above)
    original_run_id = uuid4()
    original_context = {
        "proposal_id": str(uuid4()),
        "amount": 50000,
        "currency": "USD",
        "department": "Marketing"
    }
    
    # Create mock original run for testing
    from core_platform.entities.core.workflow_types import WorkflowRun, WorkflowRunStatus
    
    original_run = WorkflowRun(
        id=original_run_id,
        workflow_id=uuid4(),
        definition_id=uuid4(),
        definition_version="1.0.0",
        definition_snapshot={"name": "Test Workflow", "steps": []},
        target_entity_type="CapExProposal",
        target_entity_id=uuid4(),
        status=WorkflowRunStatus.REJECTED,
        context=original_context,
        created_at=datetime.utcnow()
    )
    session.add(original_run)
    await session.flush()
    
    # Updated context for resubmission
    updated_context = {
        **original_context,
        "amount": 45000,  # Reduced amount
        "justification": "Reduced scope to meet budget constraints",
        "revised_by": str(uuid4())
    }
    
    # Resubmit workflow
    new_run, temporal_id = await execution_service.resubmit_workflow(
        original_run_id=original_run_id,
        revision_comment="Reduced project scope to lower cost",
        updated_context=updated_context
    )
    
    # Assertions
    assert new_run is not None
    assert new_run.resubmitted_from == original_run_id
    assert new_run.revision_comment == "Reduced project scope to lower cost"
    assert new_run.context["amount"] == 45000
    assert new_run.context["justification"] is not None
    assert new_run.status == WorkflowRunStatus.RESUBMITTED
    
    # Verify original run status updated
    assert original_run.status == WorkflowRunStatus.RESUBMITTED


@pytest.mark.asyncio
async def test_workflow_list_and_search(session: AsyncSession):
    """Test listing and searching workflow definitions."""
    
    service = WorkflowAuthoringService(session)
    account_id = uuid4()
    user_id = uuid4()
    
    # Create multiple workflows
    workflows_data = [
        ("CapEx Standard Approval", "capex", ["capex", "standard"]),
        ("CapEx Emergency Approval", "capex", ["capex", "emergency"]),
        ("OpEx Budget Approval", "opex", ["opex", "budget"]),
        ("HR Onboarding Workflow", "hr", ["hr", "onboarding"])
    ]
    
    for name, category, tags in workflows_data:
        definition, _ = await service.create_workflow(
            account_id=account_id,
            workspace_id=None,
            name=name,
            description=f"Workflow for {name}",
            schema_json={"name": name, "steps": [], "version": "1.0.0"},
            created_by=user_id,
            category=category,
            tags=tags
        )
        
        # Publish some workflows
        if "CapEx" in name:
            await service.publish_workflow(
                definition_id=definition.id,
                published_by=user_id
            )
    
    # Test listing with filters
    
    # 1. List all workflows
    all_workflows, total, has_more = await service.list_workflows(
        account_id=account_id,
        page=1,
        page_size=10
    )
    assert total == 4
    assert len(all_workflows) == 4
    
    # 2. Filter by status (published)
    published, total, _ = await service.list_workflows(
        account_id=account_id,
        status=WorkflowDefinitionStatus.PUBLISHED.value,
        page=1,
        page_size=10
    )
    assert total == 2
    assert all(w.status == WorkflowDefinitionStatus.PUBLISHED.value for w in published)
    
    # 3. Filter by category
    capex_workflows, total, _ = await service.list_workflows(
        account_id=account_id,
        category="capex",
        page=1,
        page_size=10
    )
    assert total == 2
    assert all("CapEx" in w.name for w in capex_workflows)
    
    # 4. Filter by tags
    emergency_workflows, total, _ = await service.list_workflows(
        account_id=account_id,
        tags=["emergency"],
        page=1,
        page_size=10
    )
    assert total == 1
    assert emergency_workflows[0].name == "CapEx Emergency Approval"
    
    # 5. Search by name
    search_results, total, _ = await service.list_workflows(
        account_id=account_id,
        search="onboarding",
        page=1,
        page_size=10
    )
    assert total == 1
    assert search_results[0].name == "HR Onboarding Workflow"


# Fixture for async session (would be in conftest.py)
@pytest.fixture
async def session():
    """Create async session for testing."""
    from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
    from sqlalchemy.orm import sessionmaker
    
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    
    async with engine.begin() as conn:
        # Create tables
        from core_platform.entities.base import Base
        await conn.run_sync(Base.metadata.create_all)
    
    AsyncSessionLocal = sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    
    async with AsyncSessionLocal() as session:
        yield session
        await session.rollback()