#!/usr/bin/env python3
"""
Script to create a single workflow step for the existing workflow
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from apps.api.db.database import SessionLocal
from apps.api.models.approval_workflow import ApprovalWorkflowStep, ApprovalRequest
from apps.api.models.user_group import UserGroup, UserGroupMember, GroupType, ApprovalLevel
from apps.api.models.user import User
from apps.api.models.account import Account
from apps.api.models.organization import Organization
from sqlalchemy import and_
import uuid

def create_single_workflow_step():
    """Create a single workflow step for the existing workflow"""
    db = SessionLocal()
    
    try:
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
        
        print(f"Setting up approval workflow for account: {account.id}")
        
        # Get or create a user group for approvals
        user_group = db.query(UserGroup).filter(
            and_(
                UserGroup.account_id == account.id,
                UserGroup.slug == "approval-managers"
            )
        ).first()
        
        if not user_group:
            # Create a user group for approvals
            user_group = UserGroup(
                id=str(uuid.uuid4()),
                account_id=account.id,
                organization_id=organization.id,
                name="Approval Managers",
                slug="approval-managers",
                description="Group for approval managers",
                group_type=GroupType.APPROVAL_WORKFLOW,
                requires_approval=True,
                is_active=True
            )
            db.add(user_group)
            db.flush()
            print(f"Created user group: {user_group.id}")
        else:
            print(f"Using existing user group: {user_group.id}")
        
        # Add the test user to the group with approval permissions
        existing_member = db.query(UserGroupMember).filter(
            and_(
                UserGroupMember.group_id == user_group.id,
                UserGroupMember.user_id == user.id
            )
        ).first()
        
        if not existing_member:
            group_member = UserGroupMember(
                id=str(uuid.uuid4()),
                account_id=account.id,
                organization_id=organization.id,
                group_id=user_group.id,
                user_id=user.id,
                can_approve=True,
                approval_level="MANAGER",  # Use string value directly
                is_active=True
            )
            db.add(group_member)
            print(f"Added user to group with approval permissions")
        else:
            print(f"User already in group")
        
        # Get the workflow ID from existing approval requests
        approval_request = db.query(ApprovalRequest).filter(
            ApprovalRequest.account_id == account.id
        ).first()
        
        if not approval_request:
            print("No approval requests found")
            return
        
        workflow_id = approval_request.workflow_id
        print(f"Using workflow ID: {workflow_id}")
        
        # Check if workflow step already exists
        existing_step = db.query(ApprovalWorkflowStep).filter(
            and_(
                ApprovalWorkflowStep.workflow_id == workflow_id,
                ApprovalWorkflowStep.step_number == 1
            )
        ).first()
        
        if existing_step:
            print(f"Workflow step already exists: {existing_step.id}")
            # Update the existing step to use our user group
            existing_step.approver_group_id = user_group.id
            existing_step.approval_level = "MANAGER"
            print(f"Updated existing workflow step")
        else:
            # Create the workflow step
            workflow_step = ApprovalWorkflowStep(
                id=str(uuid.uuid4()),
                workflow_id=workflow_id,
                step_number=1,
                name="Step 1",
                description="Approval step 1",
                approval_level="MANAGER",  # Use string value directly
                required_approvers=1,
                approver_group_id=user_group.id,
                is_required=True,
                can_escalate=False
            )
            db.add(workflow_step)
            print(f"Created workflow step: {workflow_step.id}")
        
        db.commit()
        print("Successfully set up workflow step")
        
    except Exception as e:
        print(f"Error setting up workflow step: {e}")
        db.rollback()
        raise
    finally:
        db.close()

if __name__ == "__main__":
    create_single_workflow_step() 