# Proposal Immutability & Locking Strategy

**Date:** October 29, 2024  
**Purpose:** Complete locking strategy for CapEx proposals with cross-utilization

---

## 🔒 Current Locking Implementation

### LockedMixin (Existing)

`CapExProposal` already inherits from `LockedMixin`:

```python
class CapExProposal(BaseEntity, WorkspaceEntityMixin, LockedMixin):
    # Fields that CAN be modified even when locked (by system/workflow)
    __allowed_when_locked__ = [
        'status', 
        'workflow_state', 
        'workflow_run_id',
        'approved_by', 
        'approved_at', 
        'approval_notes', 
        'rejection_reason'
    ]
    
    # From LockedMixin:
    is_locked: Boolean = False
    locked_at: DateTime
    locked_by: UUID
    lock_reason: String
```

### Current Check Constraints:
```sql
-- Draft proposals cannot be locked
CHECK (status = 'draft' AND is_locked = false) 
  OR (status != 'draft')

-- Approved/Cancelled proposals must be locked
CHECK (status IN ('approved', 'cancelled') AND is_locked = true) 
  OR (status NOT IN ('approved', 'cancelled'))
```

---

## 🎯 Complete Locking Strategy for Cross-Util

### Lifecycle States & Locking:

```
┌─────────────────────────────────────────────────────────┐
│ STATE 1: DRAFT                                          │
├─────────────────────────────────────────────────────────┤
│ is_locked: FALSE                                        │
│ Editable: ALL fields                                    │
│                                                          │
│ User can:                                               │
│ ✓ Edit name, description, amount                       │
│ ✓ Change cross_util_type                               │
│ ✓ Add/remove/edit cross_util_initiator_selections      │
│ ✓ Delete proposal                                      │
└─────────────────────────────────────────────────────────┘
                     ↓ Submit for Approval
┌─────────────────────────────────────────────────────────┐
│ STATE 2: SUBMITTED / PENDING_APPROVAL                   │
├─────────────────────────────────────────────────────────┤
│ is_locked: TRUE ← LOCKED ON SUBMISSION                 │
│ Editable: ONLY __allowed_when_locked__ fields          │
│                                                          │
│ User CANNOT:                                            │
│ ✗ Edit name, description, amount                       │
│ ✗ Change cross_util_type                               │
│ ✗ Edit cross_util_initiator_selections ← IMMUTABLE!    │
│ ✗ Delete proposal                                      │
│                                                          │
│ System CAN (via workflow):                             │
│ ✓ Update status                                         │
│ ✓ Update workflow_state                                │
│ ✓ Set approved_by, approved_at                         │
└─────────────────────────────────────────────────────────┘
                     ↓ Approved
┌─────────────────────────────────────────────────────────┐
│ STATE 3: APPROVED                                       │
├─────────────────────────────────────────────────────────┤
│ is_locked: TRUE (PERMANENTLY)                          │
│ Editable: NONE (except workflow fields)                │
│                                                          │
│ Complete audit trail preserved                          │
└─────────────────────────────────────────────────────────┘
                     ↓ If Rejected
┌─────────────────────────────────────────────────────────┐
│ STATE 4: REJECTED (Optional: Can Revise)               │
├─────────────────────────────────────────────────────────┤
│ is_locked: TRUE or FALSE (configurable)                │
│                                                          │
│ Option A: Unlock for revision                          │
│   → User can edit and resubmit                         │
│   → Increment submission_count                         │
│                                                          │
│ Option B: Keep locked (no revision)                    │
│   → User must create new proposal                      │
└─────────────────────────────────────────────────────────┘
```

---

## 🔧 Enhanced Locking Implementation

### 1. Update `__allowed_when_locked__` for Cross-Util

```python
class CapExProposal(BaseEntity, WorkspaceEntityMixin, LockedMixin):
    
    # Fields that can be modified even when locked (by system/workflow)
    __allowed_when_locked__ = [
        # Workflow Status Fields (System Updates)
        'status', 
        'workflow_state', 
        'workflow_run_id',
        'workflow_definition_id',  # ← Add this
        
        # Approval Fields (System Updates)
        'approved_by', 
        'approved_at', 
        'approval_notes', 
        'rejection_reason',
        'submitted_by',  # ← Add this (if not set)
        'submitted_at',  # ← Add this
        'submission_count',  # ← Add this
        
        # Lock Management (System Updates)
        'is_locked',
        'locked_at',
        'locked_by',
        'lock_reason',
    ]
    
    # ❌ NEVER ALLOWED WHEN LOCKED:
    # - name
    # - description
    # - amount
    # - department_id
    # - aop_project_id
    # - cross_util_type ← IMMUTABLE AFTER SUBMISSION
    # - cross_util_initiator_selections ← IMMUTABLE AFTER SUBMISSION
    # - cost_breakdown
    # - priority
    # - justification
```

### 2. Auto-Lock on Submission

```python
class ProposalService:
    
    async def submit_proposal(
        self,
        proposal_id: UUID,
        submitted_by: UUID,
        notes: Optional[str] = None
    ) -> ServiceResult:
        """Submit proposal for approval"""
        
        proposal = await self.proposal_repo.get_by_id(proposal_id)
        
        # Validate can submit
        if proposal.status != 'draft':
            raise ValidationError("Can only submit draft proposals")
        
        if proposal.is_locked:
            raise ValidationError("Proposal is already locked")
        
        # LOCK THE PROPOSAL
        proposal.lock(
            user_id=submitted_by,
            reason="Submitted for approval - proposal is now immutable"
        )
        
        # Update submission fields (allowed when locked)
        proposal.status = 'submitted'
        proposal.submitted_by = submitted_by
        proposal.submitted_at = datetime.now()
        proposal.submission_count += 1
        
        # Freeze cross-util selections (already immutable via lock)
        logger.info(
            f"Proposal {proposal.proposal_no} locked and submitted\n"
            f"  Cross-util type: {proposal.cross_util_type}\n"
            f"  Initiator selections: {len(proposal.cross_util_initiator_selections or [])}\n"
            f"  ⚠️  These selections are now IMMUTABLE"
        )
        
        await self.session.flush()
        
        return ServiceResult.success_result({
            'proposal_id': str(proposal_id),
            'is_locked': True,
            'status': 'submitted'
        })
```

### 3. Rejection Handling (Unlock Option)

```python
class ProposalService:
    
    async def reject_proposal(
        self,
        proposal_id: UUID,
        rejected_by: UUID,
        reason: str,
        allow_revision: bool = True  # ← Configurable
    ) -> ServiceResult:
        """Reject proposal"""
        
        proposal = await self.proposal_repo.get_by_id(proposal_id)
        
        # Update status (allowed when locked)
        proposal.status = 'rejected'
        proposal.rejection_reason = reason
        
        # Option: Unlock for revision
        if allow_revision:
            proposal.unlock(
                user_id=rejected_by,
                force=True  # Admin/approver can force unlock
            )
            
            # Reset to draft for re-editing
            proposal.status = 'draft'
            
            logger.info(
                f"Proposal {proposal.proposal_no} rejected and UNLOCKED\n"
                f"  User can now revise and resubmit\n"
                f"  ⚠️  cross_util_initiator_selections can be changed"
            )
        else:
            # Keep locked - no revision allowed
            logger.info(
                f"Proposal {proposal.proposal_no} rejected and LOCKED\n"
                f"  User must create new proposal"
            )
        
        await self.session.flush()
        
        return ServiceResult.success_result({
            'proposal_id': str(proposal_id),
            'is_locked': not allow_revision,
            'status': proposal.status
        })
```

---

## 🎨 UI Locking Indicators

### FormProposal Component:

```typescript
// FormProposal.tsx

const FormProposal = ({ proposalId }) => {
  const { data: proposal } = useFetchProposal(proposalId);
  
  // Check if proposal is locked
  const isLocked = proposal?.is_locked ?? false;
  const isEditable = proposal?.status === 'draft' && !isLocked;
  
  return (
    <Form>
      {/* Show lock indicator */}
      {isLocked && (
        <Alert variant="warning" className="mb-4">
          <LockIcon className="h-4 w-4" />
          <AlertTitle>Proposal Locked</AlertTitle>
          <AlertDescription>
            This proposal was submitted on {formatDate(proposal.submitted_at)} 
            and is now immutable. No edits can be made while in approval workflow.
          </AlertDescription>
          {proposal.lock_reason && (
            <div className="text-xs mt-1 text-gray-600">
              Reason: {proposal.lock_reason}
            </div>
          )}
        </Alert>
      )}
      
      {/* Disable all inputs if locked */}
      <Input 
        name="name"
        value={formData.name}
        onChange={handleChange}
        disabled={isLocked}  // ← Disabled when locked
      />
      
      <Input 
        name="amount"
        value={formData.amount}
        onChange={handleChange}
        disabled={isLocked}  // ← Disabled when locked
      />
      
      {/* Cross-util selections - especially important to disable */}
      <div className={isLocked ? 'opacity-50 cursor-not-allowed' : ''}>
        <Label>Cross-Utilization Type</Label>
        <RadioGroup
          value={formData.cross_util_type}
          onValueChange={handleCrossUtilTypeChange}
          disabled={isLocked}  // ← Disabled when locked
        >
          <RadioGroupItem value="internal">Internal</RadioGroupItem>
          <RadioGroupItem value="external">External</RadioGroupItem>
        </RadioGroup>
        
        {formData.cross_util_type === 'internal' && (
          <>
            <Button
              onClick={() => setShowInternalDialog(true)}
              disabled={isLocked}  // ← Disabled when locked
            >
              {isLocked ? 'View Selections (Locked)' : 'Select Projects'}
            </Button>
            
            {formData.cross_util_initiator_selections?.length > 0 && (
              <div className="mt-2 p-3 bg-blue-50 rounded border">
                <div className="flex items-center gap-2 mb-2">
                  {isLocked && <LockIcon className="h-3 w-3 text-gray-500" />}
                  <span className="text-sm font-semibold">
                    Initiator's Selections {isLocked && '(Immutable)'}
                  </span>
                </div>
                
                {formData.cross_util_initiator_selections.map(sel => (
                  <div key={sel.project_id} className="flex justify-between text-sm">
                    <span>{sel.project_name}</span>
                    <span>₹{sel.amount}L</span>
                  </div>
                ))}
                
                {isLocked && (
                  <p className="text-xs text-gray-500 mt-2">
                    These selections were locked when the proposal was submitted.
                    HOD can review and modify during approval if needed.
                  </p>
                )}
              </div>
            )}
          </>
        )}
      </div>
      
      {/* Show why user can't edit */}
      {isLocked && (
        <div className="mt-4 p-3 bg-gray-50 rounded text-sm text-gray-600">
          <strong>Why can't I edit?</strong>
          <ul className="list-disc ml-4 mt-1">
            <li>Proposal was submitted on {formatDate(proposal.submitted_at)}</li>
            <li>Currently in approval workflow</li>
            <li>Locked by: {proposal.locked_by_name}</li>
            <li>If rejected, you may be able to revise and resubmit</li>
          </ul>
        </div>
      )}
      
      {/* Only show submit button if editable */}
      {isEditable && (
        <Button type="submit">
          Submit for Approval
        </Button>
      )}
    </Form>
  );
};
```

---

## 📊 Database Constraints

### Current Constraints (Good!):
```sql
-- Enforces: Draft cannot be locked
CHECK (status = 'draft' AND is_locked = false) 
  OR (status != 'draft')

-- Enforces: Approved/Cancelled must be locked
CHECK (status IN ('approved', 'cancelled') AND is_locked = true) 
  OR (status NOT IN ('approved', 'cancelled'))
```

### Recommended Additional Constraint:
```sql
-- Enforce: Submitted proposals must be locked
ALTER TABLE capex_proposals 
  ADD CONSTRAINT ck_capex_submitted_locked
  CHECK (
    (status IN ('submitted', 'pending_approval') AND is_locked = true) 
    OR 
    (status NOT IN ('submitted', 'pending_approval'))
  );
```

---

## 🔄 Cross-Util Selection Immutability

### The Strategy:

1. **Before Submission (Draft):**
   ```
   is_locked = FALSE
   → User can freely edit cross_util_initiator_selections
   → Changes are saved to JSONB field
   → No CrossUtilizationAllocation records yet
   ```

2. **On Submission:**
   ```
   is_locked = TRUE
   → cross_util_initiator_selections becomes IMMUTABLE
   → System creates CrossUtilizationAllocation records from selections
   → These allocations can be versioned/modified by HOD/SPG
   ```

3. **During Approval:**
   ```
   is_locked = TRUE
   → Initiator cannot change proposal.cross_util_initiator_selections
   → HOD can modify CrossUtilizationAllocation records (different table!)
   → Original selections preserved in proposal for audit
   ```

### Why This Works:

```
Immutable Reference (proposal.cross_util_initiator_selections)
└── "What did the initiator originally request?"
    └── Frozen on submission via is_locked = TRUE

Mutable Allocations (CrossUtilizationAllocation table)
└── "What is currently allocated?"
    └── Can be modified by HOD/SPG
    └── Versioned with history
```

---

## ✅ Complete Checklist

### CapExProposal Entity:
- [x] Has `LockedMixin`
- [x] Has `is_locked` field
- [x] Has `__allowed_when_locked__` list
- [ ] **TODO:** Update `__allowed_when_locked__` to include submission fields
- [ ] **TODO:** Add constraint for submitted proposals must be locked

### ProposalService:
- [ ] **TODO:** Auto-lock on submission
- [ ] **TODO:** Validate cannot edit when locked
- [ ] **TODO:** Handle rejection unlock (configurable)

### UI Components:
- [ ] **TODO:** Show lock indicator
- [ ] **TODO:** Disable inputs when locked
- [ ] **TODO:** Show why locked and by whom
- [ ] **TODO:** Special indicator for cross_util_initiator_selections immutability

### Database:
- [ ] **TODO:** Add constraint: submitted proposals must be locked
- [x] Existing constraints for draft/approved

---

## 🎯 Implementation Priority

### PR #1: Entity & Service Updates (2 hours)
```python
# 1. Update __allowed_when_locked__ in CapExProposal
# 2. Add auto-lock logic in ProposalService.submit_proposal()
# 3. Add rejection unlock logic
# 4. Add database constraint
```

### PR #2: UI Updates (1 hour)
```typescript
// 1. Show lock indicator in FormProposal
// 2. Disable inputs when locked
// 3. Add explanatory messages
```

---

## 💡 Key Benefits

1. ✅ **Audit Trail:** Original selections preserved via is_locked
2. ✅ **Flexibility:** HOD can still modify allocations (different table)
3. ✅ **Security:** Initiator cannot change proposal after submission
4. ✅ **Compliance:** Complete immutability for approved proposals
5. ✅ **UX:** Clear visual indicators of what's locked and why

---

**Summary:** Leverage existing `LockedMixin`, make `cross_util_initiator_selections` immutable via `is_locked=TRUE` on submission, and allow HOD/SPG to modify allocations in the separate `CrossUtilizationAllocation` table with versioning.

**This gives us both immutability (audit) and flexibility (workflow changes)!** ✅

