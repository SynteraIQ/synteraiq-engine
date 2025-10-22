"""
Update the existing workflow definition with correct step structure
"""
import asyncio
from uuid import UUID
from core_platform.db.async_session import get_async_session
from core_platform.entities.workflow.workflow_definition import WorkflowDefinition
from sqlalchemy import select


async def update_workflow_definition():
    """Update workflow definition with correct steps structure"""
    
    definition_id = UUID("eeebf49f-e15d-45df-98c9-d30bbd86da76")
    
    # Correct workflow definition structure
    workflow_definition = {
        "steps": [
            {
                "id": "start_step",
                "name": "Start Workflow",
                "type": "notification",
                "agent_type": "start",
                "sequence": 0,
                "inputs": {
                    "message": "Workflow initiated"
                }
            },
            {
                "id": "approval_step_1",
                "name": "Manager Approval",
                "type": "approval",
                "agent_type": "approval",
                "sequence": 1,
                "inputs": {
                    "user_ids": ["5db1f1ca-7ac0-4379-8232-a836ef5a9072"],
                    "approval_message": "Please review and approve this request",
                    "notification_type": "email",
                    "timeout_hours": 24,
                    "require_all": True
                }
            },
            {
                "id": "approval_step_2",
                "name": "Director Approval",
                "type": "approval",
                "agent_type": "approval",
                "sequence": 2,
                "inputs": {
                    "user_ids": ["5db1f1ca-7ac0-4379-8232-a836ef5a9072"],
                    "approval_message": "Director review required",
                    "notification_type": "email",
                    "timeout_hours": 48,
                    "require_all": True
                }
            },
            {
                "id": "approval_step_3",
                "name": "Executive Approval",
                "type": "approval",
                "agent_type": "approval",
                "sequence": 3,
                "inputs": {
                    "user_ids": ["5db1f1ca-7ac0-4379-8232-a836ef5a9072"],
                    "approval_message": "Final executive approval needed",
                    "notification_type": "both",
                    "timeout_hours": 72,
                    "require_all": False
                }
            },
            {
                "id": "end_step",
                "name": "Complete Workflow",
                "type": "notification",
                "agent_type": "end",
                "sequence": 4,
                "inputs": {
                    "message": "Workflow completed successfully"
                }
            }
        ]
    }
    
    async for session in get_async_session():
        # Get existing workflow definition
        stmt = select(WorkflowDefinition).where(WorkflowDefinition.id == definition_id)
        result = await session.execute(stmt)
        workflow_def = result.scalar_one()
        
        print(f"Found workflow: {workflow_def.name}")
        print(f"Current steps: {len(workflow_def.steps)}")
        
        # Update definition
        workflow_def.definition = workflow_definition
        
        await session.commit()
        await session.refresh(workflow_def)
        
        print(f"\n✅ Workflow definition updated successfully!")
        print(f"   Updated steps: {len(workflow_def.steps)}")
        print(f"   Steps:")
        for step in workflow_def.steps:
            print(f"     - {step.get('name')} ({step.get('type')})")
        
        return workflow_def


if __name__ == "__main__":
    asyncio.run(update_workflow_definition())

