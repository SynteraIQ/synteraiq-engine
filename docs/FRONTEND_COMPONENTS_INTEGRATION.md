# Frontend Components Integration Guide 🎨

**Date:** 2025-10-31  
**Status:** ✅ ALL COMPONENTS READY  
**Purpose:** How to integrate the new budget components

---

## 🎯 Components Created

### 1. BudgetSummaryCard
**File:** `src/features/finance/aop/ui/BudgetSummaryCard.tsx`  
**Purpose:** Comprehensive budget summary display

### 2. LinkedProposalsList
**File:** `src/features/finance/aop/ui/LinkedProposalsList.tsx`  
**Purpose:** Show all proposals using project budget

### 3. BudgetIndicator
**File:** `src/features/finance/aop/ui/BudgetIndicator.tsx`  
**Purpose:** Compact budget display for lists

### 4. useFetchAOPProjectDetail
**File:** `src/features/finance/aop/api/useFetchAOPProjectDetail.ts`  
**Purpose:** React Query hook for project details

---

## 📝 Integration Examples

### Example 1: AOP Project Detail Page

**Create/Update:** `app/[slug]/finance/capex/aop/projects/[id]/page.tsx`

```tsx
import { useFetchAOPProjectDetail } from '@/src/features/finance/aop/api/useFetchAOPProjectDetail';
import { BudgetSummaryCard } from '@/src/features/finance/aop/ui/BudgetSummaryCard';
import { LinkedProposalsList } from '@/src/features/finance/aop/ui/LinkedProposalsList';

export default function AOPProjectDetailPage({ params }: { params: { id: string } }) {
  const { data: project, isLoading } = useFetchAOPProjectDetail({
    projectId: params.id,
    includeBudgetSummary: true,
    includeLinkedProposals: true
  });

  if (isLoading) return <Loading />;
  if (!project) return <div>Project not found</div>;

  return (
    <div className="space-y-6">
      {/* Project Header */}
      <div>
        <h1 className="text-2xl font-bold">{project.name}</h1>
        <p className="text-sm text-muted-foreground">{project.project_no}</p>
      </div>

      {/* Budget Summary */}
      {project.budget_summary && (
        <BudgetSummaryCard
          totalBudget={project.budget_summary.total_budget}
          approvedBudget={project.budget_summary.approved_budget}
          pendingBudget={project.budget_summary.pending_budget}
          availableBudget={project.budget_summary.available_budget}
          totalBudgetDisplay={project.budget_summary.total_budget_display}
          approvedBudgetDisplay={project.budget_summary.approved_budget_display}
          pendingBudgetDisplay={project.budget_summary.pending_budget_display}
          availableBudgetDisplay={project.budget_summary.available_budget_display}
        />
      )}

      {/* Year Allocations */}
      <Card>
        <CardHeader>
          <CardTitle>Year Allocations</CardTitle>
        </CardHeader>
        <CardContent>
          {project.years.map(year => (
            <div key={year.fiscal_year} className="space-y-2">
              <h3>FY {year.fiscal_year}</h3>
              <div className="grid grid-cols-3 gap-4">
                <div>
                  <p className="text-xs text-muted-foreground">Planned</p>
                  <p className="font-medium">{formatAmount(year.planned)}</p>
                </div>
                <div>
                  <p className="text-xs text-muted-foreground">Actuals</p>
                  <p className="font-medium">{formatAmount(year.actuals_till_date)}</p>
                </div>
                <div>
                  <p className="text-xs text-muted-foreground">Available</p>
                  <p className="font-medium text-green-600">
                    {formatAmount(year.available_budget)}
                  </p>
                </div>
              </div>
            </div>
          ))}
        </CardContent>
      </Card>

      {/* Linked Proposals */}
      {project.linked_proposals && (
        <Card>
          <CardHeader>
            <CardTitle>
              Linked Proposals ({project.linked_proposals_count || 0})
            </CardTitle>
          </CardHeader>
          <CardContent>
            <LinkedProposalsList
              proposals={project.linked_proposals}
              isLoading={isLoading}
            />
          </CardContent>
        </Card>
      )}
    </div>
  );
}
```

---

### Example 2: AOP Projects List (Add Budget Indicator)

**Update:** `app/[slug]/finance/capex/aop/projects/page.tsx`

```tsx
import { BudgetIndicator } from '@/src/features/finance/aop/ui/BudgetIndicator';

// In your table columns:
const columns = [
  {
    key: 'project_no',
    label: 'Project No',
    render: (project) => project.project_no
  },
  {
    key: 'name',
    label: 'Project Name',
    render: (project) => project.name
  },
  {
    key: 'budget',
    label: 'Available Budget',
    render: (project) => {
      const currentYear = project.years?.find(y => y.fiscal_year === 2025);
      if (!currentYear) return '—';
      
      return (
        <BudgetIndicator
          available={currentYear.available_budget}
          total={currentYear.planned}
          compact={true}
        />
      );
    }
  },
  // ... other columns
];
```

---

### Example 3: Proposal Creation Form (Show Budget)

**Update:** `src/features/proposals/ui/FormProposal.tsx`

```tsx
import { BudgetIndicator } from '@/src/features/finance/aop/ui/BudgetIndicator';

// Fetch department budget
const { data: departmentBudget } = useQuery({
  queryKey: ['department-budget', departmentId],
  enabled: !!departmentId,
  queryFn: async () => {
    const response = await fetchClient(
      `/finance/budget/allocations?department_id=${departmentId}&fiscal_year=2025`
    );
    return response.json();
  }
});

// In form render:
{departmentBudget && (
  <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
    <h4 className="text-sm font-medium mb-3">Department Budget</h4>
    <BudgetIndicator
      available={departmentBudget.available_budget}
      total={departmentBudget.total_budget}
      showBar={true}
    />
    {proposalAmount > departmentBudget.available_budget && (
      <p className="text-xs text-amber-600 mt-2">
        ⚠️ Proposal amount exceeds available budget. Cross-utilization will be triggered.
      </p>
    )}
  </div>
)}
```

---

## 🎨 Component API Reference

### BudgetSummaryCard

```tsx
interface BudgetSummaryCardProps {
  totalBudget: number;          // Required
  approvedBudget: number;       // Required
  pendingBudget: number;        // Required
  availableBudget: number;      // Required
  totalBudgetDisplay?: string;  // Optional (auto-formatted if not provided)
  approvedBudgetDisplay?: string;
  pendingBudgetDisplay?: string;
  availableBudgetDisplay?: string;
}

// Usage:
<BudgetSummaryCard
  totalBudget={20000000}
  approvedBudget={8000000}
  pendingBudget={2000000}
  availableBudget={10000000}
/>
```

**Features:**
- Automatic L/Cr formatting
- Visual progress bar
- Color-coded metrics
- Responsive grid layout

---

### LinkedProposalsList

```tsx
interface LinkedProposalsListProps {
  proposals: LinkedProposal[];  // Required
  isLoading?: boolean;          // Optional
}

// Usage:
<LinkedProposalsList
  proposals={project.linked_proposals}
  isLoading={isLoading}
/>
```

**Features:**
- Linear table design
- Link type badges (Primary, Donor, Receiver)
- Status badges
- Click to navigate
- Empty state

---

### BudgetIndicator

```tsx
interface BudgetIndicatorProps {
  available: number;    // Required
  total: number;        // Required
  unit?: 'L' | 'Cr' | 'auto';  // Optional (default: 'auto')
  showBar?: boolean;    // Optional (default: true)
  compact?: boolean;    // Optional (default: false)
}

// Usage - Compact (for lists):
<BudgetIndicator
  available={8000000}
  total={20000000}
  compact={true}
/>

// Usage - Full (for details):
<BudgetIndicator
  available={8000000}
  total={20000000}
  showBar={true}
/>
```

**Features:**
- Auto L/Cr formatting
- Color-coded (green/amber/red)
- Progress bar
- Low budget warning
- Compact mode for tables

---

### useFetchAOPProjectDetail

```tsx
interface UseFetchAOPProjectDetailParams {
  projectId: string;
  includeBudgetSummary?: boolean;     // Optional (default: true)
  includeLinkedProposals?: boolean;   // Optional (default: true)
  enabled?: boolean;                  // Optional (default: true)
}

// Usage:
const { data, isLoading, error, refetch } = useFetchAOPProjectDetail({
  projectId: 'uuid',
  includeBudgetSummary: true,
  includeLinkedProposals: true
});

// Returns:
data: {
  id, project_no, name, years,
  budget_summary: { total, approved, pending, available },
  linked_proposals: [...],
  linked_proposals_count: 5
}
```

**Features:**
- React Query powered
- Type-safe
- Auto-caching
- Refetch support

---

## 🚀 Quick Integration Checklist

### For AOP Project Detail Page:

- [ ] Import components
- [ ] Use useFetchAOPProjectDetail hook
- [ ] Add BudgetSummaryCard
- [ ] Add LinkedProposalsList
- [ ] Handle loading states
- [ ] Handle errors

### For AOP Projects List:

- [ ] Import BudgetIndicator
- [ ] Add to table column
- [ ] Get available_budget from year data
- [ ] Display in compact mode

### For Proposal Form:

- [ ] Import BudgetIndicator
- [ ] Fetch department budget
- [ ] Show budget availability
- [ ] Warn if exceeds available

---

## 📊 Testing Components

### Test BudgetSummaryCard

```tsx
<BudgetSummaryCard
  totalBudget={20000000}      // ₹2 Cr
  approvedBudget={8000000}    // ₹80 L
  pendingBudget={2000000}     // ₹20 L
  availableBudget={10000000}  // ₹1 Cr
/>

// Should display:
// - 4 budget metrics with icons
// - Progress bar showing 50% used
// - Color-coded values
```

### Test LinkedProposalsList

```tsx
<LinkedProposalsList
  proposals={[
    {
      proposal_id: '1',
      proposal_no: 'AR-2025-001',
      name: 'Equipment',
      amount: 5000000,
      status: 'approved',
      link_type: 'primary'
    }
  ]}
/>

// Should display:
// - Table with proposal data
// - Link type badge
// - Status badge
// - View button
```

### Test BudgetIndicator

```tsx
<BudgetIndicator
  available={8000000}
  total={20000000}
  compact={false}
/>

// Should display:
// - "₹80.00 L / ₹2.00 Cr"
// - Progress bar (40% filled)
// - "40.0% available"
// - Amber color (moderate)
```

---

## 🎉 All Components Ready!

**Backend:** ✅ 100% Complete  
**Frontend Components:** ✅ 100% Complete  
**Integration:** ⏳ 30 minutes (add to pages)

**Next:** Integrate components into existing pages and test!

**See example integrations above for exact code!**

