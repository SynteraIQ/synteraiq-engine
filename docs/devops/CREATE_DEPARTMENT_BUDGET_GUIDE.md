# Create Department Budget - Quick Guide 📊

**Time:** 5 minutes
**Purpose:** Create department-level budget allocation for non-cross-util proposals

---

## 🎯 What is Department Budget?

**Department budget allocation** is for the **entire department**, not individual projects.

- **Project budgets** = From AOP projects (for cross-utilization)
- **Department budgets** = For department as a whole (for regular proposals)

**When needed:**
- Non-cross-util proposals reserve from **department budget**
- Cross-util proposals use **project budgets**

---

## 📍 Where to Create

### Option 1: Via API (Recommended) ⭐

**Endpoint:** `POST /api/v1/finance/budget/allocations`

**Request:**
```json
{
    "department_id": "uuid-of-department",
    "fiscal_year": 2025,
    "category": "General",
    "total_budget": 10000000.00,
    "budget_type": "capex",
    "notes": "Department CapEx budget for FY2025"
}
```

**Full Example with curl:**
```bash
curl -X POST "http://localhost:8000/api/v1/finance/budget/allocations" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -d '{
    "department_id": "9ac251f4-895b-4444-a9fa-16f1e2636690",
    "fiscal_year": 2025,
    "category": "General",
    "total_budget": 10000000.00,
    "budget_type": "capex",
    "notes": "Engineering Department CapEx Budget"
  }'
```

**Response:**
```json
{
    "success": true,
    "data": {
        "id": "uuid...",
        "department_id": "uuid...",
        "fiscal_year": 2025,
        "total_budget": 10000000.00,
        "allocated_amount": 0.00,
        "reserved": 0.00,
        "available_budget": 10000000.00
    }
}
```

---

### Option 2: Via SQL (Quick & Dirty)

**Get Department ID First:**
```sql
SELECT id, name FROM departments WHERE name LIKE '%Engineering%';
-- Copy the id
```

**Create Budget Allocation:**
```sql
INSERT INTO budget_allocations (
    id,
    department_id,
    fiscal_year,
    budget_type,
    category,
    entity_type,
    entity_id,
    total_budget,
    allocated_amount,
    reserved,
    spent_amount,
    is_active,
    description,
    account_id,
    workspace_id,
    created_at,
    updated_at
)
SELECT
    gen_random_uuid(),
    d.id,  -- department_id
    2025,  -- fiscal_year
    'capex',  -- budget_type
    'General',  -- category
    'Department',  -- entity_type
    d.id,  -- entity_id (same as department for dept budgets)
    10000000.00,  -- total_budget (1 crore)
    0,  -- allocated_amount
    0,  -- reserved
    0,  -- spent_amount
    true,  -- is_active
    'Department CapEx budget for FY2025',  -- description
    d.account_id,
    d.workspace_id,
    NOW(),
    NOW()
FROM departments d
WHERE d.name = 'Engineering'  -- CHANGE THIS to your department
LIMIT 1;

-- Verify
SELECT
    id,
    department_id,
    fiscal_year,
    total_budget,
    available_budget
FROM budget_allocations
WHERE department_id IN (SELECT id FROM departments WHERE name = 'Engineering')
  AND fiscal_year = 2025
  AND budget_type = 'capex';
```

---

### Option 3: Via Python Script

**Create file:** `scripts/create_department_budget.py`

```python
"""
Create department budget allocation
"""
import asyncio
import sys
from decimal import Decimal
from uuid import UUID
from sqlalchemy import select

from core_platform.db.async_session import get_async_session_context
from core_platform.entities.finance.budget_allocation import BudgetAllocation
from core_platform.entities.core.department import Department


async def create_department_budget(
    department_name: str,
    fiscal_year: int,
    total_budget: Decimal
):
    """Create department budget allocation"""

    async with get_async_session_context() as session:
        # Find department
        stmt = select(Department).where(Department.name == department_name)
        result = await session.execute(stmt)
        department = result.scalar_one_or_none()

        if not department:
            print(f"❌ Department '{department_name}' not found")
            return

        # Check if budget already exists
        stmt = select(BudgetAllocation).where(
            BudgetAllocation.department_id == department.id,
            BudgetAllocation.fiscal_year == fiscal_year,
            BudgetAllocation.budget_type == 'capex'
        )
        result = await session.execute(stmt)
        existing = result.scalar_one_or_none()

        if existing:
            print(f"⚠️  Budget allocation already exists: {existing.id}")
            print(f"   Total: ₹{existing.total_budget:,.2f}")
            print(f"   Available: ₹{existing.available_budget:,.2f}")
            return

        # Create new budget allocation
        budget_alloc = BudgetAllocation(
            department_id=department.id,
            fiscal_year=fiscal_year,
            budget_type='capex',
            category='General',
            entity_type='Department',
            entity_id=department.id,
            total_budget=total_budget,
            allocated_amount=Decimal(0),
            reserved=Decimal(0),
            spent_amount=Decimal(0),
            is_active=True,
            description=f"{department.name} CapEx budget for FY{fiscal_year}",
            account_id=department.account_id,
            workspace_id=department.workspace_id
        )

        session.add(budget_alloc)
        await session.commit()

        print(f"✅ Created department budget:")
        print(f"   ID: {budget_alloc.id}")
        print(f"   Department: {department.name}")
        print(f"   Fiscal Year: {fiscal_year}")
        print(f"   Total Budget: ₹{total_budget:,.2f}")
        print(f"   Available: ₹{total_budget:,.2f}")


if __name__ == "__main__":
    if len(sys.argv) < 4:
        print("Usage: python create_department_budget.py <department_name> <fiscal_year> <amount>")
        print("Example: python create_department_budget.py 'Engineering' 2025 10000000")
        sys.exit(1)

    dept_name = sys.argv[1]
    fiscal_year = int(sys.argv[2])
    amount = Decimal(sys.argv[3])

    asyncio.run(create_department_budget(dept_name, fiscal_year, amount))
```

**Run:**
```bash
python scripts/create_department_budget.py "Engineering" 2025 10000000
```

---

## 🧪 Verification

### Check via SQL:
```sql
SELECT
    ba.id,
    d.name as department_name,
    ba.fiscal_year,
    ba.budget_type,
    ba.total_budget,
    ba.allocated_amount,
    ba.reserved,
    ba.available_budget,
    ba.is_active
FROM budget_allocations ba
JOIN departments d ON d.id = ba.department_id
WHERE ba.fiscal_year = 2025
  AND ba.budget_type = 'capex'
  AND ba.entity_type = 'Department'
ORDER BY d.name;
```

### Check via API:
```bash
curl -X GET "http://localhost:8000/api/v1/finance/budget/allocations?fiscal_year=2025&budget_type=capex" \
  -H "Authorization: Bearer YOUR_TOKEN"
```

---

## 📊 Budget Amounts Guide

### Sample Department Budgets:

| Department | Amount (₹) | Amount Text |
|------------|-----------|-------------|
| Engineering | 10,000,000 | 1 Crore |
| Operations | 5,000,000 | 50 Lakhs |
| IT | 3,000,000 | 30 Lakhs |
| Finance | 2,000,000 | 20 Lakhs |
| HR | 1,000,000 | 10 Lakhs |

---

## 🎯 When to Use Each Budget Type

### Department Budget (This Guide)
```
Used for: Regular proposals within department budget
Entity Type: Department
Entity ID: Department ID
Flow: No cross-utilization needed
```

### Project Budget (AOP Script)
```
Used for: Cross-utilization between projects
Entity Type: Project
Entity ID: AOP Project ID
Flow: Cross-utilization when department budget insufficient
```

---

## ⚠️ Common Issues

### Issue 1: "Budget allocation already exists"

**Check:**
```sql
SELECT * FROM budget_allocations
WHERE department_id = 'your-dept-id'
  AND fiscal_year = 2025
  AND budget_type = 'capex';
```

**Fix:** Update existing instead of creating new:
```sql
UPDATE budget_allocations
SET total_budget = 10000000.00,
    updated_at = NOW()
WHERE department_id = 'your-dept-id'
  AND fiscal_year = 2025;
```

---

### Issue 2: "Department not found"

**Check:**
```sql
SELECT id, name FROM departments;
```

**Fix:** Use exact department name or ID

---

### Issue 3: "Workspace ID is required"

**Fix:** Ensure department has workspace_id:
```sql
UPDATE departments
SET workspace_id = 'your-workspace-id'
WHERE name = 'Engineering';
```

---

## 🚀 Quick Start (Fastest Way)

**Using Postman or curl:**

1. Get department ID:
   ```sql
   SELECT id FROM departments WHERE name = 'Engineering';
   ```

2. POST to API:
   ```bash
   POST http://localhost:8000/api/v1/finance/budget/allocations

   Body:
   {
       "department_id": "uuid-from-step-1",
       "fiscal_year": 2025,
       "category": "General",
       "total_budget": 10000000.00,
       "budget_type": "capex"
   }
   ```

3. Done! ✅

---

## 📋 Complete Example (All Departments)

```sql
-- Create budgets for all departments in one go
INSERT INTO budget_allocations (
    id,
    department_id,
    fiscal_year,
    budget_type,
    category,
    entity_type,
    entity_id,
    total_budget,
    allocated_amount,
    reserved,
    spent_amount,
    is_active,
    description,
    account_id,
    workspace_id,
    created_at,
    updated_at
)
SELECT
    gen_random_uuid(),
    d.id,
    2025,
    'capex',
    'General',
    'Department',
    d.id,
    10000000.00,  -- 1 crore for all depts
    0,
    0,
    0,
    true,
    d.name || ' CapEx budget for FY2025',
    d.account_id,
    d.workspace_id,
    NOW(),
    NOW()
FROM departments d
WHERE d.account_id IS NOT NULL  -- Only active departments
  AND NOT EXISTS (
      -- Don't create duplicates
      SELECT 1 FROM budget_allocations ba
      WHERE ba.department_id = d.id
        AND ba.fiscal_year = 2025
        AND ba.budget_type = 'capex'
  );

-- Verify
SELECT COUNT(*) as total_created FROM budget_allocations
WHERE fiscal_year = 2025 AND budget_type = 'capex' AND entity_type = 'Department';
```

---

## 🎯 Summary

**Fastest:** API call (1 minute)
**Easiest:** SQL script (2 minutes)
**Most flexible:** Python script (5 minutes)

**Recommended:** Use API via Postman/curl for production

**Location:** `POST /api/v1/finance/budget/allocations`

**Done!** Department budgets created! ✅

