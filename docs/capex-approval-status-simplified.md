# Simplified CapEx Approval Status Design (Temporal-Driven)

## Core Approval Statuses

| Status | Description | Trigger Action |
|--------|-------------|----------------|
| **DRAFT** | Initial state, proposal being prepared | User creates proposal |
| **SUBMITTED** | Formally submitted for approval | User submits proposal |
| **IN_REVIEW** | Currently being reviewed by an approver | Temporal assigns to approver |
| **HOLD** | Temporarily on hold with specific reason | Reviewer places on hold |
| **AWAITING_INFO** | Paused, waiting for additional information | Reviewer requests info |
| **APPROVED** | Fully approved (all levels complete) | Temporal completes workflow |
| **REJECTED** | Rejected at any approval level | Any approver rejects |
| **REVISION_REQUIRED** | Needs revision before resubmission | Reviewer requests changes |
| **WITHDRAWN** | Submitter cancelled the proposal | User withdraws |
| **EXPIRED** | Approval period has lapsed | System timeout |

## Hold Reasons

When a proposal is placed on HOLD, a specific reason must be provided:

| Hold Reason | Description |
|-------------|-------------|
| **SCHEDULE_MEETING** | Need to schedule a meeting to discuss the proposal |
| **MORE_INFO_REQUIRED** | General request for additional information |
| **BUDGET_CLARIFICATION** | Budget details need clarification |
| **TECHNICAL_REVIEW** | Requires deeper technical evaluation |
| **COMPLIANCE_REVIEW** | Compliance or regulatory review needed |
| **EXECUTIVE_REVIEW** | Escalated for executive-level review |

## Why This Design Works with Temporal

1. **Temporal Handles Complexity**: The workflow engine manages:
   - Number of approval levels (could be 1 or 10+)
   - Routing between approvers
   - Parallel vs sequential approvals
   - Conditional approval paths
   - Escalations and timeouts

2. **Status Reflects State, Not Level**: Instead of APPROVED_L1, APPROVED_L2, etc., we just have IN_REVIEW and let Temporal track which step we're on

3. **Metadata Tracks Details**: The actual approval level, approver, etc. are stored in:
   - Temporal workflow state
   - Proposal metadata
   - Audit history

## Python Implementation

```python
import enum

class ApprovalStatus(enum.Enum):
    """Simplified CapEx approval status for Temporal-driven workflow"""
    
    # Core workflow states
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    IN_REVIEW = "IN_REVIEW"
    HOLD = "HOLD"  # Proposal on hold with specific reason
    AWAITING_INFO = "AWAITING_INFO"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    REVISION_REQUIRED = "REVISION_REQUIRED"
    WITHDRAWN = "WITHDRAWN"
    EXPIRED = "EXPIRED"

class HoldReason(enum.Enum):
    """Reasons for holding a proposal"""
    
    SCHEDULE_MEETING = "SCHEDULE_MEETING"
    MORE_INFO_REQUIRED = "MORE_INFO_REQUIRED"
    BUDGET_CLARIFICATION = "BUDGET_CLARIFICATION"
    TECHNICAL_REVIEW = "TECHNICAL_REVIEW"
    COMPLIANCE_REVIEW = "COMPLIANCE_REVIEW"
    EXECUTIVE_REVIEW = "EXECUTIVE_REVIEW"
```

## Enhanced Model with Temporal Integration

```python
class CapExProposal(Base):
    # Status fields
    approval_status = Column(
        Enum(ApprovalStatus), 
        default=ApprovalStatus.DRAFT, 
        nullable=False
    )
    
    # Temporal workflow tracking
    workflow_id = Column(String(255), nullable=True)  # Temporal workflow ID
    workflow_run_id = Column(String(255), nullable=True)  # Temporal run ID
    
    # Current state in workflow
    current_step = Column(Integer, default=0)  # Which approval step
    total_steps = Column(Integer, nullable=True)  # Total steps required
    current_approver = Column(String(255), nullable=True)  # Who's reviewing
    
    # Context fields
    hold_reason = Column(Enum(HoldReason), nullable=True)  # Specific hold reason
    hold_notes = Column(Text, nullable=True)  # Additional hold details
    awaiting_info_reason = Column(Text, nullable=True)
    revision_notes = Column(Text, nullable=True)
    rejection_reason = Column(Text, nullable=True)
    
    # Timestamps
    submitted_at = Column(DateTime, nullable=True)
    approved_at = Column(DateTime, nullable=True)
    rejected_at = Column(DateTime, nullable=True)
```

## Temporal Workflow Example

```python
@workflow.defn
class CapExApprovalWorkflow:
    @workflow.run
    async def run(self, proposal_id: str, approval_chain: List[Dict]):
        """
        approval_chain example:
        [
            {"level": 1, "approver": "manager@company.com", "threshold": 50000},
            {"level": 2, "approver": "director@company.com", "threshold": 100000},
            {"level": 3, "approver": "vp@company.com", "threshold": 500000},
            {"level": 4, "approver": "cfo@company.com", "threshold": None}
        ]
        """
        # Set status to SUBMITTED
        await workflow.execute_activity(
            update_proposal_status,
            proposal_id,
            ApprovalStatus.SUBMITTED
        )
        
        # Dynamic approval loop
        for step in approval_chain:
            # Set to IN_REVIEW with current approver
            await workflow.execute_activity(
                update_proposal_status,
                proposal_id,
                ApprovalStatus.IN_REVIEW,
                current_approver=step["approver"],
                current_step=step["level"]
            )
            
            # Wait for approval decision
            decision = await workflow.execute_activity(
                wait_for_approval_decision,
                proposal_id,
                step["approver"]
            )
            
            if decision.status == "REJECTED":
                await workflow.execute_activity(
                    update_proposal_status,
                    proposal_id,
                    ApprovalStatus.REJECTED,
                    rejection_reason=decision.reason
                )
                return
            
            elif decision.status == "HOLD":
                await workflow.execute_activity(
                    update_proposal_status,
                    proposal_id,
                    ApprovalStatus.HOLD,
                    hold_reason=decision.hold_reason,
                    hold_notes=decision.notes
                )
                # Wait for hold to be resolved...
                
            elif decision.status == "NEEDS_INFO":
                await workflow.execute_activity(
                    update_proposal_status,
                    proposal_id,
                    ApprovalStatus.AWAITING_INFO,
                    awaiting_info_reason=decision.reason
                )
                # Wait for info...
                
        # All approvals complete
        await workflow.execute_activity(
            update_proposal_status,
            proposal_id,
            ApprovalStatus.APPROVED
        )
```

## Database Schema (Simplified)

```sql
-- Simple enum matching Python exactly
CREATE TYPE capex_approval_status AS ENUM (
    'DRAFT',
    'SUBMITTED',
    'IN_REVIEW',
    'HOLD',
    'AWAITING_INFO',
    'APPROVED',
    'REJECTED',
    'REVISION_REQUIRED',
    'WITHDRAWN',
    'EXPIRED'
);

-- Hold reason enum
CREATE TYPE capex_hold_reason AS ENUM (
    'SCHEDULE_MEETING',
    'MORE_INFO_REQUIRED',
    'BUDGET_CLARIFICATION',
    'TECHNICAL_REVIEW',
    'COMPLIANCE_REVIEW',
    'EXECUTIVE_REVIEW'
);

-- Workflow tracking fields
ALTER TABLE capex_proposals ADD COLUMN IF NOT EXISTS workflow_id VARCHAR(255);
ALTER TABLE capex_proposals ADD COLUMN IF NOT EXISTS workflow_run_id VARCHAR(255);
ALTER TABLE capex_proposals ADD COLUMN IF NOT EXISTS current_step INTEGER DEFAULT 0;
ALTER TABLE capex_proposals ADD COLUMN IF NOT EXISTS total_steps INTEGER;
ALTER TABLE capex_proposals ADD COLUMN IF NOT EXISTS current_approver VARCHAR(255);
ALTER TABLE capex_proposals ADD COLUMN IF NOT EXISTS hold_reason capex_hold_reason;
ALTER TABLE capex_proposals ADD COLUMN IF NOT EXISTS hold_notes TEXT;
ALTER TABLE capex_proposals ADD COLUMN IF NOT EXISTS awaiting_info_reason TEXT;
ALTER TABLE capex_proposals ADD COLUMN IF NOT EXISTS revision_notes TEXT;
ALTER TABLE capex_proposals ADD COLUMN IF NOT EXISTS rejection_reason TEXT;
```

## API Response Example

```json
{
    "proposal_id": "CAPEX-2024-001",
    "status": "IN_REVIEW",
    "workflow": {
        "workflow_id": "capex-approval-workflow",
        "run_id": "22c4e5d8-1234-5678-90ab-cdef12345678",
        "current_step": 2,
        "total_steps": 4,
        "current_approver": "director@company.com"
    },
    "approval_history": [
        {
            "step": 1,
            "approver": "manager@company.com",
            "decision": "APPROVED",
            "timestamp": "2024-01-15T10:00:00Z",
            "comments": "Good proposal, moving forward"
        }
    ]
}
```

### Example with HOLD Status

```json
{
    "proposal_id": "CAPEX-2024-002",
    "status": "HOLD",
    "hold_reason": "SCHEDULE_MEETING",
    "hold_notes": "Need to discuss with finance team regarding budget allocation for Q2",
    "workflow": {
        "workflow_id": "capex-approval-workflow",
        "run_id": "33d5f6e9-2345-6789-01bc-defg23456789",
        "current_step": 3,
        "total_steps": 4,
        "current_approver": "vp@company.com"
    },
    "approval_history": [
        {
            "step": 1,
            "approver": "manager@company.com",
            "decision": "APPROVED",
            "timestamp": "2024-01-15T10:00:00Z"
        },
        {
            "step": 2,
            "approver": "director@company.com",
            "decision": "APPROVED",
            "timestamp": "2024-01-15T14:30:00Z"
        },
        {
            "step": 3,
            "approver": "vp@company.com",
            "decision": "HOLD",
            "timestamp": "2024-01-15T16:00:00Z",
            "hold_reason": "SCHEDULE_MEETING",
            "comments": "Proposal looks good but need to align with Q2 budget planning"
        }
    ]
}
```

## Benefits of This Approach

1. **Unlimited Approval Levels**: Temporal handles 1 to N approval steps
2. **Dynamic Routing**: Can change approval chain based on amount, department, etc.
3. **Simple Status Model**: Only 10 statuses to maintain (including HOLD)
4. **Temporal Does Heavy Lifting**: Complex logic stays in workflow, not in status
5. **Better Separation of Concerns**: Status = state, Temporal = process
6. **Flexible Hold Management**: HOLD status with specific reasons allows for various pause scenarios
7. **Clear Communication**: Hold reasons provide transparency on why approval is paused