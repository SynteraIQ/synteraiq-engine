# ApprovalService Architecture Review

## 📊 Statistics
- **Total Lines:** 2,686
- **Total Methods:** 47 methods
- **Size:** LARGE (needs refactoring)

## 🔍 Findings

### 1. ✅ Good Patterns
- Methods like `approve_workflow_step()` correctly delegate to `WorkflowExecutionService`
- Proper permission checking before workflow operations
- CapEx-specific enrichment (adds proposal info to responses)

### 2. ❌ Direct Database Access
**Location:** `list_approvals()` method (lines 110-193)

**Issue:** Building SQLAlchemy queries directly:
```python
from sqlalchemy import select, and_, or_, func
stmt = select(WorkflowRun).where(...)
result = await self.session.execute(stmt)
```

**Fix:** Move to `WorkflowRunRepository.list_workflow_runs()` with search/filter support

### 3. 🤔 Questionable Architecture

#### Proposal-Specific Operations (Should be in ProposalService?)
- `approve_proposal()` - line 1758
- `reject_proposal()` - line 1803
- `return_proposal()` - line 1849
- `hold_proposal()` - line 2054
- `release_proposal()` - line 2168

**Questions:**
- Are these just thin wrappers that call `WorkflowExecutionService`?
- Should they live in `ProposalService` since they're proposal-specific?

#### Utility/Display Methods (Should be in utils?)
- `_get_status_display()` - line 1064
- `_get_priority_display()` - line 1077
- `_calculate_tat_metrics()` - line 2309
- `_calculate_approval_status_counts()` - line 2483
- `_format_approval_status_options()` - line 2491
- `_calculate_category_counts()` - line 2521
- `_calculate_priority_counts()` - line 2529
- `_format_count_options()` - line 2537
- `_calculate_amount_range()` - line 2582
- `_extract_fiscal_years()` - line 2601
- `_get_approval_time_ranges()` - line 2625
- `_get_approval_levels()` - line 2636

**Candidates for `utils/display_utils.py` or `utils/metrics_utils.py`:**
- Status/priority display formatting
- TAT calculations
- Count/aggregation logic
- Range/options formatting

#### Enrichment Methods (Mixins or Utils?)
- `_get_user_info()` - line 1028
- `_get_department_info()` - line 1048
- `_get_approver_information()` - line 2557

**Could use existing mixins:**
- `UserFetchMixin.batch_fetch_users()`
- `DepartmentFetchMixin.batch_fetch_departments()`

### 4. ⚠️ Metadata/Search Methods
- `get_approval_metadata()` - line 2377 (107 lines!)

**This is HUGE.** Should metadata be:
- A separate service?
- Part of the generic search/filter metadata system (from docs)?
- Simplified significantly?

## 📋 Recommendations

### Priority 1: Remove Direct DB Access
Move `list_approvals()` query logic to `WorkflowRunRepository`:
```python
# In WorkflowRunRepository
async def list_approval_workflows(
    self,
    account_id: UUID,
    filters: ApprovalFilters,
    sort: SortParams,
    page: PaginationParams
) -> Tuple[List[WorkflowRun], int]:
    """List workflow runs for approvals with filters"""
```

### Priority 2: Extract Pure Functions to Utils
Move calculation/formatting methods to:
- `utils/display_utils.py` - Display formatting
- `utils/metrics_utils.py` - TAT, counts, aggregations
- `utils/approval_utils.py` - Approval-specific helpers

### Priority 3: Review Proposal Methods
Analyze:
- Do `approve_proposal()`, `reject_proposal()`, etc. belong here or in `ProposalService`?
- Are they just permission wrappers?
- Could they be consolidated?

### Priority 4: Consider Service Split
With 2,686 lines and 47 methods, consider splitting into:
- `ApprovalQueryService` - Read operations (list, get, search)
- `ApprovalCommandService` - Write operations (approve, reject, delegate)
- `ApprovalMetadataService` - Metadata generation

## 🎯 Estimated Cleanup Impact
- **Direct DB Access Fix:** ~80 lines removed, add to repository
- **Utils Extraction:** ~300-400 lines removed
- **Service Split:** Service becomes 3 smaller, focused services (~800 lines each)

Total cleanup: ~1,200-1,500 lines could be refactored
