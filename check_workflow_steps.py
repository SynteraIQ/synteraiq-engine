#!/usr/bin/env python3
"""
Script to check workflow steps in the database
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from apps.api.db.database import SessionLocal
from apps.api.models.approval_workflow import ApprovalWorkflowStep, ApprovalRequest
from sqlalchemy import and_

def check_workflow_steps():
    """Check what workflow steps exist in the database"""
    db = SessionLocal()
    
    try:
        # Get all approval requests
        approval_requests = db.query(ApprovalRequest).all()
        print(f"Found {len(approval_requests)} approval requests")
        
        for req in approval_requests:
            print(f"\nApproval Request: {req.id}")
            print(f"  Workflow ID: {req.workflow_id}")
            print(f"  Current Step: {req.current_step}")
            
            # Check if workflow step exists
            workflow_step = db.query(ApprovalWorkflowStep).filter(
                and_(
                    ApprovalWorkflowStep.workflow_id == req.workflow_id,
                    ApprovalWorkflowStep.step_number == req.current_step
                )
            ).first()
            
            if workflow_step:
                print(f"  ✅ Workflow step found: {workflow_step.id}")
                print(f"    Name: {workflow_step.name}")
                print(f"    Approval Level: {workflow_step.approval_level}")
                print(f"    Approver Group: {workflow_step.approver_group_id}")
            else:
                print(f"  ❌ No workflow step found for workflow_id={req.workflow_id}, step_number={req.current_step}")
        
        # List all workflow steps
        print(f"\nAll workflow steps in database:")
        all_steps = db.query(ApprovalWorkflowStep).all()
        for step in all_steps:
            print(f"  Step ID: {step.id}")
            print(f"    Workflow ID: {step.workflow_id}")
            print(f"    Step Number: {step.step_number}")
            print(f"    Name: {step.name}")
            print(f"    Approval Level: {step.approval_level}")
            print(f"    Approver Group: {step.approver_group_id}")
            print()
        
    except Exception as e:
        print(f"Error: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    check_workflow_steps() 