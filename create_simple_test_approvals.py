#!/usr/bin/env python3
"""
Simple script to create test approval requests for testing the approval functionality
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from apps.api.db.database import get_db
from apps.api.models.approval_workflow import ApprovalRequest, ApprovalWorkflow
from apps.api.models.user import User
from apps.api.models.account import Account
from datetime import datetime, timedelta
import uuid

def create_simple_test_approvals():
    """Create simple test approval requests"""
    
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
        
        # Create a simple test workflow
        test_workflow = db.query(ApprovalWorkflow).filter(
            ApprovalWorkflow.name == "Simple Test Workflow",
            ApprovalWorkflow.account_id == test_account.id
        ).first()
        
        if not test_workflow:
            test_workflow = ApprovalWorkflow(
                id=str(uuid.uuid4()),
                name="Simple Test Workflow",
                description="Simple test workflow for approvals",
                account_id=test_account.id,
                is_active=True
            )
            db.add(test_workflow)
            db.flush()
            print(f"✅ Created simple test workflow: {test_workflow.name}")
        
        # Create test approval requests
        test_requests = [
            {
                "title": "New Office Building Project",
                "description": "Construction of a new 5-story office building in downtown",
                "status": "pending",
                "request_type": "capex"
            },
            {
                "title": "IT Infrastructure Upgrade",
                "description": "Upgrade of network infrastructure and server equipment",
                "status": "pending", 
                "request_type": "capex"
            },
            {
                "title": "Manufacturing Equipment Purchase",
                "description": "Purchase of new CNC machines for production line",
                "status": "pending",
                "request_type": "capex"
            },
            {
                "title": "Software License Renewal",
                "description": "Annual renewal of enterprise software licenses",
                "status": "pending",
                "request_type": "capex"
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
                    request_type=request_data["request_type"],
                    status=request_data["status"],
                    requester_id=test_user.id,
                    account_id=test_account.id,
                    current_step=1,
                    requested_at=datetime.utcnow() - timedelta(days=i),
                    expires_at=datetime.utcnow() + timedelta(days=30)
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
    print("🚀 Creating simple test approval requests...")
    create_simple_test_approvals()
    print("✅ Done!") 