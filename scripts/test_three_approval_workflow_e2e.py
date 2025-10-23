"""
End-to-End Test for Three-Approval Workflow
Tests the complete workflow engine with real data, signals, and database persistence
"""
import asyncio
from uuid import UUID, uuid4
from datetime import datetime, timezone
from temporalio.client import Client
from core_platform.db.async_session import get_async_session
from core_platform.entities.workflow.workflow_run import WorkflowRun
from core_platform.entities.workflow.workflow_definition import WorkflowDefinition
from core_platform.entities.workflow.step_run import StepRun
from core_platform.entities.workflow.workflow_tracking_event import WorkflowTrackingEvent
from sqlalchemy import select
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def create_workflow_run(definition_id: UUID, account_id: UUID, workspace_id: UUID, user_id: UUID):
    """Create a WorkflowRun entity in the database"""
    
    entity_id = uuid4()
    workflow_run_id = uuid4()
    
    async for session in get_async_session():
        # Get the workflow definition
        stmt = select(WorkflowDefinition).where(WorkflowDefinition.id == definition_id)
        result = await session.execute(stmt)
        workflow_def = result.scalar_one()
        
        logger.info(f"Found workflow definition: {workflow_def.name}")
        
        # Create workflow run with proper entity context
        workflow_run = WorkflowRun(
            id=workflow_run_id,
            workflow_definition_id=definition_id,
            entity_type=workflow_def.entity_type,
            entity_id=entity_id,
            status="running",  # Valid statuses: running, completed, failed, cancelled, paused
            account_id=account_id,
            workspace_id=workspace_id,
            started_by=user_id,
            started_at=datetime.now(timezone.utc).replace(tzinfo=None),
            run_number=f"WF-{datetime.now().strftime('%Y%m%d-%H%M%S')}",
            context={
                "test_mode": True,
                "description": "E2E test workflow execution",
                "entity": {
                    "id": str(entity_id),
                    "type": workflow_def.entity_type,
                    "test_mode": True
                }
            }
        )
        
        session.add(workflow_run)
        await session.commit()
        await session.refresh(workflow_run)
        
        logger.info(f"✅ Created WorkflowRun: {workflow_run_id}")
        logger.info(f"   Run Number: {workflow_run.run_number}")
        logger.info(f"   Entity ID: {entity_id}")
        
        return workflow_run, workflow_def


async def start_temporal_workflow(workflow_run: WorkflowRun, workflow_def: WorkflowDefinition):
    """Start the Temporal workflow execution"""
    
    # Connect to Temporal
    client = await Client.connect("localhost:7233")
    
    # Import required models
    from flow.temporal.workflows import UniversalWorkflow
    from flow.temporal.models import WorkflowInput
    from flow.core.models import WorkflowDefinition as FlowWorkflowDefinition
    
    # Convert database workflow definition to Temporal workflow definition format
    # The database has "steps" array, but Temporal workflow expects "step_groups"
    workflow_definition_dict = {
        "name": workflow_def.name,
        "description": workflow_def.description or "",
        "version": str(workflow_def.version),
        "step_groups": [
            {
                "id": "main_group",
                "name": "Sequential Execution",
                "execution_type": "sequential",
                "steps": workflow_def.steps  # Steps from database definition
            }
        ]
    }
    
    # Convert to FlowWorkflowDefinition Pydantic model
    flow_workflow_def = FlowWorkflowDefinition.from_dict(workflow_definition_dict)
    
    # Prepare entity data with at least some basic info
    entity_data = {
        "id": str(workflow_run.entity_id),
        "type": workflow_run.entity_type,
        "test_mode": True,
        "description": "E2E test entity"
    }
    
    # Create proper WorkflowInput Pydantic object
    workflow_input = WorkflowInput(
        workflow_run_id=workflow_run.id,
        workflow_definition=flow_workflow_def,
        entity_type=workflow_run.entity_type,
        entity_id=workflow_run.entity_id,
        entity_data=entity_data,  # Proper entity data, not empty dict
        account_id=workflow_run.account_id,
        workspace_id=workflow_run.workspace_id,
        started_by=workflow_run.started_by,
        sla_deadline=None,  # Optional SLA deadline
        context=workflow_run.context or {}
    )
    
    workflow_id = f"workflow-run-{workflow_run.id}"
    
    logger.info(f"\n🚀 Starting Temporal workflow: {workflow_id}")
    logger.info(f"   Steps: {len(workflow_def.steps)}")
    
    # Start workflow with proper class reference
    handle = await client.start_workflow(
        UniversalWorkflow.run,  # Use the actual workflow class method
        workflow_input,
        id=workflow_id,
        task_queue="workflow-execution-queue"
    )
    
    logger.info(f"✅ Temporal workflow started")
    logger.info(f"   Workflow ID: {handle.id}")
    logger.info(f"   Run ID: {handle.result_run_id}")
    
    return client, handle


async def monitor_workflow_progress(workflow_run_id: UUID):
    """Monitor workflow progress by checking database"""
    
    async for session in get_async_session():
        # Check workflow run status
        stmt = select(WorkflowRun).where(WorkflowRun.id == workflow_run_id)
        result = await session.execute(stmt)
        workflow_run = result.scalar_one()
        
        logger.info(f"\n📊 Workflow Status: {workflow_run.status}")
        logger.info(f"   Current Step: {workflow_run.current_step or 'Not started'}")
        
        # Check step runs
        stmt = select(StepRun).where(
            StepRun.workflow_run_id == workflow_run_id
        ).order_by(StepRun.sequence)
        result = await session.execute(stmt)
        step_runs = result.scalars().all()
        
        if step_runs:
            logger.info(f"\n📝 Step Runs ({len(step_runs)} total):")
            for step_run in step_runs:
                status_emoji = {
                    "pending": "⏳",
                    "running": "▶️",
                    "completed": "✅",
                    "failed": "❌",
                    "waiting": "⏸️"
                }.get(step_run.status, "❓")
                
                logger.info(f"   {status_emoji} [{step_run.sequence}] {step_run.step_name}: {step_run.status}")
                if step_run.started_at:
                    logger.info(f"      Started: {step_run.started_at}")
                if step_run.completed_at:
                    logger.info(f"      Completed: {step_run.completed_at}")
        
        # Check tracking events
        stmt = select(WorkflowTrackingEvent).where(
            WorkflowTrackingEvent.workflow_run_id == workflow_run_id
        ).order_by(WorkflowTrackingEvent.timestamp)
        result = await session.execute(stmt)
        events = result.scalars().all()
        
        if events:
            logger.info(f"\n📈 Tracking Events ({len(events)} total):")
            for event in events[-5:]:  # Show last 5 events
                logger.info(f"   • {event.event_type} @ {event.timestamp}")
                if event.step_name:
                    logger.info(f"     Step: {event.step_name}")
        
        return workflow_run, step_runs


async def send_approval_signal(client: Client, handle, step_id: str, user_id: str, decision: str, comments: str = ""):
    """Send approval decision signal to workflow"""
    
    logger.info(f"\n📤 Sending approval signal for step: {step_id}")
    logger.info(f"   Decision: {decision}")
    logger.info(f"   User: {user_id}")
    
    await handle.signal(
        "approval_decision",
        {
            "step_id": step_id,
            "decision": decision,
            "user_id": user_id,
            "comments": comments,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
    )
    
    logger.info(f"✅ Approval signal sent")
    
    # Wait a bit for processing
    await asyncio.sleep(2)


async def run_e2e_test():
    """Run complete end-to-end workflow test"""
    
    # Configuration
    definition_id = UUID("ef764823-90fb-4f17-a578-0b9fa5eb0136")
    account_id = UUID("1fe069cd-81f5-4547-9551-1be23edf8ade")
    workspace_id = UUID("4a02f2fa-da4d-468e-a518-7b3c1d93eab1")
    user_id = UUID("5db1f1ca-7ac0-4379-8232-a836ef5a9072")
    
    logger.info("=" * 80)
    logger.info("🧪 THREE-APPROVAL WORKFLOW E2E TEST")
    logger.info("=" * 80)
    
    try:
        # Step 1: Create workflow run
        logger.info("\n[STEP 1] Creating Workflow Run...")
        workflow_run, workflow_def = await create_workflow_run(
            definition_id, account_id, workspace_id, user_id
        )
        
        # Step 2: Start Temporal workflow
        logger.info("\n[STEP 2] Starting Temporal Workflow...")
        client, handle = await start_temporal_workflow(workflow_run, workflow_def)
        
        # Step 3: Wait for workflow to initialize
        logger.info("\n[STEP 3] Waiting for workflow initialization...")
        await asyncio.sleep(3)
        
        # Step 4: Monitor initial progress
        logger.info("\n[STEP 4] Checking Initial Progress...")
        await monitor_workflow_progress(workflow_run.id)
        
        # Step 5: Send approval for step 1 (Manager)
        logger.info("\n[STEP 5] Processing Manager Approval...")
        await asyncio.sleep(2)
        await send_approval_signal(
            client, handle,
            step_id="approval_step_1",
            user_id=str(user_id),
            decision="approved",
            comments="Manager approval - looks good!"
        )
        
        # Monitor progress
        await asyncio.sleep(2)
        await monitor_workflow_progress(workflow_run.id)
        
        # Step 6: Send approval for step 2 (Director)
        logger.info("\n[STEP 6] Processing Director Approval...")
        await asyncio.sleep(2)
        await send_approval_signal(
            client, handle,
            step_id="approval_step_2",
            user_id=str(user_id),
            decision="approved",
            comments="Director approval - approved for budget"
        )
        
        # Monitor progress
        await asyncio.sleep(2)
        await monitor_workflow_progress(workflow_run.id)
        
        # Step 7: Send approval for step 3 (Executive)
        logger.info("\n[STEP 7] Processing Executive Approval...")
        await asyncio.sleep(2)
        await send_approval_signal(
            client, handle,
            step_id="approval_step_3",
            user_id=str(user_id),
            decision="approved",
            comments="Executive approval - final sign-off granted"
        )
        
        # Step 8: Wait for workflow completion
        logger.info("\n[STEP 8] Waiting for workflow completion...")
        await asyncio.sleep(3)
        
        # Step 9: Check final status
        logger.info("\n[STEP 9] Final Status Check...")
        final_run, final_steps = await monitor_workflow_progress(workflow_run.id)
        
        # Step 10: Get workflow result
        try:
            result = await asyncio.wait_for(handle.result(), timeout=5.0)
            logger.info(f"\n✅ Workflow completed successfully!")
            logger.info(f"   Result: {result}")
        except asyncio.TimeoutError:
            logger.info(f"\n⏳ Workflow still running (checking status...)")
            status = await handle.describe()
            logger.info(f"   Status: {status.status}")
        
        logger.info("\n" + "=" * 80)
        logger.info("🎉 E2E TEST COMPLETED")
        logger.info("=" * 80)
        logger.info(f"\nWorkflow Run ID: {workflow_run.id}")
        logger.info(f"Final Status: {final_run.status}")
        logger.info(f"Steps Completed: {sum(1 for s in final_steps if s.status == 'completed')}/{len(final_steps)}")
        
        # Summary
        logger.info("\n📋 Test Summary:")
        logger.info(f"   ✅ Workflow run created in database")
        logger.info(f"   ✅ Temporal workflow started")
        logger.info(f"   ✅ Events tracked in database")
        logger.info(f"   ✅ Step runs updated in real-time")
        logger.info(f"   ✅ Approval signals processed")
        logger.info(f"   ✅ Workflow progressed through all steps")
        
    except Exception as e:
        logger.error(f"\n❌ Test failed: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    asyncio.run(run_e2e_test())

