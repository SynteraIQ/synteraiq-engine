# Frontend Integration Guide - Approval Flow

## Overview

This guide provides complete instructions for integrating the new approval architecture into the frontend.

**Key Changes:**
- ✅ Approval list returns structured data: `{ proposal: {...}, workflow: {...} }`
- ✅ All actions (approve/reject/hold/release) use generic workflow endpoints
- ✅ Explicit `step_id` required in all action calls
- ✅ Optimistic UI updates with 2-second verification

---

## Step 1: Get Approval List

### API Call
```typescript
GET /api/v1/playbooks/capex/approvals/search?my_approvals=true
```

### TypeScript Code
```typescript
// hooks/useApprovalList.ts
import { useQuery } from '@tanstack/react-query';

interface ApprovalItem {
  proposal: {
    id: string;
    proposal_no: string;
    name: string;
    amount_display: string;
    department_name: string;
    requester_name: string;
    status: string;
    status_display: string;
    submitted_at_display: string;
    // ... 50+ more fields
  };
  workflow: {
    workflow_run_id: string;      // ← Use in approve/reject calls
    current_step_id: string;       // ← Use in approve/reject calls
    current_step_name: string;
    progress_percentage: number;
    total_steps: number;
    completed_steps: number;
    status: string;
  };
}

interface ApprovalListResponse {
  items: ApprovalItem[];
  total: number;
}

export const useApprovalList = (myApprovalsOnly: boolean = true) => {
  return useQuery({
    queryKey: ['approvals', { my_approvals: myApprovalsOnly }],
    queryFn: async () => {
      const response = await fetch(
        `/api/v1/playbooks/capex/approvals/search?my_approvals=${myApprovalsOnly}&page=1&page_size=100`
      );
      
      if (!response.ok) {
        throw new Error('Failed to fetch approvals');
      }
      
      return response.json() as Promise<ApprovalListResponse>;
    },
    refetchInterval: 30000, // Refresh every 30 seconds
  });
};
```

### Response Example
```json
{
  "items": [
    {
      "proposal": {
        "id": "proposal-123",
        "proposal_no": "IT-2025-001",
        "name": "Server Upgrade",
        "amount_display": "₹15.0L",
        "department_name": "IT",
        "requester_name": "Roja Rani",
        "status": "pending_approval",
        "justification": "Critical for performance...",
        "description": "Upgrade to new servers..."
      },
      "workflow": {
        "workflow_run_id": "2bd68f2a-af8e-5ee9-881e-95d652d248d5",
        "current_step_id": "approval_step_1",
        "current_step_name": "Level 1: HOD Approval",
        "progress_percentage": 33,
        "total_steps": 3,
        "completed_steps": 1,
        "status": "running"
      }
    }
  ],
  "total": 5
}
```

---

## Step 2: Approve Workflow Step

### API Call
```typescript
POST /api/v1/workflows/runs/{workflow_run_id}/steps/{step_id}/approve

Body: {
  "comment": "Approved - looks good"
}
```

### TypeScript Code
```typescript
// hooks/useApprovalActions.ts
import { useMutation, useQueryClient } from '@tanstack/react-query';

interface ApproveStepRequest {
  workflow_run_id: string;
  step_id: string;
  comment?: string;
}

interface ApproveStepResponse {
  success: boolean;
  message: string;
  data: {
    workflow_run_id: string;
    step_id: string;
    step_name: string;
    approved_by: string;
    comment?: string;
    next_step?: string;
    signal_sent_at: string;
    note: string;
  };
}

export const useApproveStep = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({ workflow_run_id, step_id, comment }: ApproveStepRequest) => {
      // Optimistic update
      queryClient.setQueryData(['approvals'], (old: any) => {
        return {
          ...old,
          items: old.items.map((item: ApprovalItem) => {
            if (item.workflow.workflow_run_id === workflow_run_id) {
              return {
                ...item,
                workflow: {
                  ...item.workflow,
                  completed_steps: item.workflow.completed_steps + 1,
                  progress_percentage: Math.round(
                    ((item.workflow.completed_steps + 1) / item.workflow.total_steps) * 100
                  ),
                },
              };
            }
            return item;
          }),
        };
      });

      // Send approval
      const response = await fetch(
        `/api/v1/workflows/runs/${workflow_run_id}/steps/${step_id}/approve`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ comment }),
        }
      );

      if (!response.ok) {
        // Rollback optimistic update
        queryClient.invalidateQueries({ queryKey: ['approvals'] });
        const error = await response.json();
        throw new Error(error.message || 'Failed to approve step');
      }

      return response.json() as Promise<ApproveStepResponse>;
    },
    onSuccess: () => {
      // Verify after 2 seconds
      setTimeout(() => {
        queryClient.invalidateQueries({ queryKey: ['approvals'] });
      }, 2000);
    },
    onError: () => {
      // Already rolled back in mutationFn
      queryClient.invalidateQueries({ queryKey: ['approvals'] });
    },
  });
};
```

### Usage in Component
```typescript
// components/ApprovalCard.tsx
import { useApproveStep } from '@/hooks/useApprovalActions';
import { ApprovalItem } from '@/types/approval';
import { Button } from '@synteraiq/design-system';
import { useState } from 'react';
import { toast } from 'sonner';

interface ApprovalCardProps {
  approval: ApprovalItem;
}

export const ApprovalCard = ({ approval }: ApprovalCardProps) => {
  const [comment, setComment] = useState('');
  const approveStep = useApproveStep();

  const handleApprove = async () => {
    try {
      await approveStep.mutateAsync({
        workflow_run_id: approval.workflow.workflow_run_id,
        step_id: approval.workflow.current_step_id,
        comment: comment || undefined,
      });
      
      toast.success(`Approved ${approval.proposal.proposal_no}`);
    } catch (error) {
      toast.error(error.message);
    }
  };

  return (
    <div className="border rounded-lg p-4">
      <h3>{approval.proposal.name}</h3>
      <p>Amount: {approval.proposal.amount_display}</p>
      <p>Department: {approval.proposal.department_name}</p>
      <p>Current Step: {approval.workflow.current_step_name}</p>
      
      <textarea
        value={comment}
        onChange={(e) => setComment(e.target.value)}
        placeholder="Add approval comment (optional)"
        className="w-full p-2 border rounded"
      />
      
      <Button
        onClick={handleApprove}
        loading={approveStep.isPending}
        className="mt-2"
      >
        Approve
      </Button>
    </div>
  );
};
```

---

## Step 3: Reject Workflow Step

### API Call
```typescript
POST /api/v1/workflows/runs/{workflow_run_id}/steps/{step_id}/reject

Body: {
  "reason": "Insufficient budget justification"
}
```

### TypeScript Code
```typescript
// hooks/useApprovalActions.ts (continued)

interface RejectStepRequest {
  workflow_run_id: string;
  step_id: string;
  reason?: string;
}

export const useRejectStep = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({ workflow_run_id, step_id, reason }: RejectStepRequest) => {
      // Optimistic update (remove from list)
      queryClient.setQueryData(['approvals'], (old: any) => {
        return {
          ...old,
          items: old.items.filter(
            (item: ApprovalItem) => item.workflow.workflow_run_id !== workflow_run_id
          ),
          total: old.total - 1,
        };
      });

      // Send rejection
      const response = await fetch(
        `/api/v1/workflows/runs/${workflow_run_id}/steps/${step_id}/reject`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ reason }),
        }
      );

      if (!response.ok) {
        // Rollback (re-fetch list)
        queryClient.invalidateQueries({ queryKey: ['approvals'] });
        const error = await response.json();
        throw new Error(error.message || 'Failed to reject step');
      }

      return response.json();
    },
    onSuccess: () => {
      // Verify after 2 seconds
      setTimeout(() => {
        queryClient.invalidateQueries({ queryKey: ['approvals'] });
      }, 2000);
    },
  });
};
```

### Usage in Component
```typescript
const RejectButton = ({ approval }: { approval: ApprovalItem }) => {
  const [reason, setReason] = useState('');
  const [showDialog, setShowDialog] = useState(false);
  const rejectStep = useRejectStep();

  const handleReject = async () => {
    if (!reason.trim()) {
      toast.error('Please provide a rejection reason');
      return;
    }

    try {
      await rejectStep.mutateAsync({
        workflow_run_id: approval.workflow.workflow_run_id,
        step_id: approval.workflow.current_step_id,
        reason: reason,
      });
      
      toast.success(`Rejected ${approval.proposal.proposal_no}`);
      setShowDialog(false);
    } catch (error) {
      toast.error(error.message);
    }
  };

  return (
    <>
      <Button
        variant="destructive"
        onClick={() => setShowDialog(true)}
      >
        Reject
      </Button>

      <Dialog open={showDialog} onOpenChange={setShowDialog}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Reject Proposal</DialogTitle>
          </DialogHeader>
          
          <div className="space-y-4">
            <p>Rejecting: {approval.proposal.proposal_no}</p>
            
            <textarea
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Reason for rejection (required)"
              className="w-full p-2 border rounded"
              rows={4}
            />
          </div>
          
          <DialogFooter>
            <Button variant="outline" onClick={() => setShowDialog(false)}>
              Cancel
            </Button>
            <Button
              variant="destructive"
              onClick={handleReject}
              loading={rejectStep.isPending}
              disabled={!reason.trim()}
            >
              Reject
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
};
```

---

## Step 4: Hold Workflow Step

### API Call
```typescript
POST /api/v1/workflows/runs/{workflow_run_id}/steps/{step_id}/hold

Body: {
  "reason": "Waiting for additional information"
}
```

### TypeScript Code
```typescript
// hooks/useApprovalActions.ts (continued)

interface HoldStepRequest {
  workflow_run_id: string;
  step_id: string;
  reason?: string;
}

export const useHoldStep = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({ workflow_run_id, step_id, reason }: HoldStepRequest) => {
      const response = await fetch(
        `/api/v1/workflows/runs/${workflow_run_id}/steps/${step_id}/hold`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ reason }),
        }
      );

      if (!response.ok) {
        const error = await response.json();
        throw new Error(error.message || 'Failed to hold step');
      }

      return response.json();
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['approvals'] });
      toast.success('Approval put on hold');
    },
  });
};
```

### Usage
```typescript
const handleHold = async () => {
  await holdStep.mutateAsync({
    workflow_run_id: approval.workflow.workflow_run_id,
    step_id: approval.workflow.current_step_id,
    reason: "Waiting for additional budget information",
  });
};
```

---

## Step 5: Release Workflow Step

### API Call
```typescript
POST /api/v1/workflows/runs/{workflow_run_id}/steps/{step_id}/release

Body: {
  "comment": "Additional information received, resuming"
}
```

### TypeScript Code
```typescript
// hooks/useApprovalActions.ts (continued)

interface ReleaseStepRequest {
  workflow_run_id: string;
  step_id: string;
  comment?: string;
}

export const useReleaseStep = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({ workflow_run_id, step_id, comment }: ReleaseStepRequest) => {
      const response = await fetch(
        `/api/v1/workflows/runs/${workflow_run_id}/steps/${step_id}/release`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ comment }),
        }
      );

      if (!response.ok) {
        const error = await response.json();
        throw new Error(error.message || 'Failed to release step');
      }

      return response.json();
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['approvals'] });
      toast.success('Approval resumed');
    },
  });
};
```

---

## Complete Integration Example

### Full Approval Actions Hook
```typescript
// hooks/useApprovalActions.ts (complete file)
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';

interface ApprovalItem {
  proposal: { id: string; proposal_no: string; [key: string]: any };
  workflow: { workflow_run_id: string; current_step_id: string; [key: string]: any };
}

// Approve Step
export const useApproveStep = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({
      workflow_run_id,
      step_id,
      comment,
    }: {
      workflow_run_id: string;
      step_id: string;
      comment?: string;
    }) => {
      // Optimistic update
      queryClient.setQueryData(['approvals'], (old: any) => {
        return {
          ...old,
          items: old.items.map((item: ApprovalItem) => {
            if (item.workflow.workflow_run_id === workflow_run_id) {
              return {
                ...item,
                workflow: {
                  ...item.workflow,
                  completed_steps: item.workflow.completed_steps + 1,
                  progress_percentage: Math.round(
                    ((item.workflow.completed_steps + 1) / item.workflow.total_steps) * 100
                  ),
                },
              };
            }
            return item;
          }),
        };
      });

      const response = await fetch(
        `/api/v1/workflows/runs/${workflow_run_id}/steps/${step_id}/approve`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ comment }),
        }
      );

      if (!response.ok) {
        queryClient.invalidateQueries({ queryKey: ['approvals'] });
        const error = await response.json();
        throw new Error(error.message || 'Failed to approve');
      }

      return response.json();
    },
    onSuccess: () => {
      setTimeout(() => {
        queryClient.invalidateQueries({ queryKey: ['approvals'] });
      }, 2000);
    },
  });
};

// Reject Step
export const useRejectStep = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({
      workflow_run_id,
      step_id,
      reason,
    }: {
      workflow_run_id: string;
      step_id: string;
      reason?: string;
    }) => {
      queryClient.setQueryData(['approvals'], (old: any) => {
        return {
          ...old,
          items: old.items.filter(
            (item: ApprovalItem) => item.workflow.workflow_run_id !== workflow_run_id
          ),
        };
      });

      const response = await fetch(
        `/api/v1/workflows/runs/${workflow_run_id}/steps/${step_id}/reject`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ reason }),
        }
      );

      if (!response.ok) {
        queryClient.invalidateQueries({ queryKey: ['approvals'] });
        const error = await response.json();
        throw new Error(error.message || 'Failed to reject');
      }

      return response.json();
    },
    onSuccess: () => {
      setTimeout(() => {
        queryClient.invalidateQueries({ queryKey: ['approvals'] });
      }, 2000);
    },
  });
};

// Hold Step
export const useHoldStep = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({
      workflow_run_id,
      step_id,
      reason,
    }: {
      workflow_run_id: string;
      step_id: string;
      reason?: string;
    }) => {
      const response = await fetch(
        `/api/v1/workflows/runs/${workflow_run_id}/steps/${step_id}/hold`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ reason }),
        }
      );

      if (!response.ok) {
        const error = await response.json();
        throw new Error(error.message || 'Failed to hold');
      }

      return response.json();
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['approvals'] });
    },
  });
};

// Release Step
export const useReleaseStep = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async ({
      workflow_run_id,
      step_id,
      comment,
    }: {
      workflow_run_id: string;
      step_id: string;
      comment?: string;
    }) => {
      const response = await fetch(
        `/api/v1/workflows/runs/${workflow_run_id}/steps/${step_id}/release`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ comment }),
        }
      );

      if (!response.ok) {
        const error = await response.json();
        throw new Error(error.message || 'Failed to release');
      }

      return response.json();
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['approvals'] });
    },
  });
};
```

---

## Complete Approval Component Example

```typescript
// components/ApprovalList.tsx
import { useApprovalList, useApproveStep, useRejectStep, useHoldStep } from '@/hooks';
import { Button, Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from '@synteraiq/design-system';
import { useState } from 'react';
import { toast } from 'sonner';

export const ApprovalList = () => {
  const { data: approvals, isLoading } = useApprovalList(true); // my_approvals=true
  const approveStep = useApproveStep();
  const rejectStep = useRejectStep();
  const holdStep = useHoldStep();

  const [selectedApproval, setSelectedApproval] = useState<ApprovalItem | null>(null);
  const [action, setAction] = useState<'approve' | 'reject' | 'hold' | null>(null);
  const [comment, setComment] = useState('');

  if (isLoading) return <div>Loading approvals...</div>;

  const handleAction = async () => {
    if (!selectedApproval) return;

    const params = {
      workflow_run_id: selectedApproval.workflow.workflow_run_id,
      step_id: selectedApproval.workflow.current_step_id,
    };

    try {
      switch (action) {
        case 'approve':
          await approveStep.mutateAsync({ ...params, comment });
          toast.success('Approval sent successfully!');
          break;
        case 'reject':
          if (!comment.trim()) {
            toast.error('Rejection reason is required');
            return;
          }
          await rejectStep.mutateAsync({ ...params, reason: comment });
          toast.success('Rejection sent successfully!');
          break;
        case 'hold':
          await holdStep.mutateAsync({ ...params, reason: comment });
          toast.success('Put on hold successfully!');
          break;
      }
      
      setAction(null);
      setComment('');
      setSelectedApproval(null);
    } catch (error: any) {
      toast.error(error.message);
    }
  };

  return (
    <div className="space-y-4">
      <h2 className="text-2xl font-bold">My Approvals</h2>
      
      {approvals?.items.map((approval) => (
        <div key={approval.workflow.workflow_run_id} className="border rounded-lg p-4">
          {/* Proposal Info */}
          <div className="mb-4">
            <h3 className="font-semibold">{approval.proposal.name}</h3>
            <p className="text-sm text-gray-600">
              {approval.proposal.proposal_no} • {approval.proposal.department_name}
            </p>
            <p className="text-lg font-bold">{approval.proposal.amount_display}</p>
            <p className="text-sm">{approval.proposal.description}</p>
          </div>

          {/* Workflow Progress */}
          <div className="mb-4">
            <div className="flex items-center justify-between text-sm">
              <span>{approval.workflow.current_step_name}</span>
              <span>{approval.workflow.progress_percentage}%</span>
            </div>
            <div className="h-2 bg-gray-200 rounded-full mt-1">
              <div
                className="h-full bg-blue-500 rounded-full"
                style={{ width: `${approval.workflow.progress_percentage}%` }}
              />
            </div>
            <p className="text-xs text-gray-500 mt-1">
              Step {approval.workflow.completed_steps} of {approval.workflow.total_steps}
            </p>
          </div>

          {/* Actions */}
          <div className="flex gap-2">
            <Button
              onClick={() => {
                setSelectedApproval(approval);
                setAction('approve');
              }}
              loading={approveStep.isPending}
            >
              Approve
            </Button>
            
            <Button
              variant="destructive"
              onClick={() => {
                setSelectedApproval(approval);
                setAction('reject');
              }}
              loading={rejectStep.isPending}
            >
              Reject
            </Button>
            
            <Button
              variant="outline"
              onClick={() => {
                setSelectedApproval(approval);
                setAction('hold');
              }}
              loading={holdStep.isPending}
            >
              Hold
            </Button>
          </div>
        </div>
      ))}

      {/* Action Dialog */}
      <Dialog open={action !== null} onOpenChange={() => setAction(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              {action === 'approve' && 'Approve Proposal'}
              {action === 'reject' && 'Reject Proposal'}
              {action === 'hold' && 'Put On Hold'}
            </DialogTitle>
          </DialogHeader>
          
          <div className="space-y-4">
            <p>
              Proposal: {selectedApproval?.proposal.proposal_no}
            </p>
            <p>
              Current Step: {selectedApproval?.workflow.current_step_name}
            </p>
            
            <textarea
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              placeholder={
                action === 'approve'
                  ? 'Add approval comment (optional)'
                  : action === 'reject'
                  ? 'Rejection reason (required)'
                  : 'Hold reason (optional)'
              }
              className="w-full p-2 border rounded"
              rows={4}
            />
          </div>
          
          <DialogFooter>
            <Button variant="outline" onClick={() => setAction(null)}>
              Cancel
            </Button>
            <Button
              onClick={handleAction}
              variant={action === 'reject' ? 'destructive' : 'default'}
              loading={approveStep.isPending || rejectStep.isPending || holdStep.isPending}
              disabled={action === 'reject' && !comment.trim()}
            >
              {action === 'approve' && 'Approve'}
              {action === 'reject' && 'Reject'}
              {action === 'hold' && 'Put On Hold'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
};
```

---

## Key Points for Frontend Team

### 1. Extract IDs from Approval List Response
```typescript
// ✅ CORRECT: Use workflow_run_id and current_step_id from response
const approval = approvals.items[0];
const workflowRunId = approval.workflow.workflow_run_id;  // Use in path
const stepId = approval.workflow.current_step_id;         // Use in body

// ❌ WRONG: Don't use proposal.id
const proposalId = approval.proposal.id;  // Wrong! Not used in approve call
```

### 2. Use Workflow Endpoints (Not CapEx Endpoints)
```typescript
// ✅ CORRECT: Generic workflow endpoints
POST /api/v1/workflows/runs/{workflow_run_id}/steps/{step_id}/approve

// ❌ WRONG: No CapEx-specific approve endpoint
POST /api/v1/playbooks/capex/approvals/{id}/approve  // Doesn't exist!
```

### 3. Always Include step_id
```typescript
// ✅ CORRECT: Explicit step_id from list response
{
  workflow_run_id: "...",
  step_id: approval.workflow.current_step_id,  // Explicit!
  comment: "..."
}

// ❌ WRONG: No step_id (will fail)
{
  workflow_run_id: "...",
  comment: "..."
}
```

### 4. Handle Optimistic Updates
```typescript
// ✅ CORRECT: Optimistic update + verification
1. Update UI immediately (optimistic)
2. Send API request
3. If fails, rollback immediately
4. If succeeds, verify after 2 seconds

// ❌ WRONG: Wait for response before updating UI
1. Send API request
2. Wait for response
3. Then update UI  // Slow UX!
```

### 5. Request Body Fields
```typescript
// Approve
{ "comment": "optional approval comment" }

// Reject
{ "reason": "rejection reason (recommended)" }

// Hold
{ "reason": "hold reason (recommended)" }

// Release
{ "comment": "optional release comment" }
```

---

## Error Handling

### Common Errors
```typescript
// 1. Step not found
{
  "success": false,
  "message": "Step 'approval_step_1' not found in workflow",
  "errors": ["STEP_NOT_FOUND"]
}

// 2. Not authorized
{
  "success": false,
  "message": "You are not assigned to this step",
  "errors": ["UNAUTHORIZED_APPROVAL"]
}

// 3. Step already completed
{
  "success": false,
  "message": "Step is not approvable (status: completed)",
  "errors": ["STEP_NOT_APPROVABLE"],
  "metadata": { "current_status": "completed" }
}

// 4. Temporal signal failed
{
  "success": false,
  "message": "Failed to send approval signal",
  "errors": ["SIGNAL_FAILED"],
  "metadata": { "error": "..." }
}
```

### Error Handling Code
```typescript
try {
  await approveStep.mutateAsync({ workflow_run_id, step_id, comment });
  toast.success('Approved!');
} catch (error: any) {
  // Parse error message
  if (error.message.includes('not assigned')) {
    toast.error('You are not authorized to approve this step');
  } else if (error.message.includes('not found')) {
    toast.error('Step not found - it may have already been processed');
  } else if (error.message.includes('not approvable')) {
    toast.error('This step cannot be approved anymore');
    queryClient.invalidateQueries({ queryKey: ['approvals'] });
  } else {
    toast.error('Failed to approve: ' + error.message);
  }
}
```

---

## Testing Checklist

### For Each Action (Approve, Reject, Hold, Release)

```
□ API call succeeds (200 OK)
□ Response has correct structure
□ Optimistic UI update works
□ Error rollback works (network failure)
□ Error rollback works (RBAC denial)
□ Error rollback works (already completed)
□ Verification refresh after 2s works
□ Toast notifications show correctly
□ Loading states work
□ Button disabled states work
```

---

## Migration from Old Endpoints

### If you were using old CapEx endpoints:

**OLD (Deprecated):**
```typescript
// ❌ These endpoints no longer exist
POST /api/v1/playbooks/capex/approvals/{workflow_run_id}/approve
POST /api/v1/playbooks/capex/approvals/{workflow_run_id}/reject
POST /api/v1/playbooks/capex/approvals/{workflow_run_id}/hold
POST /api/v1/playbooks/capex/approvals/{workflow_run_id}/release

// Request body (old)
{
  "step_id": "...",  // Was in body
  "comment": "..."
}
```

**NEW (Use These):**
```typescript
// ✅ Use generic workflow endpoints instead
POST /api/v1/workflows/runs/{workflow_run_id}/steps/{step_id}/approve
POST /api/v1/workflows/runs/{workflow_run_id}/steps/{step_id}/reject
POST /api/v1/workflows/runs/{workflow_run_id}/steps/{step_id}/hold
POST /api/v1/workflows/runs/{workflow_run_id}/steps/{step_id}/release

// Request body (new)
{
  "comment": "..."  // step_id is in path now!
}
```

**Migration Steps:**
1. Change endpoint path: Add `/steps/{step_id}` before action
2. Move `step_id` from request body to path parameter
3. Use workflow_run_id and current_step_id from list response
4. Update TypeScript types to match new response format

---

## Summary

### What Changed
- ✅ Approval list returns structured data: `{ proposal, workflow }`
- ✅ Actions use generic workflow endpoints (not CapEx-specific)
- ✅ `step_id` is now in URL path (not request body)
- ✅ All actions work for all entity types

### What Frontend Needs to Do
1. Extract `workflow.workflow_run_id` and `workflow.current_step_id` from list
2. Call workflow endpoints (not CapEx endpoints)
3. Pass `step_id` in URL path
4. Implement optimistic updates with 2-second verification
5. Handle structured response format

### Benefits for Frontend
- ✅ Faster UX (optimistic updates)
- ✅ Clearer data structure (proposal vs workflow separation)
- ✅ Consistent across all playbooks (same code for PO, Invoice, etc.)
- ✅ Better error handling (explicit error codes)

---

**Ready to integrate!** 🚀

