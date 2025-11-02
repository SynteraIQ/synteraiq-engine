# Manual Deletion Guide - ApprovalService Validation Methods

## 🎯 Goal
Delete all validation methods that call private methods from other services.

## ⚠️ IMPORTANT: Delete from BOTTOM to TOP
This keeps line numbers accurate!

## 📋 Step-by-Step Deletion Checklist

### Method 1: _batch_check_visibility
**Line:** 698
**Delete from:** Line 698 (`async def _batch_check_visibility`)
**Delete to:** Line 739 (end of method, before next section comment)
**Size:** ~42 lines

### Method 2: _validate_user_can_release  
**Line:** 650
**Delete from:** Line 650 (`async def _validate_user_can_release`)
**Delete to:** Line 695 (end of method, before next section comment)
**Size:** ~46 lines

### Method 3: _validate_user_can_hold
**Line:** 606
**Delete from:** Line 606 (`async def _validate_user_can_hold`)
**Delete to:** Line 647 (end of method, blank line before next method)
**Size:** ~42 lines

### Method 4: _validate_user_can_reject
**Line:** 586
**Delete from:** Line 586 (`async def _validate_user_can_reject`)
**Delete to:** Line 604 (end of method, blank line before next method)
**Size:** ~19 lines

### Method 5: _validate_user_can_approve
**Line:** 443
**Delete from:** Line 443 (`async def _validate_user_can_approve`)
**Delete to:** Line 584 (end of method, blank line before next method)
**Size:** ~142 lines

### Method 6: _check_previous_steps_completed
**Line:** 378
**Delete from:** Line 378 (`async def _check_previous_steps_completed`)
**Delete to:** Line 441 (end of method, blank line before next method)
**Size:** ~64 lines

## 📝 How to Delete Each Method

1. **Ctrl+G** (or Cmd+G) → Type line number (e.g., "698")
2. **Select** from `async def _batch_check_visibility` to the blank line after the method
3. **Delete** the selection
4. **Save** the file
5. **Move to next method** (go to line 650)

## ✅ After All Deletions

### Expected Result:
- **Before:** 1,164 lines
- **After:** ~809 lines
- **Reduction:** ~355 lines (30% more reduction!)

### Then Fix These 2 Methods:

#### Fix hold_workflow (remove session.flush):
Find line: `await self.session.flush()` in `hold_workflow`
Delete that line

#### Fix release_workflow (remove session.flush):
Find line: `await self.session.flush()` in `release_workflow`  
Delete that line

### Also Fix list_user_approvals:
Find these two lines calling private methods:
```python
await self.proposal_service._get_proposals_for_approval_internal(...)
await self.proposal_service._get_proposals_by_status_internal(...)
```

Replace with calls to public ProposalService.list_proposals() method

## 🎯 Final Expected State
- **Lines:** ~800
- **Methods:** 11 (down from 17)
- **Zero direct DB access** ✅
- **Zero private method calls** ✅
- **Total reduction from original:** 70% (from 2,674 lines!)

## ⚡ Quick Checklist

Copy this and check off as you go:

```
[ ] Delete _batch_check_visibility (line 698)
[ ] Delete _validate_user_can_release (line 650)
[ ] Delete _validate_user_can_hold (line 606)
[ ] Delete _validate_user_can_reject (line 586)
[ ] Delete _validate_user_can_approve (line 443)
[ ] Delete _check_previous_steps_completed (line 378)
[ ] Remove await self.session.flush() from hold_workflow
[ ] Remove await self.session.flush() from release_workflow
[ ] Fix list_user_approvals (replace private calls)
```

Ready to start? Begin with **line 698** (bottom up)!
