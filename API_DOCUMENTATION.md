# SynteraIQ API Documentation for Frontend Integration

## Base URL
```
Development: http://localhost:8000/api/v1
Production: https://api.synteraiq.com/api/v1
```

## Authentication
All API requests (except login/signup) require a Bearer token in the Authorization header:
```
Authorization: Bearer <access_token>
```

---

## 1. Authentication APIs

### 1.1 User Login
**POST** `/auth/login`
```json
Request:
{
  "email": "user@example.com",
  "password": "SecurePass@123",
  "account_slug": "example-corp"  // Optional for multi-tenant
}

Response:
{
  "success": true,
  "data": {
    "access_token": "eyJ...",
    "refresh_token": "eyJ...",
    "token_type": "bearer",
    "expires_in": 3600,
    "user": {
      "id": "uuid",
      "email": "user@example.com",
      "first_name": "John",
      "last_name": "Doe",
      "account": {
        "id": "uuid",
        "name": "Example Corporation",
        "slug": "example-corp"
      },
      "current_workspace_id": "uuid",
      "default_workspace_id": "uuid",
      "roles": ["admin"],
      "permissions": ["user.create", "user.read", "user.update"]
    },
    "account": {
      "id": "uuid",
      "name": "Example Corporation",
      "slug": "example-corp"
    },
    "workspace": {
      "id": "uuid",
      "name": "Default Workspace",
      "slug": "default"
    }
  }
}
```

### 1.2 User Logout
**POST** `/auth/logout`
```json
Request:
{
  "refresh_token": "eyJ..."  // Optional
}

Response:
{
  "success": true,
  "message": "Successfully logged out"
}
```

### 1.3 Refresh Token
**POST** `/auth/refresh`
```json
Request:
{
  "refresh_token": "eyJ..."
}

Response:
{
  "success": true,
  "data": {
    "access_token": "eyJ...",
    "token_type": "bearer",
    "expires_in": 3600
  }
}
```

### 1.4 Request Password Reset
**POST** `/auth/password-reset/request`
```json
Request:
{
  "email": "user@example.com"
}

Response:
{
  "success": true,
  "message": "Password reset link sent to email"
}
```

### 1.5 Confirm Password Reset
**POST** `/auth/password-reset/confirm`
```json
Request:
{
  "token": "reset-token-from-email",
  "new_password": "NewSecurePass@123"
}

Response:
{
  "success": true,
  "message": "Password successfully reset"
}
```

---

## 2. Account Management APIs

### 2.1 Get Current Account
**GET** `/accounts/current`
```json
Response:
{
  "success": true,
  "data": {
    "id": "uuid",
    "name": "Example Corporation",
    "slug": "example-corp",
    "display_name": "Example Corp",
    "status": "active",
    "subscription_tier": "enterprise",
    "max_users": 100,
    "max_workspaces": 10,
    "created_at": "2024-01-01T00:00:00Z",
    "settings": {},
    "config": {}
  }
}
```

### 2.2 Update Account
**PUT** `/accounts/{account_id}`
```json
Request:
{
  "name": "Updated Corporation Name",
  "display_name": "Updated Corp",
  "description": "Updated description",
  "settings": {
    "theme": "dark",
    "notifications": true
  }
}

Response:
{
  "success": true,
  "data": { /* Updated account object */ }
}
```

### 2.3 Create Account (For Super Admin)
**POST** `/accounts`
```json
Request:
{
  "name": "New Corporation",
  "slug": "new-corp",
  "admin_email": "admin@newcorp.com",
  "admin_first_name": "Admin",
  "admin_last_name": "User",
  "subscription_tier": "trial"
}

Response:
{
  "success": true,
  "data": {
    "account": { /* Account object */ },
    "admin_user": { /* User object */ },
    "default_workspace": { /* Workspace object */ }
  }
}
```

---

## 3. Workspace Management APIs

### 3.1 List User's Workspaces
**GET** `/workspaces`
```json
Query Parameters:
- page: 1
- page_size: 20
- search: "engineering"
- include_inactive: false

Response:
{
  "success": true,
  "data": {
    "items": [
      {
        "id": "uuid",
        "name": "Engineering",
        "slug": "engineering",
        "description": "Engineering workspace",
        "is_default": false,
        "is_active": true,
        "member_count": 25,
        "created_at": "2024-01-01T00:00:00Z"
      }
    ],
    "total": 5,
    "page": 1,
    "page_size": 20
  }
}
```

### 3.2 Get Workspace Details
**GET** `/workspaces/{workspace_id}`
```json
Response:
{
  "success": true,
  "data": {
    "id": "uuid",
    "name": "Engineering",
    "slug": "engineering",
    "description": "Engineering workspace",
    "is_default": false,
    "is_active": true,
    "account_id": "uuid",
    "settings": {},
    "member_count": 25,
    "created_at": "2024-01-01T00:00:00Z",
    "updated_at": "2024-01-15T00:00:00Z"
  }
}
```

### 3.3 Create Workspace
**POST** `/workspaces`
```json
Request:
{
  "name": "Marketing",
  "slug": "marketing",
  "description": "Marketing team workspace",
  "is_default": false
}

Response:
{
  "success": true,
  "data": { /* Workspace object */ }
}
```

### 3.4 Switch Workspace
**POST** `/workspaces/{workspace_id}/switch`
```json
Response:
{
  "success": true,
  "data": {
    "workspace": { /* Workspace object */ },
    "permissions": ["project.create", "project.read"],
    "role": "admin"
  }
}
```

---

## 4. User Management APIs

### 4.1 Get Current User
**GET** `/users/me`
```json
Response:
{
  "success": true,
  "data": {
    "id": "uuid",
    "email": "user@example.com",
    "first_name": "John",
    "last_name": "Doe",
    "avatar_url": "https://...",
    "status": "active",
    "account_id": "uuid",
    "department_id": "uuid",
    "created_at": "2024-01-01T00:00:00Z",
    "last_login_at": "2024-03-15T10:00:00Z"
  }
}
```

### 4.2 Update Current User
**PUT** `/users/me`
```json
Request:
{
  "first_name": "John",
  "last_name": "Smith",
  "phone": "+1234567890",
  "timezone": "America/New_York"
}

Response:
{
  "success": true,
  "data": { /* Updated user object */ }
}
```

### 4.3 List Users (Admin)
**GET** `/users`
```json
Query Parameters:
- page: 1
- page_size: 20
- search: "john"
- status: "active"
- department_id: "uuid"
- workspace_id: "uuid"

Response:
{
  "success": true,
  "data": {
    "items": [
      {
        "id": "uuid",
        "email": "user@example.com",
        "first_name": "John",
        "last_name": "Doe",
        "status": "active",
        "role": "member",
        "department_name": "Engineering",
        "last_login_at": "2024-03-15T10:00:00Z"
      }
    ],
    "total": 50,
    "page": 1,
    "page_size": 20
  }
}
```

### 4.4 Invite User
**POST** `/users/invite`
```json
Request:
{
  "email": "newuser@example.com",
  "first_name": "New",
  "last_name": "User",
  "role": "member",
  "workspace_ids": ["uuid1", "uuid2"],
  "department_id": "uuid"
}

Response:
{
  "success": true,
  "data": {
    "invitation_id": "uuid",
    "email": "newuser@example.com",
    "status": "pending",
    "expires_at": "2024-03-22T00:00:00Z"
  }
}
```

---

## 5. Department Management APIs

### 5.1 List Departments
**GET** `/departments`
```json
Query Parameters:
- page: 1
- page_size: 20
- search: "engineering"
- parent_id: "uuid"  // null for root departments
- include_inactive: false

Response:
{
  "success": true,
  "data": {
    "items": [
      {
        "id": "uuid",
        "name": "Engineering",
        "code": "ENG",
        "description": "Engineering department",
        "parent_id": null,
        "manager_id": "uuid",
        "manager_name": "John Doe",
        "employee_count": 50,
        "level": 0,
        "full_path": "Engineering",
        "is_active": true,
        "cost_center": "CC-001",
        "annual_budget": "1000000",
        "currency": "USD"
      }
    ],
    "total": 10,
    "page": 1,
    "page_size": 20
  }
}
```

### 5.2 Get Department Tree
**GET** `/departments/tree`
```json
Query Parameters:
- parent_id: "uuid"  // null for full tree
- include_inactive: false

Response:
{
  "success": true,
  "data": [
    {
      "id": "uuid",
      "name": "Corporate",
      "code": "CORP",
      "level": 0,
      "children": [
        {
          "id": "uuid",
          "name": "Engineering",
          "code": "ENG",
          "level": 1,
          "children": [
            {
              "id": "uuid",
              "name": "Backend",
              "code": "BACK",
              "level": 2,
              "children": []
            },
            {
              "id": "uuid",
              "name": "Frontend",
              "code": "FRONT",
              "level": 2,
              "children": []
            }
          ]
        }
      ]
    }
  ]
}
```

### 5.3 Create Department
**POST** `/departments`
```json
Request:
{
  "name": "Quality Assurance",
  "code": "QA",
  "description": "QA department",
  "parent_id": "uuid",
  "manager_id": "uuid",
  "cost_center": "CC-005",
  "annual_budget": "500000",
  "currency": "USD"
}

Response:
{
  "success": true,
  "data": { /* Department object */ }
}
```

### 5.4 Update Department
**PUT** `/departments/{department_id}`
```json
Request:
{
  "name": "Updated Name",
  "description": "Updated description",
  "manager_id": "uuid",
  "annual_budget": "750000"
}

Response:
{
  "success": true,
  "data": { /* Updated department object */ }
}
```

### 5.5 Move Department
**POST** `/departments/{department_id}/move`
```json
Request:
{
  "new_parent_id": "uuid"  // null to move to root
}

Response:
{
  "success": true,
  "data": {
    "id": "uuid",
    "name": "Department Name",
    "old_parent_id": "uuid",
    "new_parent_id": "uuid",
    "new_level": 2,
    "new_path": "Corporate/Engineering/QA"
  }
}
```

---

## 6. Role & Permission APIs

### 6.1 List Roles
**GET** `/roles`
```json
Query Parameters:
- page: 1
- page_size: 20
- search: "admin"
- workspace_id: "uuid"

Response:
{
  "success": true,
  "data": {
    "items": [
      {
        "id": "uuid",
        "name": "Admin",
        "slug": "admin",
        "description": "Administrator role",
        "permissions": [
          "user.create",
          "user.read",
          "user.update",
          "user.delete"
        ],
        "user_count": 5,
        "is_system": true,
        "created_at": "2024-01-01T00:00:00Z"
      }
    ],
    "total": 5,
    "page": 1,
    "page_size": 20
  }
}
```

### 6.2 Get User Permissions
**GET** `/users/me/permissions`
```json
Query Parameters:
- workspace_id: "uuid"

Response:
{
  "success": true,
  "data": {
    "roles": ["admin", "department_manager"],
    "permissions": [
      "user.create",
      "user.read",
      "user.update",
      "user.delete",
      "department.manage",
      "project.create",
      "project.read"
    ],
    "workspace_id": "uuid",
    "effective_from": "2024-01-01T00:00:00Z"
  }
}
```

### 6.3 Assign Role to User
**POST** `/users/{user_id}/roles`
```json
Request:
{
  "role": "admin",
  "workspace_id": "uuid",
  "department_id": "uuid"  // Optional
}

Response:
{
  "success": true,
  "data": {
    "user_id": "uuid",
    "role": "admin",
    "workspace_id": "uuid",
    "assigned_at": "2024-03-15T00:00:00Z"
  }
}
```

---

## 7. Membership APIs

### 7.1 List Workspace Members
**GET** `/workspaces/{workspace_id}/members`
```json
Query Parameters:
- page: 1
- page_size: 20
- search: "john"
- role: "admin"
- status: "active"

Response:
{
  "success": true,
  "data": {
    "items": [
      {
        "id": "uuid",
        "user_id": "uuid",
        "user_name": "John Doe",
        "user_email": "john@example.com",
        "role": "admin",
        "status": "active",
        "joined_at": "2024-01-15T00:00:00Z",
        "last_active": "2024-03-15T10:00:00Z"
      }
    ],
    "total": 25,
    "page": 1,
    "page_size": 20
  }
}
```

### 7.2 Add Member to Workspace
**POST** `/workspaces/{workspace_id}/members`
```json
Request:
{
  "user_id": "uuid",
  "role": "member"
}

Response:
{
  "success": true,
  "data": {
    "membership_id": "uuid",
    "user_id": "uuid",
    "workspace_id": "uuid",
    "role": "member",
    "status": "active",
    "created_at": "2024-03-15T00:00:00Z"
  }
}
```

### 7.3 Update Member Role
**PUT** `/workspaces/{workspace_id}/members/{user_id}`
```json
Request:
{
  "role": "admin"
}

Response:
{
  "success": true,
  "data": {
    "membership_id": "uuid",
    "role": "admin",
    "updated_at": "2024-03-15T00:00:00Z"
  }
}
```

### 7.4 Remove Member from Workspace
**DELETE** `/workspaces/{workspace_id}/members/{user_id}`
```json
Response:
{
  "success": true,
  "message": "Member removed from workspace"
}
```

---

## 8. Search APIs

### 8.1 Global Search
**GET** `/search`
```json
Query Parameters:
- q: "project alpha"
- types: ["users", "projects", "documents"]
- limit: 10

Response:
{
  "success": true,
  "data": {
    "results": [
      {
        "type": "project",
        "id": "uuid",
        "title": "Project Alpha",
        "description": "Main project for Q1",
        "url": "/projects/uuid",
        "relevance": 0.95
      },
      {
        "type": "user",
        "id": "uuid",
        "title": "Alpha Johnson",
        "description": "Senior Developer",
        "url": "/users/uuid",
        "relevance": 0.85
      }
    ],
    "total": 2,
    "query": "project alpha"
  }
}
```

---

## Error Responses

All API errors follow this format:
```json
{
  "success": false,
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation failed",
    "details": {
      "field": "email",
      "reason": "Invalid email format"
    }
  }
}
```

### Common Error Codes:
- `UNAUTHORIZED` - Invalid or missing token
- `FORBIDDEN` - Insufficient permissions
- `NOT_FOUND` - Resource not found
- `VALIDATION_ERROR` - Input validation failed
- `DUPLICATE_ENTRY` - Resource already exists
- `RATE_LIMIT_EXCEEDED` - Too many requests
- `INTERNAL_ERROR` - Server error

---

## Rate Limiting

API rate limits:
- Authenticated requests: 1000/hour
- Login attempts: 5/minute
- Password reset: 3/hour

Rate limit headers:
```
X-RateLimit-Limit: 1000
X-RateLimit-Remaining: 999
X-RateLimit-Reset: 1616425200
```

---

## Pagination

All list endpoints support pagination:
```
Query Parameters:
- page: Page number (default: 1)
- page_size: Items per page (default: 20, max: 100)

Response includes:
- items: Array of results
- total: Total count
- page: Current page
- page_size: Items per page
- total_pages: Total number of pages
```

---

## Filtering & Sorting

Most list endpoints support:
```
Query Parameters:
- search: Search term
- sort_by: Field to sort by
- sort_order: "asc" or "desc"
- filters: JSON object with field filters
```

Example:
```
GET /users?search=john&sort_by=created_at&sort_order=desc&filters={"status":"active","department_id":"uuid"}
```

---

## WebSocket Events (Coming Soon)

Real-time updates via WebSocket:
```javascript
// Connect
ws://localhost:8000/ws?token={access_token}

// Subscribe to events
{
  "type": "subscribe",
  "channels": ["workspace:uuid", "user:uuid"]
}

// Receive events
{
  "type": "event",
  "channel": "workspace:uuid",
  "event": "member.joined",
  "data": { /* Event data */ }
}
```

---

## Frontend Integration Example

### Using Axios
```javascript
import axios from 'axios';

// Setup axios instance
const api = axios.create({
  baseURL: 'http://localhost:8000/api/v1',
  headers: {
    'Content-Type': 'application/json'
  }
});

// Add auth token to requests
api.interceptors.request.use(config => {
  const token = localStorage.getItem('access_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Handle token refresh
api.interceptors.response.use(
  response => response,
  async error => {
    if (error.response?.status === 401) {
      const refreshToken = localStorage.getItem('refresh_token');
      if (refreshToken) {
        try {
          const { data } = await api.post('/auth/refresh', {
            refresh_token: refreshToken
          });
          localStorage.setItem('access_token', data.data.access_token);
          error.config.headers.Authorization = `Bearer ${data.data.access_token}`;
          return api.request(error.config);
        } catch (refreshError) {
          // Redirect to login
          window.location.href = '/login';
        }
      }
    }
    return Promise.reject(error);
  }
);

// Example API calls
export const authService = {
  login: (email, password) => 
    api.post('/auth/login', { email, password }),
  
  logout: () => 
    api.post('/auth/logout'),
  
  getCurrentUser: () => 
    api.get('/users/me'),
  
  getWorkspaces: () => 
    api.get('/workspaces'),
  
  switchWorkspace: (workspaceId) => 
    api.post(`/workspaces/${workspaceId}/switch`)
};
```

### Using Fetch
```javascript
class ApiClient {
  constructor(baseURL = 'http://localhost:8000/api/v1') {
    this.baseURL = baseURL;
  }

  async request(endpoint, options = {}) {
    const token = localStorage.getItem('access_token');
    
    const config = {
      ...options,
      headers: {
        'Content-Type': 'application/json',
        ...(token && { Authorization: `Bearer ${token}` }),
        ...options.headers
      }
    };

    const response = await fetch(`${this.baseURL}${endpoint}`, config);
    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.error?.message || 'API request failed');
    }

    return data;
  }

  get(endpoint) {
    return this.request(endpoint, { method: 'GET' });
  }

  post(endpoint, body) {
    return this.request(endpoint, {
      method: 'POST',
      body: JSON.stringify(body)
    });
  }

  put(endpoint, body) {
    return this.request(endpoint, {
      method: 'PUT',
      body: JSON.stringify(body)
    });
  }

  delete(endpoint) {
    return this.request(endpoint, { method: 'DELETE' });
  }
}

const api = new ApiClient();

// Usage
api.post('/auth/login', { email, password })
  .then(response => {
    localStorage.setItem('access_token', response.data.access_token);
    localStorage.setItem('refresh_token', response.data.refresh_token);
  });
```

---

## Testing with Postman

Import the Postman collection from:
```
/postman_collections/SynteraIQ_API_Collection.json
```

Environment variables:
```json
{
  "base_url": "http://localhost:8000/api/v1",
  "access_token": "{{access_token}}",
  "refresh_token": "{{refresh_token}}",
  "workspace_id": "{{workspace_id}}",
  "account_slug": "example-corp"
}
```

---

## Important Notes for Frontend

1. **Token Management**
   - Store access_token in memory or sessionStorage for security
   - Store refresh_token in httpOnly cookie or secure storage
   - Implement auto-refresh before token expiry

2. **Error Handling**
   - Always check `success` field in response
   - Display user-friendly error messages from `error.message`
   - Handle 401 errors by refreshing token or redirecting to login

3. **Multi-tenancy**
   - Include `account_slug` in login for multi-tenant scenarios
   - Store current workspace_id for workspace-scoped operations
   - Update UI when switching workspaces

4. **Permissions**
   - Cache user permissions from login response
   - Check permissions before showing UI elements
   - Handle 403 errors gracefully

5. **Real-time Updates**
   - Prepare WebSocket integration for live updates
   - Implement polling for critical data until WebSocket is ready

6. **Pagination**
   - Implement infinite scroll or pagination controls
   - Cache previous pages for better UX
   - Handle empty states

7. **Search**
   - Implement debouncing for search inputs
   - Show loading states during search
   - Cache recent searches

---

## Support & Contact

For API issues or questions:
- Email: api-support@synteraiq.com
- Slack: #api-support
- Documentation: https://docs.synteraiq.com/api

---

## Changelog

### Version 1.0.0 (Current)
- Initial API release
- Authentication & authorization
- User management
- Account & workspace management
- Department hierarchy
- Role-based access control
- Search functionality

### Upcoming Features
- WebSocket support for real-time updates
- Bulk operations
- Advanced filtering
- API versioning headers
- GraphQL endpoint