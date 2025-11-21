# AOP List View - UI Field Configuration

**Date:** 2025-11-20
**Purpose:** Define which fields to display in the AOP projects list page

## 📊 Recommended List View Columns

### Priority Order (Left to Right)

| # | Field Name | API Field | Display Field | Width | Description |
|---|-----------|-----------|---------------|-------|-------------|
| 1 | **Project No** | `project_no` | - | 120px | Project identifier/code |
| 2 | **Project Name** | `name` | - | 300px | Full project name |
| 3 | **Department** | `department_name` | - | 150px | Department name |
| 4 | **Total Budget** | `total_budget` | `total_budget_display` | 120px | Total budget across years |
| 5 | **Available** | `total_available` | `total_available_display` | 120px | Available for new proposals |
| 6 | **Approved** | `total_approved` | `total_approved_display` | 120px | Total approved budget |
| 7 | **Reserved** | `total_reserved` | `total_reserved_display` | 120px | Reserved by pending proposals |
| 8 | **Actions** | - | - | 100px | Edit, View, Delete buttons |

## ❌ Fields to REMOVE from List View

These fields should NOT be shown in the list table (but keep in detail view):

- ~~`type`~~ - Project type (GROWTH, MAINTENANCE, etc.)
- ~~`status`~~ - Project status (use badge elsewhere if needed)
- ~~`nature`~~ - Project nature
- ~~`priority`~~ - Priority level
- ~~`fiscal_year`~~ - Fiscal year
- ~~`total_actuals`~~ - Actuals spent
- ~~`total_allocated`~~ - Allocated to proposals

## 💡 Optional Enhancement: Status Badge

If you still want to show status, add it as a **small badge** next to the project name instead of a separate column:

```typescript
<TableCell>
  <Stack direction="row" spacing={1} alignItems="center">
    <Typography>{project.name}</Typography>
    <Chip
      label={project.status_label}
      color={getStatusColor(project.status_semantic)}
      size="small"
    />
  </Stack>
</TableCell>
```

## 🎨 UI Implementation Guide

### React/TypeScript Example

```typescript
interface AOPListColumn {
  field: string;
  headerName: string;
  width: number;
  valueGetter?: (project: AOPProject) => string;
  renderCell?: (project: AOPProject) => ReactNode;
}

const listColumns: AOPListColumn[] = [
  {
    field: 'project_no',
    headerName: 'Project No',
    width: 120,
  },
  {
    field: 'name',
    headerName: 'Project Name',
    width: 300,
  },
  {
    field: 'department_name',
    headerName: 'Department',
    width: 150,
  },
  {
    field: 'total_budget_display',
    headerName: 'Total Budget',
    width: 120,
    renderCell: (project) => (
      <Box textAlign="right">
        <Typography variant="body2" fontWeight="500">
          {project.total_budget_display}
        </Typography>
      </Box>
    ),
  },
  {
    field: 'total_available_display',
    headerName: 'Available',
    width: 120,
    renderCell: (project) => (
      <Box textAlign="right">
        <Typography
          variant="body2"
          color={project.total_available > 0 ? 'success.main' : 'text.secondary'}
        >
          {project.total_available_display}
        </Typography>
      </Box>
    ),
  },
  {
    field: 'total_approved_display',
    headerName: 'Approved',
    width: 120,
    renderCell: (project) => (
      <Box textAlign="right">
        <Typography variant="body2">
          {project.total_approved_display}
        </Typography>
      </Box>
    ),
  },
  {
    field: 'total_reserved_display',
    headerName: 'Reserved',
    width: 120,
    renderCell: (project) => (
      <Box textAlign="right">
        <Typography
          variant="body2"
          color={project.total_reserved > 0 ? 'warning.main' : 'text.secondary'}
        >
          {project.total_reserved_display}
        </Typography>
      </Box>
    ),
  },
];
```

### MUI DataGrid Example

```typescript
import { DataGrid, GridColDef } from '@mui/x-data-grid';

const columns: GridColDef[] = [
  {
    field: 'project_no',
    headerName: 'Project No',
    width: 120
  },
  {
    field: 'name',
    headerName: 'Project Name',
    width: 300,
    flex: 1, // Allow this column to grow
  },
  {
    field: 'department_name',
    headerName: 'Department',
    width: 150
  },
  {
    field: 'total_budget_display',
    headerName: 'Total Budget',
    width: 120,
    align: 'right',
    headerAlign: 'right',
  },
  {
    field: 'total_available_display',
    headerName: 'Available',
    width: 120,
    align: 'right',
    headerAlign: 'right',
    cellClassName: (params) =>
      params.row.total_available > 0 ? 'budget-available' : '',
  },
  {
    field: 'total_approved_display',
    headerName: 'Approved',
    width: 120,
    align: 'right',
    headerAlign: 'right',
  },
  {
    field: 'total_reserved_display',
    headerName: 'Reserved',
    width: 120,
    align: 'right',
    headerAlign: 'right',
    cellClassName: (params) =>
      params.row.total_reserved > 0 ? 'budget-reserved' : '',
  },
  {
    field: 'actions',
    headerName: 'Actions',
    width: 100,
    sortable: false,
    renderCell: (params) => (
      <Stack direction="row" spacing={1}>
        <IconButton size="small" onClick={() => onView(params.row)}>
          <VisibilityIcon />
        </IconButton>
        <IconButton size="small" onClick={() => onEdit(params.row)}>
          <EditIcon />
        </IconButton>
      </Stack>
    ),
  },
];

<DataGrid
  rows={projects}
  columns={columns}
  pageSize={20}
  rowsPerPageOptions={[20, 50, 100]}
  disableSelectionOnClick
  autoHeight
/>
```

### Ant Design Table Example

```typescript
import { Table } from 'antd';
import type { ColumnsType } from 'antd/es/table';

const columns: ColumnsType<AOPProject> = [
  {
    title: 'Project No',
    dataIndex: 'project_no',
    key: 'project_no',
    width: 120,
    fixed: 'left',
  },
  {
    title: 'Project Name',
    dataIndex: 'name',
    key: 'name',
    width: 300,
  },
  {
    title: 'Department',
    dataIndex: 'department_name',
    key: 'department_name',
    width: 150,
  },
  {
    title: 'Total Budget',
    dataIndex: 'total_budget_display',
    key: 'total_budget_display',
    width: 120,
    align: 'right',
  },
  {
    title: 'Available',
    dataIndex: 'total_available_display',
    key: 'total_available_display',
    width: 120,
    align: 'right',
    render: (text, record) => (
      <span style={{
        color: record.total_available > 0 ? '#52c41a' : '#8c8c8c'
      }}>
        {text}
      </span>
    ),
  },
  {
    title: 'Approved',
    dataIndex: 'total_approved_display',
    key: 'total_approved_display',
    width: 120,
    align: 'right',
  },
  {
    title: 'Reserved',
    dataIndex: 'total_reserved_display',
    key: 'total_reserved_display',
    width: 120,
    align: 'right',
    render: (text, record) => (
      <span style={{
        color: record.total_reserved > 0 ? '#faad14' : '#8c8c8c'
      }}>
        {text}
      </span>
    ),
  },
  {
    title: 'Actions',
    key: 'actions',
    width: 100,
    fixed: 'right',
    render: (_, record) => (
      <Space size="small">
        <Button type="link" size="small" onClick={() => onView(record)}>
          View
        </Button>
        <Button type="link" size="small" onClick={() => onEdit(record)}>
          Edit
        </Button>
      </Space>
    ),
  },
];

<Table
  columns={columns}
  dataSource={projects}
  rowKey="id"
  pagination={{
    pageSize: 20,
    showSizeChanger: true,
    showTotal: (total) => `Total ${total} projects`,
  }}
  scroll={{ x: 1200 }}
/>
```

## 🎨 Styling Recommendations

### Budget Amount Colors

```css
/* Available budget - Green when available */
.budget-available {
  color: #52c41a;
  font-weight: 500;
}

/* Reserved budget - Orange when reserved */
.budget-reserved {
  color: #faad14;
  font-weight: 500;
}

/* Approved budget - Blue */
.budget-approved {
  color: #1890ff;
}

/* Zero/empty budgets - Gray */
.budget-empty {
  color: #8c8c8c;
}
```

### Right-align Currency Columns

All budget columns should be right-aligned for better readability:

```css
.budget-column {
  text-align: right;
  font-variant-numeric: tabular-nums; /* Consistent number width */
  font-family: 'Roboto Mono', monospace; /* Monospace for numbers */
}
```

## 📱 Responsive Design

### Mobile View (< 768px)

Show only essential columns:
1. Project Name (with status badge)
2. Total Budget
3. Available
4. Actions (dropdown menu)

### Tablet View (768px - 1024px)

Show:
1. Project No
2. Project Name
3. Total Budget
4. Available
5. Actions

### Desktop View (> 1024px)

Show all recommended columns

## 🔍 Sorting & Filtering

### Default Sort

Sort by `created_at DESC` (newest first) or `project_no ASC` (alphabetical)

### Sortable Columns

- ✅ Project No
- ✅ Project Name
- ✅ Department Name
- ✅ Total Budget (raw value, not display string)
- ✅ Available Budget
- ✅ Approved Budget
- ✅ Reserved Budget

### Filterable Columns

- Department (dropdown)
- Fiscal Year (dropdown)
- Budget range (slider or input)

## 📊 Summary Row (Optional)

Add a summary row at the bottom showing totals:

```typescript
{
  project_no: 'TOTAL',
  name: `${projects.length} Projects`,
  department_name: '-',
  total_budget_display: formatCurrency(sumBy(projects, 'total_budget')),
  total_available_display: formatCurrency(sumBy(projects, 'total_available')),
  total_approved_display: formatCurrency(sumBy(projects, 'total_approved')),
  total_reserved_display: formatCurrency(sumBy(projects, 'total_reserved')),
}
```

## ✅ Implementation Checklist

- [ ] Remove `type` column from table
- [ ] Remove `status` column from table
- [ ] Add `total_budget_display` column (right-aligned)
- [ ] Add `total_available_display` column (right-aligned, green if > 0)
- [ ] Add `total_approved_display` column (right-aligned)
- [ ] Add `total_reserved_display` column (right-aligned, orange if > 0)
- [ ] Ensure all budget columns use `_display` fields (not raw values)
- [ ] Right-align all currency columns
- [ ] Add color coding for available/reserved budgets
- [ ] Test responsive layout on mobile/tablet
- [ ] Verify sorting works on budget columns
- [ ] Add department filter dropdown
- [ ] Optional: Add status badge next to project name

## 📝 API Response Fields Used

All fields are already available in the API response (`AOPProjectResponse`):

```typescript
interface AOPProject {
  // Identification
  id: string;
  project_no: string;
  name: string;

  // Department
  department_id: string;
  department_name: string;
  department_code: string;

  // Budget (use display fields for UI)
  total_budget: number;               // Raw value for calculations
  total_budget_display: string;       // "₹33 Cr" - USE THIS

  total_available: number;            // Raw value
  total_available_display: string;    // "₹15 Cr" - USE THIS

  total_approved: number;             // Raw value
  total_approved_display: string;     // "₹10 Cr" - USE THIS

  total_reserved: number;             // Raw value
  total_reserved_display: string;     // "₹5 Cr" - USE THIS

  // Status (for badge, not column)
  status: string;
  status_semantic: string;
  status_label: string;

  // Removed from list view (but available if needed)
  type: string;
  nature: string;
  priority: string;
  fiscal_year: number;
}
```

## 🎯 Expected Result

**Before (with Type & Status columns):**
```
| Project No | Name | Type | Status | Dept | ... |
```

**After (focused on budget info):**
```
| Project No | Project Name | Department | Total Budget | Available | Approved | Reserved | Actions |
| AOP-001   | IT Infra    | IT        | ₹33 Cr      | ₹15 Cr   | ₹10 Cr  | ₹8 Cr   | • • •  |
| AOP-002   | Facilities  | Admin     | ₹25 Cr      | ₹20 Cr   | ₹0      | ₹5 Cr   | • • •  |
```

This focuses the user on the most important information: project identification and budget availability.
