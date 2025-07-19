# Pagination Implementation Guide

## Overview

This document outlines the comprehensive pagination implementation across all APIs in the Synteraiq Engine. The implementation provides consistent, scalable, and user-friendly pagination for all list endpoints.

## Architecture

### Core Components

#### 1. Pagination Utilities (`apps/api/utils/pagination.py`)

**PaginationParams**: Request parameters for pagination
- `page`: Page number (1-based, default: 1)
- `page_size`: Items per page (1-100, default: 20)

**PaginationResponse**: Standardized response wrapper
- `items`: List of items for current page
- `total`: Total number of items
- `page`: Current page number
- `page_size`: Items per page
- `total_pages`: Total number of pages
- `has_next`: Whether there's a next page
- `has_prev`: Whether there's a previous page

**PaginationFilters**: Common filtering options
- `search`: Search term
- `sort_by`: Sort field
- `sort_order`: Sort order (asc/desc)

**PaginationHelper**: Database pagination utilities
- `paginate_query()`: Apply pagination to SQLAlchemy queries
- `get_pagination_info()`: Generate pagination metadata

## Implemented Endpoints

### 1. CapEx Proposals (`/capex/proposals/`)

**Endpoint**: `GET /capex/proposals/`
**Response Model**: `PaginationResponse[CapExProposalResponse]`

**Parameters**:
- `page`: Page number (1-based)
- `page_size`: Items per page (1-100)
- `status`: Filter by approval status
- `department`: Filter by department
- `aop_project_id`: Filter by AOP project
- `project_type`: Filter by project type
- `risk_level`: Filter by risk level
- `search`: Search in project name, description, department
- `sort_by`: Sort field (project_name, amount, created_at, updated_at, department, approval_status)
- `sort_order`: Sort order (asc/desc)

**Features**:
- Full-text search across multiple fields
- Multiple filter combinations
- Flexible sorting options
- Default sorting by created_at desc

### 2. Accounts (`/accounts/`)

**Endpoint**: `GET /accounts/`
**Response Model**: `PaginationResponse[AccountResponse]`

**Parameters**:
- `page`: Page number (1-based)
- `page_size`: Items per page (1-100)
- `status`: Filter by account status
- `search`: Search in account name, slug, description
- `sort_by`: Sort field (name, slug, created_at, updated_at)
- `sort_order`: Sort order (asc/desc)

**Features**:
- Account status filtering
- Search across account details
- Sort by creation/update dates

### 3. Account Signup Requests (`/accounts/signup-requests`)

**Endpoint**: `GET /accounts/signup-requests`
**Response Model**: `PaginationResponse[AccountSignupRequestResponse]`

**Parameters**:
- `page`: Page number (1-based)
- `page_size`: Items per page (1-100)
- `status`: Filter by signup request status
- `search`: Search in company name, contact name, email
- `sort_by`: Sort field (company_name, contact_name, email, created_at)
- `sort_order`: Sort order (asc/desc)

**Features**:
- Status-based filtering
- Contact information search
- Sort by request details

### 4. Account Admins (`/accounts/{account_id}/admins`)

**Endpoint**: `GET /accounts/{account_id}/admins`
**Response Model**: `PaginationResponse[AccountAdminResponse]`

**Parameters**:
- `page`: Page number (1-based)
- `page_size`: Items per page (1-100)
- `search`: Search in admin name and email
- `sort_by`: Sort field (name, email, created_at)
- `sort_order`: Sort order (asc/desc)

**Features**:
- Account-specific admin listing
- Name and email search
- Sort by admin details

### 5. Account Invitations (`/accounts/{account_id}/invitations`)

**Endpoint**: `GET /accounts/{account_id}/invitations`
**Response Model**: `PaginationResponse[AccountInvitationResponse]`

**Parameters**:
- `page`: Page number (1-based)
- `page_size`: Items per page (1-100)
- `search`: Search in invitee name and email
- `sort_by`: Sort field (invitee_name, invitee_email, created_at)
- `sort_order`: Sort order (asc/desc)

**Features**:
- Account-specific invitation listing
- Invitee information search
- Sort by invitation details

### 6. CapEx AOP Projects (`/capex/aop/projects`)

**Endpoint**: `GET /capex/aop/projects`
**Response Model**: `PaginationResponse[AOPProjectResponse]`

**Parameters**:
- `page`: Page number (1-based)
- `page_size`: Items per page (1-100)
- `department`: Filter by department
- `fiscal_year`: Filter by fiscal year
- `is_active`: Filter by active status
- `project_type`: Filter by project type
- `search`: Search in project name, description, department
- `sort_by`: Sort field (project_name, budget_amount, fiscal_year, created_at, updated_at, department, priority)
- `sort_order`: Sort order (asc/desc)

**Features**:
- Multiple filter combinations
- Budget and fiscal year filtering
- Full-text search
- Flexible sorting options

### 7. Chat Channels (`/chat/channels`)

**Endpoint**: `GET /chat/channels`
**Response Model**: `PaginationResponse[ChannelResponse]`

**Parameters**:
- `page`: Page number (1-based)
- `page_size`: Items per page (1-100)
- `search`: Search in channel name and description
- `sort_by`: Sort field (name, created_at, member_count)
- `sort_order`: Sort order (asc/desc)

**Features**:
- Channel search functionality
- Member count sorting
- Public/private channel handling

### 8. Chat Messages (`/chat/channels/{channel_id}/messages`)

**Endpoint**: `GET /chat/channels/{channel_id}/messages`
**Response Model**: `PaginationResponse[MessageResponse]`

**Parameters**:
- `page`: Page number (1-based)
- `page_size`: Items per page (1-100)
- `search`: Search in message content
- `sort_by`: Sort field (created_at)
- `sort_order`: Sort order (asc/desc)

**Features**:
- Message content search
- Chronological sorting
- Channel access control

### 9. Direct Messages (`/chat/direct-messages/{user_id}`)

**Endpoint**: `GET /chat/direct-messages/{user_id}`
**Response Model**: `PaginationResponse[DirectMessageResponse]`

**Parameters**:
- `page`: Page number (1-based)
- `page_size`: Items per page (1-100)
- `search`: Search in message content
- `sort_by`: Sort field (created_at)
- `sort_order`: Sort order (asc/desc)

**Features**:
- Direct message search
- Read status tracking
- User-specific messaging

## Usage Examples

### Basic Pagination
```bash
GET /capex/proposals/?page=1&page_size=20
```

### With Filtering
```bash
GET /capex/proposals/?page=1&page_size=20&status=APPROVED&department=IT
```

### With Search
```bash
GET /capex/proposals/?page=1&page_size=20&search=infrastructure
```

### With Sorting
```bash
GET /capex/proposals/?page=1&page_size=20&sort_by=amount&sort_order=desc
```

### Combined Parameters
```bash
GET /capex/proposals/?page=2&page_size=50&status=PENDING&search=cloud&sort_by=created_at&sort_order=desc
```

## Response Format

All paginated endpoints return a consistent response format:

```json
{
  "items": [...],
  "total": 150,
  "page": 2,
  "page_size": 20,
  "total_pages": 8,
  "has_next": true,
  "has_prev": true
}
```

## Frontend Integration

### React/TypeScript Example

```typescript
interface PaginationResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  has_next: boolean;
  has_prev: boolean;
}

const fetchProjects = async (params: {
  page: number;
  page_size: number;
  search?: string;
  status?: string;
  sort_by?: string;
  sort_order?: string;
}) => {
  const queryParams = new URLSearchParams({
    page: params.page.toString(),
    page_size: params.page_size.toString(),
    ...(params.search && { search: params.search }),
    ...(params.status && { status: params.status }),
    ...(params.sort_by && { sort_by: params.sort_by }),
    ...(params.sort_order && { sort_order: params.sort_order }),
  });

  const response = await fetch(`/api/capex/proposals/?${queryParams}`);
  return response.json() as PaginationResponse<Project>;
};
```

## Performance Considerations

### Database Optimization
- All pagination uses SQLAlchemy's `offset()` and `limit()` for efficient database queries
- Total count is calculated using `query.count()` for accurate pagination metadata
- Indexes should be created on frequently sorted and filtered fields

### Caching Strategy
- Consider caching paginated results for frequently accessed data
- Implement cache invalidation on data updates
- Use Redis for session-based caching

### Memory Management
- Limit maximum page size to prevent memory issues
- Implement query timeout for large datasets
- Use cursor-based pagination for very large datasets (future enhancement)

## Future Enhancements

### 1. Cursor-Based Pagination
For very large datasets, implement cursor-based pagination using unique identifiers instead of offset/limit.

### 2. Real-time Updates
Implement WebSocket-based real-time updates for paginated lists that need live updates.

### 3. Advanced Filtering
Add support for:
- Date range filtering
- Numeric range filtering
- Multi-select filters
- Saved filter presets

### 4. Export Functionality
Add endpoints for exporting paginated data to CSV, Excel, or PDF formats.

### 5. Analytics Integration
Track pagination usage patterns for optimization and user experience improvements.

## Testing

### Unit Tests
- Test pagination parameters validation
- Test edge cases (empty results, single page, etc.)
- Test sorting and filtering combinations

### Integration Tests
- Test API endpoints with various pagination scenarios
- Test performance with large datasets
- Test concurrent access patterns

### Load Testing
- Test pagination performance under high load
- Monitor database query performance
- Test memory usage with large result sets

## Monitoring and Logging

### Metrics to Track
- Average response time for paginated endpoints
- Most common pagination parameters
- Cache hit rates
- Database query performance

### Logging
- Log pagination parameters for debugging
- Track slow queries
- Monitor error rates

## Security Considerations

### Input Validation
- Validate all pagination parameters
- Sanitize search terms to prevent injection attacks
- Implement rate limiting for paginated endpoints

### Access Control
- Ensure proper authorization for all paginated endpoints
- Validate user permissions for filtered data
- Implement row-level security where applicable

## Conclusion

The pagination implementation provides a robust, scalable, and user-friendly solution for handling large datasets across all APIs. The consistent interface makes it easy for frontend developers to implement pagination controls, while the flexible filtering and sorting options provide powerful data exploration capabilities.

The implementation follows best practices for performance, security, and maintainability, with clear documentation and examples for easy integration. 