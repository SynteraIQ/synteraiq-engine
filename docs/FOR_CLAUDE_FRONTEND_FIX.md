# For Claude (Frontend) - Critical 30-Minute Fix 🎨

**Date:** 2025-10-31  
**Time Needed:** 30 minutes  
**Impact:** Enables complete approval flow

---

## 🎯 The ONE Change Needed

**File:** `/Users/sudha/GMR/CapEX/synteraiq-ui/apps/admin/src/features/approvals/api/useApprovalsApi.ts`

**Method:** `useApprovalAction`

---

## 🔧 Current Code (WRONG):

```typescript
export const useApprovalAction = () => {
  const queryClient = useQueryClient();
  
  return useMutation({
    mutationFn: async ({ 
      approvalId, 
      action, 
      reason,
      comment,
    }) => {
      // ❌ OLD ENDPOINT - Doesn't trigger agent flow
      const response = await fetchClient(
        `/finance/capex/approvals/${approvalId}/${action}`,
        {
          method: 'POST',
          body: JSON.stringify({ reason }),
        }
      );
      
      return response.json();
    },
  });
};
```

---

## ✅ New Code (CORRECT):

```typescript
export const useApprovalAction = () => {
  const queryClient = useQueryClient();
  
  return useMutation({
    mutationFn: async ({ 
      approvalId,  // Keep for backward compatibility
      workflow_run_id,  // 🆕 NEW - From approval object
      step_id,          // 🆕 NEW - From approval object
      action,           // 'approve' or 'reject'
      reason,
      comment,
    }: {
      approvalId: string;
      workflow_run_id: string;  // 🆕 Required
      step_id: string;           // 🆕 Required
      action: 'approve' | 'reject' | 'hold' | 'release';
      reason?: string;
      comment?: string;
    }) => {
      
      // ✅ NEW: Use Temporal signal endpoint
      const response = await fetchClient(
        `/workflows/${workflow_run_id}/signal/approval`,
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({
            step_id: step_id,
            decision: action === 'approve' ? 'approved' : 'rejected',
            comment: comment || reason || ''
          }),
        }
      );
      
      if (!response.ok) {
        const error = await parseErrorResponse(
          response, 
          `Failed to ${action} approval`
        );
        throw error;
      }
      
      return response.json();
    },
    
    onSuccess: (data, variables) => {
      // Invalidate queries
      queryClient.invalidateQueries({ queryKey: ['approvals'] });
      queryClient.invalidateQueries({ 
        queryKey: ['workflow', 'detail', variables.workflow_run_id] 
      });
    },
  });
};
```

---

## 📝 Update Call Sites

**Where `useApprovalAction` is called:**

### File: `src/providers/ApprovalIQContext.tsx`

```typescript
// BEFORE:
await executeApprovalAction({
  approvalId: approval.id,
  action,
  reason: 'Approved',
});

// AFTER:
await executeApprovalAction({
  approvalId: approval.id,
  workflow_run_id: approval.workflow_run_id,  // 🆕 ADD
  step_id: approval.step_id,                    // 🆕 ADD
  action,
  reason: 'Approved',
});
```

---

## 🔍 Verify Approval Type Has New Fields

**File:** `/Users/sudha/GMR/CapEX/synteraiq-ui/apps/admin/types/approval.ts`

**Add to Approval interface:**

```typescript
export interface Approval {
  id: string;
  title: string;
  status: string;
  entity_type: string;
  entity_id: string;
  
  // 🆕 ADD THESE:
  workflow_run_id: string;  // Backend now returns this
  step_id: string;           // Backend now returns this
  
  // Existing fields...
  requested_at: string;
  requester_name: string;
  priority: string;
  timeout_at?: string;
}
```

---

## 🧪 Testing

### Test the Fix:

1. **Get pending approvals**
   ```bash
   GET /api/v1/workflows/approvals/pending
   ```
   
   **Verify response includes:**
   ```json
   {
     "items": [
       {
         "approval_request_id": "uuid",
         "workflow_run_id": "uuid",  // ✅ Check present
         "step_id": "approval_level_1",  // ✅ Check present
         ...
       }
     ]
   }
   ```

2. **Click Approve button**
   - Check browser network tab
   - Should see: `POST /api/v1/workflows/{uuid}/signal/approval`
   - Should NOT see: `/finance/capex/approvals/`

3. **Check backend logs**
   ```bash
   tail -f logs/temporal_worker.log
   ```
   
   **Should see:**
   ```
   🎯 HANDLING APPROVAL DECISION
   Entity Type: CapExProposal
   Main proposal approval processed
   Budget allocated: ₹500,000.00
   ✅ Approval decision handled successfully
   ```

---

## 📊 Files to Change Summary

| File | Location | Change | Time |
|------|----------|--------|------|
| `useApprovalsApi.ts` | synteraiq-ui/apps/admin/src/features/approvals/api/ | Update endpoint | 15 min |
| `approval.ts` | synteraiq-ui/apps/admin/types/ | Add fields to type | 5 min |
| `ApprovalIQContext.tsx` | synteraiq-ui/apps/admin/src/providers/ | Pass new params | 10 min |

**Total: 30 minutes**

---

## ✅ Success Criteria

After this fix:

1. ✅ Approvals page loads
2. ✅ Click "Approve" button
3. ✅ Signal sent to `/workflows/{id}/signal/approval`
4. ✅ Temporal receives signal
5. ✅ `handle_approval_decision_activity` executes
6. ✅ Budget allocated
7. ✅ Proposal status updated
8. ✅ Audit trail created
9. ✅ Next step activated

**Complete production approval flow!** 🎉

---

## 🚀 Quick Start

1. Open `useApprovalsApi.ts`
2. Find `useApprovalAction`
3. Replace endpoint URL
4. Add workflow_run_id and step_id params
5. Update type definition
6. Update call sites
7. Test!

**That's it!** 30 minutes = Production ready! ✅

