<!-- 669a2a0e-6d3d-4cbf-a765-3dcfcf112e5b 3b13ed7c-fead-4a3d-a11a-684bb688aa1c -->
# Workflow Event Tracking Implementation

## Overview
Add event tracking throughout UniversalWorkflow lifecycle, using generic activities to persist events and update status.

## 1. Create Generic Tracking Activities

**File:** `flow/temporal/activities/workflow_tracking.py` (new)

Create two generic activities:
- `track_workflow_event_activity` - creates WorkflowTrackingEvent records
- `update_step_status_activity` - updates StepRun.status

```python
from temporalio import activity
from typing import Dict, Any
from datetime import datetime
from uuid import UUID
import logging

logger = logging.getLogger(__name__)

@activity.defn
async def track_workflow_event_activity(data: Dict[str, Any]) -> None:
    """
    Generic activity to track any workflow event.
    
    Args:
        data: {
            "workflow_run_id": UUID,
            "event_type": str,  # e.g., "workflow_started", "step_completed"
            "step_id": str (optional),
            "step_name": str (optional),
            "actor_id": UUID (optional),
            "actor_type": str (optional),
            "previous_state": dict (optional),
            "new_state": dict (optional),
            "metadata": dict (optional)
        }
    """
    from core_platform.db.session import get_async_session_context
    from core_platform.entities.workflow.workflow_tracking_event import WorkflowTrackingEvent
    
    async with get_async_session_context() as session:
        event = WorkflowTrackingEvent(
            workflow_run_id=UUID(data["workflow_run_id"]),
            event_type=data["event_type"],
            timestamp=datetime.utcnow(),
            step_id=data.get("step_id"),
            step_name=data.get("step_name"),
            actor_id=UUID(data["actor_id"]) if data.get("actor_id") else None,
            actor_type=data.get("actor_type", "system"),
            previous_state=data.get("previous_state"),
            new_state=data.get("new_state"),
            event_metadata=data.get("metadata", {})
        )
        session.add(event)
        await session.commit()
        
        logger.info(f"Tracked event: {data['event_type']} for workflow {data['workflow_run_id']}")

@activity.defn
async def update_step_status_activity(data: Dict[str, Any]) -> None:
    """
    Update StepRun status and timestamps.
    
    Args:
        data: {
            "workflow_run_id": UUID,
            "step_id": str,
            "status": str,  # e.g., "running", "completed", "failed", "waiting"
            "started_at": datetime (optional),
            "completed_at": datetime (optional),
            "result": dict (optional),
            "error_message": str (optional)
        }
    """
    from core_platform.db.session import get_async_session_context
    from core_platform.entities.workflow.step_run import StepRun
    from sqlalchemy import select
    
    async with get_async_session_context() as session:
        # Find the step run
        stmt = select(StepRun).where(
            StepRun.workflow_run_id == UUID(data["workflow_run_id"]),
            StepRun.step_id == data["step_id"]
        )
        result = await session.execute(stmt)
        step_run = result.scalar_one_or_none()
        
        if not step_run:
            logger.warning(f"StepRun not found for step {data['step_id']}")
            return
        
        # Update status
        step_run.status = data["status"]
        
        # Update timestamps
        if data.get("started_at"):
            step_run.started_at = data["started_at"]
        if data.get("completed_at"):
            step_run.completed_at = data["completed_at"]
        
        # Update result/error
        if data.get("result"):
            step_run.result = data["result"]
        if data.get("error_message"):
            step_run.error_message = data["error_message"]
        
        await session.commit()
        
        logger.info(f"Updated step {data['step_id']} to status {data['status']}")
```

## 2. Update UniversalWorkflow to Emit Events

**File:** `flow/temporal/workflows/universal_workflow.py`

### 2a. Add tracking helper method

Add to UniversalWorkflow class:

```python
async def _track_event(
    self,
    event_type: str,
    step_id: Optional[str] = None,
    step_name: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None
) -> None:
    """Helper to track workflow events"""
    
    await workflow.execute_activity(
        "track_workflow_event_activity",
        args=[{
            "workflow_run_id": str(self.workflow_run_id),
            "event_type": event_type,
            "step_id": step_id,
            "step_name": step_name,
            "actor_type": "system",
            "metadata": metadata or {}
        }],
        task_queue=ACTIVITY_TASK_QUEUE,
        start_to_close_timeout=timedelta(seconds=30)
    )

async def _update_step_status(
    self,
    step_id: str,
    status: str,
    started_at: Optional[datetime] = None,
    completed_at: Optional[datetime] = None,
    result: Optional[Dict[str, Any]] = None,
    error_message: Optional[str] = None
) -> None:
    """Helper to update step status"""
    
    data = {
        "workflow_run_id": str(self.workflow_run_id),
        "step_id": step_id,
        "status": status
    }
    
    if started_at:
        data["started_at"] = started_at.isoformat()
    if completed_at:
        data["completed_at"] = completed_at.isoformat()
    if result:
        data["result"] = result
    if error_message:
        data["error_message"] = error_message
    
    await workflow.execute_activity(
        "update_step_status_activity",
        args=[data],
        task_queue=ACTIVITY_TASK_QUEUE,
        start_to_close_timeout=timedelta(seconds=30)
    )
```

### 2b. Track workflow_started

In `run()` method, after workflow starts:

```python
@workflow.run
async def run(self, workflow_input: WorkflowExecutionInput) -> Dict[str, Any]:
    """Execute workflow with event tracking"""
    
    workflow.logger.info(f"Starting workflow execution")
    
    # Track workflow started
    await self._track_event(
        event_type="workflow_started",
        metadata={
            "entity_type": workflow_input.entity_type,
            "entity_id": workflow_input.entity_id,
            "definition_id": workflow_input.definition_id
        }
    )
    
    # ... rest of execution
```

### 2c. Track step events in _execute_step

Update `_execute_step()` method:

```python
async def _execute_step(self, step: Step, workflow_input: WorkflowExecutionInput) -> Any:
    """Execute a step with full event tracking"""
    
    workflow.logger.info(f"Executing step: {step.id}")
    
    step_start_time = datetime.utcnow()
    
    try:
        # 1. Track step started + update status
        await self._track_event(
            event_type="step_started",
            step_id=step.id,
            step_name=step.name,
            metadata={"agent_type": step.agent_type}
        )
        
        await self._update_step_status(
            step_id=step.id,
            status="running",
            started_at=step_start_time
        )
        
        # 2. Execute step via activity (agent handles logic)
        result = await self._execute_regular_step(step, workflow_input)
        
        # 3. Check if agent requires waiting for event
        from flow.agents.registry import agent_registry
        try:
            agent = agent_registry.get_agent(step.agent_type)
            execution_mode = getattr(agent, "execution_mode", "immediate")
            
            if execution_mode == "wait_for_event":
                # Track that step is waiting
                await self._track_event(
                    event_type="step_waiting_for_event",
                    step_id=step.id,
                    step_name=step.name,
                    metadata={"wait_event": getattr(agent, "wait_event_name", "unknown")}
                )
                
                await self._update_step_status(
                    step_id=step.id,
                    status="waiting"
                )
                
                # Wait for event
                await self._wait_for_approval(step, agent)
        
        except Exception as e:
            workflow.logger.warning(f"Could not check agent execution mode: {e}")
        
        # 4. Track step completed
        step_end_time = datetime.utcnow()
        duration_ms = int((step_end_time - step_start_time).total_seconds() * 1000)
        
        await self._track_event(
            event_type="step_completed",
            step_id=step.id,
            step_name=step.name,
            metadata={
                "duration_ms": duration_ms,
                "agent_type": step.agent_type
            }
        )
        
        await self._update_step_status(
            step_id=step.id,
            status="completed",
            completed_at=step_end_time,
            result=result
        )
        
        return result
        
    except Exception as e:
        # Track step failed
        step_end_time = datetime.utcnow()
        
        await self._track_event(
            event_type="step_failed",
            step_id=step.id,
            step_name=step.name,
            metadata={
                "error": str(e),
                "error_type": type(e).__name__
            }
        )
        
        await self._update_step_status(
            step_id=step.id,
            status="failed",
            completed_at=step_end_time,
            error_message=str(e)
        )
        
        raise
```

### 2d. Track workflow completion

At end of `run()` method:

```python
# Success
await self._track_event(
    event_type="workflow_completed",
    metadata={"duration_ms": duration_ms}
)

# Or on failure (in except block):
await self._track_event(
    event_type="workflow_failed",
    metadata={"error": str(e)}
)
```

## 3. Register Activities in Worker

**File:** `flow/temporal/worker.py`

Add new activities to worker registration:

```python
from flow.temporal.activities.workflow_tracking import (
    track_workflow_event_activity,
    update_step_status_activity
)

# In Worker creation:
activities=[
    # ... existing activities
    track_workflow_event_activity,
    update_step_status_activity,
]
```

## 4. Create StepRun Records on Workflow Start

**File:** `flow/temporal/activities/workflow_tracking.py`

Add activity to initialize step runs:

```python
@activity.defn
async def initialize_step_runs_activity(data: Dict[str, Any]) -> None:
    """
    Create StepRun records for all steps in workflow.
    
    Args:
        data: {
            "workflow_run_id": UUID,
            "definition": WorkflowDefinition dict with steps
        }
    """
    from core_platform.db.session import get_async_session_context
    from core_platform.entities.workflow.step_run import StepRun
    
    async with get_async_session_context() as session:
        definition = data["definition"]
        
        # Create step runs for all steps
        for step_group in definition.get("step_groups", []):
            for step in step_group.get("steps", []):
                step_run = StepRun(
                    workflow_run_id=UUID(data["workflow_run_id"]),
                    step_id=step["id"],
                    step_name=step["name"],
                    step_type=step.get("type", "action"),
                    status="pending",
                    sequence=step.get("sequence", 0),
                    context=step.get("inputs", {})
                )
                session.add(step_run)
        
        await session.commit()
        logger.info(f"Initialized step runs for workflow {data['workflow_run_id']}")
```

Call this at start of workflow:

```python
# In run() method, after tracking workflow_started
await workflow.execute_activity(
    "initialize_step_runs_activity",
    args=[{
        "workflow_run_id": str(self.workflow_run_id),
        "definition": self.definition.model_dump()
    }],
    task_queue=ACTIVITY_TASK_QUEUE,
    start_to_close_timeout=timedelta(seconds=30)
)
```

## Summary

This implementation:
- Tracks all major events: workflow_started/completed/failed, step_started/completed/failed/waiting_for_event
- Updates StepRun.status in real-time for UI queries
- Creates WorkflowTrackingEvent records for complete audit trail
- Uses generic activities (not one per event type)
- All events emitted from UniversalWorkflow
- Clean separation: workflow emits, activities persist

### To-dos

- [ ] Create workflow_tracking.py with generic track_workflow_event_activity and update_step_status_activity
- [ ] Add _track_event and _update_step_status helper methods to UniversalWorkflow
- [ ] Emit workflow_started, workflow_completed, workflow_failed events in run() method
- [ ] Emit step_started, step_completed, step_failed, step_waiting_for_event in _execute_step()
- [ ] Call _update_step_status to update StepRun records at each step transition
- [ ] Create initialize_step_runs_activity and call it at workflow start
- [ ] Register tracking activities in worker.py
- [ ] Test end-to-end workflow with event emission and status updates