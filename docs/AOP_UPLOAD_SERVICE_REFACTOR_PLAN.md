# AOP Upload Service - Detailed Refactoring Plan

## Current State: 1215 lines, 904 lines in main service class

---

## Issues Found

### 1. ❌ **AuditTrailManager** (55 lines)
**Problem:**
- Just wraps `log_audit_trail()` utility function
- Takes `session` in `__init__` but never uses it
- Adds no value, pure overhead

**Fix:**
```python
# REMOVE class AuditTrailManager (55 lines)

# BEFORE:
self.audit_manager = AuditTrailManager(session)
await self.audit_manager.log_upload_start(upload_session)

# AFTER:
log_audit_trail(
    action="UPLOAD_START",
    entity_type="AOPUpload",
    entity_id=None,
    user_id=upload_session.user_id,
    changes={...}
)
```

**Impact:** -55 lines, clearer code

---

### 2. ⚠️ **upload_aop() method** (164 lines)
**Problem:**
- Too long, hard to understand
- Mixes concerns: parsing, validation, batch processing, audit

**Fix Options:**

**Option A: Keep as orchestrator (RECOMMENDED)**
```python
async def upload_aop(self, ...):
    """Main orchestrator - delegates to helpers"""
    upload_session = self._create_upload_session(...)

    # Phase 1: Parse and validate
    rows = await self._parse_file(file, filename)
    projects = await self._validate_projects(rows, upload_session)

    # Phase 2: Process batches
    result = await self._process_project_batches(projects, upload_session)

    # Phase 3: Save history and audit
    await self._finalize_upload(upload_session, result)

    return self._build_success_response(result, upload_session)
```

**Option B: Extract to separate methods** (later if needed)

**Impact:** Method becomes ~40 lines (orchestration only)

---

### 3. ⚠️ **search_upload_history() method** (103 lines)
**Problem:**
- Business logic + data transformation mixed
- User lookup could be separate

**Fix:**
```python
async def search_upload_history(self, ...):
    """Search with clean separation"""
    # Repository handles SQL
    records, total = await self._history_repo.search(...)

    # Separate helper for user lookup
    user_lookup = await self._get_user_lookup(records)

    # Separate helper for transformation
    items = self._transform_to_api_response(records, user_lookup)

    return self._build_paginated_response(items, total, page, page_size)
```

**Impact:** Main method ~20 lines, 3 focused helpers

---

### 4. ⚠️ **_validate_and_prepare_data()** (61 lines)
**Problem:**
- Does both validation AND preparation
- Single Responsibility Principle violation

**Fix:**
```python
async def _validate_and_prepare_data(self, rows, ...):
    """Orchestrates validation and preparation"""
    await self._load_existing_projects(account_id)

    validated = []
    errors = []

    for row in rows:
        validation_result = self._validate_single_row(row, upload_session)
        if validation_result.is_valid:
            validated.append(validation_result.data)
        else:
            errors.extend(validation_result.errors)

    return validated, errors
```

**Impact:** Clearer separation, easier to test

---

### 5. ⚠️ **_save_upload_history()** (64 lines)
**Problem:**
- Builds complex history object
- Mixes data preparation with persistence

**Fix:**
```python
async def _save_upload_history(self, session, result):
    """Save upload history"""
    history_data = self._build_history_data(session, result)
    history = AOPUploadHistory(**history_data)
    await self._history_repo.create_entity(history)
    session.upload_history_id = history.id

def _build_history_data(self, session, result) -> dict:
    """Prepare history data - pure function"""
    return {
        'account_id': session.account_id,
        'filename': session.filename,
        # ... all fields
    }
```

**Impact:** Separation of concerns, testable

---

### 6. ⚠️ **_validate_row()** (70 lines)
**Problem:**
- Huge method with multiple validations
- Hard to understand what's being validated

**Fix:**
```python
def _validate_row(self, row: dict, row_num: int) -> ValidationResult:
    """Validate a single row - orchestrator"""
    errors = []

    # Each validation is separate, testable
    errors.extend(self._validate_required_fields(row, row_num))
    errors.extend(self._validate_project_number(row, row_num))
    errors.extend(self._validate_amounts(row, row_num))
    errors.extend(self._validate_dates(row, row_num))

    return ValidationResult(is_valid=len(errors) == 0, errors=errors)

def _validate_required_fields(self, row, row_num) -> list:
    """Validate required fields - focused"""
    errors = []
    for field in REQUIRED_FIELDS:
        if not row.get(field):
            errors.append(f"Row {row_num}: Missing {field}")
    return errors
```

**Impact:** 70 lines → 5 focused validators

---

### 7. ⚠️ **_parse_amount()** (52 lines)
**Problem:**
- Complex parsing logic with many edge cases
- Multiple responsibilities

**Status:** Actually OK - this is complex domain logic that needs to stay together

---

### 8. ⚠️ **_extract_year_allocations()** (58 lines)
**Problem:**
- Complex year data extraction
- Multiple loops and conditions

**Status:** Actually OK - domain-specific extraction logic

---

## Refactoring Priority

### 🔥 **HIGH PRIORITY** (Do Now)
1. **Remove AuditTrailManager** - Quick win, -55 lines
2. **Extract user lookup helper** from search_upload_history
3. **Extract response builders** from search_upload_history

### 🟡 **MEDIUM PRIORITY** (Weekend)
4. **Break _validate_row into focused validators**
5. **Simplify _save_upload_history**
6. **Refactor upload_aop() to pure orchestrator**

### 🟢 **LOW PRIORITY** (Future)
7. **Consider extracting BatchProcessor to separate file**
8. **Extract parsing helpers to aop_upload/parsers.py**

---

## Step-by-Step Execution

### Step 1: Remove AuditTrailManager ✅ Ready
```bash
1. Remove class AuditTrailManager (lines 256-310)
2. Remove self.audit_manager from __init__
3. Replace calls with direct log_audit_trail()
4. Test
```

### Step 2: Extract search helpers ✅ Ready
```bash
1. Add _get_user_lookup() helper
2. Add _transform_to_api_response() helper
3. Add _build_paginated_response() helper
4. Simplify search_upload_history()
```

### Step 3: Validator refactoring (Later)
```bash
1. Create ValidationResult dataclass
2. Extract _validate_required_fields()
3. Extract _validate_project_number()
4. Extract _validate_amounts()
5. Extract _validate_dates()
6. Simplify _validate_row() to orchestrator
```

---

## File Size Goals

**Current:**
- Total: 1215 lines
- ImprovedAOPUploadService: 904 lines

**After Refactoring:**
- Total: ~900 lines ✅
- ImprovedAOPUploadService: ~600 lines ✅
- Smaller, focused methods
- Better separation of concerns

---

## Success Criteria

✅ No method > 50 lines (except domain-specific parsing)
✅ No unnecessary abstraction layers
✅ Clear separation: orchestration vs logic vs helpers
✅ Each method has ONE clear purpose
✅ Code is self-documenting

---

## Next Action

**Start with Step 1:** Remove AuditTrailManager (5 minutes, low risk, immediate value)

