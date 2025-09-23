# Budget Chat UI - Frontend Integration Guide

## Overview
This guide provides all the budget-related endpoints for implementing a chat-style budget interface where users can ask questions about budgets and receive insights.

## Authentication
All endpoints require authentication. Include the bearer token in headers:
```javascript
headers: {
  'Authorization': `Bearer ${token}`,
  'Content-Type': 'application/json'
}
```

## Base URL
```
http://localhost:8000/api/v1
```

## Budget Endpoints

### 1. Budget Overview
Get comprehensive budget overview with status and breakdown.

**Endpoint:** `GET /finance/budget/overview`

**Query Parameters:**
- `fiscal_year` (optional): Format "2024-2025"
- `department` (optional): Filter by department name
- `budget_type` (optional): "capex" | "opex" | "all"
- `workspace_id` (optional): UUID of workspace
- `project_id` (optional): UUID of specific project
- `cost_center` (optional): Cost center code

**Example Request:**
```javascript
const response = await fetch('/api/v1/finance/budget/overview?fiscal_year=2024-2025&budget_type=capex', {
  headers: { 'Authorization': `Bearer ${token}` }
});
```

**Response Example:**
```json
{
  "success": true,
  "data": {
    "total_budget": 10000000,
    "total_budget_display": "₹1,00,00,000",
    "allocated": 8000000,
    "allocated_display": "₹80,00,000",
    "committed": 6000000,
    "committed_display": "₹60,00,000",
    "spent": 4000000,
    "spent_display": "₹40,00,000",
    "available": 4000000,
    "available_display": "₹40,00,000",
    "utilization_rate": 60.0,
    "spending_rate": 40.0,
    "status": {
      "level": "normal",
      "message": "Budget on track"
    },
    "breakdown_by_status": {
      "draft": {"count": 5, "amount": 500000},
      "approved": {"count": 10, "amount": 2000000},
      "in_progress": {"count": 3, "amount": 1500000}
    },
    "department_allocations": [
      {
        "department": "Engineering",
        "allocated": 3000000,
        "utilized": 1800000,
        "available": 1200000
      }
    ]
  }
}
```

### 2. Budget Insights Summary
Get AI-ready insights and recommendations.

**Endpoint:** `GET /finance/budget/insights/summary`

**Query Parameters:**
- `fiscal_year` (optional): Format "2024-2025"
- `workspace_id` (optional): UUID

**Example Request:**
```javascript
const insights = await fetch('/api/v1/finance/budget/insights/summary', {
  headers: { 'Authorization': `Bearer ${token}` }
});
```

**Response Example:**
```json
{
  "success": true,
  "data": {
    "fiscal_year": "2024-2025",
    "summary": {
      "total_budget": 10000000,
      "total_budget_display": "₹1,00,00,000",
      "utilization_percentage": 60.0
    },
    "status": {
      "level": "normal",
      "message": "Budget on track"
    },
    "recommendations": [
      "Review and prioritize pending proposals",
      "Monitor committed vs actual spending gap"
    ],
    "metrics": {
      "utilization_rate": 60.0,
      "spend_rate": 40.0,
      "commitment_coverage": 75.0
    }
  }
}
```

### 3. Department Budget Insights
Get department-wise budget breakdown.

**Endpoint:** `GET /finance/budget/insights/departments`

**Query Parameters:**
- `fiscal_year` (optional): Fiscal year
- `limit` (optional): Number of departments (default: 10)
- `workspace_id` (optional): UUID

**Response Example:**
```json
{
  "success": true,
  "data": {
    "fiscal_year": "2024-2025",
    "departments": [
      {
        "name": "Engineering",
        "total_budget": 3000000,
        "utilized": 1800000,
        "utilization": 60.0,
        "status": "normal",
        "efficiency_score": 72.0
      }
    ],
    "summary": {
      "total_departments": 5,
      "high_utilization": 2,
      "low_utilization": 1
    }
  }
}
```

### 4. Budget Trends
Get historical budget trends for analysis.

**Endpoint:** `GET /finance/budget/insights/trends`

**Query Parameters:**
- `months` (optional): Number of months to analyze (default: 6)
- `workspace_id` (optional): UUID

**Response Example:**
```json
{
  "success": true,
  "data": {
    "period": "Last 6 months",
    "trends": [
      {
        "month": "2024-04",
        "amount": 500000,
        "proposal_count": 10,
        "change_percentage": 0
      },
      {
        "month": "2024-05",
        "amount": 600000,
        "proposal_count": 12,
        "change_percentage": 20.0
      }
    ],
    "summary": {
      "total_spending": 3500000,
      "average_monthly": 583333,
      "trend_direction": "increasing"
    }
  }
}
```

### 5. Budget Alerts
Get real-time budget alerts and warnings.

**Endpoint:** `GET /finance/budget/insights/alerts`

**Query Parameters:**
- `workspace_id` (optional): UUID

**Response Example:**
```json
{
  "success": true,
  "data": {
    "alerts": [
      {
        "type": "budget_warning",
        "severity": "medium",
        "message": "Budget utilization at 78.5% - monitor closely"
      },
      {
        "type": "department_budget_critical",
        "severity": "high",
        "message": "Department budget nearly exhausted",
        "department_id": "uuid-here"
      },
      {
        "type": "spending_spike",
        "severity": "medium",
        "message": "Spending increased 45.2% this month"
      }
    ],
    "total_alerts": 3,
    "timestamp": "2024-05-20T10:30:00Z"
  }
}
```

### 6. Department Budgets
Get budget allocations by department.

**Endpoint:** `GET /finance/budget/departments`

**Query Parameters:**
- `fiscal_year` (optional): Format "2024-2025"
- `budget_type` (optional): "capex" | "opex" | "all"

**Response Example:**
```json
{
  "success": true,
  "data": {
    "departments": [
      {
        "department_id": "uuid",
        "department_name": "Engineering",
        "total_budget": 3000000,
        "total_budget_display": "₹30,00,000",
        "allocated": 2500000,
        "committed": 1800000,
        "spent": 1200000,
        "available": 1200000,
        "utilization_percentage": 60.0
      }
    ],
    "summary": {
      "total_budget": 10000000,
      "total_allocated": 8000000,
      "total_available": 4000000
    }
  }
}
```

### 7. Budget Allocations
List all budget allocations with filters.

**Endpoint:** `GET /finance/budget/allocations`

**Query Parameters:**
- `fiscal_year` (required): Format "2024-2025"
- `department_id` (optional): UUID
- `budget_type` (optional): Filter by type
- `workspace_id` (optional): UUID

**Response Example:**
```json
{
  "success": true,
  "data": {
    "allocations": [
      {
        "id": "uuid",
        "department_id": "uuid",
        "department_name": "Engineering",
        "fiscal_year": 2024,
        "category": "Infrastructure",
        "total_budget": 1000000,
        "total_budget_display": "₹10,00,000",
        "allocated_amount": 800000,
        "committed_amount": 600000,
        "spent_amount": 400000,
        "available_amount": 400000,
        "utilization_rate": 60.0,
        "is_locked": false,
        "created_at": "2024-01-15T10:00:00Z"
      }
    ],
    "total_count": 15,
    "currency": "INR"
  }
}
```

## Chat UI Implementation Suggestions

### 1. Natural Language Queries
Map user questions to appropriate endpoints:

```javascript
const budgetQueries = {
  // Overview questions
  "what is my budget status": () => fetchBudgetOverview(),
  "show budget overview": () => fetchBudgetOverview(),
  "how much budget do we have": () => fetchBudgetOverview(),

  // Department questions
  "which department is spending most": () => fetchDepartmentInsights(),
  "show department budgets": () => fetchDepartmentBudgets(),

  // Trend questions
  "show spending trends": () => fetchBudgetTrends(),
  "how is our spending this month": () => fetchBudgetTrends({months: 1}),

  // Alert questions
  "any budget alerts": () => fetchBudgetAlerts(),
  "show budget warnings": () => fetchBudgetAlerts(),

  // Insights questions
  "give me budget insights": () => fetchBudgetInsights(),
  "budget recommendations": () => fetchBudgetInsights()
};
```

### 2. Response Formatting
Format API responses as chat messages:

```javascript
function formatBudgetResponse(data, queryType) {
  switch(queryType) {
    case 'overview':
      return `
        📊 **Budget Overview for ${data.fiscal_year || 'Current Year'}**

        💰 Total Budget: ${data.total_budget_display}
        ✅ Available: ${data.available_display}
        📈 Utilization: ${data.utilization_rate}%

        Status: ${data.status.message}
        ${data.recommendations?.length ? '\n💡 Recommendations:\n' + data.recommendations.join('\n') : ''}
      `;

    case 'alerts':
      if (!data.alerts?.length) {
        return "✅ No budget alerts at this time. Everything looks good!";
      }
      return `
        ⚠️ **Budget Alerts**

        ${data.alerts.map(alert =>
          `${getSeverityIcon(alert.severity)} ${alert.message}`
        ).join('\n')}
      `;

    case 'trends':
      return `
        📈 **Budget Trends - ${data.period}**

        Total Spending: ${formatCurrency(data.summary.total_spending)}
        Monthly Average: ${formatCurrency(data.summary.average_monthly)}
        Trend: ${getTrendIcon(data.summary.trend_direction)} ${data.summary.trend_direction}
      `;
  }
}
```

### 3. Interactive Charts
Use the data to render charts in the chat:

```javascript
// For trends data
const trendChartData = {
  labels: trends.map(t => t.month),
  datasets: [{
    label: 'Monthly Spending',
    data: trends.map(t => t.amount),
    borderColor: 'rgb(75, 192, 192)',
    tension: 0.1
  }]
};

// For department data
const deptChartData = {
  labels: departments.map(d => d.name),
  datasets: [{
    label: 'Budget Utilization %',
    data: departments.map(d => d.utilization),
    backgroundColor: departments.map(d =>
      d.status === 'critical' ? '#ff6384' :
      d.status === 'warning' ? '#ffcd56' : '#36a2eb'
    )
  }]
};
```

### 4. Quick Actions
Add actionable buttons in chat responses:

```javascript
const quickActions = [
  { label: "View Details", action: "viewBudgetDetails" },
  { label: "Create Allocation", action: "createAllocation" },
  { label: "Export Report", action: "exportBudgetReport" },
  { label: "Set Alert", action: "configureBudgetAlert" }
];
```

### 5. Error Handling
Handle API errors gracefully in chat:

```javascript
async function fetchWithChatError(endpoint, options) {
  try {
    const response = await fetch(endpoint, options);
    if (!response.ok) {
      return {
        type: 'error',
        message: "I'm having trouble getting that information right now. Please try again."
      };
    }
    return await response.json();
  } catch (error) {
    return {
      type: 'error',
      message: "I couldn't connect to the budget service. Please check your connection."
    };
  }
}
```

## Permission Requirements
All budget endpoints require the `capex.budget.read` permission. Users with the following roles have access:
- Admin
- Manager
- Member

## Testing
Use the test account to verify integration:
- Email: `test@example.com`
- Password: `Test@123`

## Sample Chat Flow

```javascript
// User: "What's my budget status?"
const overview = await fetch('/api/v1/finance/budget/overview');
// Bot: Shows budget overview with status and recommendations

// User: "Which departments are overspending?"
const depts = await fetch('/api/v1/finance/budget/insights/departments?limit=5');
// Bot: Shows departments with high utilization

// User: "Show me spending trends"
const trends = await fetch('/api/v1/finance/budget/insights/trends?months=6');
// Bot: Displays trend chart with analysis

// User: "Any alerts I should know about?"
const alerts = await fetch('/api/v1/finance/budget/insights/alerts');
// Bot: Lists critical and warning alerts
```

## Notes
- All amounts are returned in both raw (number) and display (formatted string) formats
- Currency defaults to INR but can be configured
- Fiscal year format is "YYYY-YYYY" (e.g., "2024-2025")
- All dates are in ISO 8601 format
- Workspace context is automatically derived from the authenticated user