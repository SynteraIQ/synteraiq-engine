# AOPProjectService - Architectural Violations Report

## File Size: 1210 lines

---

## 🚨 CRITICAL VIOLATIONS (9 total)

### 1. Direct SQL in Service (8 calls)

Services should **delegate to repository**, not execute SQL directly.

---

### Violation #1: `_update_year_allocations()` - Line 604

**Current (❌ WRONG):**
```python
async def _update_year_allocations(self, project_id, year_data, user_id):
    # Delete existing
    stmt = delete(AOPProjectYear).where(AOPProjectYear.project_id == project_id)
    await self.session.execute(stmt)  # ❌ Service doing SQL!
```

**Should be (✅ CORRECT):**
```python
# SERVICE:
async def _update_year_allocations(self, project_id, year_data, user_id):
    await self._year_repo.delete_by_project(project_id)  # ✅ Delegate to repo

# REPOSITORY (AOPProjectYearRepository):
async def delete_by_project(self, project_id: UUID):
    stmt = delete(AOPProjectYear).where(AOPProjectYear.project_id == project_id)
    await self.session.execute(stmt)
```

**Impact:** Move 1 query to repository

---

### Violation #2: `delete_project()` - Line 665

**Current (❌ WRONG):**
```python
async def delete_project(self, project_id, account_id, user_id):
    stmt = update(AOPProject).where(AOPProject.id == project_id).values(
        deleted_at=datetime.now(),
        deleted_by=user_id
    )
    await self.session.execute(stmt)  # ❌ Service doing SQL!
```

**Should be (✅ CORRECT):**
```python
# SERVICE:
async def delete_project(self, project_id, account_id, user_id):
    project = await self._project_repo.get_by_id(project_id, account_id)
    if not project:
        return False
    await self._project_repo.soft_delete(project_id, user_id)  # ✅ Use repo

# REPOSITORY:
async def soft_delete(self, entity_id: UUID, user_id: UUID):
    stmt = update(AOPProject).where(...).values(...)
    await self.session.execute(stmt)
```

**Impact:** Move 1 query to repository (or use BaseRepository.soft_delete if it exists)

---

### Violation #3: `_create_budget_allocation_for_project_year()` - Line 965

**Current (❌ WRONG):**
```python
async def _create_budget_allocation_for_project_year(self, ...):
    stmt = select(BudgetAllocation).where(...)
    result = await self.session.execute(stmt)  # ❌ Service doing SQL!
    existing = result.scalar_one_or_none()
```

**Should be (✅ CORRECT):**
```python
# SERVICE:
async def _create_budget_allocation_for_project_year(self, ...):
    existing = await self._budget_repo.find_by_project_and_year(...)  # ✅ Use repo

# REPOSITORY:
async def find_by_project_and_year(self, project_id, fiscal_year):
    stmt = select(BudgetAllocation).where(...)
    result = await self.session.execute(stmt)
    return result.scalar_one_or_none()
```

**Impact:** Move 1 query to BudgetAllocationRepository

---

### Violation #4-8: `get_project_with_details()` - Lines 1084, 1108, 1142, 1164, 1173

**Current (❌ WRONG):**
```python
async def get_project_with_details(self, project_id, ...):
    # Multiple complex queries for:
    # - BudgetAllocation by project (Lines 1084, 1108)
    # - CapExProposal by project (Line 1142)
    # - CrossUtilizationAllocation by donor (Line 1164)
    # - CapExProposal by cross-util (Line 1173)

    # All using direct session.execute() ❌
```

**Should be (✅ CORRECT):**
```python
# SERVICE:
async def get_project_with_details(self, project_id, ...):
    project = await self._project_repo.get_by_id_with_details(project_id)
    budget_allocs = await self._budget_repo.find_by_project(project_id)
    proposals = await self._proposal_repo.find_by_project(project_id)
    # etc...

# REPOSITORIES: All SQL lives here
```

**Impact:** Create 4-5 new repository methods, move complex queries

---

## ⚠️  MEDIUM VIOLATION

### Mapper Import - Line 434

**Current (❌ WRONG):**
```python
# In SERVICE:
async def list_projects(self, ...):
    projects = await self._project_repo.list_by_account(...)

    # Service doing transformation! ❌
    from api_gateway.mappers.finance.capex.aop_mapper import AOPMapper
    items = []
    for project in projects:
        response_obj = AOPMapper.to_project_response(project)
        items.append(response_obj.model_dump())

    return ServiceResult.success_result(data={"items": items})
```

**Should be (✅ CORRECT):**
```python
# SERVICE: Returns entities
async def list_projects(self, ...):
    projects = await self._project_repo.list_by_account(...)
    return ServiceResult.success_result(data={"items": projects})  # ✅ Raw entities

# ROUTER: Does transformation
async def list_projects_endpoint(...):
    result = await service.list_projects(...)

    # Transform entities to DTOs
    items = [
        AOPMapper.to_project_response(project).model_dump()
        for project in result.data['items']
    ]

    return {"items": items, ...}
```

**Impact:** Move transformation from service to router

---

## Refactoring Priority

### 🔥 HIGH (Fix Now):
1. **Remove mapper import** - Move transformation to router
2. **Fix `delete_project`** - Use repository method
3. **Fix `_update_year_allocations`** - Use year repository

### 🟡 MEDIUM (Weekend):
4. **Fix `_create_budget_allocation_for_project_year`** - Use budget repository
5. **Refactor `get_project_with_details`** - Extract to repository methods

---

## Action Plan

### Step 1: Fix Mapper Violation (5 minutes)
```bash
1. Remove mapper import from service
2. Return raw entities in list_projects()
3. Add transformation in router
```

### Step 2: Fix Delete/Update Violations (10 minutes)
```bash
1. Add soft_delete() to AOPProjectRepository
2. Add delete_by_project() to AOPProjectYearRepository
3. Update service to use repository methods
```

### Step 3: Fix Budget Allocation Violation (15 minutes)
```bash
1. Add find_by_project_and_year() to BudgetAllocationRepository
2. Update _create_budget_allocation_for_project_year() to use it
```

### Step 4: Refactor get_project_with_details (30 minutes)
```bash
1. Create get_by_id_with_full_details() in repository
2. Move all complex queries there
3. Service just coordinates and transforms
```

---

## Expected Results

**Before:**
- 1210 lines
- 8 SQL violations
- 1 mapper violation

**After:**
- ~1100 lines (after extracting queries)
- 0 violations ✅
- Clean architecture ✅

---

## Ready?

Start with **Step 1 (easiest)**: Remove mapper import and move transformation to router.

