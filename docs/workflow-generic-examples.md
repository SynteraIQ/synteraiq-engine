# Workflow - Generic Reason Examples

## How Different Workflows Use Generic Reasons

### 1. CapEx Approval Workflow

```python
from api.entities.core.workflow_generic_reasons import GenericHoldReason, GenericRejectReason

# Hold for budget meeting
action = StepAction(
    action_type=ActionType.HOLD,
    action_reason=GenericHoldReason.SCHEDULED_PAUSE.value,
    specific_reason="BUDGET_COMMITTEE_MEETING",
    reason_details="Monthly budget committee meeting scheduled for Jan 23",
    data={
        "meeting_date": "2024-01-23",
        "committee": "Finance"
    }
)

# Reject due to budget
action = StepAction(
    action_type=ActionType.REJECTED,
    action_reason=GenericRejectReason.INSUFFICIENT_RESOURCES.value,
    specific_reason="BUDGET_EXCEEDED",
    reason_details="Request exceeds departmental budget by 40%",
    data={
        "budget_limit": 100000,
        "requested_amount": 140000
    }
)
```

### 2. Manufacturing Quality Control Workflow

```python
# Hold for inspection
action = StepAction(
    action_type=ActionType.HOLD,
    action_reason=GenericHoldReason.QUALITY_CHECK.value,
    specific_reason="DIMENSIONAL_INSPECTION",
    reason_details="Parts require dimensional verification before assembly",
    data={
        "batch_number": "B2024-001",
        "inspection_type": "CMM",
        "tolerance_spec": "±0.001mm"
    }
)

# Reject due to defect
action = StepAction(
    action_type=ActionType.REJECTED,
    action_reason=GenericRejectReason.QUALITY_STANDARDS_NOT_MET.value,
    specific_reason="SURFACE_DEFECT",
    reason_details="Surface finish outside specification",
    data={
        "measured_ra": 0.85,
        "spec_ra": 0.63,
        "defect_count": 3
    }
)
```

### 3. IT Service Request Workflow

```python
# Hold for maintenance
action = StepAction(
    action_type=ActionType.HOLD,
    action_reason=GenericHoldReason.SYSTEM_UNAVAILABLE.value,
    specific_reason="DATABASE_MAINTENANCE",
    reason_details="Cannot proceed during scheduled database maintenance",
    data={
        "maintenance_window": "2024-01-20 02:00-04:00 UTC",
        "affected_systems": ["CRM", "ERP"]
    }
)

# Reject due to capacity
action = StepAction(
    action_type=ActionType.REJECTED,
    action_reason=GenericRejectReason.CAPACITY_EXCEEDED.value,
    specific_reason="STORAGE_LIMIT",
    reason_details="Request would exceed allocated storage quota",
    data={
        "current_usage_gb": 950,
        "quota_gb": 1000,
        "requested_gb": 100
    }
)
```

### 4. HR Onboarding Workflow

```python
# Hold for background check
action = StepAction(
    action_type=ActionType.HOLD,
    action_reason=GenericHoldReason.WAITING_FOR_EXTERNAL.value,
    specific_reason="BACKGROUND_CHECK",
    reason_details="Awaiting background check results from third party",
    data={
        "vendor": "CheckR",
        "check_initiated": "2024-01-15",
        "expected_completion": "2024-01-22"
    }
)

# Skip orientation (already completed)
action = StepAction(
    action_type=ActionType.SKIPPED,
    action_reason=GenericSkipReason.ALREADY_COMPLETED.value,
    specific_reason="PREVIOUS_EMPLOYEE",
    reason_details="Employee completed orientation in previous role",
    data={
        "previous_completion_date": "2023-06-15",
        "previous_department": "Sales"
    }
)
```

### 5. Customer Order Processing Workflow

```python
# Hold for verification
action = StepAction(
    action_type=ActionType.HOLD,
    action_reason=GenericHoldReason.VERIFICATION_REQUIRED.value,
    specific_reason="PAYMENT_VERIFICATION",
    reason_details="Large order requires payment verification",
    data={
        "order_amount": 50000,
        "payment_method": "wire_transfer",
        "verification_threshold": 25000
    }
)

# Cancel due to customer request
action = StepAction(
    action_type=ActionType.CANCELLED,
    action_reason=GenericCancelReason.USER_REQUESTED.value,
    specific_reason="CUSTOMER_CANCELLATION",
    reason_details="Customer cancelled order before shipment",
    data={
        "cancellation_reason": "Found better price",
        "refund_amount": 50000
    }
)
```

## Querying Across Workflows

The generic approach enables powerful cross-workflow analytics:

```python
# Find all workflows on hold for external dependencies
external_holds = db.query(StepAction).filter(
    StepAction.action_type == ActionType.HOLD,
    StepAction.action_reason == GenericHoldReason.WAITING_FOR_EXTERNAL.value
).all()

# Group by specific reason to see what we're waiting for
for action in external_holds:
    print(f"{action.specific_reason}: {action.reason_details}")
# Output:
# BACKGROUND_CHECK: Awaiting background check results...
# VENDOR_DELIVERY: Waiting for parts from supplier...
# REGULATORY_APPROVAL: FDA approval pending...

# Find all quality-related holds across all workflows
quality_issues = db.query(
    Workflow.workflow_type,
    StepAction.specific_reason,
    func.count(StepAction.id)
).join(Step).join(StepAction).filter(
    StepAction.action_reason.in_([
        GenericHoldReason.QUALITY_CHECK.value,
        GenericRejectReason.QUALITY_STANDARDS_NOT_MET.value
    ])
).group_by(
    Workflow.workflow_type,
    StepAction.specific_reason
).all()
```

## Workflow Configuration

Define specific reasons for each workflow type:

```python
WORKFLOW_SPECIFIC_REASONS = {
    "capex_approval": {
        "HOLD": {
            "SCHEDULED_PAUSE": ["BUDGET_COMMITTEE_MEETING", "BOARD_MEETING"],
            "WAITING_FOR_INPUT": ["VENDOR_QUOTES", "TECHNICAL_SPECS"],
            "WAITING_FOR_DECISION": ["EXECUTIVE_APPROVAL", "FINANCE_APPROVAL"]
        },
        "REJECTED": {
            "INSUFFICIENT_RESOURCES": ["BUDGET_EXCEEDED", "NO_BUDGET_ALLOCATION"],
            "CRITERIA_NOT_MET": ["ROI_TOO_LOW", "PAYBACK_TOO_LONG"],
            "POLICY_VIOLATION": ["UNAPPROVED_VENDOR", "MISSING_APPROVALS"]
        }
    },
    "manufacturing": {
        "HOLD": {
            "QUALITY_CHECK": ["DIMENSIONAL_INSPECTION", "MATERIAL_TEST", "VISUAL_INSPECTION"],
            "WAITING_FOR_RESOURCE": ["MATERIAL_SHORTAGE", "TOOL_UNAVAILABLE"],
            "TECHNICAL_ISSUE": ["MACHINE_BREAKDOWN", "CALIBRATION_REQUIRED"]
        }
    }
}
```

## UI Implementation

```javascript
// Generic reason selector component
const WorkflowReasonSelector = ({ workflowType, actionType }) => {
    const [genericReason, setGenericReason] = useState('');
    const [specificReason, setSpecificReason] = useState('');
    
    // Get specific reasons based on generic selection
    const getSpecificReasons = () => {
        const config = WORKFLOW_SPECIFIC_REASONS[workflowType]?.[actionType];
        return config?.[genericReason] || [];
    };
    
    return (
        <div>
            {/* Generic reason dropdown */}
            <Select
                label="Reason Category"
                value={genericReason}
                onChange={setGenericReason}
                options={GENERIC_REASONS[actionType]}
            />
            
            {/* Specific reason dropdown (if applicable) */}
            {getSpecificReasons().length > 0 && (
                <Select
                    label="Specific Reason"
                    value={specificReason}
                    onChange={setSpecificReason}
                    options={getSpecificReasons()}
                />
            )}
            
            {/* Always show details field */}
            <TextArea
                label="Additional Details"
                required
                placeholder="Provide specific context..."
            />
        </div>
    );
};
```

## Benefits of This Approach

1. **Universal Analytics**: Can analyze patterns across all workflows
2. **Consistent UX**: Users learn one set of generic reasons
3. **Flexible Specificity**: Can be as specific as needed per workflow
4. **Easy Extension**: New workflows automatically get generic reasons
5. **Better Insights**: Can identify systemic issues across organization

Example insights:
- "30% of all workflows are on hold waiting for external dependencies"
- "Quality issues cause 15% of rejections across all processes"
- "Resource constraints are the top reason for delays"