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

### Priority 2: Budget Allocations List (3 hours)
**Location:** `app/[slug]/finance/budget/allocations/`

**Components needed:**
1. Filter bar (Fiscal Year, Department, Type)
2. Summary cards (Total, Allocated, Reserved, Available)
3. List view with visual progress bars

**API endpoint ready:**
- GET `/api/v1/finance/budget/allocations?fiscal_year=2025`

**Display:**
- Department/Project name
- Total budget
- Allocated amount (with %)
- Reserved amount (with %)
- Available budget (with %)
- Visual progress bar

**Use components:**
- `BudgetIndicator` (already exists)
- `MetricCard` (from design system)
- `LinearTable` (from design system)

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

**Budget Allocations:**
- [ ] Summary cards show correct totals
- [ ] Filters work (Fiscal Year, Department, Type)
- [ ] Table displays all allocations
- [ ] Progress bars show utilization
- [ ] Available budget highlighted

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

**Estimated time:** 6-8 hours for both features  
**Priority:** Business Roles first (needed for testing setup)

