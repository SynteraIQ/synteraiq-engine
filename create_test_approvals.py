#!/usr/bin/env python3
"""
Script to create test approval requests for testing the approval functionality
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from apps.api.db.database import get_db
from apps.api.models.approval_workflow import ApprovalRequest, ApprovalWorkflow, ApprovalWorkflowStep
from apps.api.models.user_group import UserGroup, UserGroupMember, ApprovalLevel
from apps.api.models.user import User
from apps.api.models.account import Account
from datetime import datetime, timedelta
import uuid

def create_test_approvals():
    """Create test approval requests"""
    
    # Get database session
    db = next(get_db())
    
    try:
        # Get test account
        test_account = db.query(Account).filter(Account.slug == "test-account").first()
        if not test_account:
            print("❌ Test account not found. Please run create_test_user.py first.")
            return
        
        # Get test user
        test_user = db.query(User).filter(User.email == "test@example.com").first()
        if not test_user:
            print("❌ Test user not found. Please run create_test_user.py first.")
            return
        
        # Create test user group
        test_group = db.query(UserGroup).filter(
            UserGroup.name == "Test Approvers",
            UserGroup.account_id == test_account.id
        ).first()
        
        if not test_group:
            test_group = UserGroup(
                id=str(uuid.uuid4()),
                name="Test Approvers",
                slug="test-approvers",
                description="Test approval group",
                account_id=test_account.id,
                is_active=True
            )
            db.add(test_group)
            db.flush()
            print(f"✅ Created test user group: {test_group.name}")
        
        # Add test user to group with approval permissions
        group_member = db.query(UserGroupMember).filter(
            UserGroupMember.user_id == test_user.id,
            UserGroupMember.group_id == test_group.id
        ).first()
        
        if not group_member:
            group_member = UserGroupMember(
                id=str(uuid.uuid4()),
                user_id=test_user.id,
                group_id=test_group.id,
                account_id=test_account.id,
                can_approve=True,
                is_active=True
            )
            db.add(group_member)
            db.flush()
            print(f"✅ Added test user to approval group")
        
        # Create test approval workflow
        test_workflow = db.query(ApprovalWorkflow).filter(
            ApprovalWorkflow.name == "Test CapEx Workflow",
            ApprovalWorkflow.account_id == test_account.id
        ).first()
        
        if not test_workflow:
            test_workflow = ApprovalWorkflow(
                id=str(uuid.uuid4()),
                name="Test CapEx Workflow",
                description="Test workflow for CapEx approvals",
                account_id=test_account.id,
                is_active=True
            )
            db.add(test_workflow)
            db.flush()
            print(f"✅ Created test workflow: {test_workflow.name}")
        
        # Create workflow steps
        step1 = db.query(ApprovalWorkflowStep).filter(
            ApprovalWorkflowStep.workflow_id == test_workflow.id,
            ApprovalWorkflowStep.step_number == 1
        ).first()
        
        if not step1:
            step1 = ApprovalWorkflowStep(
                id=str(uuid.uuid4()),
                workflow_id=test_workflow.id,
                step_number=1,
                name="Manager Approval",
                approval_level=ApprovalLevel.LEVEL_1,
                approver_group_id=test_group.id
            )
            db.add(step1)
            db.flush()
            print(f"✅ Created workflow step 1")
        
        # Create test approval requests
        test_requests = [
            {
                "title": "New Office Building Project",
                "description": "Construction of a new 5-story office building in downtown",
                "status": "pending",
                "amount": 2500000
            },
            {
                "title": "IT Infrastructure Upgrade",
                "description": "Upgrade of network infrastructure and server equipment",
                "status": "pending", 
                "amount": 500000
            },
            {
                "title": "Manufacturing Equipment Purchase",
                "description": "Purchase of new CNC machines for production line",
                "status": "pending",
                "amount": 1200000
            },
            {
                "title": "Software License Renewal",
                "description": "Annual renewal of enterprise software licenses",
                "status": "pending",
                "amount": 75000
            }
        ]
        
        created_count = 0
        for i, request_data in enumerate(test_requests):
            # Check if request already exists
            existing_request = db.query(ApprovalRequest).filter(
                ApprovalRequest.title == request_data["title"],
                ApprovalRequest.account_id == test_account.id
            ).first()
            
            if not existing_request:
                approval_request = ApprovalRequest(
                    id=str(uuid.uuid4()),
                    workflow_id=test_workflow.id,
                    title=request_data["title"],
                    description=request_data["description"],
                    status=request_data["status"],
                    requester_id=test_user.id,
                    account_id=test_account.id,
                    current_step=1,
                    requested_at=datetime.utcnow() - timedelta(days=i),
                    expires_at=datetime.utcnow() + timedelta(days=30),
                    is_active=True
                )
                db.add(approval_request)
                created_count += 1
                print(f"✅ Created approval request: {request_data['title']}")
        
        # Commit all changes
        db.commit()
        print(f"\n🎉 Successfully created {created_count} test approval requests!")
        print(f"📊 Total approval requests in database: {db.query(ApprovalRequest).filter(ApprovalRequest.account_id == test_account.id).count()}")
        
    except Exception as e:
        db.rollback()
        print(f"❌ Error creating test approvals: {e}")
        raise
    finally:
        db.close()

if __name__ == "__main__":
    print("🚀 Creating test approval requests...")
    create_test_approvals()
    print("✅ Done!") 