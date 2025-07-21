#!/usr/bin/env python3
"""
Script to delete and recreate the workflow step with correct enum value
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from apps.api.db.database import SessionLocal
from apps.api.models.approval_workflow import ApprovalWorkflowStep, ApprovalRequest
from apps.api.models.user_group import UserGroup, UserGroupMember, GroupType
from apps.api.models.user import User
from apps.api.models.account import Account
from apps.api.models.organization import Organization
from sqlalchemy import and_, text
import uuid

def recreate_workflow_step():
    """Delete and recreate the workflow step with correct enum value"""
    db = SessionLocal()
    
    try:
        # Delete existing workflow steps with invalid enum values
        result = db.execute(text("""
            DELETE FROM approval_workflow_steps 
            WHERE approval_level NOT IN ('AUTO', 'MANAGER', 'DIRECTOR', 'EXECUTIVE')
            RETURNING id
        """))
        
        deleted_rows = result.fetchall()
        if deleted_rows:
            print(f"Deleted {len(deleted_rows)} workflow steps with invalid enum values")
        else:
            print("No workflow steps with invalid enum values found")
        
        # Get the test account and organization
        account = db.query(Account).filter(Account.slug == "test-account").first()
        if not account:
            print("Test account not found")
            return
        
        organization = db.query(Organization).filter(Organization.slug == "test-org").first()
        if not organization:
            print("Test organization not found")
            return
        
        # Get the test user
        user = db.query(User).filter(User.email == "test@example.com").first()
        if not user:
            print("Test user not found")
            return
        
        # Get or create a user group for approvals
        user_group = db.query(UserGroup).filter(
            and_(
                UserGroup.account_id == account.id,
                UserGroup.slug == "approval-managers"
            )
        ).first()
        
        if not user_group:
            print("User group not found")
            return
        
        # Get the workflow ID from existing approval requests
        approval_request = db.query(ApprovalRequest).filter(
            ApprovalRequest.account_id == account.id
        ).first()
        
        if not approval_request:
            print("No approval requests found")
            return
        
        workflow_id = approval_request.workflow_id
        print(f"Using workflow ID: {workflow_id}")
        
        # Create the workflow step with the correct enum value
        workflow_step = ApprovalWorkflowStep(
            id=str(uuid.uuid4()),
            workflow_id=workflow_id,
            step_number=1,
            name="Step 1",
            description="Approval step 1",
            approval_level="MANAGER",  # This should be valid now
            required_approvers=1,
            approver_group_id=user_group.id,
            is_required=True,
            can_escalate=False
        )
        db.add(workflow_step)
        print(f"Created workflow step: {workflow_step.id}")
        
        db.commit()
        print("Successfully recreated workflow step")
        
    except Exception as e:
        print(f"Error: {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    recreate_workflow_step() 