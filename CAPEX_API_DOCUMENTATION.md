# CapEx API Documentation for Frontend Engineers

## Overview
The CapEx (Capital Expenditure) API provides comprehensive endpoints for managing capital expenditure proposals with multi-currency support, workflow management, and attachment handling.

## Base Configuration

- **Base URL**: `http://localhost:8000/api/v1`
- **Authentication**: Bearer Token (JWT)
- **Content-Type**: `application/json`

### Authentication Header
```
Authorization: Bearer <token>
```

## Interactive API Documentation
- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

## Core Endpoints

### 1. Dashboard Metrics
Get summary metrics and counts for CapEx proposals.

**Endpoint**: `GET /finance/capex/proposals/dashboard`

**Response Example**:
```json
{
  "base_currency": "INR",
  "currency_note": "All monetary values are in INR",
  "total_proposals": 6,
  "by_status": {
    "draft": 3,
    "submitted": 2,
    "approved": 1
  },
  "by_category": {
    "budgeted": 4,
    "unbudgeted": 2
  },
  "total_budget_requested": "750000.00",
  "total_budget_approved": "100000.00",
  "total_budget_pending": "0.00"
}
```

### 2. Create Proposal
Create a new CapEx proposal with multi-currency support.

**Endpoint**: `POST /finance/capex/proposals/`

**Request Body**:
```json
{
  "name": "New Server Infrastructure",
  "description": "Purchase of new servers for data center expansion",
  "justification": "Current capacity at 95%, need to expand",
  "payback_roi": "Expected ROI in 18 months",
  "category": "UNBUDGETED",
  "budget_requested_currency": "USD",
  "exchange_rate": 1.0,
  "budget_requested_in_currency": 150000.00,
  "cost_breakdown": {
    "capex": {
      "FY24": 100000.0,
      "FY25": 50000.0
    }
  },
  "priority": "high"
}
```

**Response**: Returns created proposal with ID and all computed fields.

### 3. List Proposals
Get paginated list of proposals with filters.

**Endpoint**: `GET /finance/capex/proposals/`

**Query Parameters**:
- `status`: Filter by status (DRAFT, SUBMITTED, APPROVED, etc.)
- `category`: Filter by category (BUDGETED, UNBUDGETED)
- `department_id`: Filter by department UUID
- `min_budget`: Minimum budget in base currency
- `max_budget`: Maximum budget in base currency
- `page`: Page number (default: 1)
- `page_size`: Items per page (default: 20, max: 100)

**Response**: Paginated list with summary metrics.

### 4. Get Single Proposal
Get detailed information about a specific proposal.

**Endpoint**: `GET /finance/capex/proposals/{proposal_id}`

**Response**: Complete proposal details including relationships and attachments.

### 5. Update Proposal
Update a proposal (only allowed for DRAFT status).

**Endpoint**: `PATCH /finance/capex/proposals/{proposal_id}`

**Request Body**: Partial update with only fields to change
```json
{
  "priority": "critical",
  "description": "URGENT: Purchase of new servers for data center expansion"
}
```

### 6. Submit Proposal
Submit a proposal for approval workflow.

**Endpoint**: `POST /finance/capex/proposals/{proposal_id}/submit`

**Request Body**:
```json
{
  "notes": "Submitting for urgent approval"
}
```

**Response**: Updated proposal with SUBMITTED status.

### 7. Get by Proposal Number
Get proposal by its unique proposal number.

**Endpoint**: `GET /finance/capex/proposals/by-number/{proposal_no}`

Example: `/finance/capex/proposals/by-number/CPX-2025-08-SMTDJ`

### 8. Validate Budget
Validate proposal budget against AOP allocation.

**Endpoint**: `POST /finance/capex/proposals/{proposal_id}/validate-budget`

## Status Workflow

```
DRAFT → SUBMITTED → PENDING_APPROVAL → APPROVED/REJECTED
         ↑                                    ↓
         └────────── REJECTED ←───────────────┘
```

### Status Rules:
- **DRAFT**: Can be edited, deleted, or submitted
- **SUBMITTED**: Locked for editing, awaiting approval
- **PENDING_APPROVAL**: In approval workflow
- **APPROVED**: Final state, cannot be modified
- **REJECTED**: Can be revised and resubmitted
- **ON_HOLD**: Temporarily paused
- **CANCELLED**: Final state, terminated

## Multi-Currency Support

### Key Concepts:
1. **Base Currency**: Account's default currency (e.g., INR)
2. **Request Currency**: Currency in which budget is requested
3. **Exchange Rate**: Conversion rate to base currency
4. **Automatic Conversion**: All totals computed in base currency

### Currency Fields in Responses:
- `budget_requested_currency`: Original currency code
- `exchange_rate`: Rate used for conversion
- `budget_requested_in_currency`: Amount in original currency
- `budget_requested_in_base`: Amount in base currency
- `base_currency`: Account's base currency
- `currency_note`: Explanation of currency handling

## Error Handling

### Common Error Responses:

**400 Bad Request**:
```json
{
  "detail": "Proposal cannot be edited in status submitted. Only DRAFT proposals can be edited."
}
```

**401 Unauthorized**:
```json
{
  "detail": "Invalid authentication credentials"
}
```

**404 Not Found**:
```json
{
  "detail": "Proposal {id} not found"
}
```

**422 Unprocessable Entity**:
```json
{
  "detail": [
    {
      "loc": ["body", "exchange_rate"],
      "msg": "Exchange rate is required for foreign currency",
      "type": "value_error"
    }
  ]
}
```

## Testing the API

### Using the Test Script:
```bash
python scripts/test_capex_api.py
```

### Using cURL:

1. **Get Dashboard**:
```bash
curl -H "Authorization: Bearer <token>" \
  http://localhost:8000/api/v1/finance/capex/proposals/dashboard
```

2. **Create Proposal**:
```bash
curl -X POST -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"name":"Test Proposal","budget_requested_in_currency":10000}' \
  http://localhost:8000/api/v1/finance/capex/proposals/
```

## Frontend Integration Tips

### 1. Authentication
- Store JWT token securely (localStorage/sessionStorage)
- Include in all API requests
- Handle token expiration gracefully

### 2. Currency Handling
- Always display base currency for totals
- Show original currency alongside for reference
- Validate exchange rates for foreign currencies

### 3. Status Management
- Disable edit buttons for non-DRAFT proposals
- Show appropriate actions based on status
- Update UI immediately after status changes

### 4. Error Handling
```javascript
try {
  const response = await fetch(url, {
    headers: {
      'Authorization': `Bearer ${token}`,
      'Content-Type': 'application/json'
    }
  });
  
  if (!response.ok) {
    const error = await response.json();
    // Handle specific error cases
    if (response.status === 400) {
      showValidationError(error.detail);
    } else if (response.status === 401) {
      redirectToLogin();
    }
  }
  
  const data = await response.json();
  // Process successful response
} catch (error) {
  // Handle network errors
  showNetworkError();
}
```

### 5. Pagination
```javascript
const fetchProposals = async (page = 1, pageSize = 20) => {
  const params = new URLSearchParams({
    page: page.toString(),
    page_size: pageSize.toString(),
    // Add filters as needed
    status: 'DRAFT'
  });
  
  const response = await fetch(
    `/api/v1/finance/capex/proposals/?${params}`,
    { headers }
  );
  
  const data = await response.json();
  // data.proposals = array of proposals
  // data.total = total count
  // data.total_pages = number of pages
};
```

## Additional Endpoints (Coming Soon)

- **Approve Proposal**: `POST /finance/capex/proposals/{id}/approve`
- **Reject Proposal**: `POST /finance/capex/proposals/{id}/reject`
- **Pending Approvals**: `GET /finance/capex/proposals/pending-approvals`
- **Attachment Upload**: `POST /finance/capex/proposals/{id}/attachments`
- **Download Attachment**: `GET /finance/capex/attachments/{id}/download`

## Support and Contact

For API issues or questions:
- Check Swagger documentation: http://localhost:8000/docs
- Review test script: `scripts/test_capex_api.py`
- Check server logs: `server.log`

## Environment Variables

Required for production:
```env
DATABASE_URL=postgresql://user:pass@localhost/db
SECRET_KEY=your-secret-key-min-32-chars
ENVIRONMENT=production
```

---

Last Updated: 2025-08-07
API Version: 1.0.0