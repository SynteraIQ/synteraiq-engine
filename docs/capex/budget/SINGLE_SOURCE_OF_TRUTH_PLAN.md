# Single Source of Truth for Budget Architecture

**Created**: 2025-01-XX
**Status**: Planning
**Related**: `BUDGET_ARCHITECTURE.md`, `../architecture/BUDGET_TRACKING_REFACTORING.md`

## Goals

1. **AOPProjectYear** = Source of truth for **budgeted projects** (from AOP Excel or manual creation)
   - Contains: `planned`, `allocated_amount`, `reserved_amount`, `actuals_till_date` (all from Excel/manual)
   - Real-time data for current fiscal year comes from AOPProjectYear
2. **AOPProject.total_budget** = Persistent field (not computed property) for performance
3. **BudgetAllocation** = For **unbudgeted proposals, playbook-level budgets, reserved funds**
   - NOT a mirror of AOPProjectYear
   - Tracks: unbudgeted proposals, department/workspace-level budgets, cross-utilization
4. **BudgetMovements** = Read-only audit trail (immutable)
5. **Remove AOP Project Years view** - integrate into main budget views
6. **Current fiscal year prominence** - default all metrics, proposals, and displays to current fiscal year
7. **Incremental implementation** - solve step by step

## Current State Analysis

### Current Architecture Issues

**Dual Tracking Problem** (from `BUDGET_TRACKING_REFACTORING.md`):
- `aop_project_years`: Contains `planned`, `approved`, `allocated_amount`, `reserved_amount`, `actuals_till_date`
- `budget_allocations`: Contains `total_budget`, `allocated_amount`, `reserved`, `available_budget`
- Both are updated separately, causing sync issues

**Current Flow**:
1. AOP Upload → Creates `AOPProjectYear` with `planned` amounts
2. AOP Upload → Auto-creates `BudgetAllocation` from `AOPProjectYear.planned` (line 231 in `aop_project_service.py`)
3. Budget mutations → Update BOTH `BudgetAllocation` AND `AOPProjectYear` (via `adjust_*_amount()`)

**Current Fiscal Year Handling**:
- No centralized current fiscal year determination
- Each service uses `datetime.now().year` or user-selected fiscal year
- No default fiscal year in proposal creation

## Target Architecture

### Single Source of Truth Model

```
AOPProjectYear (Source of Truth for Budgeted Projects)
    │
    ├─ planned (from Excel/manual) ← SOURCE
    ├─ allocated_amount (from Excel "Previously Approved") ← SOURCE
    ├─ reserved_amount (from Excel, if exists) ← SOURCE
    ├─ actuals_till_date (from accounting) ← SOURCE
    │
    └─> AOPProject.total_budget (PERSISTENT field - sum of all years.planned)
            │
            └─> BudgetAllocation (For Unbudgeted/Playbook-Level)
                    │
                    ├─ Unbudgeted proposals (no aop_project_id)
                    ├─ Department/workspace-level budgets
                    ├─ Reserved funds not yet allocated to projects
                    └─ Cross-utilization tracking
```

### Key Principles

1. **AOPProjectYear** = Source of truth for budgeted projects (Excel or manual creation)
   - All fields (`planned`, `allocated_amount`, `reserved_amount`) come from Excel/manual
   - Real-time data for current fiscal year comes from AOPProjectYear
2. **AOPProject.total_budget** = Persistent field (stored, not computed) for performance
3. **BudgetAllocation** = For unbudgeted proposals, playbook-level budgets, reserved funds
   - NOT a mirror of AOPProjectYear
   - Tracks things that don't have AOP projects
4. **BudgetMovements** = Read-only audit trail (immutable)
5. **Current Fiscal Year** = Centralized utility, defaults everywhere
6. **Historical data** = We'll handle later (focus on current fiscal year first)

## Implementation Plan (Incremental)

### Phase 1: Current Fiscal Year Infrastructure

**Goal**: Establish centralized current fiscal year handling

**Tasks**:
1. Create `get_current_fiscal_year()` utility function
   - Location: `core_platform/utils/fiscal_year.py`
   - Logic: Account-level fiscal year config OR default to `datetime.now().year`
   - Cache result per account/workspace

2. Add fiscal year context to all budget queries
   - Default to current fiscal year when not specified
   - Update `BudgetQueryService` to default fiscal_year parameter

3. Update proposal creation defaults
   - Default `fiscal_year` to current fiscal year in proposal forms
   - Update `CapExProposalService.create_proposal()` to use current fiscal year if not provided

**Files to Modify**:
- `core_platform/utils/fiscal_year.py` (new file)
- `core_platform/services/finance/capex/budget/query_service.py`
- `core_platform/services/finance/capex/proposal/proposal_service.py`
- Frontend: Proposal creation forms, budget views

### Phase 2: Make AOPProjectYear the Source of Truth

**Goal**: Establish AOPProjectYear as the single source of truth for budgeted projects

**Key Decision**: AOPProjectYear.allocated_amount and reserved_amount come from Excel/manual, NOT computed

**Tasks**:
1. Verify dual updates are already removed
   - Check `BudgetMutationService` - should already be done (no `adjust_*_amount()` calls)
   - Confirm mutations only update BudgetAllocation (for unbudgeted proposals)

2. Update AOPProjectYear fields to be source of truth
   - `allocated_amount` = From Excel "Previously Approved" column (not computed)
   - `reserved_amount` = From Excel if exists, or manual entry (not computed)
   - These are WRITTEN during AOP upload/manual creation, not computed

3. Make AOPProject.total_budget a persistent field
   - Add `total_budget` column to `aop_projects` table
   - Update it when years are added/updated
   - Remove computed `@property` method
   - Use for faster queries (no need to sum years every time)

4. Clarify BudgetAllocation purpose
   - BudgetAllocation is for: unbudgeted proposals, playbook-level budgets, reserved funds
   - NOT a mirror of AOPProjectYear
   - Update documentation and code comments

**Files to Modify**:
- `core_platform/entities/finance/capex/aop_project.py` (add total_budget column, remove computed property)
- `core_platform/services/finance/capex/aop/aop_project_service.py` (update total_budget when years change)
- `core_platform/services/finance/capex/aop/aop_upload_service.py` (ensure allocated/reserved come from Excel)
- Documentation updates

### Phase 3: Remove AOP Project Years View

**Goal**: Integrate year-wise data into main budget views, remove separate "Years" dialog/view

**Tasks**:
1. Audit AOP Project Years UI components
   - `ProjectYearsDialog.tsx` - Remove or integrate into project detail
   - `AOPProjectDetailView.tsx` - Keep year table but make it part of budget summary
   - `ProjectSpreadsheetView.tsx` - Keep but make it secondary view

2. Update budget views to show current fiscal year prominently
   - Budget allocations page: Default to current fiscal year
   - Project detail: Highlight current fiscal year row
   - Summary cards: Show current fiscal year totals first

3. Remove standalone "Years" navigation/view
   - If there's a separate route/page for years, remove it
   - Integrate into project detail or budget views

**Files to Modify**:
- `apps/admin/app/[slug]/playbooks/[playbookSlug]/projects/views/ProjectListView.tsx`
- `apps/admin/src/features/playbooks/capex/projects/ui/ProjectYearsDialog.tsx` (remove or refactor)
- `apps/admin/src/features/playbooks/capex/aop/ui/AOPProjectDetailView.tsx`
- Budget views to default to current fiscal year

### Phase 4: AOP Upload Flow - Fix Fiscal Year Extraction

**Goal**: Fix AOP upload to use user-selected fiscal year and create AOPProjectYear for each fiscal year found

**Issues Identified**:
1. `_extract_year_allocations()` doesn't receive user-selected `fiscal_year` parameter
2. Extracts ALL fiscal years from Excel without filtering by user-selected fiscal year
3. Uses `datetime.now().year` instead of fiscal year utility
4. Should ignore previous years, only extract fiscal years >= user-selected fiscal year

**Tasks**:
1. Update `_extract_year_allocations()` to accept `fiscal_year` parameter
   - Filter to only extract fiscal years >= user-selected fiscal year
   - Ignore previous years (e.g., if user selects FY26, ignore FY25, FY24, etc.)
   - Use fiscal year utility for defaults instead of `datetime.now().year`

2. Pass `fiscal_year` from `_validate_row()` to `_extract_year_allocations()`
   - Get fiscal_year from project_data or upload context
   - Pass it to the extraction method

3. Update default fallback logic
   - If no year columns found, use user-selected fiscal_year (or current fiscal year utility)
   - Don't use `datetime.now().year`

4. Ensure multiple fiscal years are created
   - For each fiscal year column found (FY26, FY27, FY28), create separate AOPProjectYear
   - Each AOPProjectYear gets its own BudgetAllocation

5. Review `_create_budget_allocation_for_project_year()` method
   - Ensure it reads from `AOPProjectYear.planned` (already does - line 1120)
   - Verify historical vs current year logic uses user-selected fiscal year
   - Ensure no circular dependencies

**Files to Modify**:
- `core_platform/services/finance/capex/aop/aop_upload_service.py`:
  - `_extract_year_allocations()` method (lines 1496-1700)
  - `_validate_row()` method (line 1238 - where it calls _extract_year_allocations)
  - `_validate_and_prepare_data()` method (to pass fiscal_year through)
- `core_platform/services/finance/capex/aop/aop_project_service.py` (lines 1064-1177)

### Phase 5: Make Current Fiscal Year Prominent Everywhere

**Goal**: Default all displays, metrics, and operations to current fiscal year

**Tasks**:
1. Update all budget queries to default to current fiscal year
   - `BudgetQueryService.list_budget_allocations()` - default fiscal_year
   - `BudgetAnalyticsService` methods - default fiscal_year
   - All API endpoints - make fiscal_year optional, default to current

2. Update frontend to default to current fiscal year
   - Budget allocations page: Default fiscal year selector
   - Proposal creation: Default fiscal year
   - All metric cards: Show current fiscal year first
   - Filters: Pre-select current fiscal year

3. Add current fiscal year indicators
   - Badge/label showing "Current FY" in tables
   - Highlight current fiscal year rows
   - Summary cards show current fiscal year prominently

**Files to Modify**:
- `core_platform/services/finance/capex/budget/query_service.py`
- `core_platform/services/finance/capex/budget/analytics_service.py`
- `api_gateway/routers/finance/capex/budget.py`
- Frontend: All budget/proposal views

### Phase 6: Testing & Validation

**Goal**: Ensure single source of truth works correctly

**Tasks**:
1. Test AOP upload flow
   - Upload AOP with multiple fiscal years
   - Verify BudgetAllocation created from AOPProjectYear.planned
   - Verify historical vs current year logic

2. Test budget mutations
   - Create proposal → Verify only BudgetAllocation updated
   - Approve proposal → Verify BudgetAllocation updated
   - Verify AOPProjectYear values computed correctly

3. Test current fiscal year defaults
   - Create proposal without fiscal_year → Should default to current
   - Query budgets without fiscal_year → Should default to current
   - Verify UI shows current fiscal year prominently

4. Performance testing
   - Verify computed AOPProjectYear values don't slow queries
   - Test with large datasets

## Success Criteria

- [ ] AOPProjectYear.planned is never written to by budget mutations
- [ ] BudgetAllocation is the only place where allocated/reserved are written
- [ ] AOPProjectYear.allocated_amount/reserved_amount are computed (not stored)
- [ ] Current fiscal year is determined centrally and used as default everywhere
- [ ] AOP Project Years view is removed/integrated
- [ ] All metrics default to current fiscal year
- [ ] Proposal creation defaults to current fiscal year
- [ ] No dual updates in codebase
- [ ] All tests passing
- [ ] Performance acceptable

## Migration Notes

**Backward Compatibility**:
- Keep `AOPProjectYear.allocated_amount` and `reserved_amount` columns for now
- Mark them as deprecated/computed in entity
- Can remove columns later after full migration

**Data Migration**:
- No data migration needed if using computed properties
- If using database view, existing data remains valid

## Risks & Mitigations

**Risk 1**: Performance degradation from computed properties
- **Mitigation**: Use database view or materialized columns, cache results

**Risk 2**: Breaking existing queries
- **Mitigation**: Full audit of all AOPProjectYear reads, update gradually

**Risk 3**: Current fiscal year logic inconsistent
- **Mitigation**: Centralize in utility function, use everywhere

## Timeline Estimate

- **Phase 1**: 2-3 days (Current fiscal year infrastructure)
- **Phase 2**: 3-4 days (Remove dual updates)
- **Phase 3**: 2-3 days (Remove AOP Project Years view)
- **Phase 4**: 1-2 days (AOP upload flow)
- **Phase 5**: 3-4 days (Current fiscal year prominence)
- **Phase 6**: 2-3 days (Testing)

**Total**: ~2-3 weeks

## References

- `BUDGET_ARCHITECTURE.md` - Current architecture
- `../architecture/BUDGET_TRACKING_REFACTORING.md` - Existing refactoring plan
- `core_platform/services/finance/capex/aop/aop_project_service.py` - AOP upload logic
- `core_platform/services/finance/capex/budget/mutation_service.py` - Budget mutations

## Implementation Todos

### Phase 1: Current Fiscal Year Infrastructure ✅ (COMPLETE)
- [x] Create centralized `get_current_fiscal_year()` utility function
- [x] Update budget queries to default to current fiscal year
- [x] Update AOP upload to use current fiscal year for filtering
- [ ] Update proposal creation to default to current fiscal year

### Phase 2: Make AOPProjectYear Source of Truth
- [ ] Verify dual updates are removed (check mutation_service.py)
- [ ] Make AOPProjectYear.allocated_amount/reserved_amount come from Excel (not computed)
- [ ] Add persistent `total_budget` column to AOPProject table
- [ ] Update AOPProject.total_budget when years are added/updated
- [ ] Remove computed `@property` for total_budget
- [ ] Clarify BudgetAllocation purpose (unbudgeted, playbook-level, reserved funds)

### Phase 3: Remove AOP Project Years View
- [ ] Audit and identify AOP Project Years UI components to remove/integrate
- [ ] Remove standalone AOP Project Years view, integrate into main views

### Phase 4: AOP Upload Flow ✅ (COMPLETE)
- [x] Verify AOP upload flow properly uses AOPProjectYear as source
- [x] Update upload service to use current fiscal year defaults
- [x] Fix fiscal year extraction to filter by user-selected fiscal year

### Phase 5: Current Fiscal Year Prominence
- [ ] Make current fiscal year prominent in all budget displays
- [ ] Update proposal creation to default to current fiscal year

### Phase 6: Testing
- [ ] Test that AOPProjectYear is source of truth for budgeted projects
- [ ] Test that BudgetAllocation works for unbudgeted proposals
- [ ] Test AOP upload creates correct AOPProjectYear records
- [ ] Test AOPProject.total_budget is updated correctly

