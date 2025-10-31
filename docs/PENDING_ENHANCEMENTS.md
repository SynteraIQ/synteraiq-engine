# Pending Enhancements 📋

**Date:** 2025-10-31
**Status:** Documented for future implementation

---

## 🔢 Enhancement: Auto-Generate AOP Project Numbers

### Current Status: ❌ NOT IMPLEMENTED

**What's Implemented:**
- ✅ **Proposal numbers** are auto-generated: `AR-2025-001`, `IT-2025-042`
- ❌ **AOP project numbers** come from Excel upload or fallback to `AUTO-{UUID}`

**Required Format:**
```
{DEPT_CODE}-{YYYY}-{XXX}
```

**Examples:**
- AERO → `AR-2025-001`
- IT → `IT-2025-001`
- Cargo → `CG-2025-001`

---

### Current Implementation

**✅ Proposals (Working):**
```python
# Location: core_platform/services/finance/capex/proposal_service.py:2955
async def _generate_proposal_number(
    self,
    department_id: UUID,
    fiscal_year: Optional[int] = None
) -> str:
    """
    Format: {DEPT_CODE}-{YYYY}-{XXX}
    Example: AR-2025-001, IT-2025-042
    """
    dept_code = department.code.upper()  # From Department entity
    year = fiscal_year or datetime.now().year
    sequence = count + 1  # Department + Year scoped
    
    return f"{dept_code}-{year}-{sequence:03d}"
```

**❌ AOP Projects (Fallback):**
```python
# Location: core_platform/services/finance/capex/aop_upload_service.py:1055
if 'project_no' not in extracted_data or not extracted_data.get('project_no'):
    extracted_data['project_no'] = f"AUTO-{uuid4().hex[:8].upper()}"
    # ❌ Should generate: AR-2025-001 format instead
```

---

### What Needs to Be Done

**1. Add `_generate_project_number()` to AOPProjectService**

```python
# Location: core_platform/services/finance/capex/aop_project_service.py

async def _generate_project_number(
    self,
    department_id: UUID,
    fiscal_year: int
) -> str:
    """
    Auto-generate project number with department code.
    
    Format: {DEPT_CODE}-{YYYY}-{XXX}
    Example: AR-2025-001, CG-2025-042
    
    Args:
        department_id: Department ID
        fiscal_year: Fiscal year from upload
        
    Returns:
        Generated project number
    """
    from core_platform.repositories.core.department import DepartmentRepository
    from sqlalchemy import select, func, and_
    
    # Get department to extract code
    dept_repo = DepartmentRepository(self.session)
    department = await dept_repo.get_by_id(department_id)
    
    if not department or not department.code:
        logger.warning(f"Department {department_id} has no code, using generic")
        dept_code = "PRJ"
    else:
        dept_code = department.code.upper()
    
    # Get next sequence number for this department + year
    pattern = f"{dept_code}-{fiscal_year}-%"
    
    stmt = select(func.count(AOPProject.id)).where(
        and_(
            AOPProject.project_no.like(pattern),
            AOPProject.department_id == department_id,
            AOPProject.fiscal_year == fiscal_year
        )
    )
    
    result = await self.session.execute(stmt)
    count = result.scalar() or 0
    
    # Next sequence number
    sequence = count + 1
    
    # Generate project number
    project_no = f"{dept_code}-{fiscal_year}-{sequence:03d}"
    
    logger.info(
        f"Generated project number: {project_no}\n"
        f"  Department: {department.name} ({dept_code})\n"
        f"  Year: {fiscal_year}\n"
        f"  Sequence: {sequence}"
    )
    
    return project_no
```

**2. Update AOP Upload Service**

```python
# Location: core_platform/services/finance/capex/aop_upload_service.py:1053-1055

# OLD (current):
if 'project_no' not in extracted_data or not extracted_data.get('project_no'):
    extracted_data['project_no'] = f"AUTO-{uuid4().hex[:8].upper()}"

# NEW (proposed):
if 'project_no' not in extracted_data or not extracted_data.get('project_no'):
    # Auto-generate using department code and fiscal year
    department_id = extracted_data.get('department_id')  # Resolved earlier
    fiscal_year = extracted_data.get('fiscal_year') or datetime.now().year
    
    extracted_data['project_no'] = await self._aop_service._generate_project_number(
        department_id=department_id,
        fiscal_year=fiscal_year
    )
```

**3. Ensure Department Codes Exist**

Departments must have `code` field populated:
```sql
-- Check current department codes
SELECT id, name, code FROM departments;

-- Update missing codes (example):
UPDATE departments SET code = 'AR' WHERE name = 'AERO';
UPDATE departments SET code = 'IT' WHERE name = 'IT';
UPDATE departments SET code = 'CG' WHERE name = 'Cargo';
-- etc...
```

---

### Department Code Mapping (Reference)

From customer's Excel/requirements:

| Department Name | Code |
|----------------|------|
| AERO | AR |
| AOCC | AP |
| ARFF | AF |
| ASO | AS |
| Cargo | CG |
| CFL | CF |
| Corp Comm | CC |
| FMS | FM |
| EM | EM |
| GTD | GT |
| Guest Relations | GR |
| HR | HR |
| IT | IT |
| Landscape | LP |
| Non-Aero | NA |
| P & C | PC |
| P&E | PE |
| Pax Ex | PX |
| S & V | SV |
| Environment | EV |
| Safety | SA |
| TOPS | TO |
| Transportation | TP |
| Innovex | IX |

---

### Technical Notes

**Sequence Scope:**
- Counter is per department + fiscal year
- Example: `AR-2025-001`, `AR-2025-002`, `AR-2026-001` (resets per year)

**Conflict Handling:**
- If department has no code: fallback to generic "PRJ"
- If duplicate detected: increment sequence
- Pattern matching: `{CODE}-{YEAR}-%` ensures proper scoping

**Database Schema:**
- `departments.code` already exists ✅
- `aop_projects.project_no` already exists ✅
- `aop_projects.fiscal_year` already exists ✅
- No migration needed, just service logic

---

### Testing Plan

**After Implementation:**

1. **Upload AOP without project_no column** → Should auto-generate `AR-2025-001`
2. **Upload multiple projects same dept** → Should sequence `AR-2025-002`, `AR-2025-003`
3. **Different fiscal years** → Should reset counter `AR-2026-001`
4. **Different departments** → Should use different codes `IT-2025-001`, `CG-2025-001`
5. **Department without code** → Should use fallback `PRJ-2025-001`

**SQL Verification:**
```sql
SELECT project_no, name, fiscal_year, d.name as dept_name, d.code
FROM aop_projects p
JOIN departments d ON p.department_id = d.id
ORDER BY project_no;
```

---

### Estimated Effort

- **Backend Implementation:** 1-2 hours
  - Add method to `AOPProjectService`
  - Update `AOPUploadService` to call it
  - Add logging and error handling
  
- **Testing:** 30 minutes
  - Test various scenarios above
  - Verify SQL queries
  
- **Total:** ~2-3 hours

---

### Priority

**Medium** - Nice to have, not blocking.

**Current workaround:**
- Excel file includes `project_no` column
- Or fallback generates `AUTO-{UUID}` which is acceptable for now

**Benefits when implemented:**
- Consistent numbering across proposals and projects
- Easy to identify department and year from number
- Professional appearance for customer reports
- Reduces manual effort in Excel preparation

---

### Related Files

**Service Layer:**
- `core_platform/services/finance/capex/aop_project_service.py`
- `core_platform/services/finance/capex/aop_upload_service.py`
- `core_platform/services/finance/capex/proposal_service.py` (reference implementation)

**Entities:**
- `core_platform/entities/core/department.py` (has `code` field)
- `core_platform/entities/finance/capex/aop_project.py` (has `project_no` field)

**Repository:**
- `core_platform/repositories/core/department.py`
- `core_platform/repositories/finance/capex/aop_project.py`

---

### Questions to Clarify (Future)

1. **Exact department codes** - Customer to provide final mapping
2. **Counter reset policy** - Confirm if yearly reset is desired
3. **Excel column** - Keep `project_no` optional or required?
4. **Backfill existing projects?** - Or only for new uploads?

---

**Status:** 📝 Documented, ready for implementation when customer confirms requirements.


