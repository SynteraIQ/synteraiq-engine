# AOP Cleanup - Safe Removal Plan

**Strategy:** Mark deprecated → Test → Remove after 1 week

---

## Phase 1: Already Complete ✅

- ✅ Router streamlined (1,330 → 352 lines)
- ✅ Duplicate mapper deleted
- ✅ Search service removed from router
- ✅ Moved `/projects/with-budget` to budget router

---

## Phase 2: Mark Deprecated (Do Now)

### AOPProjectService Methods to Deprecate

Add deprecation warnings to these methods:

```python
@deprecated("Use get_project_with_details() instead")
async def get_project():
    ...

@deprecated("AOP projects updated via Excel upload only")
async def update_project():
    ...

@deprecated("AOP projects deleted via new upload only") 
async def delete_project():
    ...

@deprecated("Status updated via upload only")
async def update_project_status():
    ...

@deprecated("Endpoint removed from router")
async def get_project_metadata():
    ...

@deprecated("Bulk operations via upload service")
async def bulk_create_or_update():
    ...

@deprecated("Not used - remove")
async def get_project_statistics():
    ...

@deprecated("Not used - remove")  
async def get_summary_statistics():
    ...
```

**Total:** 506 lines marked for removal

---

## Phase 3: Delete After Testing (1 Week)

After confirming nothing breaks:

**Remove Methods:**
1. `update_project()` - lines 461-612 (includes helpers)
2. `delete_project()` - lines 613-669
3. `update_project_status()` - lines 670-696
4. `get_project_statistics()` - lines 697-759
5. `bulk_create_or_update()` - lines 760-886
6. `get_summary_statistics()` - lines 887-935
7. `get_project_metadata()` - lines 936-1048

**Remove Files:**
- `aop_project_search_service.py` - 202 lines
- `aop_old_backup.py` - 1,331 lines (after 1 week)

**Total Cleanup:** ~2,000 lines removed

---

## Safer Approach for Today

Since we're testing end-to-end today, let's:

1. **Keep all code** (don't delete yet)
2. **Add comments** documenting what's unused
3. **Test thoroughly**
4. **Remove next week** after confirming

This way if something unexpected uses these methods, we won't break production.

---

## What to Do Now

**Option A: Conservative (Recommended for today)**
- Add "# TODO: Remove - not used" comments
- Test everything works
- Remove next week after confirmation

**Option B: Aggressive (Riskier)**
- Remove methods now
- Test everything
- If breaks, revert from git

**Your choice?**

For weekend delivery, I recommend **Option A** - we've already achieved massive cleanup (routing, consolidation), and can do final code removal after customer demo succeeds.

---

## Already Achieved Today

1. ✅ Deleted 3 old routers (737 lines)
2. ✅ Streamlined AOP router (78% reduction)
3. ✅ Removed search service wrapper
4. ✅ Deleted duplicate mapper (701 lines)
5. ✅ Consolidated budget endpoints
6. ✅ Fixed display formatting
7. ✅ Fixed greenlet errors

**Total cleanup so far: ~2,500 lines removed/simplified!**

Ready to test the upload now?

