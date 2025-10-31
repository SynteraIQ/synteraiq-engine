# CapEx Router Cleanup Analysis 🧹

**Date:** 2025-10-31
**Goal:** Remove unused/duplicate endpoints, keep only essential ones

---

## Current Endpoint Inventory

### 1. AOP Router (aop.py) - 19 endpoints

**Essential (Keep):**
- ✅ `GET /projects` - List AOP projects
- ✅ `GET /projects/{project_id}` - Get project details (with budget summary)
- ✅ `POST /upload` - Upload AOP Excel file
- ✅ `GET /uploads` - List upload history

**Search/Metadata (Review):**
- ⚠️ `GET /projects/search` - Duplicate of list with filters?
- ⚠️ `POST /projects/search` - Advanced search
- ⚠️ `GET /projects/search/metadata` - Search metadata
- ⚠️ `GET /uploads/search` - Upload search
- ⚠️ `POST /uploads/search` - Advanced upload search
- ⚠️ `GET /uploads/metadata` - Upload metadata

**CRUD (Review):**
- ⚠️ `POST /projects` - Manual project creation (needed?)
- ⚠️ `PUT /projects/{project_id}` - Update project (needed?)
- ⚠️ `DELETE /projects/{project_id}` - Delete project (needed?)

**Bulk/Advanced (Review):**
- ⚠️ `POST /import` - Import (vs upload?)
- ⚠️ `GET /export` - Export projects
- ⚠️ `GET /statistics` - Statistics
- ⚠️ `POST /bulk-update` - Bulk operations

**Recommendation:**
```
KEEP (6):
- GET /projects (list with filters)
- GET /projects/{project_id} (details)
- POST /upload (AOP upload)
- GET /uploads (history)
- GET /statistics (useful for dashboard)
- GET /export (for reporting)

REMOVE (13):
- All /search endpoints (use list with filters)
- All /metadata endpoints (not used in UI)
- POST /projects (AOP only via upload)
- PUT /projects/{project_id} (AOP only via upload)
- DELETE /projects/{project_id} (soft delete via upload)
- POST /import (duplicate of upload)
- POST /bulk-update (not needed yet)
```

---

### 2. Approval Router (approval.py) - 17 endpoints

**Essential (Keep):**
- ✅ `GET /pending` - Get my pending approvals
- ✅ `POST /{workflow_run_id}/approve` - DEPRECATED (use Temporal signal)
- ✅ `POST /{workflow_run_id}/reject` - DEPRECATED (use Temporal signal)

**Legacy/Deprecated:**
- ❌ `GET ""` - List all approvals (use pending)
- ❌ `GET /search` - Search approvals
- ❌ `POST /search` - Advanced search
- ❌ `POST /bulk-approve` - Bulk approve (not implemented)
- ❌ `POST /{workflow_run_id}/hold` - On hold (not used)
- ❌ `POST /{workflow_run_id}/release` - Release hold (not used)
- ❌ `GET /history` - History (use workflow timeline)
- ❌ `POST /{proposal_id}/delegate` - Delegation (not implemented)
- ❌ `GET /matrix` - Get approval matrix (wrong router)
- ❌ `PUT /matrix` - Update matrix (wrong router)
- ❌ `GET /analytics` - Analytics (not implemented)
- ❌ `GET /search/metadata` - Metadata (not used)
- ❌ `GET /metadata` - Metadata (not used)
- ❌ `GET /health` - Health check (belongs in main.py)

**Recommendation:**
```
KEEP (1):
- GET /pending (essential for approval dashboard)

REMOVE (16):
- All others (legacy, not used, or belong elsewhere)

NOTE:
- Approvals now happen via Temporal signals:
  POST /workflows/{workflow_run_id}/signal/approval
- This router can be drastically simplified or removed
```

---

### 3. Attachment Router (attachment.py) - 7 endpoints

**Essential (Keep):**
- ✅ `POST ""` - Upload attachment
- ✅ `GET /{attachment_id}/download` - Download file
- ✅ `GET ""` - List attachments for proposal
- ✅ `DELETE /{attachment_id}` - Delete attachment

**Review:**
- ⚠️ `GET /{attachment_id}` - Get metadata (needed?)
- ⚠️ `POST /bulk` - Bulk upload (needed?)
- ⚠️ `GET /{attachment_id}/analysis` - AI analysis (not implemented?)

**Recommendation:**
```
KEEP (4):
- POST "" (upload)
- GET "" (list)
- GET /{attachment_id}/download
- DELETE /{attachment_id}

REVIEW/REMOVE (3):
- GET /{attachment_id} (metadata - keep if used in UI)
- POST /bulk (if not used, remove)
- GET /{attachment_id}/analysis (remove if not implemented)
```

---

### 4. Autofill Router (autofill.py) - 1 endpoint

**Essential:**
- ✅ `POST ""` - Autofill proposal data

**Recommendation:** KEEP (useful feature)

---

### 5. Budget Router (budget.py) - 5 endpoints ✅

**All Essential:**
- ✅ `GET /check` - Budget availability
- ✅ `GET /allocations` - List allocations
- ✅ `GET /allocations/{id}` - Get allocation
- ✅ `GET /movements` - Audit trail
- ✅ `GET /movements/{id}` - Movement details

**Recommendation:** KEEP ALL (recently consolidated, all needed)

---

### 6. Dashboard Router (dashboard.py) - 2 endpoints

**Essential:**
- ✅ `GET /summary` - Dashboard summary
- ✅ `GET /trends` - Trends

**Recommendation:** KEEP ALL (needed for dashboard)

---

### 7. Proposal Router (proposal.py) - 14 endpoints

**Essential (Keep):**
- ✅ `POST ""` - Create proposal (draft)
- ✅ `GET /{proposal_id}` - Get proposal
- ✅ `PATCH /{proposal_id}` - Update proposal (draft)
- ✅ `POST /{proposal_id}/submit` - Submit for approval
- ✅ `GET /{proposal_id}/workflow-status` - Workflow steps
- ✅ `GET /{proposal_id}/timeline` - Proposal timeline
- ✅ `POST /{proposal_id}/attachments` - Upload attachment
- ✅ `GET /{proposal_id}/attachments` - List attachments
- ✅ `GET /{proposal_id}/attachments/download` - Download attachments

**Deprecated/Legacy:**
- ❌ `GET ""` - List proposals (DEPRECATED, marked)
- ❌ `POST /search` - Search (DEPRECATED, marked)
- ❌ `GET /search/metadata` - Metadata (DEPRECATED, marked)
- ❌ `GET /search` - Search (use list endpoint from different router)
- ❌ `DELETE /{proposal_id}` - Delete (soft delete not needed?)

**Recommendation:**
```
KEEP (9):
- POST "" (create)
- GET /{proposal_id} (get)
- PATCH /{proposal_id} (update draft)
- POST /{proposal_id}/submit (submit)
- GET /{proposal_id}/workflow-status (workflow)
- GET /{proposal_id}/timeline (timeline)
- POST /{proposal_id}/attachments (upload)
- GET /{proposal_id}/attachments (list)
- GET /{proposal_id}/attachments/download (download)

REMOVE (5):
- GET "" (deprecated)
- POST /search (deprecated)
- GET /search/metadata (deprecated)
- GET /search (use list from somewhere else)
- DELETE /{proposal_id} (soft delete not exposed)
```

---

## Summary of Removals

### Total Endpoints: 65
### Can Remove: ~40 (60% reduction!)

**By Router:**
- AOP: 19 → 6 (remove 13)
- Approval: 17 → 1 (remove 16) ⚠️ *Biggest cleanup*
- Attachment: 7 → 4 (remove 3)
- Autofill: 1 → 1 (keep)
- Budget: 5 → 5 (keep all)
- Dashboard: 2 → 2 (keep all)
- Proposal: 14 → 9 (remove 5)

**After Cleanup: 28 essential endpoints** ✨

---

## Action Plan

### Phase 1: Mark Deprecated (Safe, Reversible)
Add `deprecated=True` to endpoints we plan to remove.
Test for 1-2 days to see if anything breaks.

### Phase 2: Remove Deprecated
After confirming nothing uses them, delete the code.

### Phase 3: Consolidate
Move remaining endpoints to logical locations.

---

## Router-by-Router Cleanup

### 🔴 CRITICAL: Approval Router (approval.py)

**Current Problem:**
- 17 endpoints
- Most are legacy or not used
- Approvals now via Temporal signals
- Mixing concerns (matrix endpoints, analytics, health checks)

**Recommended Structure:**
```python
# Keep ONLY:
@router.get("/pending")  # My pending approvals
async def get_pending_approvals(...):
    # Delegates to ApprovalDashboardService
    ...

# Everything else REMOVE or MOVE:
# - Matrix endpoints → /approval-matrices router
# - Analytics → /dashboard router
# - Health → main.py
# - Bulk operations → not implemented
# - Delegate → not implemented
# - Hold/Release → not used
# - Approve/Reject → USE TEMPORAL SIGNAL INSTEAD
```

**After Cleanup:**
```python
# approval.py becomes super simple:
router = APIRouter(prefix="/playbooks/{playbook_slug}/approvals")

@router.get("/pending")  # Only endpoint needed!
async def get_pending_approvals(...)
    ...
```

---

### 🟡 MODERATE: AOP Router (aop.py)

**Remove Search Endpoints:**
```python
# ❌ Remove these:
@router.get("/projects/search")
@router.post("/projects/search")
@router.get("/projects/search/metadata")
@router.get("/uploads/search")
@router.post("/uploads/search")
@router.get("/uploads/metadata")

# ✅ Replace with filtered list:
GET /projects?department_id=xxx&fiscal_year=2025&status=active
```

**Remove Manual CRUD:**
```python
# ❌ Remove these (AOP only via upload):
@router.post("/projects")  # Manual create
@router.put("/projects/{project_id}")  # Manual update
@router.delete("/projects/{project_id}")  # Manual delete

# AOP projects come from Excel upload only!
```

**Keep Core:**
```python
# ✅ Keep:
GET /projects (with filters)
GET /projects/{project_id}
POST /upload
GET /uploads
GET /statistics
GET /export
POST /bulk-update (if used for corrections)
```

---

### 🟢 MINOR: Proposal Router (proposal.py)

**Remove Deprecated:**
```python
# ❌ Already marked deprecated:
@router.get("", deprecated=True)
@router.post("/search", deprecated=True)
@router.get("/search/metadata", deprecated=True)

# Just delete them!
```

**Consider:**
```python
# ⚠️ Review if needed:
@router.delete("/{proposal_id}")  # Soft delete exposed?
@router.get("/search")  # If still used, keep
```

---

### 🟢 MINOR: Attachment Router (attachment.py)

**Review:**
```python
# ⚠️ Check if used:
@router.get("/{attachment_id}")  # Metadata
@router.post("/bulk")  # Bulk upload
@router.get("/{attachment_id}/analysis")  # AI analysis

# If not used in UI → remove
```

---

## Cleanup Script

Want me to create a script that:
1. Lists all endpoints
2. Checks if used in frontend (grep React Query hooks)
3. Marks unused ones for removal
4. Generates cleanup PR

Or should we start manually with the approval router (biggest win)?

---

## Start Here (Recommended)

**File:** `api_gateway/routers/finance/capex/approval.py`

**Current:** 17 endpoints, ~500 lines
**After:** 1 endpoint, ~50 lines
**Impact:** Massive simplification

Shall I start cleaning up the approval router?

