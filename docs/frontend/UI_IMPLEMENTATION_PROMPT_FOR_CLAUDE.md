# UI Implementation Prompt for Claude 🎨

**Date:** 2025-10-30
**Purpose:** Complete UI implementation for CapEx testing scenarios
**For:** Claude AI (Frontend Engineer)

---

## 📋 Context

You are implementing the frontend UI for a comprehensive CapEx (Capital Expenditure) management system. The backend is 100% complete with all APIs ready. Your task is to create/update UI components to support the complete testing flow.

**Tech Stack:**
- Next.js 14 (App Router)
- TypeScript
- React Query (TanStack Query)
- Design System: `@synteraiq/design-system`
- Existing patterns: Linear design, IQ Panel pattern

**Base Path:** `/apps/admin/`

---

## 🎯 What Needs to be Implemented

### Priority 1: Critical for Testing

1. **Business Roles Management UI**
2. **Budget Allocations List View**
3. **AOP Projects Sidebar Enhancement** (DONE ✅)
4. **Proposal Form Enhancements**
5. **Cross-Utilization UI Polish**

---

## 1️⃣ Business Roles Management UI

### Location
`app/[slug]/settings/business-roles/`

### Backend API (Ready)
```typescript
// GET /api/v1/core/business-roles
interface BusinessRole {
  id: string;
  code: string;  // e.g., "HOD", "SPG", "GM"
  name: string;  // e.g., "Head of Department"
  description?: string;
  level: number;  // Hierarchy level (0-5)
  can_approve: boolean;
  created_at: string;
  updated_at: string;
}

// POST /api/v1/core/business-roles
interface CreateBusinessRoleRequest {
  code: string;
  name: string;
  description?: string;
  level: number;
  can_approve: boolean;
}

// PUT /api/v1/core/business-roles/{id}
// DELETE /api/v1/core/business-roles/{id}
```

### UI Requirements

**List View:**
- Linear table with columns: Code, Name, Level, Can Approve, Actions
- Search/filter by code or name
- Sort by level (ascending/descending)
- Badge for "Can Approve" status
- Create button → Opens dialog
- Row actions: Edit, Delete

**Create/Edit Dialog:**
```tsx
Fields:
- Code (uppercase, required, max 20 chars)
- Name (required, max 100 chars)
- Description (optional, textarea)
- Level (number input, 0-10, required)
- Can Approve (toggle/checkbox)

Validation:
- Code must be unique
- Code must be uppercase
- Level must be non-negative
```

**Design Pattern:**
- Follow existing Linear list page pattern
- Use `LinearTable` component
- Use `Dialog` from design system
- Use `Form` with react-hook-form

**Example existing pattern:**
Reference: `app/[slug]/settings/departments/` for similar CRUD UI

---

## 2️⃣ Budget Allocations List View (Read-Only Dashboard)

### Location
`app/[slug]/finance/budget/allocations/`

### ⚠️ IMPORTANT: View-Only
This is a **read-only dashboard** for viewing budget status. No CRUD operations!

**Budget Flow:**
1. AOP Upload → Auto-creates budget allocations
2. Proposal Created → Reserves budget
3. Proposal Approved → Allocates budget
4. This page → Shows status (read-only audit)

**Why Read-Only?**
- Prevents manual budget manipulation
- Maintains data integrity
- Single source of truth (approvals control budgets)
- Audit trail is automatic

### Backend API (Ready)
```typescript
// GET /api/v1/finance/budget/allocations?fiscal_year=2025
interface BudgetAllocation {
  id: string;
  department_id: string;
  department_name?: string;
  aop_project_id?: string;
  aop_project_name?: string;
  fiscal_year: number;
  budget_type: 'capex' | 'opex';
  total: number;  // Total budget
  allocated_amount: number;  // Allocated (approved)
  reserved: number;  // Reserved (pending)
  available_budget: number;  // Calculated: total - allocated - reserved
  currency: string;
  created_at: string;
  updated_at: string;
}

// Response includes display fields:
{
  total_display: "₹2.00 Cr",
  allocated_display: "₹80.00 L",
  reserved_display: "₹20.00 L",
  available_display: "₹1.00 Cr"
}
```

### UI Requirements

**READ-ONLY DESIGN:**
- No create/edit/delete buttons
- No inline editing
- Just display and filter
- Like a dashboard/report

**List View:**
- Filter by:
  - Fiscal Year (dropdown: 2024, 2025, 2026)
  - Department (multi-select)
  - Budget Type (All, CapEx, OpEx)
- Linear table columns:
  - Department/Project Name
  - Type (badge)
  - Total Budget
  - Allocated (with %)
  - Reserved (with %)
  - Available (with %)
  - Progress bar (visual)
- Summary cards at top:
  - Total Budget (all depts)
  - Total Allocated
  - Total Reserved
  - Total Available

**Design:**
```tsx
// Top Summary Cards
<div className="grid grid-cols-4 gap-4">
  <MetricCard title="Total Budget" value="₹10.00 Cr" icon={TrendingUp} />
  <MetricCard title="Allocated" value="₹6.00 Cr" color="success" />
  <MetricCard title="Reserved" value="₹1.00 Cr" color="warning" />
  <MetricCard title="Available" value="₹3.00 Cr" color="info" />
</div>

// Filters
<div className="flex gap-4">
  <Select label="Fiscal Year" />
  <MultiSelect label="Department" />
  <Select label="Budget Type" />
</div>

// Table with visual progress
<LinearTable
  columns={[
    { key: 'name', label: 'Project/Department' },
    { key: 'type', label: 'Type', render: (row) => <Badge>{row.type}</Badge> },
    { key: 'total', label: 'Total', render: (row) => row.total_display },
    {
      key: 'allocated',
      label: 'Allocated',
      render: (row) => (
        <div>
          <div>{row.allocated_display}</div>
          <div className="text-xs text-muted">
            {((row.allocated_amount / row.total) * 100).toFixed(1)}%
          </div>
        </div>
      )
    },
    { key: 'reserved', label: 'Reserved' },
    {
      key: 'available',
      label: 'Available',
      render: (row) => (
        <span className="font-semibold text-green-600">
          {row.available_display}
        </span>
      )
    },
    {
      key: 'progress',
      label: 'Utilization',
      render: (row) => {
        const usedPercent = ((row.allocated_amount + row.reserved) / row.total) * 100;
        const allocatedPercent = (row.allocated_amount / row.total) * 100;
        return (
          <div className="w-full">
            <div className="h-2 bg-gray-100 rounded-full overflow-hidden">
              <div className="h-full flex">
                <div
                  className="bg-green-500"
                  style={{ width: `${allocatedPercent}%` }}
                />
                <div
                  className="bg-amber-500"
                  style={{ width: `${(reserved / total * 100)}%` }}
                />
              </div>
            </div>
            <div className="text-xs text-muted mt-1">{usedPercent.toFixed(1)}%</div>
          </div>
        );
      }
    }
  ]}
  data={allocations}
/>
```

**React Query Hook:**
```typescript
// src/features/finance/budget/api/useFetchBudgetAllocations.ts
export const useFetchBudgetAllocations = ({
  fiscalYear,
  departmentId,
  budgetType
}: {
  fiscalYear: number;
  departmentId?: string;
  budgetType?: string;
}) => {
  return useQuery({
    queryKey: ['budget-allocations', fiscalYear, departmentId, budgetType],
    queryFn: async () => {
      const params = new URLSearchParams({
        fiscal_year: fiscalYear.toString()
      });
      if (departmentId) params.append('department_id', departmentId);
      if (budgetType) params.append('budget_type', budgetType);

      const response = await fetchClient(
        `/finance/budget/allocations?${params.toString()}`
      );
      if (!response.ok) throw new Error('Failed to fetch allocations');
      const result = await response.json();
      return result.data;
    }
  });
};
```

---

## 3️⃣ AOP Projects Sidebar (DONE ✅)

**Status:** Complete!
**File:** `app/[slug]/finance/capex/projects/sidebars/ProjectDetailsSidebar.tsx`

**Shows all 21 fields:**
- Basic info, Classification, WBS, Planning, Budget, Metadata
- Visual indicators (checkmarks, icons)
- All fields from Excel upload

✅ No work needed here!

---

## 4️⃣ Proposal Form Enhancements

### Location
`app/[slug]/finance/capex/proposals/` (Form components)

### What's Working
- ✅ Basic proposal creation
- ✅ AOP project selection
- ✅ Budget shortfall detection
- ✅ Internal cross-util dialog
- ✅ External cross-util flow

### What Needs Polish

**A. Department Selector (if not auto-detected):**
```tsx
// In FormProposal.tsx - Add department selector if user has multiple departments
{!autoDetectedDepartment && (
  <FormField
    control={form.control}
    name="department_id"
    render={({ field }) => (
      <FormItem>
        <FormLabel>Department *</FormLabel>
        <Select onValueChange={field.onChange} value={field.value}>
          <SelectTrigger>
            <SelectValue placeholder="Select department" />
          </SelectTrigger>
          <SelectContent>
            {userDepartments.map(dept => (
              <SelectItem key={dept.id} value={dept.id}>
                {dept.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </FormItem>
    )}
  />
)}
```

**B. Available Budget Display (in AOP project selector):**
```tsx
// Show available budget next to each project option
<SelectItem value={project.id}>
  <div className="flex items-center justify-between w-full">
    <span>{project.name}</span>
    <span className="text-xs text-green-600 ml-4">
      Available: {formatAmount(project.available_budget)}
    </span>
  </div>
</SelectItem>
```

**C. Real-time Budget Check:**
```tsx
// Watch amount field and show live budget status
const amount = form.watch('amount');
const selectedProject = form.watch('aop_project_id');

{selectedProject && amount && (
  <div className="bg-blue-50 border border-blue-200 rounded p-3">
    <div className="flex items-center justify-between">
      <div>
        <p className="text-sm font-medium">Budget Check</p>
        <p className="text-xs text-muted">Project: {projectName}</p>
      </div>
      <div className="text-right">
        <p className="text-sm">
          Available: <span className="font-semibold">{availableBudget}</span>
        </p>
        <p className="text-sm">
          Requested: <span className="font-semibold">{amount}</span>
        </p>
        {shortfall > 0 && (
          <p className="text-sm text-amber-600">
            Shortfall: ₹{shortfall}L
          </p>
        )}
      </div>
    </div>
  </div>
)}
```

---

## 5️⃣ Cross-Utilization UI Polish

### A. Request Detail Page
**Location:** `app/[slug]/finance/capex/cross-utilization/[id]/`

**What exists:**
- Basic detail view
- SPG allocation form

**Enhancements needed:**

**1. Timeline/Status Indicator:**
```tsx
<div className="mb-6">
  <h3 className="text-sm font-medium mb-3">Request Progress</h3>
  <div className="flex items-center gap-2">
    <Step status="completed" label="Submitted" />
    <Connector />
    <Step status="completed" label="Initiator HOD" />
    <Connector />
    <Step status="in_progress" label="SPG Allocation" />
    <Connector />
    <Step status="pending" label="Donor HODs" />
    <Connector />
    <Step status="pending" label="Approved" />
  </div>
</div>
```

**2. Allocation Summary (after SPG allocates):**
```tsx
<Card>
  <CardHeader>
    <CardTitle>Budget Allocations</CardTitle>
  </CardHeader>
  <CardContent>
    <div className="space-y-3">
      <div className="flex justify-between text-sm">
        <span className="text-muted">Requested:</span>
        <span className="font-semibold">₹200.00 L</span>
      </div>
      <div className="flex justify-between text-sm">
        <span className="text-muted">Allocated:</span>
        <span className="font-semibold text-green-600">₹200.00 L</span>
      </div>
      <Separator />
      <div className="space-y-2">
        <p className="text-xs font-medium">Sources:</p>
        {allocations.map(alloc => (
          <div key={alloc.id} className="flex items-center justify-between bg-muted/30 rounded p-2">
            <div>
              <p className="text-sm font-medium">{alloc.donor_project_name}</p>
              <p className="text-xs text-muted">{alloc.donor_department_name}</p>
            </div>
            <div className="text-right">
              <p className="text-sm font-semibold">₹{alloc.amount} L</p>
              <Badge variant={alloc.status === 'approved' ? 'success' : 'warning'}>
                {alloc.status}
              </Badge>
            </div>
          </div>
        ))}
      </div>
    </div>
  </CardContent>
</Card>
```

### B. SPG Allocation Form
**What exists:** Basic project selector and amount inputs

**Enhancements:**

**1. Live Total Calculation:**
```tsx
const allocations = form.watch('allocations');
const totalAllocated = allocations?.reduce((sum, a) => sum + (a.amount || 0), 0) || 0;
const remaining = requiredAmount - totalAllocated;

<div className="sticky top-0 bg-background border-b p-4 mb-4">
  <div className="grid grid-cols-3 gap-4">
    <div>
      <p className="text-xs text-muted">Required</p>
      <p className="text-lg font-semibold">₹{requiredAmount} L</p>
    </div>
    <div>
      <p className="text-xs text-muted">Allocated</p>
      <p className="text-lg font-semibold text-green-600">₹{totalAllocated} L</p>
    </div>
    <div>
      <p className="text-xs text-muted">Remaining</p>
      <p className={`text-lg font-semibold ${remaining === 0 ? 'text-green-600' : 'text-amber-600'}`}>
        ₹{Math.abs(remaining)} L
      </p>
    </div>
  </div>
  {remaining === 0 && (
    <Alert className="mt-2" variant="success">
      ✓ Full amount allocated!
    </Alert>
  )}
</div>
```

**2. Project Selector with Budget Info:**
```tsx
// Show available budget for each selectable project
{projects.map(project => (
  <div
    key={project.id}
    className="border rounded p-3 cursor-pointer hover:border-primary"
    onClick={() => addAllocation(project)}
  >
    <div className="flex items-start justify-between">
      <div>
        <p className="font-medium">{project.name}</p>
        <p className="text-xs text-muted">{project.department_name}</p>
        <p className="text-xs text-muted mt-1">
          Budget Type: {project.type} | FY: {project.fiscal_year}
        </p>
      </div>
      <div className="text-right">
        <p className="text-sm font-semibold text-green-600">
          ₹{project.available_budget_display}
        </p>
        <p className="text-xs text-muted">Available</p>
      </div>
    </div>
    <div className="mt-2">
      <BudgetIndicator
        available={project.available_budget}
        total={project.total_budget}
        compact
      />
    </div>
  </div>
))}
```

---

## 🎨 Design System Components to Use

### Already Available:
```typescript
// From @synteraiq/design-system
import {
  Button,
  Card, CardHeader, CardTitle, CardContent,
  Dialog, DialogContent, DialogHeader, DialogTitle,
  Form, FormField, FormItem, FormLabel,
  Input, Textarea,
  Select, SelectTrigger, SelectValue, SelectContent, SelectItem,
  Badge,
  Alert,
  Separator,
  LinearTable,
  MetricCard,
  Loading,
  Toast
} from '@synteraiq/design-system';
```

### Custom Components (already exist):
```typescript
// Reuse these existing components
import { BudgetIndicator } from '@/src/features/finance/aop/ui/BudgetIndicator';
import { BudgetSummaryCard } from '@/src/features/finance/aop/ui/BudgetSummaryCard';
import { LinkedProposalsList } from '@/src/features/finance/aop/ui/LinkedProposalsList';
```

---

## 📝 Coding Patterns to Follow

### 1. API Hooks Pattern:
```typescript
// Location: src/features/{domain}/api/
export const useFetch{Entity} = ({ param }: { param: string }) => {
  return useQuery({
    queryKey: ['entity-key', param],
    queryFn: async () => {
      const response = await fetchClient(`/api/path?param=${param}`);
      if (!response.ok) {
        const error = await parseErrorResponse(response, 'Failed to fetch');
        throw error;
      }
      const result = await response.json();
      return result.data;
    },
    staleTime: 30000
  });
};

export const useCreate{Entity} = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (data: CreateRequest) => {
      const response = await fetchClient('/api/path', {
        method: 'POST',
        body: JSON.stringify(data)
      });
      if (!response.ok) throw new Error('Failed');
      return response.json();
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['entity-key'] });
      toast.success('Created successfully');
    },
    onError: (error) => {
      showErrorToast(error);
    }
  });
};
```

### 2. List Page Pattern:
```typescript
// Reference: Existing department/user list pages
export default function EntityListPage() {
  const [filters, setFilters] = useState({});
  const { data, isLoading } = useFetch{Entities}(filters);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <h1>Entity Management</h1>
        <Button onClick={() => setDialogOpen(true)}>Create</Button>
      </div>

      {/* Filters */}
      <FilterBar onFilterChange={setFilters} />

      {/* Table */}
      <LinearTable
        columns={columns}
        data={data}
        isLoading={isLoading}
        onRowClick={handleRowClick}
      />

      {/* Create/Edit Dialog */}
      <EntityDialog open={dialogOpen} onClose={() => setDialogOpen(false)} />
    </div>
  );
}
```

### 3. Form Pattern (react-hook-form):
```typescript
const form = useForm<FormData>({
  resolver: zodResolver(schema),
  defaultValues: {}
});

const { mutate: createEntity, isLoading } = useCreate{Entity}();

const onSubmit = (data: FormData) => {
  createEntity(data, {
    onSuccess: () => {
      onClose();
      form.reset();
    }
  });
};

return (
  <Form {...form}>
    <form onSubmit={form.handleSubmit(onSubmit)}>
      {/* Fields */}
      <FormField
        control={form.control}
        name="fieldName"
        render={({ field }) => (
          <FormItem>
            <FormLabel>Label *</FormLabel>
            <Input {...field} />
            <FormMessage />
          </FormItem>
        )}
      />

      {/* Submit */}
      <Button type="submit" disabled={isLoading}>
        {isLoading ? <Loading /> : 'Save'}
      </Button>
    </form>
  </Form>
);
```

---

## 🎯 Implementation Priorities

### Phase 1: Core CRUD (Do First)
1. **Business Roles Management** (2-3 hours)
   - List view with Linear table
   - Create/Edit dialog
   - Delete confirmation
   - Search/filter

2. **Budget Allocations Dashboard** (2 hours)
   - Read-only list view with filters
   - Summary cards
   - Visual progress bars
   - No CRUD operations (dashboard only)

### Phase 2: Enhancements (Do Second)
3. **Proposal Form Polish** (1-2 hours)
   - Department selector
   - Live budget check
   - Available budget display

4. **Cross-Util UI Polish** (1-2 hours)
   - Timeline indicator
   - Allocation summary
   - Live total calculation
   - Better project selector

---

## 🧪 Testing Checklist

For each implemented feature:

- [ ] Component renders without errors
- [ ] Loading states display correctly
- [ ] Error states handled gracefully
- [ ] Form validation works
- [ ] API calls succeed
- [ ] Success/error toasts show
- [ ] Data refreshes after mutations
- [ ] Responsive on mobile
- [ ] Follows Linear design patterns
- [ ] TypeScript types are correct
- [ ] No console errors

---

## 📚 Reference Files

**Existing patterns to copy from:**
```
app/[slug]/settings/departments/  ← CRUD list pattern
app/[slug]/finance/capex/projects/ ← AOP list pattern
src/features/finance/aop/ui/BudgetIndicator.tsx ← Budget display
src/features/proposals/ui/FormProposal.tsx ← Form pattern
```

**API Client:**
```typescript
import { fetchClient } from '@/src/utils/api-client';
import { parseErrorResponse } from '@/src/utils/error-handler';
```

**Design tokens:**
```typescript
import { linearTokens } from '@synteraiq/design-system';
```

---

## 🚀 Getting Started

1. **Start with Business Roles** (highest priority for testing)
2. **Follow existing patterns** (copy from departments page)
3. **Test as you go** (verify each component works)
4. **Ask questions if unclear** (don't guess)

---

## ✅ Success Criteria

When done, testers should be able to:
- ✅ Create all 6 business roles (EMPLOYEE, HOD, SPG, GM, VP, CEO)
- ✅ View budget allocations after AOP upload
- ✅ See budget summary and utilization
- ✅ Create proposals with live budget feedback
- ✅ Complete cross-util flow with visual feedback

---

**READY TO BUILD!** 🎨

Focus on clean, working code following existing patterns.
Backend APIs are 100% ready and tested!

Let me know if you need clarification on any API or component! 🚀

