# Prompt for Claude (Copy & Paste) 📋

---

Hi Claude! 👋

I need you to implement the missing UI components for our CapEx management system. The backend is 100% complete with all APIs ready.

## 📁 Read This Document First

Please read this comprehensive guide I've prepared for you:
```
/Users/sudha/GMR/CapEX/synteraiq-ui/apps/admin/../../synteraiq-engine/docs/UI_IMPLEMENTATION_PROMPT_FOR_CLAUDE.md
```

## 🎯 What to Implement

### Priority 1: Business Roles Management (3 hours)
**Location:** `app/[slug]/settings/business-roles/`

**Components needed:**
1. List view with Linear table
2. Create/Edit dialog
3. Delete confirmation

**API endpoints ready:**
- GET `/api/v1/core/business-roles`
- POST `/api/v1/core/business-roles`
- PUT `/api/v1/core/business-roles/{id}`
- DELETE `/api/v1/core/business-roles/{id}`

**Fields:**
- Code (uppercase, unique, required)
- Name (required)
- Description (optional)
- Level (number, 0-10, required)
- Can Approve (boolean)

**Reference:** Copy pattern from `app/[slug]/settings/departments/`

---

### Priority 2: Budget Allocations Dashboard (2 hours)
**Location:** `app/[slug]/finance/capex/budget/allocations`

**IMPORTANT: Read-only view only!** Budgets are allocated automatically when proposals are approved. This page is just for visibility/audit.

**Components needed:**
1. Filter bar (Fiscal Year, Department, Type)
2. Summary cards (Total, Allocated, Reserved, Available)
3. List view with visual progress bars

**API endpoint ready:**
- GET `/api/v1/finance/capex/budget/allocations?fiscal_year=2025`
- Returns summary object with totals included!

**Display:**
- Department/Project name
- Total budget
- Allocated amount (with %) - from approved proposals
- Reserved amount (with %) - from pending proposals
- Available budget (with %)
- Visual progress bar

**Use components:**
- `BudgetIndicator` (already exists)
- `MetricCard` (from design system)
- `LinearTable` (from design system)

**No CRUD operations needed!** Just display data.

---

### Priority 3: Budget Movements (Audit Trail) (2 hours)
**Location:** `app/[slug]/finance/capex/budget/movements`

**IMPORTANT: Read-only audit trail!** Shows complete history of all budget operations.

**API endpoints ready (all under /finance/capex/budget):**
- GET `/api/v1/finance/capex/budget/movements?proposal_id={id}`
- GET `/api/v1/finance/capex/budget/movements?project_id={id}`
- GET `/api/v1/finance/capex/budget/movements?fiscal_year=2025`
- GET `/api/v1/finance/capex/budget/movements/{movement_id}` (details)

**Components needed:**
1. Filter bar (Proposal, Project, Movement Type, Fiscal Year, Date Range)
2. Timeline view (chronological list)
3. Movement detail cards

**Display for each movement:**
- Movement type (badge: create, reserve, release, allocate, transfer_out, transfer_in)
- From → To (entities)
- Amount
- Before/After state (allocated, reserved, available)
- Performed by (user name)
- Performed at (timestamp)
- Reason
- Context (expandable JSON)

**Design like a timeline:**
```tsx
<div className="space-y-4">
  {movements.map(movement => (
    <Card key={movement.id} className="relative">
      {/* Timeline dot */}
      <div className="absolute -left-3 top-4 w-6 h-6 rounded-full bg-blue-500" />

      <CardContent className="pl-8">
        {/* Movement header */}
        <div className="flex items-center justify-between mb-2">
          <Badge variant={getMovementVariant(movement.movement_type)}>
            {movement.movement_type}
          </Badge>
          <span className="text-xs text-muted">
            {movement.performed_at_display}
          </span>
        </div>

        {/* Movement details */}
        <div className="space-y-1">
          <p className="text-sm font-medium">{movement.reason}</p>

          {/* From → To */}
          {movement.from_entity_name && movement.to_entity_name && (
            <p className="text-xs text-muted">
              {movement.from_entity_name} → {movement.to_entity_name}
            </p>
          )}

          {/* Amount */}
          <p className="text-sm font-semibold text-green-600">
            Amount: {movement.amount_display}
          </p>

          {/* State change */}
          {movement.before_available && movement.after_available && (
            <p className="text-xs text-muted">
              Available: {movement.before_available_display} → {movement.after_available_display}
            </p>
          )}

          {/* Performed by */}
          <p className="text-xs text-muted">
            By: {movement.performed_by_name}
          </p>
        </div>
      </CardContent>
    </Card>
  ))}
</div>
```

**Movement Type Colors:**
- create: Blue
- reserve: Amber
- release: Gray
- allocate: Green
- transfer_out: Red
- transfer_in: Green

---

## 📚 Important Files to Reference

**Existing patterns:**
- `app/[slug]/settings/departments/` - CRUD pattern
- `app/[slug]/finance/capex/projects/` - List pattern
- `src/features/finance/aop/ui/BudgetIndicator.tsx` - Budget display
- `src/features/proposals/ui/FormProposal.tsx` - Form pattern

**Design system:**
- Import from `@synteraiq/design-system`
- Use `linearTokens` for styling
- Follow Linear design patterns

**API utilities:**
- `fetchClient` from `@/src/utils/api-client`
- `parseErrorResponse` from `@/src/utils/error-handler`
- `useQuery`, `useMutation` from `@tanstack/react-query`

---

## ✅ Success Criteria

**Business Roles:**
- [ ] Can create new business role
- [ ] Can edit existing role
- [ ] Can delete role
- [ ] Validation works (unique code, required fields)
- [ ] Table shows all roles with search/sort

**Budget Allocations (Read-only):**
- [ ] Summary cards show correct totals
- [ ] Filters work (Fiscal Year, Department, Type)
- [ ] Table displays all allocations
- [ ] Progress bars show utilization
- [ ] Available budget highlighted
- [ ] No create/edit/delete buttons (read-only!)

**Budget Movements (Read-only Audit Trail):**
- [ ] Timeline view displays chronologically
- [ ] Filters work (Proposal, Project, Type, Fiscal Year)
- [ ] Movement type badges color-coded
- [ ] Before/After states visible
- [ ] Performed by user shown
- [ ] Can expand to see context/JSON
- [ ] No create/edit/delete buttons (read-only!)

---

## 🎨 Design Guidelines

1. **Follow Linear design** - minimalist, clean, functional
2. **Use existing components** - don't create new ones if possible
3. **Copy existing patterns** - be consistent
4. **Add loading states** - for all async operations
5. **Handle errors gracefully** - show error messages
6. **Mobile responsive** - test on small screens

---

## 🚀 Start Here

1. Read the full implementation guide (link above)
2. Start with Business Roles (simpler CRUD)
3. Test it works end-to-end
4. Then do Budget Allocations
5. Ask questions if anything is unclear!

---

**The detailed guide has:**
- Complete API contracts with TypeScript types
- Full component code examples
- React Query hook patterns
- Design system usage
- Testing checklist

**Backend is 100% ready - just build the UI!** 🎨

Let me know when you start and if you need any clarification! 🚀

---

**Estimated time:** 6-8 hours for all 3 features
**Priority Order:**
1. Business Roles (needed for testing setup) - 3 hours
2. Budget Allocations (dashboard) - 2 hours
3. Budget Movements (audit trail) - 2 hours

---

## ⚠️ Important Clarification

**Budget Allocations Page:**
- ✅ Purpose: **View-only** / **Audit trail**
- ✅ Shows: What budgets exist, what's allocated, what's available
- ❌ No manual allocation - budgets are auto-created from AOP upload
- ❌ No manual spending - allocations happen via proposal approval

**Why?**
- Prevents over-allocation
- Maintains budget integrity
- Single source of truth (AOP → Proposal → Approval → Allocation)

**Think of it as a "Budget Dashboard" not a "Budget Manager"**

