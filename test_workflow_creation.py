#!/usr/bin/env python3
"""
Direct Workflow Definition Creation Test
Test workflow creation directly without the full server
"""

import asyncio
import os
import sys
from uuid import uuid4, UUID
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

# Add the project root to the path
sys.path.insert(0, os.path.abspath('.'))

from core_platform.entities.workflow import WorkflowDefinition
from core_platform.services.workflow.management.definition_service import WorkflowDefinitionService

async def test_workflow_creation():
    """Test creating a workflow definition directly"""
    print("🧪 Testing Direct Workflow Definition Creation")
    print("=" * 60)
    
    # Create in-memory SQLite database for testing
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=True
    )
    
    # Create session
    async_session = sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    
    async with async_session() as session:
        try:
            # Create workflow definition service
            service = WorkflowDefinitionService(session)
            
            # Test data
            template_id = uuid4()
            account_id = uuid4()
            workspace_id = uuid4()
            name = "Test Workflow"
            description = "Test workflow description"
            workflow_type = "capex_approval"
            definition = {
                "name": "Test Workflow",
                "description": "Test workflow",
                "steps": [
                    {
                        "id": "step1",
                        "name": "First Step",
                        "type": "approval",
                        "required": True
                    }
                ]
            }
            settings = {
                "project_type": "budgeted"
            }
            created_by = uuid4()
            
            print(f"📊 Creating workflow with:")
            print(f"   - template_id: {template_id}")
            print(f"   - account_id: {account_id}")
            print(f"   - workspace_id: {workspace_id}")
            print(f"   - name: {name}")
            print(f"   - workflow_type: {workflow_type}")
            
            # Create workflow
            result = await service.create_workflow(
                template_id=template_id,
                account_id=account_id,
                workspace_id=workspace_id,
                name=name,
                description=description,
                workflow_type=workflow_type,
                definition=definition,
                settings=settings,
                created_by=created_by
            )
            
            print(f"📊 Creation result:")
            print(f"   - success: {result.success}")
            print(f"   - message: {result.message}")
            
            if result.success:
                workflow = result.data
                print(f"   - workflow_id: {workflow.id}")
                print(f"   - workflow.account_id: {workflow.account_id}")
                print(f"   - workflow.workspace_id: {workflow.workspace_id}")
                print("✅ Workflow creation successful!")
                return True
            else:
                print(f"   - errors: {result.errors}")
                print("❌ Workflow creation failed!")
                return False
            
        except Exception as e:
            print(f"❌ Exception during workflow creation: {e}")
            import traceback
            traceback.print_exc()
            return False

if __name__ == "__main__":
    try:
        result = asyncio.run(test_workflow_creation())
        if result:
            print("\n✅ Test passed!")
        else:
            print("\n❌ Test failed!")
    except Exception as e:
        print(f"❌ Test failed with error: {e}")
        import traceback
        traceback.print_exc()