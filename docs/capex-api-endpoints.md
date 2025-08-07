# CapEx Proposal API Endpoints

## Base URL
`/api/v1/finance/capex/proposals`

## Endpoints

### 1. Create Proposal
**POST** `/capex/proposals`
- **Description**: Create a new CapEx proposal
- **Request Body**: `CapExProposalCreate`
- **Response**: `CapExProposalResponse`
- **Notes**: 
  - Currency defaults to account base currency if not specified
  - Exchange rate required for foreign currencies
  - Amount in base currency auto-computed if not provided

### 2. Update Proposal (PATCH)
**PATCH** `/capex/proposals/{proposal_id}`
- **Description**: Update a CapEx proposal
- **Restrictions**: Only DRAFT proposals can be updated
- **Request Body**: `CapExProposalUpdate`
- **Response**: `CapExProposalResponse`

### 3. Submit Proposal
**POST** `/capex/proposals/{proposal_id}/submit`
- **Description**: Submit a proposal for approval workflow
- **Effect**: Locks the proposal and triggers workflow
- **Status Change**: DRAFT/REJECTED → SUBMITTED
- **Request Body**: `CapExProposalSubmit` (optional notes)
- **Response**: `CapExProposalResponse`

### 4. Get Single Proposal
**GET** `/capex/proposals/{proposal_id}`
- **Description**: Get full proposal details
- **Response**: `CapExProposalResponse` with all relationships

### 5. Get Proposal by Number
**GET** `/capex/proposals/by-number/{proposal_no}`
- **Description**: Get proposal by proposal number
- **Response**: `CapExProposalResponse`

### 6. List Proposals
**GET** `/capex/proposals`
- **Description**: List proposals with filters
- **Query Parameters**:
  - `status`: Filter by ProposalStatus
  - `category`: Filter by ProposalCategory (BUDGETED/UNBUDGETED)
  - `department_id`: Filter by department UUID
  - `aop_project_id`: Filter by AOP project UUID
  - `submitted_by`: Filter by submitter UUID
  - `min_budget`: Minimum budget in BASE CURRENCY
  - `max_budget`: Maximum budget in BASE CURRENCY
  - `from_date`: From submission date
  - `to_date`: To submission date
  - `page`: Page number (default: 1)
  - `page_size`: Items per page (default: 20, max: 100)
- **Response**: `CapExProposalListResponse` with pagination

### 7. Dashboard Summary
**GET** `/capex/proposals/dashboard`
- **Description**: Get summary counts by status
- **Query Parameters**:
  - `department_id`: Optional department filter
- **Response**: `CapExProposalDashboardMetrics`
- **Includes**:
  - Total proposals count
  - Counts by status (draft, submitted, approved, rejected, etc.)
  - Counts by category (budgeted/unbudgeted)
  - Total budget metrics in base currency
  - Budget breakdown by status and category

### 8. Delete Proposal
**DELETE** `/capex/proposals/{proposal_id}`
- **Description**: Soft delete a proposal
- **Restrictions**: Only DRAFT proposals can be deleted
- **Response**: 204 No Content

## Workflow Endpoints

### 9. Approve Proposal
**POST** `/capex/proposals/{proposal_id}/approve`
- **Description**: Approve a proposal
- **Status Change**: PENDING_APPROVAL → APPROVED
- **Request Body**: `CapExProposalApprove` (optional notes)
- **Response**: `CapExProposalResponse`

### 10. Reject Proposal
**POST** `/capex/proposals/{proposal_id}/reject`
- **Description**: Reject a proposal
- **Status Change**: PENDING_APPROVAL/ON_HOLD → REJECTED
- **Request Body**: `CapExProposalReject` (required reason)
- **Response**: `CapExProposalResponse`

## Additional Endpoints

### 11. Get Pending Approvals
**GET** `/capex/proposals/pending-approvals`
- **Description**: Get proposals pending approval for current user
- **Response**: List of `CapExProposalListItem`

### 12. Get Proposals by AOP
**GET** `/capex/proposals/by-aop/{aop_project_id}`
- **Description**: Get all proposals linked to an AOP project
- **Response**: List of `CapExProposalListItem`

### 13. Validate Budget Against AOP
**POST** `/capex/proposals/{proposal_id}/validate-budget`
- **Description**: Validate proposal budget against AOP allocation
- **Response**: Validation result with budget details

## Key Features

### Multi-Currency Support
- All monetary values in responses are in account's base currency
- Currency defaults to account base currency if not specified
- Exchange rate validation for foreign currencies
- Automatic computation of amounts in base currency

### Status Workflow
```
DRAFT → SUBMITTED → PENDING_APPROVAL → APPROVED
                                     ↘ REJECTED
                                     ↘ ON_HOLD
```

### Edit Restrictions
- **DRAFT**: Can be edited (PATCH), deleted, submitted
- **SUBMITTED**: Can only transition to next status
- **PENDING_APPROVAL**: Can be approved, rejected, or put on hold
- **APPROVED**: Final state, no changes allowed
- **REJECTED**: Can be revised back to DRAFT
- **ON_HOLD**: Can be moved back to pending or rejected
- **CANCELLED**: Final state, no changes allowed

### Response Format
All responses include:
- `base_currency`: Account's base currency code
- `currency_note`: Clear indication that values are in base currency
- Nested relationships (AOP project, department, submitter, attachments)