# SynteraIQ RBAC Frontend Implementation Guide

## 🎯 Overview

This guide provides everything a frontend engineer needs to implement Role-Based Access Control (RBAC) in the SynteraIQ application. The system uses a three-tier permission model with JWT-based authentication.

## 📋 Table of Contents

1. [Authentication Flow](#authentication-flow)
2. [TypeScript Interfaces](#typescript-interfaces)
3. [API Endpoints](#api-endpoints)
4. [Permission System](#permission-system)
5. [Implementation Patterns](#implementation-patterns)
6. [UI Components](#ui-components)
7. [Error Handling](#error-handling)
8. [Testing Guide](#testing-guide)

---

## 🔐 Authentication Flow

### JWT Token Structure
```typescript
interface JWTPayload {
  sub: string;           // User ID
  email: string;         // User email
  account_id: string;    // Account ID (tenant isolation)
  workspace_id: string;  // Current workspace ID
  roles: string[];       // Array of role slugs
  permissions: string[]; // Array of permission keys
  exp: number;          // Token expiration
  iat: number;          // Issued at
}
```

### Authentication Headers
```typescript
// All API requests require Bearer token
const headers = {
  'Authorization': `Bearer ${accessToken}`,
  'Content-Type': 'application/json'
}
```

---

## 📘 TypeScript Interfaces

### Core Authentication Types
```typescript
// User Information
interface User {
  id: string;
  email: string;
  first_name: string;
  last_name: string;
  is_active: boolean;
  account_id: string;
  workspace_id: string;
  created_at: string;
  updated_at: string;
  
  // Display helpers
  full_name: string;
  display_name: string;
  avatar_url?: string;
}

// Current User Context
interface CurrentUser extends User {
  roles: Role[];
  permissions: Permission[];
  effective_permissions: string[]; // All permissions from all roles
}

// Role Definition
interface Role {
  id: string;
  name: string;
  slug: string;
  description?: string;
  account_id: string;
  permissions: Permission[];
  created_at: string;
  updated_at: string;
}

// Permission Definition
interface Permission {
  id: string;
  key: string;              // e.g., "finance.capex.proposals.create"
  description?: string;
  level: 'system' | 'platform' | 'domain';
  category: string;
  resource: string;
  action: string;
  account_id: string;
  created_at: string;
  updated_at: string;
}

// Permission Check Response
interface PermissionCheckResult {
  permission: string;
  granted: boolean;
  reason?: string;
  scope?: {
    account_id?: string;
    workspace_id?: string;
    resource_id?: string;
  };
}

// User Role Assignment
interface UserRole {
  id: string;
  user_id: string;
  role_id: string;
  account_id: string;
  workspace_id?: string;
  granted_by: string;
  granted_at: string;
  expires_at?: string;
  is_active: boolean;
  
  // Related entities
  user?: User;
  role?: Role;
}
```

### API Response Types
```typescript
// Standard API Response Wrapper
interface APIResponse<T = any> {
  success: boolean;
  message: string;
  data?: T;
  errors?: APIError[];
  meta?: {
    pagination?: PaginationMeta;
    [key: string]: any;
  };
  timestamp: string;
  request_id: string;
}

// Pagination
interface PaginationMeta {
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
  has_next: boolean;
  has_prev: boolean;
}

// Error Response
interface APIError {
  code: string;
  message: string;
  field?: string;
  details?: Record<string, any>;
}

// Authentication Responses
interface LoginResponse {
  access_token: string;
  refresh_token: string;
  token_type: 'bearer';
  expires_in: number;
  user: CurrentUser;
}

interface RefreshResponse {
  access_token: string;
  expires_in: number;
}
```

---

## 🌐 API Endpoints

### Authentication Endpoints

#### POST /api/v1/auth/login
```typescript
interface LoginRequest {
  email: string;
  password: string;
}

// Usage
const response = await fetch('/api/v1/auth/login', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ email, password })
});
const result: APIResponse<LoginResponse> = await response.json();
```

#### POST /api/v1/auth/refresh
```typescript
interface RefreshRequest {
  refresh_token: string;
}

const response = await fetch('/api/v1/auth/refresh', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ refresh_token })
});
const result: APIResponse<RefreshResponse> = await response.json();
```

#### GET /api/v1/auth/me
```typescript
// Get current user info
const response = await fetch('/api/v1/auth/me', {
  headers: { 'Authorization': `Bearer ${token}` }
});
const result: APIResponse<CurrentUser> = await response.json();
```

#### POST /api/v1/auth/logout
```typescript
const response = await fetch('/api/v1/auth/logout', {
  method: 'POST',
  headers: { 'Authorization': `Bearer ${token}` }
});
```

### User Management

#### GET /api/v1/users
```typescript
interface UserListParams {
  page?: number;
  page_size?: number;
  search?: string;
  role?: string;
  is_active?: boolean;
}

// Usage
const params = new URLSearchParams({
  page: '1',
  page_size: '20',
  search: 'john'
});

const response = await fetch(`/api/v1/users?${params}`, {
  headers: { 'Authorization': `Bearer ${token}` }
});
const result: APIResponse<User[]> = await response.json();
```

#### GET /api/v1/users/{user_id}
```typescript
const response = await fetch(`/api/v1/users/${userId}`, {
  headers: { 'Authorization': `Bearer ${token}` }
});
const result: APIResponse<User> = await response.json();
```

#### POST /api/v1/users
```typescript
interface CreateUserRequest {
  email: string;
  first_name: string;
  last_name: string;
  password: string;
  workspace_id?: string;
}

const response = await fetch('/api/v1/users', {
  method: 'POST',
  headers: {
    'Authorization': `Bearer ${token}`,
    'Content-Type': 'application/json'
  },
  body: JSON.stringify(userData)
});
const result: APIResponse<User> = await response.json();
```

### Role Management

#### GET /api/v1/roles
```typescript
const response = await fetch('/api/v1/roles', {
  headers: { 'Authorization': `Bearer ${token}` }
});
const result: APIResponse<Role[]> = await response.json();
```

#### POST /api/v1/roles
```typescript
interface CreateRoleRequest {
  name: string;
  slug: string;
  description?: string;
  permission_ids: string[];
}

const response = await fetch('/api/v1/roles', {
  method: 'POST',
  headers: {
    'Authorization': `Bearer ${token}`,
    'Content-Type': 'application/json'
  },
  body: JSON.stringify(roleData)
});
const result: APIResponse<Role> = await response.json();
```

#### POST /api/v1/roles/assign
```typescript
interface AssignRoleRequest {
  user_id: string;
  role_id: string;
  workspace_id?: string;
  expires_at?: string;
}

const response = await fetch('/api/v1/roles/assign', {
  method: 'POST',
  headers: {
    'Authorization': `Bearer ${token}`,
    'Content-Type': 'application/json'
  },
  body: JSON.stringify(assignment)
});
const result: APIResponse<UserRole> = await response.json();
```

### Permission Management

#### GET /api/v1/permissions
```typescript
interface PermissionListParams {
  category?: string;
  is_system?: boolean;
  search?: string;
  page?: number;
  page_size?: number;
}

const response = await fetch('/api/v1/permissions', {
  headers: { 'Authorization': `Bearer ${token}` }
});
const result: APIResponse<Permission[]> = await response.json();
```

#### POST /api/v1/permissions/check
```typescript
interface PermissionCheckRequest {
  permission: string;
  resource_id?: string;
  context?: Record<string, any>;
}

const response = await fetch('/api/v1/permissions/check', {
  method: 'POST',
  headers: {
    'Authorization': `Bearer ${token}`,
    'Content-Type': 'application/json'
  },
  body: JSON.stringify({ permission: 'finance.capex.proposals.create' })
});
const result: APIResponse<PermissionCheckResult> = await response.json();
```

#### POST /api/v1/permissions/check-batch
```typescript
interface BatchPermissionCheckRequest {
  permissions: string[];
  resource_id?: string;
  context?: Record<string, any>;
}

const response = await fetch('/api/v1/permissions/check-batch', {
  method: 'POST',
  headers: {
    'Authorization': `Bearer ${token}`,
    'Content-Type': 'application/json'
  },
  body: JSON.stringify({
    permissions: [
      'finance.capex.proposals.create',
      'finance.capex.proposals.approve'
    ]
  })
});
const result: APIResponse<PermissionCheckResult[]> = await response.json();
```

---

## 🎨 Permission System

### Permission Hierarchy
```typescript
// Three-tier permission structure
enum PermissionLevel {
  SYSTEM = 'system',     // Infrastructure, DevOps, Super Admin
  PLATFORM = 'platform', // Account, Workspace, User management  
  DOMAIN = 'domain'      // Business features (Finance, Workflows)
}

// Permission naming convention: level.category.resource.action
const permissionExamples = {
  system: [
    'system.infrastructure.database.read',
    'system.security.audit.export'
  ],
  platform: [
    'platform.accounts.users.create',
    'platform.workspaces.settings.update'
  ],
  domain: [
    'finance.capex.proposals.create',
    'finance.capex.proposals.approve',
    'finance.aop.projects.upload'
  ]
};
```

### Common Permissions by Module
```typescript
const FINANCE_PERMISSIONS = {
  // CapEx Proposals
  'finance.capex.proposals.read': 'View proposals',
  'finance.capex.proposals.create': 'Create proposals',
  'finance.capex.proposals.edit': 'Edit proposals',
  'finance.capex.proposals.submit': 'Submit proposals for approval',
  'finance.capex.proposals.approve': 'Approve proposals',
  'finance.capex.proposals.reject': 'Reject proposals',
  
  // AOP Projects
  'finance.aop.projects.read': 'View AOP projects',
  'finance.aop.projects.create': 'Create AOP projects',
  'finance.aop.projects.edit': 'Edit AOP projects',
  'finance.aop.projects.upload': 'Upload project data',
  
  // Analytics
  'finance.analytics.dashboards.read': 'View dashboards',
  'finance.analytics.reports.export': 'Export reports'
};

const PLATFORM_PERMISSIONS = {
  // User Management
  'platform.users.read': 'View users',
  'platform.users.create': 'Create users',
  'platform.users.edit': 'Edit users',
  'platform.users.delete': 'Delete users',
  
  // Role Management
  'platform.roles.read': 'View roles',
  'platform.roles.create': 'Create roles',
  'platform.roles.assign': 'Assign roles to users',
  
  // Workspace Management
  'platform.workspaces.read': 'View workspaces',
  'platform.workspaces.create': 'Create workspaces',
  'platform.workspaces.settings': 'Manage workspace settings'
};
```

---

## 🛠️ Implementation Patterns

### Authentication Service
```typescript
class AuthService {
  private accessToken: string | null = null;
  private refreshToken: string | null = null;
  private currentUser: CurrentUser | null = null;

  async login(email: string, password: string): Promise<CurrentUser> {
    const response = await fetch('/api/v1/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password })
    });

    if (!response.ok) {
      throw new Error('Login failed');
    }

    const result: APIResponse<LoginResponse> = await response.json();
    
    if (result.success && result.data) {
      this.accessToken = result.data.access_token;
      this.refreshToken = result.data.refresh_token;
      this.currentUser = result.data.user;
      
      // Store tokens securely
      localStorage.setItem('access_token', this.accessToken);
      localStorage.setItem('refresh_token', this.refreshToken);
      
      return this.currentUser;
    }
    
    throw new Error(result.message || 'Login failed');
  }

  async refreshAccessToken(): Promise<string> {
    if (!this.refreshToken) {
      throw new Error('No refresh token available');
    }

    const response = await fetch('/api/v1/auth/refresh', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: this.refreshToken })
    });

    if (!response.ok) {
      this.logout();
      throw new Error('Token refresh failed');
    }

    const result: APIResponse<RefreshResponse> = await response.json();
    
    if (result.success && result.data) {
      this.accessToken = result.data.access_token;
      localStorage.setItem('access_token', this.accessToken);
      return this.accessToken;
    }
    
    throw new Error('Token refresh failed');
  }

  logout(): void {
    this.accessToken = null;
    this.refreshToken = null;
    this.currentUser = null;
    localStorage.removeItem('access_token');
    localStorage.removeItem('refresh_token');
  }

  getToken(): string | null {
    return this.accessToken || localStorage.getItem('access_token');
  }

  getCurrentUser(): CurrentUser | null {
    return this.currentUser;
  }

  isAuthenticated(): boolean {
    return !!this.getToken();
  }
}

// Usage
const authService = new AuthService();
```

### Permission Service
```typescript
class PermissionService {
  private permissionCache = new Map<string, PermissionCheckResult>();
  private cacheExpiry = 5 * 60 * 1000; // 5 minutes

  async checkPermission(permission: string, resourceId?: string): Promise<boolean> {
    const cacheKey = `${permission}:${resourceId || 'global'}`;
    const cached = this.permissionCache.get(cacheKey);
    
    if (cached && Date.now() - cached.timestamp < this.cacheExpiry) {
      return cached.granted;
    }

    try {
      const token = authService.getToken();
      if (!token) return false;

      const response = await fetch('/api/v1/permissions/check', {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({ 
          permission, 
          resource_id: resourceId 
        })
      });

      if (!response.ok) return false;

      const result: APIResponse<PermissionCheckResult> = await response.json();
      
      if (result.success && result.data) {
        const checkResult = {
          ...result.data,
          timestamp: Date.now()
        };
        
        this.permissionCache.set(cacheKey, checkResult);
        return checkResult.granted;
      }
      
      return false;
    } catch (error) {
      console.error('Permission check failed:', error);
      return false;
    }
  }

  async checkPermissions(permissions: string[], resourceId?: string): Promise<Record<string, boolean>> {
    try {
      const token = authService.getToken();
      if (!token) {
        return permissions.reduce((acc, perm) => ({ ...acc, [perm]: false }), {});
      }

      const response = await fetch('/api/v1/permissions/check-batch', {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({ 
          permissions, 
          resource_id: resourceId 
        })
      });

      if (!response.ok) {
        return permissions.reduce((acc, perm) => ({ ...acc, [perm]: false }), {});
      }

      const result: APIResponse<PermissionCheckResult[]> = await response.json();
      
      if (result.success && result.data) {
        return result.data.reduce((acc, check) => ({
          ...acc,
          [check.permission]: check.granted
        }), {});
      }
      
      return permissions.reduce((acc, perm) => ({ ...acc, [perm]: false }), {});
    } catch (error) {
      console.error('Batch permission check failed:', error);
      return permissions.reduce((acc, perm) => ({ ...acc, [perm]: false }), {});
    }
  }

  clearCache(): void {
    this.permissionCache.clear();
  }

  // Helper methods for common permission patterns
  canReadFinanceData(): Promise<boolean> {
    return this.checkPermission('finance.capex.proposals.read');
  }

  canCreateProposal(): Promise<boolean> {
    return this.checkPermission('finance.capex.proposals.create');
  }

  canApproveProposal(): Promise<boolean> {
    return this.checkPermission('finance.capex.proposals.approve');
  }

  canManageUsers(): Promise<boolean> {
    return this.checkPermission('platform.users.create');
  }
}

const permissionService = new PermissionService();
```

### API Client with Auto-Refresh
```typescript
class APIClient {
  private baseURL = '/api/v1';

  async request<T>(
    endpoint: string, 
    options: RequestInit = {}
  ): Promise<APIResponse<T>> {
    const url = `${this.baseURL}${endpoint}`;
    const token = authService.getToken();

    const config: RequestInit = {
      ...options,
      headers: {
        'Content-Type': 'application/json',
        ...(token && { 'Authorization': `Bearer ${token}` }),
        ...options.headers,
      },
    };

    let response = await fetch(url, config);

    // Handle token refresh
    if (response.status === 401 && token) {
      try {
        await authService.refreshAccessToken();
        const newToken = authService.getToken();
        
        config.headers = {
          ...config.headers,
          'Authorization': `Bearer ${newToken}`,
        };
        
        response = await fetch(url, config);
      } catch (error) {
        authService.logout();
        window.location.href = '/login';
        throw error;
      }
    }

    if (!response.ok) {
      throw new APIError(response.status, await response.text());
    }

    return response.json();
  }

  // Convenience methods
  async get<T>(endpoint: string): Promise<APIResponse<T>> {
    return this.request<T>(endpoint, { method: 'GET' });
  }

  async post<T>(endpoint: string, data: any): Promise<APIResponse<T>> {
    return this.request<T>(endpoint, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  async put<T>(endpoint: string, data: any): Promise<APIResponse<T>> {
    return this.request<T>(endpoint, {
      method: 'PUT',
      body: JSON.stringify(data),
    });
  }

  async delete<T>(endpoint: string): Promise<APIResponse<T>> {
    return this.request<T>(endpoint, { method: 'DELETE' });
  }
}

class APIError extends Error {
  constructor(public status: number, public response: string) {
    super(`API Error ${status}: ${response}`);
  }
}

const apiClient = new APIClient();
```

---

## 🎨 UI Components

### Permission Guard Component
```tsx
interface PermissionGuardProps {
  permission: string;
  resourceId?: string;
  fallback?: React.ReactNode;
  children: React.ReactNode;
}

const PermissionGuard: React.FC<PermissionGuardProps> = ({
  permission,
  resourceId,
  fallback = null,
  children
}) => {
  const [hasPermission, setHasPermission] = useState<boolean>(false);
  const [loading, setLoading] = useState<boolean>(true);

  useEffect(() => {
    const checkPermission = async () => {
      setLoading(true);
      const granted = await permissionService.checkPermission(permission, resourceId);
      setHasPermission(granted);
      setLoading(false);
    };

    checkPermission();
  }, [permission, resourceId]);

  if (loading) {
    return <div>Loading...</div>; // Or your loading component
  }

  return hasPermission ? <>{children}</> : <>{fallback}</>;
};

// Usage
<PermissionGuard 
  permission="finance.capex.proposals.create"
  fallback={<div>You don't have permission to create proposals</div>}
>
  <CreateProposalButton />
</PermissionGuard>
```

### Permission Hook
```tsx
interface UsePermissionResult {
  hasPermission: boolean;
  loading: boolean;
  error: Error | null;
}

const usePermission = (permission: string, resourceId?: string): UsePermissionResult => {
  const [hasPermission, setHasPermission] = useState<boolean>(false);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<Error | null>(null);

  useEffect(() => {
    const checkPermission = async () => {
      try {
        setLoading(true);
        setError(null);
        const granted = await permissionService.checkPermission(permission, resourceId);
        setHasPermission(granted);
      } catch (err) {
        setError(err instanceof Error ? err : new Error('Permission check failed'));
        setHasPermission(false);
      } finally {
        setLoading(false);
      }
    };

    if (permission) {
      checkPermission();
    }
  }, [permission, resourceId]);

  return { hasPermission, loading, error };
};

// Usage
const ProposalActions: React.FC<{ proposalId: string }> = ({ proposalId }) => {
  const { hasPermission: canEdit } = usePermission('finance.capex.proposals.edit', proposalId);
  const { hasPermission: canApprove } = usePermission('finance.capex.proposals.approve', proposalId);

  return (
    <div>
      {canEdit && <EditButton />}
      {canApprove && <ApproveButton />}
    </div>
  );
};
```

### Multiple Permissions Hook
```tsx
const usePermissions = (permissions: string[], resourceId?: string) => {
  const [permissionState, setPermissionState] = useState<Record<string, boolean>>({});
  const [loading, setLoading] = useState<boolean>(true);

  useEffect(() => {
    const checkPermissions = async () => {
      setLoading(true);
      const results = await permissionService.checkPermissions(permissions, resourceId);
      setPermissionState(results);
      setLoading(false);
    };

    if (permissions.length > 0) {
      checkPermissions();
    }
  }, [permissions, resourceId]);

  return {
    permissions: permissionState,
    loading,
    hasPermission: (permission: string) => permissionState[permission] || false,
    hasAnyPermission: (perms: string[]) => perms.some(p => permissionState[p]),
    hasAllPermissions: (perms: string[]) => perms.every(p => permissionState[p])
  };
};

// Usage
const FinanceDashboard: React.FC = () => {
  const { permissions, hasPermission } = usePermissions([
    'finance.capex.proposals.read',
    'finance.capex.proposals.create',
    'finance.aop.projects.read',
    'finance.analytics.dashboards.read'
  ]);

  return (
    <div>
      {hasPermission('finance.capex.proposals.read') && <ProposalsList />}
      {hasPermission('finance.capex.proposals.create') && <CreateProposalButton />}
      {hasPermission('finance.aop.projects.read') && <AOPProjectsList />}
      {hasPermission('finance.analytics.dashboards.read') && <AnalyticsDashboard />}
    </div>
  );
};
```

### User Management Components
```tsx
// Role Assignment Component
interface RoleAssignmentProps {
  userId: string;
  currentRoles: Role[];
  availableRoles: Role[];
  onRoleAssigned: (role: Role) => void;
  onRoleRemoved: (roleId: string) => void;
}

const RoleAssignment: React.FC<RoleAssignmentProps> = ({
  userId,
  currentRoles,
  availableRoles,
  onRoleAssigned,
  onRoleRemoved
}) => {
  const assignRole = async (roleId: string) => {
    try {
      const response = await apiClient.post('/roles/assign', {
        user_id: userId,
        role_id: roleId
      });

      if (response.success && response.data) {
        const assignedRole = availableRoles.find(r => r.id === roleId);
        if (assignedRole) {
          onRoleAssigned(assignedRole);
        }
      }
    } catch (error) {
      console.error('Failed to assign role:', error);
    }
  };

  const removeRole = async (roleId: string) => {
    try {
      const response = await apiClient.delete(`/roles/assign`, {
        body: JSON.stringify({
          user_id: userId,
          role_id: roleId
        })
      });

      if (response.success) {
        onRoleRemoved(roleId);
      }
    } catch (error) {
      console.error('Failed to remove role:', error);
    }
  };

  return (
    <PermissionGuard permission="platform.roles.assign">
      <div>
        <h3>Current Roles</h3>
        {currentRoles.map(role => (
          <div key={role.id} className="role-item">
            <span>{role.name}</span>
            <button onClick={() => removeRole(role.id)}>Remove</button>
          </div>
        ))}

        <h3>Available Roles</h3>
        {availableRoles
          .filter(role => !currentRoles.find(cr => cr.id === role.id))
          .map(role => (
            <div key={role.id} className="role-item">
              <span>{role.name}</span>
              <button onClick={() => assignRole(role.id)}>Assign</button>
            </div>
          ))}
      </div>
    </PermissionGuard>
  );
};
```

---

## 🚨 Error Handling

### Common Error Scenarios
```typescript
enum ErrorCodes {
  UNAUTHORIZED = 'UNAUTHORIZED',
  FORBIDDEN = 'FORBIDDEN',
  PERMISSION_DENIED = 'PERMISSION_DENIED',
  INVALID_TOKEN = 'INVALID_TOKEN',
  TOKEN_EXPIRED = 'TOKEN_EXPIRED',
  USER_INACTIVE = 'USER_INACTIVE',
  ROLE_NOT_FOUND = 'ROLE_NOT_FOUND',
  PERMISSION_NOT_FOUND = 'PERMISSION_NOT_FOUND'
}

interface RBACError extends APIError {
  code: ErrorCodes;
  context?: {
    permission?: string;
    resource_id?: string;
    user_id?: string;
    role_id?: string;
  };
}

// Error Handler
class ErrorHandler {
  static handleAuthError(error: RBACError): void {
    switch (error.code) {
      case ErrorCodes.UNAUTHORIZED:
      case ErrorCodes.INVALID_TOKEN:
      case ErrorCodes.TOKEN_EXPIRED:
        authService.logout();
        window.location.href = '/login';
        break;

      case ErrorCodes.PERMISSION_DENIED:
        // Show permission denied message
        this.showPermissionDenied(error.context?.permission);
        break;

      case ErrorCodes.USER_INACTIVE:
        // Show account suspended message
        this.showAccountSuspended();
        break;

      default:
        console.error('Unknown auth error:', error);
    }
  }

  private static showPermissionDenied(permission?: string): void {
    const message = permission 
      ? `You don't have permission to perform this action: ${permission}`
      : 'You don\'t have permission to perform this action';
    
    // Show toast/notification
    this.showNotification(message, 'error');
  }

  private static showAccountSuspended(): void {
    this.showNotification('Your account has been suspended. Please contact support.', 'error');
  }

  private static showNotification(message: string, type: 'error' | 'warning' | 'info'): void {
    // Implement your notification system here
    console.log(`${type.toUpperCase()}: ${message}`);
  }
}
```

---

## 🧪 Testing Guide

### Test Data Setup
```typescript
// Mock User Data
const mockUsers: User[] = [
  {
    id: 'user-1',
    email: 'admin@example.com',
    first_name: 'Admin',
    last_name: 'User',
    full_name: 'Admin User',
    display_name: 'Admin User',
    is_active: true,
    account_id: 'account-1',
    workspace_id: 'workspace-1',
    created_at: '2024-01-01T00:00:00Z',
    updated_at: '2024-01-01T00:00:00Z'
  },
  {
    id: 'user-2',
    email: 'manager@example.com',
    first_name: 'Finance',
    last_name: 'Manager',
    full_name: 'Finance Manager',
    display_name: 'Finance Manager',
    is_active: true,
    account_id: 'account-1',
    workspace_id: 'workspace-1',
    created_at: '2024-01-01T00:00:00Z',
    updated_at: '2024-01-01T00:00:00Z'
  }
];

// Mock Roles
const mockRoles: Role[] = [
  {
    id: 'role-1',
    name: 'Administrator',
    slug: 'admin',
    description: 'Full system access',
    account_id: 'account-1',
    permissions: [],
    created_at: '2024-01-01T00:00:00Z',
    updated_at: '2024-01-01T00:00:00Z'
  },
  {
    id: 'role-2',
    name: 'Finance Manager',
    slug: 'finance-manager',
    description: 'Finance module access',
    account_id: 'account-1',
    permissions: [],
    created_at: '2024-01-01T00:00:00Z',
    updated_at: '2024-01-01T00:00:00Z'
  }
];

// Mock Permissions
const mockPermissions: Permission[] = [
  {
    id: 'perm-1',
    key: 'finance.capex.proposals.create',
    description: 'Create CapEx proposals',
    level: 'domain',
    category: 'finance',
    resource: 'proposals',
    action: 'create',
    account_id: 'account-1',
    created_at: '2024-01-01T00:00:00Z',
    updated_at: '2024-01-01T00:00:00Z'
  },
  {
    id: 'perm-2',
    key: 'finance.capex.proposals.approve',
    description: 'Approve CapEx proposals',
    level: 'domain',
    category: 'finance',
    resource: 'proposals',
    action: 'approve',
    account_id: 'account-1',
    created_at: '2024-01-01T00:00:00Z',
    updated_at: '2024-01-01T00:00:00Z'
  }
];
```

### Test Utilities
```typescript
// Mock API Client for Testing
class MockAPIClient extends APIClient {
  private mockResponses = new Map<string, any>();

  setMockResponse(endpoint: string, response: any): void {
    this.mockResponses.set(endpoint, response);
  }

  async request<T>(endpoint: string, options: RequestInit = {}): Promise<APIResponse<T>> {
    const mockResponse = this.mockResponses.get(endpoint);
    if (mockResponse) {
      return Promise.resolve(mockResponse);
    }
    
    // Call the real API or throw an error
    throw new Error(`No mock response configured for: ${endpoint}`);
  }
}

// Test User Session
class TestUserSession {
  static createAdminSession(): CurrentUser {
    return {
      ...mockUsers[0],
      roles: [mockRoles[0]],
      permissions: mockPermissions,
      effective_permissions: mockPermissions.map(p => p.key)
    };
  }

  static createManagerSession(): CurrentUser {
    return {
      ...mockUsers[1],
      roles: [mockRoles[1]],
      permissions: [mockPermissions[0]], // Only create permission
      effective_permissions: ['finance.capex.proposals.create']
    };
  }

  static createGuestSession(): CurrentUser {
    return {
      ...mockUsers[1],
      roles: [],
      permissions: [],
      effective_permissions: []
    };
  }
}

// Permission Test Helper
class PermissionTestHelper {
  static mockPermissionCheck(permission: string, granted: boolean): void {
    jest.spyOn(permissionService, 'checkPermission').mockResolvedValue(granted);
  }

  static mockBatchPermissionCheck(permissions: Record<string, boolean>): void {
    jest.spyOn(permissionService, 'checkPermissions').mockResolvedValue(permissions);
  }
}
```

### Example Tests
```typescript
// Component Tests
describe('PermissionGuard', () => {
  it('renders children when permission is granted', async () => {
    PermissionTestHelper.mockPermissionCheck('finance.capex.proposals.create', true);

    render(
      <PermissionGuard permission="finance.capex.proposals.create">
        <div data-testid="protected-content">Protected Content</div>
      </PermissionGuard>
    );

    await waitFor(() => {
      expect(screen.getByTestId('protected-content')).toBeInTheDocument();
    });
  });

  it('renders fallback when permission is denied', async () => {
    PermissionTestHelper.mockPermissionCheck('finance.capex.proposals.create', false);

    render(
      <PermissionGuard 
        permission="finance.capex.proposals.create"
        fallback={<div data-testid="access-denied">Access Denied</div>}
      >
        <div data-testid="protected-content">Protected Content</div>
      </PermissionGuard>
    );

    await waitFor(() => {
      expect(screen.getByTestId('access-denied')).toBeInTheDocument();
      expect(screen.queryByTestId('protected-content')).not.toBeInTheDocument();
    });
  });
});

// Service Tests
describe('PermissionService', () => {
  let mockApiClient: MockAPIClient;

  beforeEach(() => {
    mockApiClient = new MockAPIClient();
  });

  it('caches permission check results', async () => {
    mockApiClient.setMockResponse('/permissions/check', {
      success: true,
      data: { permission: 'test.permission', granted: true }
    });

    // First call
    const result1 = await permissionService.checkPermission('test.permission');
    expect(result1).toBe(true);

    // Second call should use cache
    const result2 = await permissionService.checkPermission('test.permission');
    expect(result2).toBe(true);

    // Verify API was called only once
    expect(mockApiClient.request).toHaveBeenCalledTimes(1);
  });
});
```

---

## 🎯 Quick Start Checklist

### Frontend Developer Setup
1. **Install Dependencies**
   ```bash
   npm install jwt-decode
   # or if using a specific HTTP client
   npm install axios
   ```

2. **Set up Authentication Service**
   - Implement `AuthService` class
   - Add token storage (localStorage/sessionStorage)
   - Configure auto-refresh logic

3. **Set up Permission Service**
   - Implement `PermissionService` class
   - Add caching mechanism
   - Create permission check methods

4. **Create UI Components**
   - `PermissionGuard` component
   - `usePermission` hook
   - `usePermissions` hook for batch checks

5. **Configure API Client**
   - Add Authorization header injection
   - Handle 401 responses with token refresh
   - Implement error handling

6. **Test with Sample User**
   - Use test account: `test@example.com` / `Test@123`
   - This account has all necessary permissions for testing

### Common Integration Points
1. **Navigation**: Hide/show menu items based on permissions
2. **Page Access**: Guard entire pages with permission checks
3. **Action Buttons**: Enable/disable based on user permissions
4. **Data Tables**: Show/hide columns or actions based on permissions
5. **Forms**: Validate permissions before allowing submissions

---

## 📞 Support & Troubleshooting

### Common Issues

1. **Token Refresh Loops**
   ```typescript
   // Prevent infinite refresh loops
   let isRefreshing = false;
   
   if (response.status === 401 && !isRefreshing) {
     isRefreshing = true;
     try {
       await authService.refreshAccessToken();
     } finally {
       isRefreshing = false;
     }
   }
   ```

2. **Permission Cache Issues**
   ```typescript
   // Clear cache on user context change
   useEffect(() => {
     permissionService.clearCache();
   }, [currentUser.id, currentUser.workspace_id]);
   ```

3. **Development vs Production URLs**
   ```typescript
   const BASE_URL = process.env.NODE_ENV === 'development' 
     ? 'http://localhost:8000/api/v1'
     : '/api/v1';
   ```

### Debug Helpers
```typescript
// Add to window object for debugging
if (process.env.NODE_ENV === 'development') {
  (window as any).authService = authService;
  (window as any).permissionService = permissionService;
}
```

---

This guide provides everything needed to implement RBAC in the SynteraIQ frontend. The system is designed to be secure by default while providing a smooth developer experience.