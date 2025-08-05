# CapEx Approval Status Design

## Approval Status Workflow

| Status | Description | Trigger Action |
|--------|-------------|----------------|
| **DRAFT** | Initial state when proposal is created but not submitted | User creates new proposal |
| **SUBMITTED** | Proposal formally submitted for review | User clicks "Submit for Approval" |
| **UNDER_REVIEW** | Proposal is being actively reviewed by approvers | System assigns to first approver |
| **CLARIFICATION_REQUIRED** | Reviewer needs additional information | Reviewer requests clarification |
| **MEETING_SCHEDULED** | Proposal discussion meeting has been scheduled | Reviewer schedules meeting |
| **APPROVED_L1** | Approved at Level 1 (e.g., Manager) | L1 approver approves |
| **APPROVED_L2** | Approved at Level 2 (e.g., Director) | L2 approver approves |
| **APPROVED_L3** | Approved at Level 3 (e.g., VP) | L3 approver approves |
| **APPROVED_L4** | Approved at Level 4 (e.g., Executive/CFO) | L4 approver approves |
| **APPROVED** | Final approval - all required levels completed | Last required approver approves |
| **REJECTED** | Proposal rejected at any level | Any approver rejects |
| **REVISION_REQUESTED** | Sent back for major changes | Reviewer requests revision |
| **RESUBMITTED** | Revised proposal resubmitted | User resubmits after revision |
| **ON_HOLD** | Temporarily paused (budget freeze, strategic review) | Admin/Executive action |
| **WITHDRAWN** | Submitter withdraws the proposal | User withdraws |
| **EXPIRED** | Approval period has expired | System auto-expires |
| **CANCELLED** | Administratively cancelled | Admin cancels |

## Status Flow Rules

### Valid Transitions
- **DRAFT** → SUBMITTED, WITHDRAWN
- **SUBMITTED** → UNDER_REVIEW, WITHDRAWN
- **UNDER_REVIEW** → CLARIFICATION_REQUIRED, MEETING_SCHEDULED, APPROVED_L1, REJECTED, REVISION_REQUESTED, ON_HOLD
- **CLARIFICATION_REQUIRED** → UNDER_REVIEW, REJECTED, WITHDRAWN
- **MEETING_SCHEDULED** → UNDER_REVIEW, REJECTED, ON_HOLD
- **APPROVED_L1** → APPROVED_L2, APPROVED (if only 1 level required)
- **APPROVED_L2** → APPROVED_L3, APPROVED (if only 2 levels required)
- **APPROVED_L3** → APPROVED_L4, APPROVED (if only 3 levels required)
- **APPROVED_L4** → APPROVED
- **REJECTED** → RESUBMITTED, CANCELLED
- **REVISION_REQUESTED** → DRAFT, WITHDRAWN
- **RESUBMITTED** → UNDER_REVIEW
- **ON_HOLD** → UNDER_REVIEW, CANCELLED
- **APPROVED** → (Terminal state)
- **WITHDRAWN** → (Terminal state)
- **EXPIRED** → (Terminal state)
- **CANCELLED** → (Terminal state)

## Python Implementation

```python
import enum

class CapExApprovalStatus(enum.Enum):
    """CapEx approval status enum - no conversion needed"""
    
    # Initial states
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    
    # Review states
    UNDER_REVIEW = "UNDER_REVIEW"
    CLARIFICATION_REQUIRED = "CLARIFICATION_REQUIRED"
    MEETING_SCHEDULED = "MEETING_SCHEDULED"
    
    # Approval levels
    APPROVED_L1 = "APPROVED_L1"
    APPROVED_L2 = "APPROVED_L2"
    APPROVED_L3 = "APPROVED_L3"
    APPROVED_L4 = "APPROVED_L4"
    APPROVED = "APPROVED"
    
    # Rejection/Revision states
    REJECTED = "REJECTED"
    REVISION_REQUESTED = "REVISION_REQUESTED"
    RESUBMITTED = "RESUBMITTED"
    
    # Hold/Cancel states
    ON_HOLD = "ON_HOLD"
    WITHDRAWN = "WITHDRAWN"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"
```

## Database Schema

```sql
-- Create the enum type exactly matching Python values
CREATE TYPE capex_approval_status AS ENUM (
    'DRAFT',
    'SUBMITTED',
    'UNDER_REVIEW',
    'CLARIFICATION_REQUIRED',
    'MEETING_SCHEDULED',
    'APPROVED_L1',
    'APPROVED_L2',
    'APPROVED_L3',
    'APPROVED_L4',
    'APPROVED',
    'REJECTED',
    'REVISION_REQUESTED',
    'RESUBMITTED',
    'ON_HOLD',
    'WITHDRAWN',
    'EXPIRED',
    'CANCELLED'
);

-- Additional fields for status context
ALTER TABLE capex_proposals ADD COLUMN IF NOT EXISTS approval_level_required INTEGER DEFAULT 1;
ALTER TABLE capex_proposals ADD COLUMN IF NOT EXISTS current_approval_level INTEGER DEFAULT 0;
ALTER TABLE capex_proposals ADD COLUMN IF NOT EXISTS clarification_notes TEXT;
ALTER TABLE capex_proposals ADD COLUMN IF NOT EXISTS meeting_date TIMESTAMP;
ALTER TABLE capex_proposals ADD COLUMN IF NOT EXISTS hold_reason TEXT;
ALTER TABLE capex_proposals ADD COLUMN IF NOT EXISTS revision_notes TEXT;
```

## Temporal Workflow States

```go
// Temporal workflow states - exact match with Python
const (
    StatusDraft                = "DRAFT"
    StatusSubmitted           = "SUBMITTED"
    StatusUnderReview         = "UNDER_REVIEW"
    StatusClarificationRequired = "CLARIFICATION_REQUIRED"
    StatusMeetingScheduled    = "MEETING_SCHEDULED"
    StatusApprovedL1          = "APPROVED_L1"
    StatusApprovedL2          = "APPROVED_L2"
    StatusApprovedL3          = "APPROVED_L3"
    StatusApprovedL4          = "APPROVED_L4"
    StatusApproved            = "APPROVED"
    StatusRejected            = "REJECTED"
    StatusRevisionRequested   = "REVISION_REQUESTED"
    StatusResubmitted         = "RESUBMITTED"
    StatusOnHold              = "ON_HOLD"
    StatusWithdrawn           = "WITHDRAWN"
    StatusExpired             = "EXPIRED"
    StatusCancelled           = "CANCELLED"
)
```

## API Response Example

```json
{
    "proposal_id": "CAPEX-2024-001",
    "status": "UNDER_REVIEW",
    "approval_level_required": 3,
    "current_approval_level": 1,
    "status_context": {
        "clarification_notes": null,
        "meeting_date": null,
        "hold_reason": null,
        "revision_notes": null
    },
    "status_history": [
        {
            "status": "DRAFT",
            "timestamp": "2024-01-15T10:00:00Z",
            "actor": "john.doe@company.com"
        },
        {
            "status": "SUBMITTED",
            "timestamp": "2024-01-15T14:30:00Z",
            "actor": "john.doe@company.com"
        },
        {
            "status": "UNDER_REVIEW",
            "timestamp": "2024-01-15T14:31:00Z",
            "actor": "system"
        }
    ]
}
```

## Key Benefits

1. **No Conversion Needed**: Status values are identical across Python, Database, and Temporal
2. **Clear State Machine**: Well-defined transitions prevent invalid status changes
3. **Audit Trail**: Status history tracking for compliance
4. **Context Preservation**: Additional fields capture why status changed
5. **Multi-Level Approval**: Supports organizations with varying approval hierarchies