# Approval UI Integration Guide

## Current Implementation: Hybrid Approach (Optimistic + Verification)

### Overview

Approval flow uses **optimistic UI updates** with delayed verification.
This provides fast UX while ensuring eventual consistency.

---

## Frontend Integration (Current - Option 4)

### Step 1: Get Approval List

```typescript
GET /api/v1/playbooks/capex/approvals/search?my_approvals=true

Response:
{
  "items": [
    {
      "proposal": {
        "id": "proposal-123",
        "proposal_no": "IT-2025-001",
        "amount_display": "₹15.0L",
        "status": "pending_approval",
        ... // 50+ enriched fields
      },
      "workflow": {
        "workflow_run_id": "workflow-456",      // ← Use in POST path
        "current_step_id": "approval_step_1",   // ← Use in POST body
        "current_step_name": "Level 1: HOD",
        "progress_percentage": 33,
        "total_steps": 3,
        "completed_steps": 1
      }
    }
  ]
}
```

### Step 2: Approve with Optimistic Update

```typescript
const handleApprove = async (approval: ApprovalItem, comment: string) => {
  // 1. OPTIMISTIC UPDATE (instant feedback)
  // ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  const previousState = { ...approval };

  // Update UI immediately (before API call)
  updateApprovalInList(approval.workflow.workflow_run_id, {
    workflow: {
      ...approval.workflow,
      progress_percentage: calculateNextProgress(approval),
      completed_steps: approval.workflow.completed_steps + 1,
      current_step_name: getNextStepName(approval)
    }
  });

  // Show success toast
  toast.success(`Approval sent for ${approval.proposal.proposal_no}`);

  try {
    // 2. SEND APPROVAL (Temporal-first)
    // ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    const result = await fetch(
      `/api/v1/playbooks/capex/approvals/${approval.workflow.workflow_run_id}/approve`,
      {
        method: 'POST',
        body: JSON.stringify({
          step_id: approval.workflow.current_step_id,  // Explicit!
          comment: comment
        })
      }
    );

    if (!result.ok) {
      // 3. ROLLBACK on error
      // ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
      updateApprovalInList(approval.workflow.workflow_run_id, previousState);
      toast.error("Failed to send approval");
      return;
    }

    // 4. VERIFY after 2 seconds (ensure consistency)
    // ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    setTimeout(async () => {
      await refreshApprovalList();  // Fetch actual state from server
    }, 2000);

  } catch (error) {
    // Rollback on network error
    updateApprovalInList(approval.workflow.workflow_run_id, previousState);
    toast.error("Network error - please try again");
  }
};
```

### Step 3: Reject with Optimistic Update

```typescript
const handleReject = async (approval: ApprovalItem, reason: string) => {
  // Similar to approve, but with "rejected" state
  const previousState = { ...approval };

  // Optimistic: Remove from "My Approvals" list
  removeFromApprovalList(approval.workflow.workflow_run_id);
  toast.success(`Rejection sent for ${approval.proposal.proposal_no}`);

  try {
    const result = await fetch(
      `/api/v1/playbooks/capex/approvals/${approval.workflow.workflow_run_id}/reject`,
      {
        method: 'POST',
        body: JSON.stringify({
          step_id: approval.workflow.current_step_id,
          reason: reason
        })
      }
    );

    if (!result.ok) {
      // Rollback: Add back to list
      addToApprovalList(previousState);
      toast.error("Failed to send rejection");
      return;
    }

    // Verify after 2 seconds
    setTimeout(async () => {
      await refreshApprovalList();
    }, 2000);

  } catch (error) {
    addToApprovalList(previousState);
    toast.error("Network error - please try again");
  }
};
```

---

## Why This Works

### Temporal Processing Time
```
User clicks "Approve"
  ↓
Signal sent to Temporal        (< 100ms)
  ↓
Workflow receives signal        (< 100ms)
  ↓
Activity updates database       (< 500ms)
  ↓
TOTAL: ~700ms (less than 1 second)
```

### User Experience Timeline
```
t=0ms:    User clicks "Approve"
          ↓ Optimistic update (instant!)
          ✅ UI shows "Approved" immediately

t=100ms:  Signal sent to Temporal
          ✅ Backend confirms signal received

t=700ms:  Activity updates database
          ✅ Approval actually processed

t=2000ms: Frontend refreshes list
          ✅ Verifies optimistic update was correct
```

### Edge Cases Handled
```
1. Network failure before signal sent:
   ❌ Rollback immediately

2. Signal fails to reach Temporal:
   ❌ API returns error → Rollback immediately

3. Activity fails (rare):
   ✅ Optimistic shows "approved"
   ✅ Refresh after 2s shows "still pending"
   ✅ User sees "Processing failed, try again"

4. Multiple users approve same step:
   ✅ First one wins (Temporal handles concurrency)
   ✅ Second gets "Step already approved" error
   ✅ UI rollback + error message
```

---

## Future: WebSocket Real-Time Updates

### When to Implement
- ✅ Workflow Builder (React Flow) is in UI
- ✅ Multiple users collaborate on approvals
- ✅ Real-time status updates are critical
- ✅ Complex workflows with many steps

### Architecture (Future)

```
┌─────────────────────────────────────────────────────────────┐
│ 1. User Approves                                             │
│    POST /approvals/{id}/approve                             │
└─────────────────────────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────────┐
│ 2. Temporal Activity Completes                              │
│    flow/temporal/activities/decision_handler.py             │
│                                                              │
│    async def handle_approval_decision_activity(...):        │
│        # Update database                                    │
│        proposal.status = "approved"                         │
│        session.commit()                                     │
│                                                              │
│        # Send WebSocket notification                        │
│        await notification_service.send_realtime_update({    │
│            "type": "approval_processed",                    │
│            "workflow_run_id": workflow_run_id,              │
│            "step_id": step_id,                              │
│            "status": "completed",                           │
│            "next_step_id": next_step_id,                    │
│            "progress_percentage": 66                        │
│        })                                                    │
└─────────────────────────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────────┐
│ 3. Frontend Receives WebSocket Event                        │
│    useWebSocket("approvals")                                │
│                                                              │
│    websocket.on("approval_processed", (data) => {           │
│        if (data.workflow_run_id === currentWorkflow) {      │
│            // Update UI with actual state                   │
│            updateWorkflowProgress(data);                    │
│            toast.success("Approval processed!");            │
│        }                                                     │
│    });                                                       │
└─────────────────────────────────────────────────────────────┘
```

### Implementation Plan (Future)

#### Backend Changes
```python
# 1. Notification Service
core_platform/services/notification/realtime_notification_service.py

class RealtimeNotificationService:
    async def send_workflow_update(
        self,
        workflow_run_id: UUID,
        event_type: str,  # "step_completed", "workflow_completed", etc.
        data: Dict[str, Any]
    ):
        # Send to WebSocket server
        await redis_pub_sub.publish(
            channel=f"workflow:{workflow_run_id}",
            message={"type": event_type, "data": data}
        )

# 2. Activity Integration
flow/temporal/activities/decision_handler.py

async def handle_approval_decision_activity(...):
    # Update database
    proposal.status = "approved"

    # Send real-time notification
    notification_service = RealtimeNotificationService()
    await notification_service.send_workflow_update(
        workflow_run_id=workflow_run_id,
        event_type="approval_processed",
        data={
            "step_id": step_id,
            "decision": "approved",
            "next_step": next_step_id,
            "progress": progress_percentage
        }
    )

# 3. WebSocket Endpoint
api_gateway/routers/websocket/approvals.py

@router.websocket("/ws/approvals/{workflow_run_id}")
async def approval_updates(
    websocket: WebSocket,
    workflow_run_id: str
):
    await websocket.accept()

    # Subscribe to Redis channel
    pubsub = redis_client.pubsub()
    await pubsub.subscribe(f"workflow:{workflow_run_id}")

    # Forward messages to client
    async for message in pubsub.listen():
        await websocket.send_json(message)
```

#### Frontend Changes
```typescript
// 1. WebSocket Hook
const useApprovalUpdates = (workflowRunId: string) => {
  const [updates, setUpdates] = useState([]);

  useEffect(() => {
    const ws = new WebSocket(
      `/ws/approvals/${workflowRunId}`
    );

    ws.onmessage = (event) => {
      const data = JSON.parse(event.data);

      if (data.type === "approval_processed") {
        // Update local state
        setUpdates(prev => [...prev, data]);

        // Refresh approval list
        queryClient.invalidateQueries(['approvals']);
      }
    };

    return () => ws.close();
  }, [workflowRunId]);

  return updates;
};

// 2. Approval Component
const ApprovalButton = ({ approval }) => {
  const [isProcessing, setIsProcessing] = useState(false);

  // Listen for real-time updates
  useApprovalUpdates(approval.workflow.workflow_run_id);

  const handleApprove = async () => {
    setIsProcessing(true);

    const result = await POST("/approvals/{id}/approve", {
      step_id: approval.workflow.current_step_id,
      comment: comment
    });

    if (!result.success) {
      setIsProcessing(false);
      toast.error(result.message);
    }

    // WebSocket will update UI when activity completes
    // No need for polling or manual refresh!
  };

  return (
    <Button
      onClick={handleApprove}
      loading={isProcessing}
    >
      {isProcessing ? "Processing..." : "Approve"}
    </Button>
  );
};
```

### Infrastructure Required (Future)
```yaml
# docker-compose.yml
services:
  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"

  websocket-server:
    build: .
    command: uvicorn api_gateway.main:app --ws
    depends_on:
      - redis
```

---

## Current Recommendation (MVP)

### Frontend Implementation
```typescript
// approvals/useApprovalActions.ts
export const useApprovalActions = () => {
  const queryClient = useQueryClient();

  const approve = async (
    workflowRunId: string,
    stepId: string,
    comment: string
  ) => {
    // 1. Optimistic update
    queryClient.setQueryData(['approvals'], (old) => {
      return old.map(item => {
        if (item.workflow.workflow_run_id === workflowRunId) {
          return {
            ...item,
            workflow: {
              ...item.workflow,
              completed_steps: item.workflow.completed_steps + 1,
              progress_percentage: calculateProgress(item.workflow.completed_steps + 1, item.workflow.total_steps)
            }
          };
        }
        return item;
      });
    });

    // 2. Send approval
    try {
      const result = await apiClient.post(
        `/playbooks/capex/approvals/${workflowRunId}/approve`,
        {
          step_id: stepId,
          comment: comment
        }
      );

      if (!result.success) {
        // Rollback optimistic update
        queryClient.invalidateQueries(['approvals']);
        throw new Error(result.message);
      }

      // 3. Verify after 2 seconds
      setTimeout(() => {
        queryClient.invalidateQueries(['approvals']);
      }, 2000);

      return result;

    } catch (error) {
      // Rollback on error
      queryClient.invalidateQueries(['approvals']);
      throw error;
    }
  };

  return { approve, reject };
};

// Usage in component
const ApprovalCard = ({ approval }) => {
  const { approve } = useApprovalActions();
  const [comment, setComment] = useState("");

  const handleApprove = async () => {
    try {
      await approve(
        approval.workflow.workflow_run_id,
        approval.workflow.current_step_id,
        comment
      );
      toast.success("Approval sent successfully!");
    } catch (error) {
      toast.error(error.message);
    }
  };

  return (
    <Button onClick={handleApprove}>
      Approve
    </Button>
  );
};
```

---

## Expected Timing (Current Implementation)

```
t=0ms:     User clicks "Approve"
           ↓ Optimistic UI update
           ✅ UI shows progress immediately

t=100ms:   POST /approvals/{id}/approve
           ✅ Signal sent to Temporal
           ✅ API returns success

t=700ms:   Temporal activity completes
           ✅ Database updated
           ✅ Step marked as completed
           ✅ Next step activated

t=2000ms:  Frontend refreshes list
           ✅ Fetches actual state
           ✅ Verifies optimistic update was correct
           ✅ If different, corrects UI
```

### User Experience
```
User's perspective:
  1. Click "Approve" → See progress immediately (optimistic)
  2. After 2 seconds → UI confirms or corrects (verification)
  3. Total perceived latency: ~0ms (instant!)
```

---

## Error Handling

### Scenario 1: Network Failure (Before Signal Sent)
```typescript
POST /approvals/{id}/approve → Network Error

Frontend:
  ✅ catch block executes immediately
  ✅ Rollback optimistic update
  ✅ Show error: "Network error - please try again"
  ✅ User can retry
```

### Scenario 2: Signal Failed (Backend Error)
```typescript
POST /approvals/{id}/approve → 500 Error

Backend:
  ❌ Temporal client failed to send signal
  ❌ Returns error (no DB changes)

Frontend:
  ✅ Rollback optimistic update
  ✅ Show error message from backend
  ✅ User can retry
```

### Scenario 3: Activity Failed (After Signal Sent)
```typescript
POST /approvals/{id}/approve → 200 Success

Temporal:
  ✅ Signal received
  ❌ Activity failed (e.g., DB constraint violation)
  ❌ Temporal retries activity

Frontend:
  ✅ Optimistic shows "approved"
  ✅ After 2s refresh: still shows "pending"
  ✅ User sees discrepancy
  ✅ Can check Temporal UI for details
```

### Scenario 4: Concurrent Approval (Two Users)
```typescript
User A and User B both approve same step

User A:
  POST /approvals/{id}/approve → 200 Success
  ✅ First to send signal
  ✅ Approval processed

User B (100ms later):
  POST /approvals/{id}/approve → 400 Error
  ❌ "Step already completed"
  ✅ Rollback optimistic update
  ✅ Refresh list shows User A approved
```

---

## Testing Checklist

### Manual Testing
```bash
# 1. Happy path
□ Create proposal
□ Submit proposal
□ Open approvals list
□ Click approve
□ Verify optimistic update (instant)
□ Wait 2 seconds
□ Verify refresh shows correct state

# 2. Rejection
□ Open approvals list
□ Click reject
□ Enter reason
□ Verify optimistic update (instant)
□ Wait 2 seconds
□ Verify refresh shows correct state

# 3. Error handling
□ Disconnect network
□ Click approve
□ Verify error message
□ Verify UI rolled back
□ Reconnect network
□ Retry approval
□ Verify success

# 4. Concurrent approval
□ Open same approval in two browser tabs
□ Click approve in both tabs (quickly)
□ Verify first one succeeds
□ Verify second one gets error
□ Verify UI in both tabs eventually consistent
```

---

## Future: WebSocket Implementation

### When to Implement
- ✅ Workflow Builder (React Flow) is in production
- ✅ Real-time collaboration is needed
- ✅ Multiple approvers work simultaneously
- ✅ Visual workflow updates in real-time

### Benefits of WebSocket (Future)
1. ✅ **Instant Updates** - No 2-second delay
2. ✅ **Multi-User** - All users see updates simultaneously
3. ✅ **Visual Workflow** - React Flow nodes update in real-time
4. ✅ **Better UX** - No optimistic rollbacks

### Implementation Checklist (Future)
```
Backend:
  □ Add Redis for pub/sub
  □ Create RealtimeNotificationService
  □ Update activities to send notifications
  □ Add WebSocket router
  □ Add WebSocket authentication

Frontend:
  □ Add WebSocket client library
  □ Create useWebSocket hook
  □ Update approval components
  □ Update React Flow integration
  □ Handle reconnection logic

Infrastructure:
  □ Deploy Redis
  □ Configure WebSocket server
  □ Add health checks
  □ Monitor connection count

Testing:
  □ Test WebSocket connection
  □ Test message delivery
  □ Test reconnection
  □ Test multiple users
  □ Load testing
```

### Reference Implementation
```
See: docs/architecture/WEBSOCKET_IMPLEMENTATION_PLAN.md (to be created)
```

---

## Summary

### Current (Optimistic + Verification)
```
✅ Implemented and ready
✅ Fast UX (instant feedback)
✅ Safe (verifies after 2s)
✅ Simple (no infrastructure changes)
✅ Good enough for MVP
```

### Future (WebSocket)
```
🔄 To be implemented when:
   - Workflow Builder in UI
   - Real-time collaboration needed
   - Complex workflows in production
```

---

**Current approach provides excellent UX with minimal complexity!** ✅
**WebSocket can be added later without breaking changes.** ✅

