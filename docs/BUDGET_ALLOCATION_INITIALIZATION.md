# Budget Allocation Initialization Strategy

**Problem:** AOP projects don't automatically create `BudgetAllocation` records  
**Current Status:** TEMPORARY fix in `CrossUtilizationService` creates on-the-fly  
**Long-term Solution:** Automatic creation during AOP upload + one-time migration

---

## 🔴 Current Issue

**Location:** `core_platform/services/finance/cross_utilization_service.py:486-531`

```python
# TEMPORARY FIX FOR DEMO: Find or create budget allocation on-the-fly
# TODO: Remove this after implementing proper budget allocation initialization
```

**Problem:**
- When SPG allocates from AOP projects, we need `BudgetAllocation` records
- Currently creates them on-demand during allocation (not ideal)
- Should be created when AOP is uploaded or updated

---

## ✅ Long-term Solution

### Phase 1: One-Time Migration (IMMEDIATE)

Run the initialization script to create `BudgetAllocation` for all existing AOP projects:

```bash
# Dry run (see what would be created)
python scripts/initialize_budget_allocations_from_aop.py --dry-run

# Actual creation
python scripts/initialize_budget_allocations_from_aop.py --fiscal-year 2025

# Sync if AOP budgets changed after creation
python scripts/initialize_budget_allocations_from_aop.py --sync --fiscal-year 2025
```

**What it does:**
- Creates `BudgetAllocation` for every `AOPProject`
- Sets `total_budget` from `AOPProjectYear.planned`
- Links via `aop_project_id` foreign key
- Idempotent (skips if already exists)

### Phase 2: Automatic Creation (PRODUCTION)

Add to `AOPProjectService` to auto-create during upload:

**Location:** `core_platform/services/finance/capex/aop_project_service.py`

```python
async def create_project(self, project_data: Dict) -> AOPProject:
    """Create AOP project with automatic budget allocation."""
    
    # 1. Create AOPProject
    project = await self._project_repo.create(**project_data)
    
    # 2. Create AOPProjectYear records
    for year_data in project_data.get('years', []):
        year = await self._year_repo.create(
            aop_project_id=project.id,
            **year_data
        )
        
        # 3. AUTO-CREATE BudgetAllocation for this year
        await self._create_budget_allocation_for_project(
            project=project,
            fiscal_year=year.year,
            planned_budget=year.planned
        )
    
    return project

async def _create_budget_allocation_for_project(
    self,
    project: AOPProject,
    fiscal_year: int,
    planned_budget: Decimal
):
    """
    Create BudgetAllocation for an AOP project.
    
    This is the PROPER way to create budget allocations.
    Should be called when:
    - AOP project is created
    - AOP project year is added
    - AOP budget is updated
    """
    from core_platform.entities.finance.budget_allocation import BudgetAllocation
    from uuid import uuid4
    
    # Check if already exists
    stmt = select(BudgetAllocation).where(
        and_(
            BudgetAllocation.entity_type == 'Project',
            BudgetAllocation.entity_id == project.id,
            BudgetAllocation.fiscal_year == fiscal_year
        )
    )
    result = await self.session.execute(stmt)
    existing = result.scalar_one_or_none()
    
    if existing:
        # Update if budget changed
        if existing.total_budget != planned_budget:
            existing.total_budget = planned_budget
            await self.session.flush()
        return existing
    
    # Create new
    budget_alloc = BudgetAllocation(
        id=uuid4(),
        account_id=project.account_id,
        workspace_id=project.workspace_id,
        department_id=project.department_id,
        entity_type='Project',
        entity_id=project.id,
        budget_type='capex',
        fiscal_year=fiscal_year,
        category='project_budget',
        total_budget=planned_budget,
        allocated_amount=Decimal(0),
        reserved=Decimal(0),
        spent_amount=Decimal(0),
        is_active=True,
        aop_project_id=project.id,
        description=f"Budget for {project.name} (FY{fiscal_year})",
        created_by=project.created_by,
        updated_by=project.updated_by
    )
    
    self.session.add(budget_alloc)
    await self.session.flush()
    
    logger.info(
        f"✅ Created BudgetAllocation for {project.name}: "
        f"₹{planned_budget:,.2f} (FY{fiscal_year})"
    )
    
    return budget_alloc
```

### Phase 3: Remove Temporary Fix

Once Phase 1 & 2 are done, remove the temporary fix from `CrossUtilizationService`:

```python
# In allocate_from_projects(), lines 486-531
# DELETE THIS ENTIRE BLOCK:

# TEMPORARY FIX FOR DEMO: Find or create budget allocation on-the-fly
# ...
# If no budget allocation exists, create one (TEMPORARY)
# ...

# REPLACE WITH:

# Get budget allocation (should always exist now)
stmt = select(BudgetAllocation).where(
    and_(
        BudgetAllocation.entity_type == 'Project',
        BudgetAllocation.entity_id == aop_project_id,
        BudgetAllocation.fiscal_year == fiscal_year
    )
)
result = await self.session.execute(stmt)
budget_alloc = result.scalar_one_or_none()

if not budget_alloc:
    raise ResourceNotFoundException(
        f"Budget allocation not found for project {aop_project.name}. "
        f"This should have been created during AOP upload."
    )
```

---

## 🎯 Implementation Checklist

### Before Demo (URGENT)

- [ ] Run initialization script for FY 2025
  ```bash
  python scripts/initialize_budget_allocations_from_aop.py --fiscal-year 2025
  ```
- [ ] Verify all AOP projects have budget allocations
  ```sql
  SELECT 
      ap.id,
      ap.name,
      ba.id as budget_allocation_id,
      ba.total_budget
  FROM aop_projects ap
  LEFT JOIN budget_allocations ba ON ba.entity_id = ap.id AND ba.entity_type = 'Project'
  WHERE ba.id IS NULL;
  ```
- [ ] Should return 0 rows (all projects have allocations)

### After Demo (PRODUCTION)

- [ ] Add `_create_budget_allocation_for_project()` to `AOPProjectService`
- [ ] Call it in `create_project()`, `update_project()`, `add_year()`
- [ ] Test with new AOP upload
- [ ] Verify budget allocations auto-created
- [ ] Remove temporary fix from `CrossUtilizationService`
- [ ] Add error if budget allocation missing (should never happen now)

---

## 🔍 Verification Queries

**Check if all projects have budget allocations:**
```sql
SELECT 
    COUNT(*) as total_projects,
    COUNT(ba.id) as with_budget_allocation,
    COUNT(*) - COUNT(ba.id) as missing_budget_allocation
FROM aop_projects ap
LEFT JOIN budget_allocations ba 
    ON ba.entity_id = ap.id 
    AND ba.entity_type = 'Project'
    AND ba.fiscal_year = 2025
WHERE ap.deleted_at IS NULL;
```

**List projects without budget allocations:**
```sql
SELECT 
    ap.id,
    ap.project_no,
    ap.name,
    ap.department_id,
    d.name as department_name
FROM aop_projects ap
LEFT JOIN departments d ON d.id = ap.department_id
LEFT JOIN budget_allocations ba 
    ON ba.entity_id = ap.id 
    AND ba.entity_type = 'Project'
    AND ba.fiscal_year = 2025
WHERE ba.id IS NULL 
  AND ap.deleted_at IS NULL;
```

**Check budget allocation details:**
```sql
SELECT 
    ap.name as project_name,
    ap.project_no,
    ba.total_budget,
    ba.allocated_amount,
    ba.reserved,
    ba.spent_amount,
    (ba.total_budget - ba.allocated_amount - ba.reserved) as available
FROM aop_projects ap
JOIN budget_allocations ba 
    ON ba.entity_id = ap.id 
    AND ba.entity_type = 'Project'
    AND ba.fiscal_year = 2025
WHERE ba.is_active = true
ORDER BY ap.name;
```

---

## 💡 Why This Matters

**Problem with Temporary Fix:**
1. Creates budget allocations during allocation (late)
2. Might miss some edge cases
3. Harder to track budget history
4. Can't report on available budget before allocation

**Benefits of Proper Solution:**
1. Budget allocations exist from day 1
2. Can show available budget in dashboards
3. Can reserve budget before approval
4. Complete audit trail from upload
5. Cleaner code, no "TEMPORARY" comments

---

## 🚀 Rollout Plan

### Week 1 (Before Demo)
- Run initialization script ✅
- Verify all projects have allocations ✅
- Keep temporary fix (safety net) ✅

### Week 2 (After Demo)
- Implement Phase 2 (automatic creation)
- Test with new AOP upload
- Verify works as expected

### Week 3 (Production)
- Remove temporary fix
- Add error handling
- Monitor for issues

### Week 4 (Cleanup)
- Remove initialization script (one-time use)
- Update documentation
- Close tickets

---

## 📞 Support

If budget allocations are missing:

1. **Check if script was run:**
   ```bash
   python scripts/initialize_budget_allocations_from_aop.py --dry-run
   ```

2. **Run initialization:**
   ```bash
   python scripts/initialize_budget_allocations_from_aop.py --fiscal-year 2025
   ```

3. **If still issues:**
   - Check AOP project has year data
   - Check `planned` budget is set
   - Check database constraints
   - Review logs for errors

---

**Status:** Script ready, waiting for execution before demo  
**Owner:** Backend team  
**Priority:** HIGH (required for demo)

