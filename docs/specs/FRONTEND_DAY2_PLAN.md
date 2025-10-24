# 🎨 Cross-Utilization Frontend - Day 2 Plan

**Target:** Full production-ready UI in 12 hours
**Date:** Day 2
**Status:** Ready to Execute

---

## 🎯 **Goals**

Build a complete, Linear-style UI for:
1. Business Role & Role Map management
2. Cross-Utilization request creation & management
3. Budget allocation & approval flow
4. Integration with existing CapEx pages

---

## ⏰ **Timeline (12 Hours)**

### **Morning Session (6 hours)**

#### **Session 1: Role Management (2 hours)** 9:00 - 11:00

**1.1 Business Roles List Page (45 min)**
- Location: `apps/admin/app/[slug]/roles/business-roles/page.tsx`
- Use LinearTable pattern
- Columns: Code, Name, Scope, Playbook, Category
- Actions: Edit, Delete, "Assign Users" (prominent)
- Filter: By playbook, by scope

**1.2 Create/Edit Business Role Dialog (45 min)**
- Component: `CreateBusinessRoleDialog.tsx`
- Fields: code, name, scope, category, playbook_id (optional), description
- Validation: Code format, scope enum
- React Query: `useCreateBusinessRole`, `useUpdateBusinessRole`

**1.3 Role Map Management Dialog (30 min)**
- Component: `AssignRoleDialog.tsx`
- Select: User, Workspace, Department, Playbook (all optional)
- Fields: valid_from, valid_to, is_primary, notes
- Show existing assignments with Remove option
- React Query: `useCreateRoleMap`, `useDeleteRoleMap`

---

#### **Session 2: Cross-Utilization Basics (2 hours)** 11:00 - 13:00

**2.1 React Query Hooks (30 min)**
- File: `apps/admin/src/features/finance/cross-utilization/api/`
- `useCreateCrossUtilRequest.ts`
- `useFetchCrossUtilRequests.ts`
- `useAllocateBudgets.ts`
- `useTransferBudget.ts`
- `useFetchAvailableBudgets.ts`

**2.2 Type Definitions (15 min)**
- File: `apps/admin/src/features/finance/cross-utilization/model/types.ts`
- CrossUtilizationRequest interface
- CrossUtilizationAllocation interface
- BudgetAllocation interface
- Request/response types

**2.3 Requests List Page (1h 15min)**
- Location: `apps/admin/app/[slug]/finance/cross-utilization/page.tsx`
- Use LinearTable pattern
- Columns:
  - Request ID (truncated)
  - Type (internal/external badge)
  - Requesting Entity (icon + name)
  - Requested Amount (formatted)
  - Allocated (progress bar if partial)
  - Status (colored badge)
  - Created (relative time)
- Filters: Status, Type, Playbook
- Primary action: "Allocate" (if status = draft/submitted)
- Secondary actions: View, Delete (if draft)

---

#### **Session 3: Create Request Flow (2 hours)** 13:00 - 15:00

**3.1 Create Request Dialog (1h)**
- Component: `CreateCrossUtilRequestDialog.tsx`
- Context: Trigger from Proposal page
- Auto-fill:
  - triggering_entity_type = 'CapExProposal'
  - triggering_entity_id = proposal.id
  - requesting_entity_type = 'Department'
  - requesting_entity_id = proposal.department_id
- User inputs:
  - type (internal/external radio)
  - requested_amount (with validation)
  - justification (textarea, min 10 chars)
- React Query: `useCreateCrossUtilRequest`
- Success: Redirect to allocate step

**3.2 Integration with Proposal Page (1h)**
- File: `apps/admin/app/[slug]/finance/capex/proposals/[id]/page.tsx`
- Add "Cross-Utilization" section
- Show budget shortfall warning if budget insufficient
- "Request Budget Reallocation" button
- Opens CreateCrossUtilRequestDialog
- List existing cross-util requests for this proposal
- Link to cross-util detail page

---

### **Afternoon Session (6 hours)**

#### **Session 4: Budget Allocation UI (2.5 hours)** 15:00 - 17:30

**4.1 Allocate Budgets Dialog (2h)**
- Component: `AllocateBudgetsDialog.tsx`
- Complexity: HIGH (most important UI!)

**Layout:**
```
┌─────────────────────────────────────────┐
│ Allocate Budgets                    [X] │
├─────────────────────────────────────────┤
│                                         │
│ Request: IT Dept needs ₹20,00,000       │
│ Currently Allocated: ₹8,00,000 (40%)    │
│ Remaining: ₹12,00,000                   │
│                                         │
│ ┌─────────────────────────────────────┐ │
│ │ Available Budget Sources            │ │
│ │                                     │ │
│ │ [Search projects...]                │ │
│ │                                     │ │
│ │ ┌───────────────────────────────┐   │ │
│ │ │ ☑ Project A - Network Upgrade │   │ │
│ │ │   Available: ₹15,00,000       │   │ │
│ │ │   Allocate: [₹8,00,000____]   │   │ │
│ │ └───────────────────────────────┘   │ │
│ │                                     │ │
│ │ ┌───────────────────────────────┐   │ │
│ │ │ ☐ Project B - Server Room     │   │ │
│ │ │   Available: ₹25,00,000       │   │ │
│ │ │   Allocate: [₹0________]      │   │ │
│ │ └───────────────────────────────┘   │ │
│ └─────────────────────────────────────┘ │
│                                         │
│ Selected Allocations (2):               │
│ • Project A: ₹8,00,000                  │
│ • Workspace Pool: ₹12,00,000            │
│ ─────────────────────────────────────   │
│ Total: ₹20,00,000 ✅                    │
│                                         │
├─────────────────────────────────────────┤
│              [Cancel]  [Allocate Budgets]│
└─────────────────────────────────────────┘
```

**Features:**
- Fetch available budgets (API: GET /finance/budgets/available)
- Search/filter budgets
- Select multiple sources
- Input allocation amount per source
- Real-time validation (total must match requested)
- Visual progress indicator
- Submit allocations

**4.2 Budget Source Selector Component (30 min)**
- Component: `BudgetSourceSelector.tsx`
- Reusable checkbox list
- Shows: Entity type icon, name, code, available amount
- Input for allocation amount
- Validation: Can't exceed available

---

#### **Session 5: Request Detail & Approval (2 hours)** 17:30 - 19:30

**5.1 Request Detail Page (1h)**
- Location: `apps/admin/app/[slug]/finance/cross-utilization/[id]/page.tsx`
- Layout (Linear-style):
  - Header: Request ID, Type badge, Status badge
  - Request Info card:
    - Triggering Entity (link to proposal)
    - Requesting Entity (link to department)
    - Requested Amount
    - Justification
    - Initiated by, Created at
  - Allocations card:
    - Table of allocations
    - Donor name, code, amount, status
    - Total allocated
    - Progress bar
  - Timeline card:
    - Created
    - Allocated (if done)
    - Approved (if done)
    - Transferred (if done)

**5.2 Approval UI (1h)**
- If current user is approver:
  - Show "Approve" and "Reject" buttons
  - Add comments textarea
  - On approve: Call transfer API
  - On reject: Update status + add comment
- Show approval status badges
- Show who approved/rejected

---

#### **Session 6: Polish & Testing (1.5 hours)** 19:30 - 21:00

**6.1 UI Polish (45 min)**
- Linear-style consistency
- Color-coded status badges:
  - draft: gray
  - submitted: blue
  - allocated: purple
  - approved: green
  - transferred: emerald
  - rejected: red
- Icons for entity types
- Currency formatting (₹)
- Relative time display
- Loading states
- Error handling

**6.2 E2E Testing (45 min)**
- Test create request from proposal
- Test allocate budgets
- Test approval flow
- Test budget transfer
- Test list/filter/search
- Test role management
- Fix any bugs

---

## 📋 **File Structure**

```
apps/admin/
├── app/[slug]/
│   ├── roles/
│   │   └── business-roles/
│   │       ├── page.tsx (list)
│   │       └── views/
│   │           └── BusinessRolesIQView.tsx
│   ├── finance/
│   │   └── cross-utilization/
│   │       ├── page.tsx (list)
│   │       ├── [id]/
│   │       │   └── page.tsx (detail)
│   │       └── views/
│   │           └── CrossUtilRequestsIQView.tsx
│   └── capex/
│       └── proposals/
│           └── [id]/
│               └── page.tsx (enhanced with cross-util)
│
└── src/features/
    ├── roles/
    │   ├── api/
    │   │   ├── useCreateBusinessRole.ts
    │   │   ├── useFetchBusinessRoles.ts
    │   │   ├── useCreateRoleMap.ts
    │   │   └── useResolveRole.ts
    │   ├── model/
    │   │   └── types.ts
    │   └── ui/
    │       ├── CreateBusinessRoleDialog/
    │       ├── AssignRoleDialog/
    │       └── RoleResolutionTester/
    │
    └── finance/
        └── cross-utilization/
            ├── api/
            │   ├── useCreateCrossUtilRequest.ts
            │   ├── useFetchCrossUtilRequests.ts
            │   ├── useFetchCrossUtilRequest.ts
            │   ├── useAllocateBudgets.ts
            │   ├── useTransferBudget.ts
            │   └── useFetchAvailableBudgets.ts
            ├── model/
            │   ├── types.ts
            │   └── schemas.ts (Zod)
            └── ui/
                ├── CreateCrossUtilRequestDialog/
                ├── AllocateBudgetsDialog/
                ├── BudgetSourceSelector/
                ├── CrossUtilStatusBadge/
                └── CrossUtilTimeline/
```

---

## 🎨 **Design System Guidelines**

### **Linear-Style Requirements:**

1. **List Pages:**
   - Use `LinearTable` component
   - No `PageHeader` (use breadcrumb)
   - Auto-sizing columns
   - Hover actions
   - Inline search

2. **Dialogs:**
   - Max width: `sm:max-w-[600px]`
   - Dialog title: `text-base font-semibold`
   - Border on header/footer: `pb-4 border-b`, `pt-4 border-t`
   - Button height: `h-9 text-sm`
   - Input height: `h-9`
   - Spacing: `space-y-4`

3. **Colors:**
   - Status badges: Tailwind semantic colors
   - Entity type icons: Consistent with left nav
   - Amounts: Bold, INR symbol
   - Progress bars: Purple gradient

4. **Typography:**
   - Tables: `text-sm`
   - Amounts: `font-semibold`
   - Descriptions: `text-muted-foreground`

---

## 🔧 **Technical Patterns**

### **React Query:**
```typescript
// Query
export const useFetchCrossUtilRequests = (filters: Filters) => {
  return useQuery({
    queryKey: ['cross-util-requests', filters],
    queryFn: () => fetchClient.get('/finance/cross-utilization', { params: filters })
  });
};

// Mutation
export const useCreateCrossUtilRequest = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: CreateRequest) =>
      fetchClient.post('/finance/cross-utilization', data),
    onSuccess: () => {
      queryClient.invalidateQueries(['cross-util-requests']);
    }
  });
};
```

### **Form Validation (Zod):**
```typescript
const createRequestSchema = z.object({
  type: z.enum(['internal', 'external']),
  requesting_entity_type: z.string(),
  requesting_entity_id: z.string().uuid(),
  requested_amount: z.number().positive(),
  justification: z.string().min(10),
  playbook_id: z.string().uuid()
});
```

### **Components:**
```typescript
// Follow Linear-style dialog pattern
<Dialog open={isOpen} onOpenChange={onClose}>
  <DialogContent className="sm:max-w-[600px]">
    <DialogHeader className="pb-4 border-b">
      <DialogTitle className="text-base font-semibold">
        Create Cross-Utilization Request
      </DialogTitle>
    </DialogHeader>

    <div className="space-y-4 pt-4">
      {/* Form fields */}
    </div>

    <DialogFooter className="pt-4 border-t">
      <Button variant="outline" className="h-9 text-sm">Cancel</Button>
      <Button className="h-9 text-sm">Create Request</Button>
    </DialogFooter>
  </DialogContent>
</Dialog>
```

---

## 📋 **Implementation Checklist**

### **Phase 1: Role Management (2h)**
- [ ] Create `apps/admin/app/[slug]/roles/business-roles/page.tsx`
- [ ] Create `BusinessRolesIQView.tsx` (LinearTable)
- [ ] Create `CreateBusinessRoleDialog.tsx`
- [ ] Create `EditBusinessRoleDialog.tsx`
- [ ] Create `AssignRoleDialog.tsx`
- [ ] Create React Query hooks (4 hooks)
- [ ] Add to left navigation
- [ ] Test CRUD operations

### **Phase 2: Cross-Utilization List (2h)**
- [ ] Create `apps/admin/app/[slug]/finance/cross-utilization/page.tsx`
- [ ] Create `CrossUtilRequestsIQView.tsx` (LinearTable)
- [ ] Create `CrossUtilStatusBadge.tsx` component
- [ ] Create `useFetchCrossUtilRequests.ts` hook
- [ ] Add filters (status, type, playbook)
- [ ] Add to left navigation
- [ ] Test list/filter/search

### **Phase 3: Create Request (2h)**
- [ ] Create `CreateCrossUtilRequestDialog.tsx`
- [ ] Create `useCreateCrossUtilRequest.ts` hook
- [ ] Add Zod schema validation
- [ ] Test form validation
- [ ] Integrate with proposal page
- [ ] Add budget shortfall indicator
- [ ] Test end-to-end creation

### **Phase 4: Budget Allocation (2.5h)**
- [ ] Create `AllocateBudgetsDialog.tsx` (complex!)
- [ ] Create `BudgetSourceSelector.tsx` component
- [ ] Create `useFetchAvailableBudgets.ts` hook
- [ ] Create `useAllocateBudgets.ts` hook
- [ ] Add search/filter for budget sources
- [ ] Add real-time total validation
- [ ] Add visual progress indicator
- [ ] Test allocation flow

### **Phase 5: Request Detail & Approval (2h)**
- [ ] Create `apps/admin/app/[slug]/finance/cross-utilization/[id]/page.tsx`
- [ ] Create `CrossUtilRequestDetail.tsx` component
- [ ] Create `CrossUtilTimeline.tsx` component
- [ ] Create `AllocationsList.tsx` component
- [ ] Add approval buttons (if user is approver)
- [ ] Create `useTransferBudget.ts` hook
- [ ] Test detail view
- [ ] Test approval flow

### **Phase 6: Polish & Testing (1.5h)**
- [ ] Apply Linear-style consistently
- [ ] Add loading states everywhere
- [ ] Add error handling
- [ ] Currency formatting (₹)
- [ ] Status color coding
- [ ] Icon consistency
- [ ] E2E testing (create → allocate → approve → transfer)
- [ ] Fix bugs
- [ ] Performance check

---

## 🎯 **Key Features**

### **Must-Have (MVP):**
1. ✅ List cross-util requests
2. ✅ Create request from proposal
3. ✅ Allocate budgets (multi-source)
4. ✅ Approve request
5. ✅ Transfer budgets
6. ✅ View request detail
7. ✅ Manage business roles
8. ✅ Assign roles to users

### **Nice-to-Have (if time permits):**
- ⚙️ Budget source recommendations (AI)
- ⚙️ Allocation optimization
- ⚙️ Cross-util analytics dashboard
- ⚙️ Notification on approval
- ⚙️ Timeline visualization
- ⚙️ Export to Excel

---

## 🚦 **Success Criteria**

### **Functional:**
- [ ] Can create cross-util request from proposal
- [ ] Can allocate budgets from multiple sources
- [ ] Can approve/reject request
- [ ] Can transfer budgets
- [ ] Can manage roles and assignments
- [ ] All validations work
- [ ] Error handling works

### **Non-Functional:**
- [ ] Linear-style design consistent
- [ ] Loading states smooth
- [ ] No console errors
- [ ] Type-safe (no TypeScript errors)
- [ ] Responsive layout
- [ ] Performance acceptable (<1s loads)

---

## 🎨 **UI Mockups**

### **1. Requests List Page**
```
┌────────────────────────────────────────────────────────────────┐
│ Beezops > Finance > Cross-Utilization                         │
├────────────────────────────────────────────────────────────────┤
│                                                                │
│ [Search requests...]                   [Filter ▾] [Type ▾]    │
│                                                                │
│ ┌──────────────────────────────────────────────────────────┐  │
│ │ ID       Type     Requesting   Amount      Status       │  │
│ │──────────────────────────────────────────────────────────│  │
│ │ CU-001   INT      IT Dept      ₹20,00,000   Allocated   │  │
│ │ CU-002   EXT      Operations   ₹15,00,000   Draft       │  │
│ │ CU-003   INT      Marketing    ₹10,00,000   Transferred │  │
│ └──────────────────────────────────────────────────────────┘  │
└────────────────────────────────────────────────────────────────┘
```

### **2. Allocate Budgets Dialog**
```
┌────────────────────────────────────────────────────────┐
│ Allocate Budgets                                   [X] │
├────────────────────────────────────────────────────────┤
│                                                        │
│ IT Department needs ₹20,00,000                         │
│ ▓▓▓▓▓░░░░░ 40% allocated (₹8,00,000)                  │
│                                                        │
│ Available Budget Sources (15)                          │
│ [Search...]                                            │
│                                                        │
│ ☑ Network Upgrade (PRJ-2024-001)                       │
│   Available: ₹15,00,000                                │
│   Allocate: ₹8,00,000                                  │
│                                                        │
│ ☑ Workspace Reserve Pool                               │
│   Available: ₹50,00,000                                │
│   Allocate: ₹12,00,000                                 │
│                                                        │
│ ☐ Server Room Expansion (PRJ-2024-003)                 │
│   Available: ₹25,00,000                                │
│                                                        │
│ ────────────────────────────────────────────           │
│ Total: ₹20,00,000 / ₹20,00,000 ✅                      │
│                                                        │
├────────────────────────────────────────────────────────┤
│                    [Cancel]  [Allocate Budgets]        │
└────────────────────────────────────────────────────────┘
```

### **3. Request Detail Page**
```
┌────────────────────────────────────────────────────────┐
│ Beezops > Finance > Cross-Utilization > CU-001        │
├────────────────────────────────────────────────────────┤
│                                                        │
│ CU-001    [Internal]  [Allocated]   [Approve] [Reject]│
│                                                        │
│ ┌──────────────────────────────────────────────────┐  │
│ │ Request Details                                  │  │
│ │ From: Network Upgrade Proposal (PROP-2024-045)   │  │
│ │ For: IT Department                               │  │
│ │ Amount: ₹20,00,000                               │  │
│ │ Justification: Critical network infrastructure…  │  │
│ │ Initiated by: Neha Iyer • 2 hours ago            │  │
│ └──────────────────────────────────────────────────┘  │
│                                                        │
│ ┌──────────────────────────────────────────────────┐  │
│ │ Budget Allocations (2 sources)                   │  │
│ │ • Network Upgrade (PRJ-001): ₹8,00,000           │  │
│ │ • Workspace Pool: ₹12,00,000                     │  │
│ │ ─────────────────────────────────────            │  │
│ │ Total: ₹20,00,000 ✅                             │  │
│ └──────────────────────────────────────────────────┘  │
│                                                        │
│ ┌──────────────────────────────────────────────────┐  │
│ │ Timeline                                         │  │
│ │ ✓ Created - 2 hours ago (Neha Iyer)              │  │
│ │ ✓ Allocated - 1 hour ago (Neha Iyer)             │  │
│ │ ○ Pending Approval                               │  │
│ └──────────────────────────────────────────────────┘  │
└────────────────────────────────────────────────────────┘
```

---

## 🚀 **Getting Started**

### **Step 1: Set up feature structure**
```bash
cd apps/admin
mkdir -p src/features/finance/cross-utilization/{api,model,ui}
mkdir -p src/features/roles/{api,model,ui}
mkdir -p app/[slug]/finance/cross-utilization/[id]
mkdir -p app/[slug]/roles/business-roles
```

### **Step 2: API Hooks First**
- Start with types and API hooks
- Test against backend APIs
- Ensure data flows correctly

### **Step 3: UI Components**
- Build list pages (reuse LinearTable)
- Build dialogs (follow Linear-style)
- Test interactions

### **Step 4: Integration**
- Connect to proposal page
- Add navigation items
- End-to-end testing

---

## 📊 **Estimated Time**

| Task | Time | Priority |
|------|------|----------|
| Role Management UI | 2h | HIGH |
| Cross-Util List | 2h | HIGH |
| Create Request | 2h | HIGH |
| Allocate Budgets | 2.5h | CRITICAL |
| Request Detail | 2h | HIGH |
| Polish & Testing | 1.5h | MEDIUM |
| **TOTAL** | **12h** | |

---

## ✅ **Backend Ready:**

All APIs are ready and tested:
- ✅ POST /finance/cross-utilization
- ✅ GET /finance/cross-utilization
- ✅ POST /finance/cross-utilization/{id}/allocate
- ✅ POST /finance/cross-utilization/{id}/transfer
- ✅ POST /business-roles
- ✅ GET /business-roles
- ✅ POST /role-maps
- ✅ POST /role-maps/resolve

---

## 🎯 **Success Metrics**

**End of Day 2:**
- ✅ User can create cross-util request
- ✅ User can allocate budgets
- ✅ User can approve/reject
- ✅ Budgets are transferred
- ✅ Full audit trail visible
- ✅ Linear-style design
- ✅ Demo-ready!

---

## 🚀 **Ready to Start!**

Backend is 100% complete. Frontend plan is detailed and actionable.

**Let's ship this! 💪**

