# Workflow - Generic Reasons Design Options

## Overview

For a truly generic workflow system, we need to balance structure with flexibility. Here are three approaches for handling action reasons:

## Option 1: Generic Reason Enums (Recommended)

Use generic reasons that apply to any workflow type:

```python
class GenericHoldReason(enum.Enum):
    WAITING_FOR_INPUT = "WAITING_FOR_INPUT"
    WAITING_FOR_RESOURCE = "WAITING_FOR_RESOURCE"
    SCHEDULED_PAUSE = "SCHEDULED_PAUSE"
    QUALITY_CHECK = "QUALITY_CHECK"
    TECHNICAL_ISSUE = "TECHNICAL_ISSUE"
    # ... etc
```

**Pros:**
- Works for any workflow type
- Maintains structure for reporting
- Easy to implement

**Cons:**
- Less specific than domain reasons
- May need "OTHER" frequently

## Option 2: Universal Reason Enum

Single enum used for all action types:

```python
class UniversalWorkflowReason(enum.Enum):
    # Categorized but universal
    RESOURCE_UNAVAILABLE = "RESOURCE_UNAVAILABLE"
    VALIDATION_FAILED = "VALIDATION_FAILED"
    TIMING_CONSTRAINT = "TIMING_CONSTRAINT"
    # ... etc
```

**Pros:**
- Simpler model (one enum)
- Consistent across all actions
- Easier frontend implementation

**Cons:**
- Some reasons don't make sense for all actions
- Less semantic meaning

## Option 3: Hybrid Approach (Most Flexible)

Combine generic enums with workflow-specific configuration:

```python
# Database stores generic reason + specific reason
class StepAction:
    action_reason = Column(String(50))  # Generic reason
    specific_reason = Column(String(100))  # Workflow-specific
    
# Configuration per workflow type
WORKFLOW_CONFIGS = {
    "capex_approval": {
        "hold_reasons": {
            "WAITING_FOR_DECISION": ["BUDGET_MEETING", "EXECUTIVE_REVIEW"],
            "WAITING_FOR_INPUT": ["VENDOR_QUOTES", "SPECIFICATIONS"]
        }
    }
}
```

## Recommended Implementation

### 1. Database Schema

```sql
-- Generic reason (from enum)
action_reason VARCHAR(50),

-- Specific reason (workflow-specific)
specific_reason VARCHAR(100),

-- Detailed explanation
reason_details TEXT,

-- Category for grouping
reason_category VARCHAR(50),
```

### 2. Usage Examples

#### Manufacturing Workflow
```python
# Quality check hold
action = StepAction(
    action_type=ActionType.HOLD,
    action_reason=GenericHoldReason.QUALITY_CHECK.value,
    specific_reason="DIMENSIONAL_INSPECTION",
    reason_details="Part dimensions need verification before assembly",
    data={
        "inspection_type": "dimensional",
        "tolerance": "±0.001mm"
    }
)
```

#### IT Service Workflow
```python
# System unavailable
action = StepAction(
    action_type=ActionType.HOLD,
    action_reason=GenericHoldReason.SYSTEM_UNAVAILABLE.value,
    specific_reason="DATABASE_MAINTENANCE",
    reason_details="Scheduled database maintenance window",
    data={
        "maintenance_window": "2024-01-20 02:00-04:00 UTC"
    }
)
```

#### HR Onboarding Workflow
```python
# Waiting for external
action = StepAction(
    action_type=ActionType.HOLD,
    action_reason=GenericHoldReason.WAITING_FOR_EXTERNAL.value,
    specific_reason="BACKGROUND_CHECK",
    reason_details="Waiting for third-party background check results",
    data={
        "vendor": "CheckR",
        "expected_date": "2024-01-22"
    }
)
```

### 3. Configuration Pattern

```python
class WorkflowReasonService:
    def get_reasons_for_workflow(self, workflow_type: str, action_type: str):
        """Get both generic and specific reasons for a workflow"""
        
        # Always include generic reasons
        generic_reasons = GenericHoldReason if action_type == "HOLD" else ...
        
        # Add workflow-specific reasons if configured
        specific_reasons = WORKFLOW_CONFIGS.get(workflow_type, {}).get(action_type, [])
        
        return {
            "generic": [r.value for r in generic_reasons],
            "specific": specific_reasons
        }
```

### 4. Frontend Implementation

```javascript
// Hierarchical reason selection
const ReasonSelector = ({ workflowType, actionType, onSelect }) => {
    const [genericReason, setGenericReason] = useState('');
    const [specificReason, setSpecificReason] = useState('');
    
    return (
        <>
            <Select 
                label="Reason Category"
                value={genericReason}
                onChange={setGenericReason}
                options={getGenericReasons(actionType)}
            />
            
            {genericReason && getSpecificReasons(workflowType, actionType, genericReason).length > 0 && (
                <Select
                    label="Specific Reason"
                    value={specificReason}
                    onChange={setSpecificReason}
                    options={getSpecificReasons(workflowType, actionType, genericReason)}
                />
            )}
            
            <TextArea
                label="Additional Details"
                placeholder="Provide more context..."
            />
        </>
    );
};
```

## Migration from Specific to Generic

If starting with approval-specific reasons:

```sql
-- Migration mapping
UPDATE step_actions_v2 
SET action_reason = CASE 
    WHEN action_reason = 'SCHEDULE_MEETING' THEN 'SCHEDULED_PAUSE'
    WHEN action_reason = 'MORE_INFO_REQUIRED' THEN 'WAITING_FOR_INPUT'
    WHEN action_reason = 'BUDGET_CLARIFICATION' THEN 'WAITING_FOR_INPUT'
    WHEN action_reason = 'TECHNICAL_REVIEW' THEN 'QUALITY_CHECK'
    -- ... etc
END,
specific_reason = action_reason  -- Keep original as specific
WHERE action_reason IS NOT NULL;
```

## Benefits of Generic Approach

1. **Universal Application**: Works for any workflow type
2. **Consistent Reporting**: Can aggregate across different workflows
3. **Easier Learning**: Users learn one set of reasons
4. **Flexible Specificity**: Can add detail through specific_reason and comments
5. **Evolution Friendly**: Can add new generic reasons without breaking existing

## Examples Across Industries

### Manufacturing
- HOLD: `QUALITY_CHECK` → "Dimensional Inspection"
- REJECT: `CRITERIA_NOT_MET` → "Tolerance Exceeded"

### Healthcare
- HOLD: `WAITING_FOR_INPUT` → "Lab Results Pending"
- REJECT: `POLICY_VIOLATION` → "Insurance Pre-auth Required"

### Finance
- HOLD: `VERIFICATION_REQUIRED` → "Large Transaction Review"
- REJECT: `THRESHOLD_EXCEEDED` → "Daily Limit Exceeded"

### IT Operations
- HOLD: `SCHEDULED_PAUSE` → "Maintenance Window"
- REJECT: `RESOURCE_CONSTRAINT` → "CPU Quota Exceeded"

## Recommendation

Use **Generic Reason Enums** with optional **Specific Reasons** for the best balance of:
- Structure (for reporting/analytics)
- Flexibility (for different workflows)
- Usability (not too many options)
- Extensibility (can add workflow-specific details)