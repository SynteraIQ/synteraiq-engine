# AOP Excel Mapping & Excel-Like View Plan

## Overview

1. **1-1 Mapping**: Ensure all Excel columns map directly to AOP Project entity fields (except Project_Year allocations which are special)
2. **Excel-Like View**: Create a spreadsheet-style view in UI for viewing all projects in an Excel-like grid

## Part 1: 1-1 Excel Field to Project Field Mapping

### Current State Issues

1. **`cost` field**: Maps to `total_budget` but entity doesn't store it - it's calculated from year allocations
2. **Unused fields in config**: `project_background`, `spent_till_date` don't exist in entity
3. **Missing field**: `location` exists in entity but not in mapping config
4. **Default inconsistencies**: `type` and `nature` defaults differ between config and entity

### Clean 1-1 Mapping Requirements

**Excel Column → Project Entity Field** (direct mapping, no special handling):

| Excel Column | Project Field | Type | Required | Notes |
|--------------|---------------|------|----------|-------|
| Project Name | `name` | String(255) | Yes | - |
| Department | `department_id` | UUID | Yes | Via `get_or_create_by_name()` lookup |
| Project No | `project_no` | String(50) | **Always Auto-generated** | Format: `{DEPARTMENT_CODE}-{YEAR}-{SEQUENCE}` (e.g., `AR-2025-001`) |
| Type | `type` | String(100) | No | Enum mapping |
| Nature | `nature` | String(100) | No | Enum mapping |
| Priority | `priority` | String(50) | No | Enum mapping |
| Description | `description` | Text | No | - |
| Category | `category` | String(100) | No | - |
| Status | `status` | String(100) | No | Default: 'draft' |
| WBS Number | `wbs_number` | String(100) | No | - |
| IO/WBS Issued | `io_wbs_issued` | Boolean | No | Default: false |
| Covered in MYTP | `covered_in_mytp` | Boolean | No | Default: false |
| Location | `location` | String(200) | No | **MISSING FROM CONFIG** |

**Special Fields** (NOT direct mapping):
- **Project No**: Always auto-generated - Format: `{DEPARTMENT_CODE}-{YEAR}-{SEQUENCE}`
  - Department code from department lookup (e.g., "AR")
  - Year from upload fiscal year or current year (e.g., "2025")
  - Sequence number (3 digits, auto-increment per department+year, e.g., "001")
  - Example: `AR-2025-001`, `AR-2025-002`, `ENG-2025-001`
  - Excel column ignored (always auto-generated)
- **Cost/Budget**: Stored as `project_cost` (optional, for reference only)
  - Excel "cost" column → `AOPProject.project_cost`
  - Used only for reference, NOT for calculations
  - Total Budget always calculated from `sum(AOPProjectYear.planned)`
- **Approved**: Flows to Budget Allocations
  - Excel "Previously Approved Value for FY2025" → `AOPProjectYear.approved`
  - Automatically sets `BudgetAllocation.allocated_amount = approved` on upload
- **Year Allocations**: Extracted dynamically from columns like "FY2025", "Value for FY2025", etc.
  - `planned` → `AOPProjectYear.planned` → `BudgetAllocation.total_budget`
  - `approved` → `AOPProjectYear.approved` → `BudgetAllocation.allocated_amount`

**Fields to Remove/Change from Config**:
- `project_background` - No corresponding entity field
- `spent_till_date` - No corresponding entity field
- `project_no` - Always auto-generated, Excel column should be ignored (keep in config but mark as auto-generated only)

### Implementation Steps

1. **Remove unused fields** from `aop_column_mapping.json`:
   - Remove `project_background`
   - Remove `spent_till_date`

2. **Add missing field** to `aop_column_mapping.json`:
   - Add `location` field mapping with aliases

3. **Fix `cost` field handling**:
   - Keep `cost` in config but document it's used for year allocation fallback only
   - Don't store `total_budget` in project data - service calculates from year allocations

4. **Align defaults**:
   - Update entity defaults OR config defaults to match
   - Recommendation: Use entity defaults (empty string for `type`, `nature`)

5. **Update project_no generation**:
   - Always auto-generate project_no (ignore Excel column even if present)
   - Format: `{DEPARTMENT_CODE}-{YEAR}-{SEQUENCE}`
   - Get department code from department lookup (department.code)
   - Get fiscal year from upload context or current year
   - Generate sequence number (3 digits, padded, unique per department+year)
   - Check existing projects to ensure uniqueness
   - Example: `AR-2025-001`, `AR-2025-002`, `ENG-2025-001`

6. **Update validation logic**:
   - Ensure `_validate_row` doesn't try to set `total_budget` on project
   - Only use `cost` for year allocation extraction fallback
   - Always auto-generate project_no, never use Excel column value

---

## Part 2: Excel-Like Spreadsheet View

### Requirements

Users want to view all projects in an Excel-like grid/spreadsheet view:
- All Excel columns visible as columns
- All projects as rows
- Excel-like editing feel (maybe read-only initially)
- Toggle between "List View" (current LinearTable) and "Excel View" (new spreadsheet)

### Component Architecture

**New Component**: `ProjectSpreadsheetView.tsx`

**Features**:
1. **Grid Layout**: Excel-like table with fixed/sticky header
2. **Columns**: Show all project fields in same order as Excel upload
3. **Sorting**: Click column headers to sort
4. **Filtering**: Column filters (dropdown/search per column)
5. **Scrolling**: Horizontal + vertical scroll
6. **Export**: Export to Excel/CSV
7. **View Toggle**: Switch between List View and Excel View

### UI Location

**In `AopMergedView.tsx`**:
- Add view toggle: "List View" | "Excel View" tabs/buttons
- Conditionally render:
  - List View: Current `ProjectList` component (LinearTable)
  - Excel View: New `ProjectSpreadsheetView` component

### Component Structure

```tsx
// ProjectSpreadsheetView.tsx
export function ProjectSpreadsheetView({
  projects,
  selectedProject,
  onSelectProject,
}: ProjectSpreadsheetViewProps) {
  // Column definitions matching Excel order
  const columns = [
    { key: 'project_no', label: 'Project No', width: 120 },
    { key: 'name', label: 'Project Name', width: 200 },
    { key: 'department', label: 'Department', width: 150 },
    { key: 'type', label: 'Type', width: 120 },
    { key: 'nature', label: 'Nature', width: 120 },
    { key: 'priority', label: 'Priority', width: 100 },
    { key: 'status', label: 'Status', width: 100 },
    { key: 'category', label: 'Category', width: 120 },
    { key: 'description', label: 'Description', width: 250 },
    { key: 'location', label: 'Location', width: 150 },
    { key: 'wbs_number', label: 'WBS Number', width: 120 },
    { key: 'io_wbs_issued', label: 'IO/WBS Issued', width: 120 },
    { key: 'covered_in_mytp', label: 'Covered in MYTP', width: 120 },
    // Year allocations as separate columns (FY2025 Planned, FY2025 Approved, etc.)
  ];

  // Excel-like grid with:
  // - Fixed header row
  // - Sortable columns
  // - Filterable columns
  // - Horizontal/vertical scroll
  // - Row selection/highlighting
}
```

### Implementation Options

**Option 1: Build Custom Spreadsheet Component**
- Pros: Full control, matches design system
- Cons: More work, need to build sorting/filtering

**Option 2: Use Existing Library (e.g., `react-data-grid`, `@tanstack/react-table`)**
- Pros: Faster, proven solution
- Cons: May need styling adjustments

**Option 3: Use `LinearTable` with Excel-like styling**
- Pros: Reuse existing component
- Cons: Less Excel-like feel

**Recommendation**: Option 2 - Use `@tanstack/react-table` with custom Excel-like styling (compact, grid-like appearance)

### Column Order (Matching Excel Upload Order)

1. Project No
2. Project Name
3. Department
4. Type
5. Nature
6. Priority
7. Status
8. Category
9. Description
10. Location
11. WBS Number
12. IO/WBS Issued
13. Covered in MYTP
14. **Year Allocations** (dynamically added columns):
    - FY2024 Planned
    - FY2024 Approved
    - FY2024 Actuals
    - FY2025 Planned
    - FY2025 Approved
    - ... (all years from year allocations)

### Features to Implement

1. **Sorting**: Click column header to sort ascending/descending
2. **Column Filters**: Dropdown/search per column
3. **Column Resizing**: Drag column borders to resize
4. **Row Selection**: Click row to select (same as list view)
5. **Sticky Header**: Header row stays visible when scrolling
6. **Horizontal Scroll**: Scroll horizontally to see all columns
7. **Export**: Button to export current view to Excel/CSV
8. **View Toggle**: Easy switch between List and Excel view

---

## Implementation Plan

### Phase 1: Clean Mapping Config & Budget Tracking (Backend)

#### 1.1: Database Migration
1. Add `project_cost` column to `aop_projects` table (nullable DECIMAL(15,2))

#### 1.2: Entity Updates
1. Add `project_cost` field to `AOPProject` entity (optional, for reference)

#### 1.3: Mapping Config Cleanup
1. Remove `project_background` from `aop_column_mapping.json`
2. Remove `spent_till_date` from `aop_column_mapping.json`
3. Add `location` field to `aop_column_mapping.json`
4. Update `project_no` in config to mark as `always_auto_generate: true` (ignore Excel column)

#### 1.4: Upload Service Updates
1. Update `_validate_row` to map `location` field
2. Update `_validate_row` to always auto-generate project_no (ignore Excel value)
3. Update `_validate_row` to store `cost` → `project_cost` (optional, for reference only)
4. Create `_generate_project_no()` method:
   - Format: `{DEPARTMENT_CODE}-{YEAR}-{SEQUENCE}`
   - Get department code from department lookup
   - Get fiscal year from upload context or current year
   - Query existing projects to find next sequence number
   - Ensure uniqueness within account+workspace+department+year

#### 1.5: Budget Allocation Updates
1. Update `_create_budget_allocation_for_project_year` to:
   - Set `BudgetAllocation.total_budget = year_entity.planned` (existing)
   - Set `BudgetAllocation.allocated_amount = year_entity.approved or Decimal(0)` (NEW)

#### 1.6: Defaults & Testing
1. Update entity defaults OR config defaults to align
2. Test upload with all fields (verify project_no format)
3. Test `project_cost` storage (optional field)
4. Test `approved` → `BudgetAllocation.allocated_amount` flow

**Files**:
- `alembic/versions/XXXX_add_project_cost_to_aop_projects.py` (new migration)
- `core_platform/entities/finance/capex/aop_project.py` (add project_cost field)
- `core_platform/configuration/finance/aop_column_mapping.json`
- `core_platform/services/finance/capex/aop/aop_upload_service.py`
- `core_platform/services/finance/capex/aop/aop_project_service.py` (update budget allocation creation)

### Phase 2: Excel-Like View Component (Frontend)

1. Install `@tanstack/react-table` (if not already installed)
2. Create `ProjectSpreadsheetView.tsx` component
3. Define column structure matching Excel order
4. Implement Excel-like grid styling (compact, grid lines)
5. Add sorting functionality
6. Add column filtering
7. Add horizontal/vertical scrolling
8. Add export to Excel/CSV functionality
9. Add view toggle in `AopMergedView.tsx`
10. Test with real project data

**Files**:
- `apps/admin/src/features/capex/projects/ui/ProjectSpreadsheetView.tsx` (new)
- `apps/admin/app/[slug]/playbooks/[playbookSlug]/aop/views/AopMergedView.tsx`
- `apps/admin/src/features/capex/projects/ui/index.ts` (export)

### Phase 3: Year Allocation Columns (Frontend)

1. Extract unique fiscal years from all projects
2. Dynamically add columns for each year:
   - `FY{year} Planned`
   - `FY{year} Approved`
   - `FY{year} Actuals`
   - `FY{year} Estimate`
   - `FY{year} Likely`
3. Render year allocation data in corresponding cells
4. Group year columns visually (maybe with section header)

**Files**:
- `apps/admin/src/features/capex/projects/ui/ProjectSpreadsheetView.tsx`

---

## Success Criteria

### Phase 1: Mapping & Budget Tracking
1. ✅ All Excel columns map 1-1 to project fields (except year allocations)
2. ✅ No unused fields in mapping config
3. ✅ All entity fields have corresponding Excel column mappings
4. ✅ `project_cost` field added and populated (optional)
5. ✅ `approved` amounts flow to `BudgetAllocation.allocated_amount`
6. ✅ `total_budget` always calculated from `sum(planned)` (source of truth)
7. ✅ Project numbers auto-generated in format `{DEPT_CODE}-{YEAR}-{SEQ}`

### Phase 2: Excel-Like View
8. ✅ Excel-like view shows all projects in spreadsheet format
9. ✅ Column order matches Excel upload order
10. ✅ Sorting and filtering work in Excel view
11. ✅ Users can toggle between List View and Excel View
12. ✅ Year allocations displayed as separate columns per fiscal year

---

## Questions for User

1. **Year Allocation Columns**: Should year allocations be:
   - Separate columns per year+type (FY2025 Planned, FY2025 Approved, etc.)?
   - Grouped by year with sub-columns?
   - Collapsed/expandable groups?

2. **Editing**: Should Excel view be read-only initially, or allow inline editing?

3. **Export**: Should export include all projects or only filtered/visible?

4. **Performance**: How many projects expected? (Affects pagination/virtualization)

5. **Column Widths**: Fixed widths or auto-size based on content?

