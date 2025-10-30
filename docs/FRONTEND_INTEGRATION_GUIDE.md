# Frontend Integration Guide 🎨

**Date:** 2025-10-30
**Status:** Backend APIs Ready
**Purpose:** Guide for frontend integration with CapEx approval workflow

---

## 🎯 Overview

The frontend needs to integrate with the **UniversalWorkflow** approval system through Temporal signals.

**Architecture:**
```
UI → API Signal → Temporal → UniversalWorkflow → Decision Handler → Business Logic
```

---

## 📋 Key API Endpoints

### 1. Get Workflow Status

**Get current workflow steps and status**

```http
GET /api/v1/workflow/runs/{workflow_run_id}/steps
```

**Response:**
```json
{
    "success": true,
    "data": {
        "steps": [
            {
                "id": "initiator_submit",
                "step_name": "Initiator: Submit Proposal",
                "step_type": "system",
                "status": "completed",
                "sequence": 1
            },
            {
                "id": "approval_level_1",
                "step_name": "Level 1: Head of Department",
                "step_type": "approval",
                "status": "waiting",  // ← Currently waiting for approval
                "sequence": 2,
                "assigned_to_id": "uuid...",
                "assigned_to_name": "John Doe",
                "assigned_to_email": "john@company.com",
                "context": {
                    "metadata": {
                        "business_role_code": "HOD",
                        "business_role_name": "Head of Department",
                        "level_order": 1
                    }
                }
            },
            {
                "id": "approval_level_2",
                "step_name": "Level 2: Vice President",
                "step_type": "approval",
                "status": "not_started",
                "sequence": 3
            }
        ],
        "current_step": "approval_level_1",
        "workflow_status": "running"
    }
}
```

---

### 2. Send Approval Signal (NEW! ⭐)

**This is the KEY endpoint that connects to our agent integration!**

```http
POST /api/v1/workflows/{workflow_run_id}/signal/approval
```

**Request Body:**
```json
{
    "step_id": "approval_level_1",
    "decision": "approved",  // or "rejected"
    "comment": "Approved. Looks good!"  // optional
}
```

**Response:**
```json
{
    "success": true,
    "message": "Approval decision sent to workflow",
    "data": {
        "workflow_run_id": "uuid...",
        "step_id": "approval_level_1",
        "decision": "approved"
    }
}
```

**What Happens Behind the Scenes:**
1. Signal sent to Temporal workflow
2. UniversalWorkflow receives signal
3. `_wait_for_approval()` method continues execution
4. **`handle_approval_decision_activity` executes** 🆕
5. `ApprovalWorkflowHelper.mark_as_approved()` called
6. Budget allocated, status updated, audit trail created ✅
7. Workflow moves to next step

---

### 3. Get Pending Approvals

**Get list of approvals waiting for current user**

```http
GET /api/v1/workflow/approvals/pending
```

**Response:**
```json
{
    "success": true,
    "data": {
        "pending_approvals": [
            {
                "id": "uuid...",
                "workflow_run_id": "uuid...",
                "step_id": "approval_level_1",
                "title": "Approval Required: CapEx Proposal",
                "entity_type": "capex_proposal",
                "entity_id": "uuid...",
                "description": "Proposal for new equipment",
                "priority": "high",
                "assigned_on": "2025-10-30T10:00:00Z",
                "timeout_at": "2025-10-31T10:00:00Z",
                "sequence_number": 1
            }
        ],
        "count": 1
    }
}
```

---

### 4. Get Proposal with Workflow

**Get proposal details including workflow status**

```http
GET /api/v1/finance/capex/proposals/{proposal_id}
```

**Response includes:**
```json
{
    "id": "uuid...",
    "proposal_no": "PROP-2025-001",
    "name": "New Equipment Purchase",
    "amount": 5000000.00,
    "status": "pending_approval",

    // Workflow information
    "workflow_run_id": "uuid...",
    "workflow_definition_id": "uuid...",

    // Current step information
    "current_workflow_step": {
        "step_id": "approval_level_1",
        "step_name": "HOD Approval",
        "status": "waiting",
        "assigned_to": {
            "id": "uuid...",
            "name": "John Doe",
            "email": "john@company.com"
        }
    }
}
```

---

## 🔄 Complete Frontend Flow

### Flow 1: Submit Proposal & Start Workflow

```typescript
// 1. Submit proposal
const submitProposal = async (proposalId: string) => {
    const response = await fetch(`/api/v1/finance/capex/proposals/${proposalId}/submit`, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${token}`
        },
        body: JSON.stringify({
            // submission data if needed
        })
    });

    const result = await response.json();

    // Backend automatically:
    // - Reserves budget (if non-cross-util)
    // - Creates cross-util request (if needed)
    // - Resolves workflow
    // - Starts Temporal workflow
    // - Returns workflow_run_id

    return result.data.workflow_run_id;
};
```

---

### Flow 2: Display Approval UI

```typescript
// 1. Get workflow steps
const getWorkflowSteps = async (workflowRunId: string) => {
    const response = await fetch(`/api/v1/workflow/runs/${workflowRunId}/steps`, {
        headers: {
            'Authorization': `Bearer ${token}`
        }
    });

    const result = await response.json();
    return result.data.steps;
};

// 2. Display in UI
const ApprovalPanel = ({ workflowRunId }) => {
    const [steps, setSteps] = useState([]);

    useEffect(() => {
        loadSteps();
    }, [workflowRunId]);

    const loadSteps = async () => {
        const steps = await getWorkflowSteps(workflowRunId);
        setSteps(steps);
    };

    const currentStep = steps.find(s => s.status === 'waiting');
    const canApprove = currentStep?.assigned_to_id === currentUserId;

    return (
        <div>
            {/* Vertical stepper showing all steps */}
            <StepIndicator steps={steps} />

            {/* Approval button if user can approve */}
            {canApprove && (
                <div>
                    <button onClick={() => handleApprove(currentStep)}>
                        Approve
                    </button>
                    <button onClick={() => handleReject(currentStep)}>
                        Reject
                    </button>
                </div>
            )}
        </div>
    );
};
```

---

### Flow 3: Approve Step (KEY!)

```typescript
// This is the CRITICAL integration point with our new agent system!

const handleApprove = async (step: WorkflowStep, comment: string) => {
    try {
        // Send approval signal to Temporal
        const response = await fetch(
            `/api/v1/workflows/${step.workflow_run_id}/signal/approval`,
            {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${token}`
                },
                body: JSON.stringify({
                    step_id: step.id,
                    decision: 'approved',
                    comment: comment
                })
            }
        );

        const result = await response.json();

        if (result.success) {
            // Signal sent successfully!
            // Backend now:
            // 1. UniversalWorkflow receives signal
            // 2. handle_approval_decision_activity executes
            // 3. Budget allocated
            // 4. Status updated
            // 5. Audit trail created
            // 6. Next step activated

            showNotification('Approval successful!');

            // Refresh workflow steps
            await loadSteps();

            // Optionally refresh proposal to see updated status
            await refreshProposal();
        }

    } catch (error) {
        console.error('Approval failed:', error);
        showError('Failed to approve. Please try again.');
    }
};

const handleReject = async (step: WorkflowStep, reason: string) => {
    try {
        const response = await fetch(
            `/api/v1/workflows/${step.workflow_run_id}/signal/approval`,
            {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${token}`
                },
                body: JSON.stringify({
                    step_id: step.id,
                    decision: 'rejected',
                    comment: reason
                })
            }
        );

        const result = await response.json();

        if (result.success) {
            // Backend now:
            // 1. UniversalWorkflow receives signal
            // 2. handle_rejection_decision_activity executes
            // 3. Budget reservations released
            // 4. Status updated to 'rejected'
            // 5. Audit trail created
            // 6. Workflow ends

            showNotification('Proposal rejected');
            await loadSteps();
        }

    } catch (error) {
        console.error('Rejection failed:', error);
        showError('Failed to reject. Please try again.');
    }
};
```

---

### Flow 4: Real-time Status Updates (Optional)

```typescript
// Poll for workflow status changes
const useWorkflowStatus = (workflowRunId: string) => {
    const [steps, setSteps] = useState([]);
    const [loading, setLoading] = useState(false);

    useEffect(() => {
        // Initial load
        loadSteps();

        // Poll every 5 seconds
        const interval = setInterval(() => {
            loadSteps();
        }, 5000);

        return () => clearInterval(interval);
    }, [workflowRunId]);

    const loadSteps = async () => {
        setLoading(true);
        try {
            const response = await fetch(
                `/api/v1/workflow/runs/${workflowRunId}/steps`,
                {
                    headers: { 'Authorization': `Bearer ${token}` }
                }
            );
            const result = await response.json();
            setSteps(result.data.steps);
        } finally {
            setLoading(false);
        }
    };

    return { steps, loading, refresh: loadSteps };
};

// Usage
const ProposalDetailPage = ({ proposalId }) => {
    const { proposal } = useProposal(proposalId);
    const { steps, loading, refresh } = useWorkflowStatus(proposal.workflow_run_id);

    return (
        <div>
            <ProposalDetails proposal={proposal} />
            <WorkflowSteps steps={steps} onApprove={handleApprove} />
        </div>
    );
};
```

---

## 🎨 UI Components Needed

### 1. Workflow Stepper Component

```typescript
interface WorkflowStep {
    id: string;
    step_name: string;
    step_type: 'system' | 'approval' | 'placeholder';
    status: 'completed' | 'waiting' | 'not_started' | 'failed';
    sequence: number;
    assigned_to_name?: string;
    assigned_to_email?: string;
    context?: {
        metadata?: {
            business_role_code?: string;
            business_role_name?: string;
            description?: string;
        }
    };
}

const WorkflowStepper: React.FC<{
    steps: WorkflowStep[];
    currentStepId: string;
}> = ({ steps, currentStepId }) => {
    return (
        <div className="workflow-stepper">
            {steps.map((step, index) => (
                <StepItem
                    key={step.id}
                    step={step}
                    isActive={step.id === currentStepId}
                    isCompleted={step.status === 'completed'}
                    isFailed={step.status === 'failed'}
                />
            ))}
        </div>
    );
};
```

---

### 2. Approval Action Component

```typescript
const ApprovalActions: React.FC<{
    step: WorkflowStep;
    canApprove: boolean;
    onApprove: (comment: string) => void;
    onReject: (reason: string) => void;
}> = ({ step, canApprove, onApprove, onReject }) => {
    const [comment, setComment] = useState('');
    const [showRejectDialog, setShowRejectDialog] = useState(false);

    if (!canApprove) {
        return (
            <div className="approval-waiting">
                Waiting for {step.assigned_to_name} to approve
            </div>
        );
    }

    return (
        <div className="approval-actions">
            <textarea
                placeholder="Add a comment (optional)"
                value={comment}
                onChange={(e) => setComment(e.target.value)}
            />

            <div className="button-group">
                <button
                    className="btn-approve"
                    onClick={() => onApprove(comment)}
                >
                    Approve
                </button>

                <button
                    className="btn-reject"
                    onClick={() => setShowRejectDialog(true)}
                >
                    Reject
                </button>
            </div>

            {showRejectDialog && (
                <RejectDialog
                    onConfirm={(reason) => {
                        onReject(reason);
                        setShowRejectDialog(false);
                    }}
                    onCancel={() => setShowRejectDialog(false)}
                />
            )}
        </div>
    );
};
```

---

### 3. Pending Approvals Dashboard

```typescript
const PendingApprovalsDashboard: React.FC = () => {
    const [approvals, setApprovals] = useState([]);

    useEffect(() => {
        loadPendingApprovals();
    }, []);

    const loadPendingApprovals = async () => {
        const response = await fetch('/api/v1/workflow/approvals/pending', {
            headers: { 'Authorization': `Bearer ${token}` }
        });
        const result = await response.json();
        setApprovals(result.data.pending_approvals);
    };

    return (
        <div className="approvals-dashboard">
            <h2>Pending Approvals ({approvals.length})</h2>

            {approvals.map(approval => (
                <ApprovalCard
                    key={approval.id}
                    approval={approval}
                    onClick={() => navigateToProposal(approval.entity_id)}
                />
            ))}
        </div>
    );
};
```

---

## 🔧 API Integration Examples

### Using Fetch API

```typescript
// Helper function
const apiCall = async (url: string, options: RequestInit = {}) => {
    const token = getAuthToken();

    const response = await fetch(`${API_BASE_URL}${url}`, {
        ...options,
        headers: {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${token}`,
            ...options.headers
        }
    });

    if (!response.ok) {
        throw new Error(`API call failed: ${response.statusText}`);
    }

    return response.json();
};

// Usage
const approveStep = (workflowRunId: string, stepId: string, comment: string) => {
    return apiCall(`/workflows/${workflowRunId}/signal/approval`, {
        method: 'POST',
        body: JSON.stringify({
            step_id: stepId,
            decision: 'approved',
            comment
        })
    });
};
```

---

### Using Axios

```typescript
import axios from 'axios';

const api = axios.create({
    baseURL: API_BASE_URL,
    headers: {
        'Content-Type': 'application/json'
    }
});

// Add auth token interceptor
api.interceptors.request.use(config => {
    const token = getAuthToken();
    if (token) {
        config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
});

// Approve step
const approveStep = async (
    workflowRunId: string,
    stepId: string,
    comment?: string
) => {
    const response = await api.post(
        `/workflows/${workflowRunId}/signal/approval`,
        {
            step_id: stepId,
            decision: 'approved',
            comment
        }
    );
    return response.data;
};

// Reject step
const rejectStep = async (
    workflowRunId: string,
    stepId: string,
    reason: string
) => {
    const response = await api.post(
        `/workflows/${workflowRunId}/signal/approval`,
        {
            step_id: stepId,
            decision: 'rejected',
            comment: reason
        }
    );
    return response.data;
};
```

---

### Using React Query

```typescript
import { useMutation, useQuery, useQueryClient } from 'react-query';

// Get workflow steps
const useWorkflowSteps = (workflowRunId: string) => {
    return useQuery(
        ['workflow-steps', workflowRunId],
        () => api.get(`/workflow/runs/${workflowRunId}/steps`),
        {
            refetchInterval: 5000, // Poll every 5 seconds
            enabled: !!workflowRunId
        }
    );
};

// Approve mutation
const useApproveStep = () => {
    const queryClient = useQueryClient();

    return useMutation(
        ({ workflowRunId, stepId, comment }: ApprovalParams) =>
            api.post(`/workflows/${workflowRunId}/signal/approval`, {
                step_id: stepId,
                decision: 'approved',
                comment
            }),
        {
            onSuccess: (data, variables) => {
                // Invalidate and refetch workflow steps
                queryClient.invalidateQueries(['workflow-steps', variables.workflowRunId]);
                queryClient.invalidateQueries(['pending-approvals']);
            }
        }
    );
};

// Usage in component
const ApprovalButton = ({ workflowRunId, stepId }) => {
    const { mutate: approve, isLoading } = useApproveStep();

    const handleApprove = () => {
        approve({
            workflowRunId,
            stepId,
            comment: 'Approved via UI'
        });
    };

    return (
        <button onClick={handleApprove} disabled={isLoading}>
            {isLoading ? 'Approving...' : 'Approve'}
        </button>
    );
};
```

---

## 🧪 Testing the Integration

### 1. Test Approval Flow

```bash
# 1. Submit a proposal
POST /api/v1/finance/capex/proposals/{id}/submit

# 2. Get workflow steps
GET /api/v1/workflow/runs/{workflow_run_id}/steps

# 3. Send approval signal
POST /api/v1/workflows/{workflow_run_id}/signal/approval
{
    "step_id": "approval_level_1",
    "decision": "approved",
    "comment": "Test approval"
}

# 4. Verify next step activated
GET /api/v1/workflow/runs/{workflow_run_id}/steps

# Should see:
# - Step 1: completed
# - Step 2: waiting (new current step)
```

---

### 2. Test Error Handling

```typescript
// Handle API errors
const handleApprove = async () => {
    try {
        await approveStep(workflowRunId, stepId, comment);
        showSuccess('Approved successfully!');
    } catch (error) {
        if (error.response?.status === 409) {
            showError('This step has already been approved');
        } else if (error.response?.status === 403) {
            showError('You do not have permission to approve this step');
        } else if (error.response?.status === 404) {
            showError('Workflow step not found');
        } else {
            showError('Failed to approve. Please try again.');
        }
    }
};
```

---

## 📊 Data Flow Diagram

```
┌─────────────┐
│   UI/React  │
└──────┬──────┘
       │
       │ 1. User clicks "Approve"
       ↓
┌─────────────────────────────────┐
│ POST /workflows/{id}/signal/    │
│      approval                    │
└──────┬──────────────────────────┘
       │
       │ 2. Send signal to Temporal
       ↓
┌─────────────────────────────────┐
│  Temporal Client                │
└──────┬──────────────────────────┘
       │
       │ 3. Signal delivered
       ↓
┌─────────────────────────────────┐
│  UniversalWorkflow              │
│  _wait_for_approval()           │
└──────┬──────────────────────────┘
       │
       │ 4. Decision received
       ↓
┌─────────────────────────────────┐
│  handle_approval_decision_      │
│  activity                       │ 🆕 NEW!
└──────┬──────────────────────────┘
       │
       │ 5. Execute business logic
       ↓
┌─────────────────────────────────┐
│  ApprovalWorkflowHelper         │
│  .mark_as_approved()            │
└──────┬──────────────────────────┘
       │
       │ 6. Update database
       ↓
┌─────────────────────────────────┐
│  - Convert reservation → alloc  │
│  - Update proposal status       │
│  - Create audit trail           │
│  - Check if final approval      │
└──────┬──────────────────────────┘
       │
       │ 7. Move to next step
       ↓
┌─────────────────────────────────┐
│  UniversalWorkflow continues    │
│  to next step                   │
└─────────────────────────────────┘
```

---

## 🚀 Quick Start Checklist

For frontend developer:

- [ ] Understand signal-based approval architecture
- [ ] Implement `POST /workflows/{id}/signal/approval` call
- [ ] Handle approval/rejection in UI
- [ ] Display workflow steps with stepper
- [ ] Show current step and assigned user
- [ ] Enable approve/reject buttons for assigned user
- [ ] Add comment/reason input
- [ ] Handle API errors gracefully
- [ ] Refresh workflow steps after action
- [ ] Test end-to-end with backend

---

## 📞 Need Help?

**Backend endpoints working?**
```bash
curl http://localhost:8000/api/v1/health
```

**Temporal worker running?**
```bash
ps aux | grep temporal_worker
```

**Signal not working?**
- Check workflow_run_id is correct
- Check step_id matches current step
- Check Temporal worker logs
- Verify user has permission

---

**TLDR:** Use `POST /workflows/{id}/signal/approval` to approve/reject. Backend handles everything else! ✅

