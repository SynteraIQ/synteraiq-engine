# Dynamic Components Reference

This catalog keeps backend + frontend contracts aligned for the chat/playbook dynamic components.

## Usage Checklist
1. **Backend**: emit `dynamic_components: [{ type, props }]` using `core_platform.dynamic_components.build_dynamic_component` (pass `status={...}` for loading/empty/error states).
2. **Frontend**: ensure the `type` is registered under `apps/admin/src/features/dynamic-components/registry/registry.ts`.
3. **Docs**: add/update the entry below with props + sample payload.
4. **Demo**: add a sample schema to `apps/admin/app/demo/dynamic/page.tsx` so designers/devs can preview the component with mock data.

## Demo Gallery
Visit `/demo/dynamic` in the admin app to see all components rendered with sample payloads. The gallery includes tabs for:
- Normal rendering (with data)
- Empty states (no data)
- Loading states (skeleton UI)
- Error states (user-friendly error messages)

Each tab has an editable JSON sidebar so you can tweak schemas in real-time and see the changes instantly.

## Components

### department-budget-summary
- **Backend Source**: `GetBudgetSummaryTool` (`ai_platform/agents/tools/budget.py`)
- **UI Renderer**: `DepartmentBudgetSummary` (`apps/admin/src/features/dynamic-components/components/DepartmentBudgetSummary/`)
- **Props**:
  ```json
  {
    "data": [
      {
        "department_name": "S & V",
        "total_budget": 5024000000,
        "total_budget_display": "₹502.40 Cr",
        "allocated_amount": 0,
        "reserved": 0,
        "available_budget": 5024000000,
        "allocation_count": 2
      }
    ],
    "totals": {
      "total_budget": 10855147000,
      "total_allocated": 0,
      "total_reserved": 0,
      "total_available": 10855147000
    }
  }
  ```
- **Notes**: Table ordering handled in UI, backend should send aggregated rows and totals if available.

