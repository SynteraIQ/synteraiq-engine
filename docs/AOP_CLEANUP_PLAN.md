# AOP Service Cleanup Plan

## Goal: Minimize Maintenance Burden

### Phase 1: Consolidate Upload History Search ✅ READY TO IMPLEMENT

**Current Problem:**
- Two services handle upload history: `AOPUploadService` and `AOPUploadHistorySearchService`
- Router needs to know which service to use for what
- Duplication and cognitive overhead

**Solution:**
Merge `AOPUploadHistorySearchService.search()` into `AOPUploadService.search_upload_history()`

**Steps:**

1. **Add `search_upload_history()` to `AOPUploadService`**
   ```python
   async def search_upload_history(
       self,
       account_id: UUID,
       workspace_id: Optional[UUID] = None,
       search_term: Optional[str] = None,
       fiscal_year: Optional[int] = None,
       status: Optional[str] = None,
       sort_by: str = "uploaded_at",
       sort_order: str = "desc",
       page: int = 1,
       page_size: int = 20
   ) -> ServiceResult[Dict[str, Any]]:
       """Search upload history with filters, sorting, and pagination"""
   ```

2. **Implement using direct SQLAlchemy queries** (not BaseSearchService)
   - Build query with filters
   - Apply sorting
   - Paginate
   - Transform to response format
   - ~100 lines of straightforward code

3. **Update router to use `AOPUploadService.search_upload_history()`**
   ```python
   result = await handler.execute_service(
       service_class=AOPUploadService,  # Changed from AOPUploadHistorySearchService
       method_name="search_upload_history",
       account_id=current_user.account_id,
       workspace_id=ctx.workspace_id,
       fiscal_year=fiscal_year,
       status=status,
       sort_by=sort_by,
       sort_order=sort_order,
       page=page,
       page_size=page_size
   )
   ```

4. **Delete `aop_upload_search_service.py`** (224 lines removed)

5. **Update imports in router**

**Benefits:**
- ✅ Single service for all upload operations
- ✅ Simpler router imports
- ✅ Direct queries (easier to debug)
- ✅ 224 lines deleted, ~100 added = **net -124 lines**
- ✅ One less abstraction layer

**Risk:** Low - just moving code

---

### Phase 2: Consolidate Project Search (Future)

Similarly, `AOPProjectSearchService` could be merged into `AOPProjectService.list_projects()` with search/filter capabilities.

---

### Phase 3: Review All CapEx Services (Future)

After consolidation, review all CapEx services for:
- Unused methods
- Dead code
- Opportunities for further simplification

---

## Success Metrics

**Before:**
- 2 services for upload history
- Router imports 2 services
- 224 lines in search service + 1300 in upload service = 1524 total

**After:**
- 1 service for upload history
- Router imports 1 service
- ~1400 lines in upload service
- **Net: -124 lines, -1 service, -1 abstraction layer**

---

## Implementation Time: 30 minutes

1. Copy search logic from `aop_upload_search_service.py` (10 min)
2. Simplify to direct queries (remove BaseSearchService abstraction) (10 min)
3. Update router (5 min)
4. Test (5 min)
5. Delete old service and commit

---

## Decision: MERGE NOW ✅

Simpler is better for long-term maintenance.

