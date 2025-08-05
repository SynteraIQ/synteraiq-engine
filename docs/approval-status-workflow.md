# CapEx Approval Status Workflow

## Approval Status Flow

```
SUBMITTED → QUEUED → PENDING → APPROVED
                           ↓
                        REJECTED
                           ↓
                         HOLD (with sub-states)
                           ↓
                       CANCELLED
```

## Status Definitions

### Main Statuses

1. **SUBMITTED** - Initial status when a proposal is created
   - User has submitted the proposal
   - Awaiting system validation

2. **QUEUED** - Proposal has been validated and queued for review
   - Passed initial validation
   - Waiting for reviewer assignment

3. **PENDING** - Under active review
   - Assigned to reviewer(s)
   - Decision in progress

4. **APPROVED** - Proposal has been approved
   - All approvals received
   - Ready for implementation

5. **REJECTED** - Proposal has been rejected
   - Does not meet criteria
   - Can be revised and resubmitted

6. **HOLD** - Proposal is on hold pending additional actions
   - Requires more information
   - Has sub-states (see below)

7. **CANCELLED** - Proposal has been cancelled
   - Withdrawn by submitter
   - Or cancelled by admin

### Hold Sub-states (stored in `hold_reason` field)

- **SCHEDULE_MEETING** - Need to schedule a meeting to discuss
- **MORE_INFO_REQUIRED** - Need additional information from submitter
- **BUDGET_CLARIFICATION** - Need budget details clarification
- **TECHNICAL_REVIEW** - Awaiting technical team review
- **COMPLIANCE_REVIEW** - Awaiting compliance team review
- **EXECUTIVE_REVIEW** - Escalated to executive level

## Database Schema Updates

```sql
-- Create new enum type
CREATE TYPE approval_status_new AS ENUM (
    'SUBMITTED',
    'QUEUED', 
    'PENDING',
    'APPROVED',
    'REJECTED',
    'HOLD',
    'CANCELLED'
);

-- Create hold reason enum
CREATE TYPE hold_reason_type AS ENUM (
    'SCHEDULE_MEETING',
    'MORE_INFO_REQUIRED',
    'BUDGET_CLARIFICATION',
    'TECHNICAL_REVIEW',
    'COMPLIANCE_REVIEW',
    'EXECUTIVE_REVIEW'
);

-- Add hold_reason column
ALTER TABLE capex_proposals 
ADD COLUMN hold_reason hold_reason_type NULL;

-- Add hold_details for additional context
ALTER TABLE capex_proposals 
ADD COLUMN hold_details TEXT NULL;
```

## Python Enum Updates

```python
class ApprovalStatus(enum.Enum):
    """CapEx approval status workflow"""
    
    SUBMITTED = "SUBMITTED"
    QUEUED = "QUEUED"
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    HOLD = "HOLD"
    CANCELLED = "CANCELLED"

class HoldReason(enum.Enum):
    """Reasons for holding a proposal"""
    
    SCHEDULE_MEETING = "SCHEDULE_MEETING"
    MORE_INFO_REQUIRED = "MORE_INFO_REQUIRED"
    BUDGET_CLARIFICATION = "BUDGET_CLARIFICATION"
    TECHNICAL_REVIEW = "TECHNICAL_REVIEW"
    COMPLIANCE_REVIEW = "COMPLIANCE_REVIEW"
    EXECUTIVE_REVIEW = "EXECUTIVE_REVIEW"
```

## State Transitions

Valid transitions:
- SUBMITTED → QUEUED, CANCELLED
- QUEUED → PENDING, HOLD, CANCELLED
- PENDING → APPROVED, REJECTED, HOLD, CANCELLED
- APPROVED → (terminal state)
- REJECTED → SUBMITTED (resubmission), CANCELLED
- HOLD → PENDING, REJECTED, CANCELLED
- CANCELLED → (terminal state)

## API Updates

When setting status to HOLD, must provide:
- `hold_reason`: One of the HoldReason enum values
- `hold_details`: Optional text description

Example:
```json
{
    "status": "HOLD",
    "hold_reason": "MORE_INFO_REQUIRED",
    "hold_details": "Please provide detailed cost breakdown for hardware components"
}
```