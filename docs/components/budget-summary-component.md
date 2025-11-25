# Budget Summary Component Specification

## Component: `budget-summary-card`

This component displays the CapEx budget summary for a fiscal year with visual insights.

---

## When to Use

- User asks: "show budget for FY26", "what's the budget status", "budget overview"
- Tool: `get_budget_summary`

---

## Response Structure

> **Note**: All department names, amounts, and percentages are **dynamic** - populated from real-time database data. The examples below use sample values for illustration.

```json
{
  "type": "budget-summary-card",
  "props": {
    "fiscalYear": 2026,
    "header": {
      "title": "CapEx Budget Summary",
      "subtitle": "FY2026 (Apr 2025 - Mar 2026)",
      "healthScore": 75,
      "healthStatus": "healthy",
      "healthLabel": "Healthy utilization"
    },
    "metrics": {
      "totalBudget": {
        "value": 150000000,
        "display": "₹15.00 Cr",
        "label": "Total Budget"
      },
      "allocated": {
        "value": 112500000,
        "display": "₹11.25 Cr",
        "percentage": 75.0,
        "label": "Allocated"
      },
      "reserved": {
        "value": 15000000,
        "display": "₹1.50 Cr",
        "percentage": 10.0,
        "label": "Reserved"
      },
      "available": {
        "value": 22500000,
        "display": "₹2.25 Cr",
        "percentage": 15.0,
        "label": "Available"
      }
    },
    "utilizationChart": {
      "type": "donut",
      "segments": [
        { "label": "Allocated", "value": 75.0, "color": "#3b82f6" },
        { "label": "Reserved", "value": 10.0, "color": "#f59e0b" },
        { "label": "Available", "value": 15.0, "color": "#10b981" }
      ]
    },
    "departments": [
      {
        "id": "dept-uuid-1",
        "name": "Engineering",
        "totalBudget": 50000000,
        "totalBudgetDisplay": "₹5.00 Cr",
        "allocated": 40000000,
        "allocatedDisplay": "₹4.00 Cr",
        "available": 10000000,
        "availableDisplay": "₹1.00 Cr",
        "utilizationPercentage": 80.0,
        "projectCount": 12
      },
      {
        "id": "dept-uuid-2",
        "name": "Operations",
        "totalBudget": 35000000,
        "totalBudgetDisplay": "₹3.50 Cr",
        "allocated": 28000000,
        "allocatedDisplay": "₹2.80 Cr",
        "available": 7000000,
        "availableDisplay": "₹0.70 Cr",
        "utilizationPercentage": 80.0,
        "projectCount": 8
      }
    ],
    "insights": [
      {
        "type": "info",
        "icon": "trending-up",
        "message": "Budget utilization is at 75%, on track for the fiscal year"  // Dynamic %
      },
      {
        "type": "warning",
        "icon": "alert-circle",
        "message": "{department_name} is at high utilization"  // Dynamic - actual dept name
      }
    ],
    "actions": [
      {
        "label": "View All Departments",
        "action": "navigate",
        "target": "/budget/departments"
      },
      {
        "label": "Create Proposal",
        "action": "navigate",
        "target": "/proposals/new"
      }
    ],
    "suggestions": [
      "Show detailed budget for {top_department_name}",  // Dynamic - uses actual top department
      "Compare with FY25",
      "Show pending proposals",
      "View top budget consumers"
    ],
    "enableRowChat": true,
    "lastUpdated": "2024-11-24T10:30:00Z"
  }
}
```

---

## UI Layout (React Component Reference)

```
┌─────────────────────────────────────────────────────────────────────┐
│  📊 CapEx Budget Summary                           🟢 Healthy (75%)│
│  FY2026 (Apr 2025 - Mar 2026)                                       │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  ┌──────────────┐  ┌─────────────────────────────────────────────┐ │
│  │              │  │  Total Budget    ₹15.00 Cr                  │ │
│  │    DONUT     │  │  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ │ │
│  │    CHART     │  │                                             │ │
│  │              │  │  Allocated       ₹11.25 Cr     75%  ████████ │ │
│  │   75%        │  │  Reserved        ₹1.50 Cr      10%  ██       │ │
│  │  utilized    │  │  Available       ₹2.25 Cr      15%  ███      │ │
│  └──────────────┘  └─────────────────────────────────────────────┘ │
│                                                                     │
├─────────────────────────────────────────────────────────────────────┤
│  💡 Insights                                                        │
│  ├─ ℹ️ Budget utilization is at 75%, on track for the fiscal year  │
│  └─ ⚠️ Engineering department is at 80% utilization                │
├─────────────────────────────────────────────────────────────────────┤
│  📋 Department Breakdown                                            │
│  ┌────────────────────────────────────────────────────────────────┐ │
│  │ Department    │ Budget    │ Allocated │ Available │ Util%  │💬│ │
│  ├────────────────────────────────────────────────────────────────┤ │
│  │ Engineering   │ ₹5.00 Cr  │ ₹4.00 Cr  │ ₹1.00 Cr  │ 80%  🟡│💬│ │
│  │ Operations    │ ₹3.50 Cr  │ ₹2.80 Cr  │ ₹0.70 Cr  │ 80%  🟡│💬│ │
│  │ IT            │ ₹2.50 Cr  │ ₹1.50 Cr  │ ₹1.00 Cr  │ 60%  🟢│💬│ │
│  │ ...           │           │           │           │        │  │ │
│  └────────────────────────────────────────────────────────────────┘ │
├─────────────────────────────────────────────────────────────────────┤
│  Suggestions:                                                       │
│  [Show Engineering budget] [Compare with FY25] [Pending proposals]  │
└─────────────────────────────────────────────────────────────────────┘
```

---

## Health Status Logic

| Utilization % | Status    | Color  | Label                |
|--------------|-----------|--------|----------------------|
| 0-40%        | low       | 🟢     | Room for growth      |
| 40-70%       | healthy   | 🟢     | Healthy utilization  |
| 70-90%       | warning   | 🟡     | Approaching capacity |
| 90-100%      | critical  | 🔴     | Near capacity        |
| >100%        | exceeded  | ⛔     | Over budget          |

---

## Row Chat Feature

When `enableRowChat: true`, each department row has a chat icon (💬) that:
1. Opens a context-scoped chat session
2. Pre-populates context: `{ "context_type": "department", "context_id": "dept-uuid", "department_name": "Engineering" }`
3. Shows suggestions like: "Show projects in Engineering", "Engineering budget breakdown"

---

## Accessibility

- Use semantic HTML (`<table>`, `<th>`, `<td>`)
- Include `aria-label` for chart
- Color-blind friendly palette with icons
- Keyboard navigation support

---

## Text Response (Fallback)

When dynamic components aren't supported:

```markdown
## CapEx Budget Summary 🟢

**FY2026** (Apr 2025 - Mar 2026)

**Total Budget:** ₹15.00 Cr
**Allocated:** ₹11.25 Cr (75% utilized) — Healthy utilization
**Reserved:** ₹1.50 Cr
**Available:** ₹2.25 Cr

Across **5** departments

**Top Departments by Budget:**
  • Engineering: ₹5.00 Cr (80% utilized)
  • Operations: ₹3.50 Cr (80% utilized)
  • IT: ₹2.50 Cr (60% utilized)

**You might also want to:**
  → Show detailed budget for Engineering
  → Compare with FY25
  → Show pending proposals
```
