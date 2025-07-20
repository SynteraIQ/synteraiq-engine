#!/usr/bin/env python3
"""
Script to fix the workflow step enum value
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from apps.api.db.database import SessionLocal
from apps.api.models.approval_workflow import ApprovalWorkflowStep
from sqlalchemy import and_

def fix_workflow_step_enum():
    """Fix the workflow step enum value"""
    db = SessionLocal()
    
    try:
        # Find the workflow step we created
        workflow_step = db.query(ApprovalWorkflowStep).filter(
            ApprovalWorkflowStep.approval_level == "MANAGER"
        ).first()
        
        if workflow_step:
            print(f"Found workflow step: {workflow_step.id}")
            print(f"Current approval_level: {workflow_step.approval_level}")
            
            # Update to use the correct enum value
            workflow_step.approval_level = "LEVEL_1"
            
            db.commit()
            print(f"Updated approval_level to: {workflow_step.approval_level}")
        else:
            print("No workflow step found with MANAGER approval level")
        
    except Exception as e:
        print(f"Error: {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    fix_workflow_step_enum() 