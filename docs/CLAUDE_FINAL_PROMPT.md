# Final UI Tasks for Claude 🎯

**Date:** 2025-10-30
**Estimated Time:** 4-6 hours
**Priority:** High - needed for testing

---

## 🚨 CRITICAL: Use Backend Display Fields!

**Backend sends pre-formatted display fields** - DO NOT format currency on frontend!

### Example:
```typescript
// ❌ WRONG - Don't do this:
value={formatCurrencyCompact(project.total_budget)}

// ✅ CORRECT - Use backend display field:
value={project.total_budget_display}  // Already formatted as "₹3.20 Cr"
```

**Backend display fields include:**
- `total_budget_display`
- `approved_budget_display`
- `pending_budget_display`
- `available_budget_display`
- `total_display`, `allocated_display`, `reserved_display` (for budget allocations)
- `amount_display` (for proposals/movements)

**Why?**
- Backend uses 2 decimal precision (3.20 Cr)
- Frontend `formatCurrencyCompact` uses 0 decimals (3 Cr) ❌
- Always prefer backend formatting for consistency

---

## ✅ What Already Exists

1. **Business Roles Management** - COMPLETE ✅
   - Location: `app/[slug]/business-roles/`
   - Has: List, Create, Edit, Delete
   - **Action: Clean up code, verify works**

2. **AOP Projects Sidebar** - COMPLETE ✅
   - Shows all 21 Excel fields
   - **Action: None needed**

3. **Proposal Form** - COMPLETE ✅
   - Cross-utilization flows work
   - **Action: Minor polish (optional)**

---

## 🎯 What Needs to be Built

### Task 1: Budget Menu Pages (4-6 hours)

Create new menu section under Finance → Budget with 2 pages:

---

#### 1A. Budget Allocations Dashboard (2-3 hours)

**Location:** `app/[slug]/finance/capex/budget/allocations/page.tsx`

**API Endpoint:**
```
GET /api/v1/finance/capex/budget/allocations?fiscal_year=2025
```

**Response Format:**
```typescript
{
  allocations: [
    {
      id: string;
      department_name: string;
      aop_project_name: string;
      aop_project_no: string;
      fiscal_year: number;
      budget_type: 'capex';
      total: number;
      allocated_amount: number;
      reserved: number;
      available_budget: number;
      // Display strings
      total_display: "₹2.00 Cr";
      allocated_display: "₹80.00 L";
      reserved_display: "₹20.00 L";
      available_display: "₹1.00 Cr";
      // Percentages
      allocated_percent: 40;
      reserved_percent: 10;
      available_percent: 50;
    }
  ],
  summary: {
    total_budget: number;
    total_allocated: number;
    total_reserved: number;
    total_available: number;
    total_budget_display: string;
    total_allocated_display: string;
    total_reserved_display: string;
    total_available_display: string;
  }
}
```

**UI Design:**

```tsx
export default function BudgetAllocationsPage() {
  const [fiscalYear, setFiscalYear] = useState(2025);
  const [departmentId, setDepartmentId] = useState<string | undefined>();

  const { data, isLoading } = useFetchBudgetAllocations({
    fiscalYear,
    departmentId
  });

  return (
    <div className="space-y-6 p-6">
      {/* Page Header */}
      <div>
        <h1 className="text-2xl font-bold">Budget Allocations</h1>
        <p className="text-sm text-muted-foreground mt-1">
          View budget status across all projects
        </p>
      </div>

      {/* Filters */}
      <div className="flex gap-4">
        <Select value={fiscalYear} onValueChange={setFiscalYear}>
          <SelectTrigger className="w-40">
            <SelectValue>FY {fiscalYear}</SelectValue>
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={2024}>FY 2024</SelectItem>
            <SelectItem value={2025}>FY 2025</SelectItem>
            <SelectItem value={2026}>FY 2026</SelectItem>
          </SelectContent>
        </Select>

        <DepartmentSelect
          value={departmentId}
          onChange={setDepartmentId}
          placeholder="All Departments"
        />
      </div>

      {/* Summary Cards */}
      {data?.summary && (
        <div className="grid grid-cols-4 gap-4">
          <MetricCard
            title="Total Budget"
            value={data.summary.total_budget_display}
            icon={TrendingUp}
            color="info"
          />
          <MetricCard
            title="Allocated"
            value={data.summary.total_allocated_display}
            icon={CheckCircle}
            color="success"
          />
          <MetricCard
            title="Reserved"
            value={data.summary.total_reserved_display}
            icon={Clock}
            color="warning"
          />
          <MetricCard
            title="Available"
            value={data.summary.total_available_display}
            icon={DollarSign}
            color="default"
          />
        </div>
      )}

      {/* Allocations Table */}
      <Card>
        <CardHeader>
          <CardTitle>Project Budgets</CardTitle>
        </CardHeader>
        <CardContent>
          <LinearTable
            data={data?.allocations || []}
            columns={columns}
            isLoading={isLoading}
          />
        </CardContent>
      </Card>
    </div>
  );
}

// Table columns
const columns: LinearTableColumn<BudgetAllocation>[] = [
  {
    key: 'project',
    label: 'Project',
    render: (item) => (
      <div>
        <p className="font-medium text-sm">{item.aop_project_name}</p>
        <p className="text-xs text-muted-foreground">{item.aop_project_no}</p>
      </div>
    )
  },
  {
    key: 'department',
    label: 'Department',
    render: (item) => (
      <span className="text-sm">{item.department_name}</span>
    )
  },
  {
    key: 'total',
    label: 'Total Budget',
    className: 'text-right',
    render: (item) => (
      <span className="font-medium">{item.total_display}</span>
    )
  },
  {
    key: 'allocated',
    label: 'Allocated',
    className: 'text-right',
    render: (item) => (
      <div className="text-right">
        <p className="text-sm font-medium text-green-600">
          {item.allocated_display}
        </p>
        <p className="text-xs text-muted-foreground">
          {item.allocated_percent.toFixed(1)}%
        </p>
      </div>
    )
  },
  {
    key: 'reserved',
    label: 'Reserved',
    className: 'text-right',
    render: (item) => (
      <div className="text-right">
        <p className="text-sm font-medium text-amber-600">
          {item.reserved_display}
        </p>
        <p className="text-xs text-muted-foreground">
          {item.reserved_percent.toFixed(1)}%
        </p>
      </div>
    )
  },
  {
    key: 'available',
    label: 'Available',
    className: 'text-right',
    render: (item) => (
      <span className="font-semibold text-emerald-600">
        {item.available_display}
      </span>
    )
  },
  {
    key: 'utilization',
    label: 'Utilization',
    render: (item) => {
      const usedPercent = item.allocated_percent + item.reserved_percent;
      return (
        <div className="w-32">
          <div className="h-2 bg-gray-100 rounded-full overflow-hidden">
            <div className="h-full flex">
              <div
                className="bg-green-500"
                style={{ width: `${item.allocated_percent}%` }}
              />
              <div
                className="bg-amber-500"
                style={{ width: `${item.reserved_percent}%` }}
              />
            </div>
          </div>
          <p className="text-xs text-muted-foreground mt-1">
            {usedPercent.toFixed(1)}% used
          </p>
        </div>
      );
    }
  }
];
```

**React Query Hook:**
```typescript
// src/features/finance/budget/api/useFetchBudgetAllocations.ts
export const useFetchBudgetAllocations = ({
  fiscalYear,
  departmentId
}: {
  fiscalYear: number;
  departmentId?: string;
}) => {
  return useQuery({
    queryKey: ['capex-budget-allocations', fiscalYear, departmentId],
    queryFn: async () => {
      const params = new URLSearchParams({
        fiscal_year: fiscalYear.toString()
      });
      if (departmentId) params.append('department_id', departmentId);

      const response = await fetchClient(
        `/finance/capex/budget/allocations?${params}`
      );
      if (!response.ok) throw new Error('Failed to fetch');
      const result = await response.json();
      return result.data;
    }
  });
};
```

---

#### 1B. Budget Movements (Audit Trail) (2-3 hours)

**Location:** `app/[slug]/finance/capex/budget/movements/page.tsx`

**API Endpoint:**
```
GET /api/v1/finance/capex/budget/movements?fiscal_year=2025
```

**Response Format:**
```typescript
{
  movements: [
    {
      id: string;
      proposal_id: string;
      proposal_no: string;
      movement_type: 'create' | 'reserve' | 'release' | 'allocate' | 'transfer_out' | 'transfer_in';
      from_entity_name: string;
      to_entity_name: string;
      amount: number;
      amount_display: "₹50.00 L";
      before_allocated: number;
      after_allocated: number;
      before_available: number;
      after_available: number;
      before_allocated_display: string;
      after_allocated_display: string;
      before_available_display: string;
      after_available_display: string;
      reason: string;
      context: object;
      performed_by: string;
      performed_by_name: string;
      performed_at: string;
      performed_at_display: "Oct 30, 2025 12:49 PM";
      fiscal_year: number;
    }
  ],
  total_count: number;
  has_more: boolean;
}
```

**UI Design (Timeline):**

```tsx
export default function BudgetMovementsPage() {
  const [filters, setFilters] = useState({
    fiscalYear: 2025,
    proposalId: undefined,
    movementType: undefined
  });

  const { data, isLoading } = useFetchBudgetMovements(filters);

  return (
    <div className="space-y-6 p-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold">Budget Movements</h1>
        <p className="text-sm text-muted-foreground mt-1">
          Complete audit trail of all budget operations
        </p>
      </div>

      {/* Filters */}
      <div className="flex gap-4">
        <Select
          value={filters.fiscalYear}
          onValueChange={(fy) => setFilters(f => ({ ...f, fiscalYear: fy }))}
        >
          <SelectTrigger className="w-40">
            <SelectValue>FY {filters.fiscalYear}</SelectValue>
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={2025}>FY 2025</SelectItem>
            <SelectItem value={2026}>FY 2026</SelectItem>
          </SelectContent>
        </Select>

        <Select
          value={filters.movementType}
          onValueChange={(type) => setFilters(f => ({ ...f, movementType: type }))}
        >
          <SelectTrigger className="w-48">
            <SelectValue placeholder="All Types" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="create">Create</SelectItem>
            <SelectItem value="reserve">Reserve</SelectItem>
            <SelectItem value="release">Release</SelectItem>
            <SelectItem value="allocate">Allocate</SelectItem>
            <SelectItem value="transfer_out">Transfer Out</SelectItem>
            <SelectItem value="transfer_in">Transfer In</SelectItem>
          </SelectContent>
        </Select>
      </div>

      {/* Timeline */}
      <div className="relative pl-8 space-y-4">
        {/* Timeline line */}
        <div className="absolute left-3 top-0 bottom-0 w-0.5 bg-border" />

        {data?.movements.map((movement, index) => (
          <Card key={movement.id} className="relative">
            {/* Timeline dot */}
            <div
              className={`absolute -left-5 top-4 w-3 h-3 rounded-full border-2 border-background ${getMovementColor(movement.movement_type)}`}
            />

            <CardContent className="pt-4">
              {/* Header */}
              <div className="flex items-start justify-between mb-3">
                <div className="flex items-center gap-2">
                  <Badge variant={getMovementVariant(movement.movement_type)}>
                    {movement.movement_type}
                  </Badge>
                  {movement.proposal_no && (
                    <span className="text-xs text-muted-foreground">
                      {movement.proposal_no}
                    </span>
                  )}
                </div>
                <span className="text-xs text-muted-foreground">
                  {movement.performed_at_display}
                </span>
              </div>

              {/* Reason */}
              <p className="text-sm font-medium mb-2">{movement.reason}</p>

              {/* Flow: From → To */}
              {movement.from_entity_name && movement.to_entity_name && (
                <div className="flex items-center gap-2 text-xs text-muted-foreground mb-2">
                  <span>{movement.from_entity_name}</span>
                  <span>→</span>
                  <span>{movement.to_entity_name}</span>
                </div>
              )}

              {/* Amount */}
              <div className="flex items-center gap-4 text-sm">
                <div>
                  <span className="text-muted-foreground">Amount: </span>
                  <span className="font-semibold text-green-600">
                    {movement.amount_display}
                  </span>
                </div>

                {/* State change */}
                {movement.before_available_display && movement.after_available_display && (
                  <div>
                    <span className="text-muted-foreground">Available: </span>
                    <span className="text-xs">
                      {movement.before_available_display} → {movement.after_available_display}
                    </span>
                  </div>
                )}
              </div>

              {/* Performed by */}
              <p className="text-xs text-muted-foreground mt-2">
                By: {movement.performed_by_name}
              </p>
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Load More */}
      {data?.has_more && (
        <Button variant="outline" onClick={loadMore}>
          Load More
        </Button>
      )}
    </div>
  );
}

// Helper functions
function getMovementColor(type: string): string {
  const colors = {
    create: 'bg-blue-500',
    reserve: 'bg-amber-500',
    release: 'bg-gray-500',
    allocate: 'bg-green-500',
    transfer_out: 'bg-red-500',
    transfer_in: 'bg-emerald-500'
  };
  return colors[type] || 'bg-gray-500';
}

function getMovementVariant(type: string) {
  const variants = {
    create: 'default',
    reserve: 'warning',
    release: 'secondary',
    allocate: 'success',
    transfer_out: 'destructive',
    transfer_in: 'success'
  };
  return variants[type] || 'default';
}
```

**React Query Hook:**
```typescript
// src/features/finance/budget/api/useFetchBudgetMovements.ts
export const useFetchBudgetMovements = ({
  fiscalYear,
  proposalId,
  movementType,
  limit = 50
}: {
  fiscalYear?: number;
  proposalId?: string;
  movementType?: string;
  limit?: number;
}) => {
  return useQuery({
    queryKey: ['budget-movements', fiscalYear, proposalId, movementType],
    queryFn: async () => {
      const params = new URLSearchParams({ limit: limit.toString() });
      if (fiscalYear) params.append('fiscal_year', fiscalYear.toString());
      if (proposalId) params.append('proposal_id', proposalId);
      if (movementType) params.append('movement_type', movementType);

      const response = await fetchClient(
        `/finance/capex/budget/movements?${params}`
      );
      if (!response.ok) throw new Error('Failed to fetch movements');
      const result = await response.json();
      return result.data;
    }
  });
};
```

---

### Task 2: Business Roles Cleanup (1 hour)

**Location:** `app/[slug]/business-roles/`

**IMPORTANT: Hide scope and category fields!**
- Backend now auto-sets: scope='account', category='approval'
- UI should NOT show these fields
- Only show: code, name, description, can_approve

**What to do:**
1. Remove scope and category from create/edit forms
2. Remove any console.logs
3. Verify CRUD operations work:
   - Create role
   - Edit role
   - Delete role
   - List/search/sort
4. Add loading states if missing
5. Test end-to-end

**Files to check:**
- `app/[slug]/business-roles/page.tsx`
- `app/[slug]/business-roles/views/BusinessRolesIQView.tsx`
- `src/features/business-roles/ui/CreateBusinessRoleDialog/`
- `src/features/business-roles/ui/EditBusinessRoleDialog/`
- `src/features/business-roles/api/`

**Verification:**
- [ ] Can create: HOD, SPG, GM, VP, CEO roles
- [ ] Can edit role details
- [ ] Can delete role (with confirmation)
- [ ] Table displays correctly
- [ ] Search works
- [ ] No console errors
- [ ] Loading states show
- [ ] Success/error toasts work

---

## 📁 File Structure to Create

```
apps/admin/
├── app/
│   └── [slug]/
│       └── finance/
│           └── capex/
│               └── budget/
│                   ├── allocations/
│                   │   └── page.tsx  ← NEW
│                   └── movements/
│                       └── page.tsx  ← NEW
│
└── src/
    └── features/
        └── finance/
            └── budget/
                ├── api/
                │   ├── useFetchBudgetAllocations.ts  ← NEW
                │   └── useFetchBudgetMovements.ts    ← NEW
                └── model/
                    └── types.ts  ← NEW (TypeScript interfaces)
```

---

## 🎯 Implementation Order

**Day 1 (3-4 hours):**
1. Create API hooks (30 min)
2. Create Budget Allocations page (2 hours)
3. Test allocations page (30 min)

**Day 2 (2-3 hours):**
1. Create Budget Movements page (2 hours)
2. Test movements page (30 min)
3. Cleanup Business Roles (1 hour)

**Total: 5-7 hours**

---

## ✅ Success Criteria

**Budget Allocations Page:**
- [ ] Summary cards show correct totals
- [ ] Filters work (Fiscal Year, Department)
- [ ] Table shows all allocations
- [ ] Progress bars display utilization
- [ ] Available budget highlighted
- [ ] Responsive design
- [ ] No console errors

**Budget Movements Page:**
- [ ] Timeline displays chronologically
- [ ] Filters work (FY, Proposal, Type)
- [ ] Movement type badges color-coded
- [ ] Before/After states visible
- [ ] Performed by user shown
- [ ] Can load more (pagination)
- [ ] No console errors

**Business Roles:**
- [ ] All CRUD operations work
- [ ] Code is clean (no console.logs)
- [ ] Loading/error states handled
- [ ] Can create test roles for demo

---

## 🎨 Design System Components

```typescript
import {
  Card, CardHeader, CardTitle, CardContent,
  LinearTable,
  MetricCard,
  Select, SelectTrigger, SelectValue, SelectContent, SelectItem,
  Badge,
  Button,
  Loading
} from '@synteraiq/design-system';

import {
  TrendingUp, CheckCircle, Clock, DollarSign,
  FileText, Activity
} from 'lucide-react';
```

---

## 📚 Reference Files

**Copy patterns from:**
- `app/[slug]/finance/capex/projects/` - List page pattern
- `app/[slug]/finance/capex/proposals/` - Filter pattern
- `src/features/finance/aop/ui/BudgetIndicator.tsx` - Budget display

**API utilities:**
```typescript
import { fetchClient } from '@/src/utils/api-client';
import { useQuery } from '@tanstack/react-query';
```

---

## 🚀 Getting Started

1. **Create API hooks first** (easy to test)
2. **Build Allocations page** (simpler of the two)
3. **Build Movements page** (timeline is trickier)
4. **Review Business Roles** (should be quick)

---

## ⚠️ Important Notes

**Both pages are READ-ONLY:**
- No create/edit/delete buttons
- No form inputs for budget changes
- Just display data
- Think "Dashboard" not "Manager"

**Why?**
- Budgets auto-managed via approvals
- Prevents manual errors
- Maintains data integrity
- Automatic audit trail

---

**READY TO BUILD!** 🎨

Backend APIs are 100% ready and tested.
Just build the UI following the patterns above! 🚀

Let me know if you need clarification on anything!

