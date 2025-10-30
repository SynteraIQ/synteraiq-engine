# Weekend Production Delivery Checklist

**Deadline:** This Weekend
**Status:** Demo successful ✅ → Production deployment 🚀
**Goal:** Fully functional CapEx system with cross-utilization

---

## 🏗️ Architecture Patterns (MUST FOLLOW)

### 1. ServiceResult Pattern

**ALL service methods called via ServiceHandler MUST return ServiceResult:**

```python
# ✅ CORRECT
class MyService:
    async def do_something(self, param: str) -> MyEntity:
        # Business logic
        result = await self.repo.create(param)
        return result  # ServiceHandler wraps this automatically

# ServiceHandler automatically wraps return value in ServiceResult
```

**Service methods return entities/data directly. ServiceHandler wraps them.**

### 2. Audit Trail Pattern

**ALL critical operations MUST create audit records:**

```python
# For budget movements
movement = CapExBudgetMovement(
    id=uuid4(),
    proposal_id=proposal_id,
    movement_type='reserve',  # reserve, release, transfer, allocate
    from_entity_type='BudgetAllocation',
    from_entity_id=budget_id,
    to_entity_type='CapExProposal',
    to_entity_id=proposal_id,
    amount=amount,
    before_allocated=budget.allocated_amount,
    after_allocated=budget.allocated_amount + amount,
    cross_util_request_id=cross_util_request_id,  # if applicable
    performed_by=user_id,
    reason="Budget reserved for pending proposal",
    context={
        "ip_address": request.client.host,
        "user_agent": request.headers.get("user-agent"),
        "proposal_no": proposal.proposal_no
    }
)
session.add(movement)
```

**Why:** Complete audit trail for budget tracking across the whole AOP!

### 3. Verbose Logging Pattern

**ALL critical operations MUST have comprehensive logging:**

```python
logger.info(
    f"═══════════════════════════════════════════════════════════\n"
    f"💰 BUDGET OPERATION\n"
    f"═══════════════════════════════════════════════════════════\n"
    f"Operation: Reserve Budget\n"
    f"Proposal: {proposal.proposal_no}\n"
    f"Amount: ₹{amount:,.2f}\n"
    f"Budget ID: {budget_id}\n"
    f"User: {user_id}\n"
    f"═══════════════════════════════════════════════════════════"
)

# Then do operation

logger.info(
    f"  ✓ Budget reserved successfully\n"
    f"    Reservation ID: {reservation.id}\n"
    f"    Before: ₹{before_reserved:,.2f}\n"
    f"    After: ₹{after_reserved:,.2f}"
)
```

**Why:** Easy debugging in production, customer can see what happened!

### 4. Clean Architecture (STRICT!)

**Router → ServiceHandler → Service → Repository → Database**

```python
# ✅ ROUTER ONLY DOES:
@router.post("/resource")
async def create_resource(
    request_body: ResourceCreate,
    _: bool = Depends(PermissionChecker("resource.create")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    handler = ServiceHandler(session, current_user)
    
    # ONLY call service via handler
    service_result = await handler.execute_service(
        service_class=ResourceService,
        method_name="create_resource",
        **request_body.model_dump()
    )
    
    if not service_result.success:
        handler.error_response(message=service_result.message)
    
    return handler.success_response(data=service_result.data)
```

**❌ ROUTER NEVER:**
- Imports Entity classes
- Imports Repository classes  
- Calls `session.execute()` or `session.commit()`
- Does business logic
- Does database queries

**See:** `docs/ARCHITECTURE_RULES.md` for complete guide

### 5. Transaction Management

**ServiceHandler manages ALL transactions automatically:**

```python
# In service method:
async def create_something(self, name: str):
    # Do operations
    item = await self.repo.create(name=name)
    
    # Do more operations
    await self.other_service.notify(item.id)
    
    # NO session.commit() needed!
    # ServiceHandler commits if this returns successfully
    # ServiceHandler rollsback if this raises exception
    
    return item
```

**Why:** Consistent transaction boundaries, no partial commits!

---

## 🎯 Critical Path (Must Complete)

### Day 1 (Today - Backend)

#### 1. Database Verification [15 min]
```bash
cd /Users/sudha/GMR/CapEX/synteraiq-engine

# Verify migrations applied
psql your_database << EOF
-- All migrations applied?
SELECT version_num FROM alembic_version ORDER BY version_num DESC LIMIT 5;

-- Budget tracking tables exist?
\dt budget_reservations
\dt capex_budget_movements

-- Cross-util fields added?
SELECT column_name, data_type 
FROM information_schema.columns 
WHERE table_name = 'cross_utilization_requests' 
  AND column_name LIKE '%initiator_hod%';

SELECT column_name, data_type 
FROM information_schema.columns 
WHERE table_name = 'cross_utilization_allocations' 
  AND column_name LIKE '%donor%';
EOF
```

**Expected:** All tables exist, all fields present

**Note:** Budget allocations will be created on-the-fly (temporary fix is safe)

#### 2. Create Approval Matrix [15 min]
```bash
# Use the Python script (easiest)
cd /Users/sudha/GMR/CapEX/synteraiq-engine
python scripts/setup_approval_matrix.py
```

**Or SQL (from APPROVAL_MATRIX_SETUP_GUIDE.md):**
- Get account_id, workspace_id, playbook_id
- Run INSERT statement
- Verify: `SELECT id, name FROM approval_matrices WHERE is_active = true;`

#### 3. Database Verification [10 min]
```sql
-- 1. All migrations applied?
SELECT version_num FROM alembic_version;

-- 2. Budget tracking tables exist?
\dt budget_reservations
\dt capex_budget_movements

-- 3. Cross-util fields exist?
\d cross_utilization_requests
-- Should see: approved_by_initiator_hod, total_reserved

\d cross_utilization_allocations
-- Should see: donor_department_id, approved_by_donor_hod

-- 4. Budget allocations initialized?
SELECT COUNT(*) FROM budget_allocations
WHERE entity_type = 'Project' AND fiscal_year = 2025;
-- Should match AOP project count

-- 5. Sample budget allocation details
SELECT
    ba.id,
    ba.total_budget,
    ba.allocated_amount,
    ba.reserved,
    ba.available_budget
FROM budget_allocations ba
LIMIT 5;
```

#### 4. Backend Testing [1 hour]
```bash
# Start backend
cd /Users/sudha/GMR/CapEX/synteraiq-engine
python run_api_gateway.py

# Test endpoints (use Postman or curl)

# 1. Create proposal with cross-util
curl -X POST http://localhost:8000/api/v1/finance/capex/proposals \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Test Proposal",
    "amount": 10000000,
    "cross_util_type": "internal",
    "cross_util_initiator_selections": [...]
  }'

# 2. Get cross-util request
curl http://localhost:8000/api/v1/finance/cross-utilization/by-proposal/{proposal_id} \
  -H "Authorization: Bearer $TOKEN"

# 3. Check workflow steps
curl http://localhost:8000/api/v1/workflow/status/{proposal_id} \
  -H "Authorization: Bearer $TOKEN"
```

**Verify:**
- ✅ Proposal created
- ✅ Cross-util request created
- ✅ Budget reserved
- ✅ Workflow steps generated
- ✅ Initiator step auto-completed

#### 5. Backend Cleanup [30 min]
- [ ] Review all logs for errors
- [ ] Check for any unhandled exceptions
- [ ] Verify all endpoints return proper status codes
- [ ] Test error scenarios (invalid data, missing permissions)

---

### Day 2 (Saturday - Frontend)

#### 1. UI Components for Cross-Util [2-3 hours]

**Already Working:**
- ✅ Proposal form with internal cross-util selection
- ✅ Workflow steps panel showing cross-util metadata
- ✅ Budget shortfall alert

**Need to Complete:**

**A. Initiator HOD Approval UI**
```typescript
// Location: apps/admin/app/[slug]/finance/capex/approvals/[id]/InitiatorHODApproval.tsx

"use client";

import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';

export function InitiatorHODApproval({ requestId }: { requestId: string }) {
  const [notes, setNotes] = useState('');
  const [loading, setLoading] = useState(false);

  const handleApprove = async () => {
    setLoading(true);
    try {
      const response = await fetch(
        `/api/v1/finance/cross-utilization/${requestId}/approve-initiator-hod`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            notes,
            business_role: 'HOD',
            context: {}
          })
        }
      );

      if (!response.ok) throw new Error('Approval failed');

      // Redirect to dashboard or show success
      window.location.href = '/finance/capex/approvals';
    } catch (error) {
      console.error(error);
      alert('Failed to approve');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-4">
      <h2>Approve Cross-Utilization Request</h2>
      <Textarea
        placeholder="Optional notes..."
        value={notes}
        onChange={(e) => setNotes(e.target.value)}
      />
      <Button onClick={handleApprove} disabled={loading}>
        Approve Request
      </Button>
    </div>
  );
}
```

**B. SPG Allocation UI** (Already exists, verify working)
```typescript
// Location: apps/admin/app/[slug]/finance/capex/cross-utilization/[id]/CrossUtilRequestDetail.tsx
// Should already have ProjectAllocationForm
```

**C. Donor HOD Approval UI**
```typescript
// Location: apps/admin/app/[slug]/finance/capex/donor-hod/[allocationId]/DonorHODApproval.tsx

"use client";

import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';

export function DonorHODApproval({
  allocationId,
  allocation
}: {
  allocationId: string;
  allocation: any;
}) {
  const [notes, setNotes] = useState('');
  const [loading, setLoading] = useState(false);

  const handleApprove = async () => {
    setLoading(true);
    try {
      const response = await fetch(
        `/api/v1/finance/cross-utilization/allocations/${allocationId}/approve-donor-hod`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            notes,
            business_role: 'HOD',
            context: {}
          })
        }
      );

      if (!response.ok) throw new Error('Approval failed');

      window.location.href = '/finance/capex/donor-hod/pending';
    } catch (error) {
      console.error(error);
      alert('Failed to approve');
    } finally {
      setLoading(false);
    }
  };

  const handleReject = async () => {
    const reason = prompt('Rejection reason (required):');
    if (!reason) return;

    setLoading(true);
    try {
      const response = await fetch(
        `/api/v1/finance/cross-utilization/allocations/${allocationId}/reject-donor-hod`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            reason,
            business_role: 'HOD',
            context: {}
          })
        }
      );

      if (!response.ok) throw new Error('Rejection failed');

      window.location.href = '/finance/capex/donor-hod/pending';
    } catch (error) {
      console.error(error);
      alert('Failed to reject');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-4">
      <h2>Donor HOD Approval</h2>
      <div className="border p-4 rounded">
        <p><strong>From Project:</strong> {allocation.donor_name}</p>
        <p><strong>Amount:</strong> ₹{allocation.allocated_amount.toLocaleString()}</p>
        <p><strong>Status:</strong> {allocation.status}</p>
      </div>

      <Textarea
        placeholder="Optional notes..."
        value={notes}
        onChange={(e) => setNotes(e.target.value)}
      />

      <div className="flex gap-2">
        <Button onClick={handleApprove} disabled={loading}>
          Approve
        </Button>
        <Button
          onClick={handleReject}
          disabled={loading}
          variant="destructive"
        >
          Reject
        </Button>
      </div>
    </div>
  );
}
```

**D. Pending Approvals Dashboard**
```typescript
// Location: apps/admin/app/[slug]/finance/capex/donor-hod/pending/page.tsx

"use client";

import { useEffect, useState } from 'react';

export default function PendingDonorHODApprovals() {
  const [allocations, setAllocations] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch('/api/v1/finance/cross-utilization/allocations/pending')
      .then(res => res.json())
      .then(data => {
        setAllocations(data.data || []);
        setLoading(false);
      })
      .catch(err => {
        console.error(err);
        setLoading(false);
      });
  }, []);

  if (loading) return <div>Loading...</div>;

  return (
    <div>
      <h1>Pending Donor HOD Approvals</h1>
      <div className="space-y-4">
        {allocations.map((alloc: any) => (
          <div key={alloc.id} className="border p-4 rounded">
            <h3>{alloc.donor_name}</h3>
            <p>Amount: ₹{alloc.allocated_amount.toLocaleString()}</p>
            <a href={`/finance/capex/donor-hod/${alloc.id}`}>
              View & Approve →
            </a>
          </div>
        ))}
      </div>
    </div>
  );
}
```

#### 2. Add Missing Backend Endpoint [30 min]

**Need to add:** List pending allocations for donor HOD

```python
# Location: api_gateway/routers/finance/cross_utilization.py

@router.get("/allocations/pending", summary="Get pending donor HOD approvals")
async def get_pending_donor_hod_approvals(
    _: bool = Depends(PermissionChecker("finance.cross_utilization.read")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get all allocations pending donor HOD approval for current user's department.
    """
    handler = ServiceHandler(session, current_user)

    from core_platform.repositories.finance import CrossUtilizationAllocationRepository
    from sqlalchemy import select, and_

    repo = CrossUtilizationAllocationRepository(session)

    # Get user's department
    # TODO: Get from user profile
    user_department_id = current_user.department_id  # Assuming this exists

    # Get pending allocations for this department
    stmt = select(CrossUtilizationAllocation).where(
        and_(
            CrossUtilizationAllocation.donor_department_id == user_department_id,
            CrossUtilizationAllocation.status == 'pending'
        )
    )

    result = await session.execute(stmt)
    allocations = result.scalars().all()

    return handler.success_response(
        data=[{
            "id": str(alloc.id),
            "request_id": str(alloc.request_id),
            "donor_name": alloc.donor_name,
            "allocated_amount": float(alloc.allocated_amount),
            "status": alloc.status,
            "donor_department_id": str(alloc.donor_department_id)
        } for alloc in allocations],
        message=f"Found {len(allocations)} pending approval(s)"
    )
```

#### 3. Frontend Testing [1 hour]
- [ ] Test internal cross-util flow end-to-end
- [ ] Test external cross-util flow end-to-end
- [ ] Test initiator HOD approval
- [ ] Test SPG allocation
- [ ] Test donor HOD approval
- [ ] Test donor HOD rejection
- [ ] Verify budget tracking works
- [ ] Check all UI states (loading, error, success)

---

### Day 3 (Sunday - Integration & Polish)

#### 1. End-to-End Testing [2 hours]

**Test Scenario 1: Internal Cross-Util**
1. Login as initiator
2. Create proposal with shortfall
3. Select internal cross-util
4. Choose projects from same department
5. Submit proposal
6. Verify: Budget reserved, workflow created
7. Login as approver
8. Approve proposal
9. Verify: Budget transferred, proposal approved

**Test Scenario 2: External Cross-Util**
1. Login as initiator
2. Create proposal with shortfall
3. Submit (external auto-detected)
4. Login as initiator's HOD
5. Approve cross-util request
6. Login as SPG
7. Allocate from donor departments
8. Verify: Budget reserved from donors
9. Login as donor HOD
10. Approve allocation
11. Verify: Reservation converted to allocation
12. Login as senior approver (VP/EVP)
13. Approve proposal
14. Verify: Complete budget transfer

**Test Scenario 3: Rejection Flows**
1. Donor HOD rejects allocation
2. Verify: Budget released
3. SPG can re-allocate from different project

#### 2. Bug Fixes [2 hours]
- [ ] Fix any issues found in testing
- [ ] Handle edge cases
- [ ] Improve error messages
- [ ] Add loading states where missing

#### 3. Documentation [1 hour]
- [ ] Update README with deployment instructions
- [ ] Create USER_GUIDE.md for end users
- [ ] Document API endpoints for future reference
- [ ] Add troubleshooting guide

#### 4. Production Deployment [1 hour]

**Pre-deployment Checklist:**
```bash
# 1. Run all migrations on production DB
cd /Users/sudha/GMR/CapEX/synteraiq-engine
alembic upgrade head

# 2. Initialize budget allocations on production
python scripts/initialize_budget_allocations_from_aop.py --fiscal-year 2025

# 3. Create approval matrix on production
python scripts/setup_approval_matrix.py

# 4. Verify production database
psql $PROD_DB_URL -f scripts/verify_production_setup.sql

# 5. Backend deployment
# ... your deployment process ...

# 6. Frontend deployment
cd /Users/sudha/GMR/CapEX/synteraiq-ui
npm run build
# ... your deployment process ...

# 7. Smoke test on production
curl https://your-prod-url/api/v1/health
```

---

## 📋 Final Verification Checklist

### Backend ✅
- [ ] All migrations applied
- [ ] Budget allocations initialized
- [ ] Approval matrix created
- [ ] All endpoints working
- [ ] Error handling proper
- [ ] Logging comprehensive
- [ ] Performance acceptable

### Frontend ✅
- [ ] Proposal form working
- [ ] Internal cross-util working
- [ ] External cross-util working
- [ ] Initiator HOD approval UI
- [ ] SPG allocation UI
- [ ] Donor HOD approval UI
- [ ] Workflow steps display
- [ ] Budget tracking visible

### Integration ✅
- [ ] End-to-end internal flow
- [ ] End-to-end external flow
- [ ] Budget reservation working
- [ ] Budget transfer working
- [ ] Approval chain working
- [ ] Notifications working (if implemented)

### Production ✅
- [ ] Database migrated
- [ ] Data initialized
- [ ] Backend deployed
- [ ] Frontend deployed
- [ ] Smoke tests passed
- [ ] User acceptance testing

---

## 🚨 Risk Mitigation

### High Risk Items

**1. Missing Donor HOD UI**
- **Risk:** Can't complete external cross-util flow
- **Mitigation:** Prioritize this component on Day 2
- **Fallback:** Manual SQL updates for demo

**2. Budget Allocation Not Initialized**
- **Risk:** Cross-util allocation fails
- **Mitigation:** Run script FIRST on Day 1
- **Fallback:** Temporary fix creates on-the-fly

**3. Approval Matrix Missing**
- **Risk:** Proposals can't be submitted
- **Mitigation:** Create on Day 1
- **Fallback:** Use SQL to create directly

### Medium Risk Items

**4. Frontend-Backend Integration Issues**
- **Risk:** UI can't call new endpoints
- **Mitigation:** Test early, fix quickly
- **Fallback:** Use Postman for backend testing

**5. Performance Issues**
- **Risk:** Slow queries, timeouts
- **Mitigation:** Add indexes, optimize queries
- **Fallback:** Limit data scope for demo

---

## 📞 Support & Escalation

**If Stuck:**
1. Check logs (`server.log`, browser console)
2. Review documentation (docs/*.md)
3. Test with Postman/curl directly
4. Check database state with SQL queries
5. Rollback to last working state if needed

**Emergency Contacts:**
- Backend: [Your contact]
- Frontend: Claude AI assist
- Database: [DBA contact]
- DevOps: [Deployment team]

---

## 🎯 Success Criteria

**By Sunday EOD:**
- ✅ All backend endpoints working
- ✅ All frontend UIs functional
- ✅ Internal cross-util flow complete
- ✅ External cross-util flow complete
- ✅ Deployed to production
- ✅ Smoke tests passed
- ✅ Customer can use the system

---

## 📊 Time Estimates

| Day | Tasks | Estimated Time |
|-----|-------|----------------|
| **Day 1** | Backend setup & testing | 3-4 hours |
| **Day 2** | Frontend UI development | 4-5 hours |
| **Day 3** | Integration, testing, deployment | 5-6 hours |
| **Total** | | **12-15 hours** |

**Buffer:** 3-4 hours for unexpected issues

---

**YOU CAN DO THIS! 💪**

Focus on one task at a time, test frequently, and don't hesitate to use the temporary fixes if needed. The backend is solid - just need to connect the UI pieces!

**Architecture Compliance:**
- ✅ All routers use ServiceHandler pattern
- ✅ All services return proper data (wrapped by ServiceHandler)
- ✅ All critical operations have audit trail (CapExBudgetMovement)
- ✅ All operations have verbose logging
- ✅ No routers talk to database directly
- ✅ No session.commit() in routers
- ✅ Clean separation of concerns

**Before Starting:**
1. Review `docs/ARCHITECTURE_RULES.md` (5 min read)
2. Review patterns above (5 min read)
3. Start with database verification

Good luck! 🚀

