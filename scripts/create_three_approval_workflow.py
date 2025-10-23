"""
Create a workflow definition with Start, 3 Approvals, and End nodes
"""
import asyncio
from uuid import UUID
from core_platform.db.async_session import get_async_session
from core_platform.entities.workflow.workflow_definition import WorkflowDefinition


async def create_three_approval_workflow():
    """Create workflow definition with 3 sequential approvals"""
    
    # IDs provided by user
    account_id = UUID("1fe069cd-81f5-4547-9551-1be23edf8ade")
    workspace_id = UUID("4a02f2fa-da4d-468e-a518-7b3c1d93eab1")
    
    # Workflow definition with Start -> 3 Approvals -> End
    workflow_definition = {
        "steps": [
            {
                "id": "start_step",
                "name": "Start Workflow",
                "type": "action",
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
                "type": "action",
                "agent_type": "end",
                "sequence": 4,
                "inputs": {
                    "message": "Workflow completed successfully"
                }
            }
        ]
    }
    
    async for session in get_async_session():
        # Create the WorkflowDefinition entity
        workflow_def = WorkflowDefinition(
            name="Three-Level Approval Workflow",
            description="Sequential approval workflow: Manager → Director → Executive",
            workflow_type="approval",
            entity_type="purchase_request",
            domain="finance",
            version=1,
            is_active=True,
            account_id=account_id,
            workspace_id=workspace_id,
            definition=workflow_definition,
            settings={
                "allow_parallel": False,
                "require_sequential": True,
                "auto_advance": True
            }
        )
        
        session.add(workflow_def)
        await session.commit()
        await session.refresh(workflow_def)
        
        print(f"✅ Workflow definition created successfully!")
        print(f"   ID: {workflow_def.id}")
        print(f"   Name: {workflow_def.name}")
        print(f"   Type: {workflow_def.workflow_type}")
        print(f"   Version: {workflow_def.version}")
        print(f"   Account ID: {workflow_def.account_id}")
        print(f"   Workspace ID: {workflow_def.workspace_id}")
        print(f"   Steps: Start → Manager Approval → Director Approval → Executive Approval → End")
        print(f"\n   Total steps: 5 (1 Start, 3 Approvals, 1 End)")
        
        return workflow_def


if __name__ == "__main__":
    asyncio.run(create_three_approval_workflow())

