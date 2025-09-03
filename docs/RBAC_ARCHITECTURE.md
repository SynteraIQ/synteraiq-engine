# SynteraIQ RBAC Architecture Documentation

## Table of Contents
1. [Overview](#overview)
2. [Architecture Principles](#architecture-principles)
3. [Permission Hierarchy](#permission-hierarchy)
4. [System Components](#system-components)
5. [Permission Structure](#permission-structure)
6. [Role Management](#role-management)
7. [API Specifications](#api-specifications)
8. [Integration Patterns](#integration-patterns)
9. [Security Model](#security-model)
10. [Performance Optimization](#performance-optimization)
11. [Migration Strategy](#migration-strategy)
12. [Implementation Guide](#implementation-guide)

---

## Overview

The SynteraIQ Role-Based Access Control (RBAC) system is a hierarchical, microservice-ready authorization framework designed to handle complex permission management across system, platform, and domain levels. It provides fine-grained access control while maintaining high performance and scalability.

### Key Features
- **Three-tier permission model** (System → Platform → Domain)
- **Multi-tenancy support** with account and workspace isolation
- **Microservice-ready architecture**
- **Permission inheritance and wildcards**
- **Context-aware authorization**
- **Comprehensive audit trail**
- **High-performance caching**
- **Service-to-service authorization**

### Design Goals
1. **Scalability**: Support from single deployment to distributed microservices
2. **Flexibility**: Adapt to various business domains and use cases
3. **Performance**: Sub-millisecond permission checks through caching
4. **Security**: Complete audit trail and policy enforcement
5. **Maintainability**: Clear separation of concerns and self-documenting permissions

---

## Architecture Principles

### 1. Hierarchical Permission Model
Permissions are organized in three distinct layers, each serving specific purposes:

```
┌─────────────────────────────────────────────────┐
│            SYSTEM LEVEL (Layer 1)               │
│  Infrastructure • DevOps • Super Admin • Audit  │
│  Scope: Global across entire platform           │
│  Example: system.infrastructure.database.read   │
└─────────────────┬───────────────────────────────┘
                  │ Inherits
┌─────────────────▼───────────────────────────────┐
│           PLATFORM LEVEL (Layer 2)              │
│  Multi-tenant • Account • Workspace • Users     │
│  Scope: Account or Workspace                    │
│  Example: platform.workspaces.create            │
└─────────────────┬───────────────────────────────┘
                  │ Inherits
┌─────────────────▼───────────────────────────────┐
│            DOMAIN LEVEL (Layer 3)               │
│  Finance • Workflows • Projects • Analytics     │
│  Scope: Business features within workspace      │
│  Example: finance.capex.proposals.approve       │
└─────────────────────────────────────────────────┘
```

### 2. Permission Key Convention
All permissions follow a strict naming convention:
```
<level>.<category>.<resource>.<action>
```

Examples:
- `system.security.audit.export`
- `platform.users.roles.assign`
- `finance.capex.proposals.create`

### 3. Scope-Based Authorization
Permissions can be scoped to different levels:
- **Global**: System-wide permissions
- **Account**: Permissions within a customer account
- **Workspace**: Permissions within a specific workspace
- **Resource**: Permissions on specific resources

### 4. Service Autonomy
Each microservice:
- Registers its own permissions on startup
- Maintains permission metadata
- Enforces permissions at service boundaries
- Reports permission usage for analytics

---

## Permission Hierarchy

### System Level Permissions

System-level permissions control infrastructure and platform-wide operations.

```yaml
system:
  infrastructure:
    database:
      - read: View database metrics and status
      - write: Modify database configurations
      - backup: Create and restore backups
    cache:
      - read: View cache statistics
      - flush: Clear cache entries
    logs:
      - read: Access system logs
      - export: Export log data
      - delete: Remove log entries
    metrics:
      - read: View system metrics
      - export: Export metrics data
    config:
      - read: View system configuration
      - manage: Modify system settings
  
  services:
    health:
      - read: Check service health status
    restart: Restart services
    deploy: Deploy new service versions
    scale: Scale service instances
    
  security:
    audit:
      - read: View audit logs
      - export: Export audit data
      - delete: Remove audit entries
    keys:
      - manage: Manage API keys
      - rotate: Rotate encryption keys
    certificates:
      - manage: Manage SSL certificates
      
  admin:
    sudo: Super admin access
    impersonate: Impersonate other users
    emergency_access: Emergency system access
```

### Platform Level Permissions

Platform-level permissions manage multi-tenant operations and account management.

```yaml
platform:
  accounts:
    create: Create new accounts
    read: View account information
    update: Modify account settings
    delete: Delete accounts
    suspend: Suspend account access
    billing:
      manage: Manage billing settings
      
  workspaces:
    create: Create new workspaces
    read: View workspace information
    update: Modify workspace settings
    delete: Delete workspaces
    members:
      manage: Manage workspace members
      invite: Invite new members
      remove: Remove members
      
  users:
    create: Create new users
    read: View user information
    update: Modify user settings
    delete: Delete users
    roles:
      assign: Assign roles to users
      revoke: Revoke user roles
    password:
      reset: Reset user passwords
      
  rbac:
    roles:
      create: Create new roles
      read: View role information
      update: Modify roles
      delete: Delete roles
      clone: Clone existing roles
    permissions:
      manage: Manage permissions
      assign: Assign permissions to roles
    assignments:
      manage: Manage role assignments
      
  integrations:
    api_keys:
      create: Create API keys
      manage: Manage API keys
      revoke: Revoke API keys
    webhooks:
      create: Create webhooks
      manage: Manage webhooks
    sso:
      configure: Configure SSO settings
```

### Domain Level Permissions

Domain-level permissions control business features and functionality.

```yaml
finance:
  capex:
    proposals:
      create: Create CapEx proposals
      read: View proposals
      update: Modify proposals
      delete: Delete proposals
      approve: Approve proposals
      reject: Reject proposals
      comment: Comment on proposals
    budgets:
      allocate: Allocate budgets
      transfer: Transfer between budgets
      view: View budget details
      
  aop:
    projects:
      create: Create AOP projects
      read: View projects
      update: Modify projects
      delete: Delete projects
      export: Export project data
    uploads:
      manage: Manage file uploads
      process: Process uploaded files
      
workflows:
  definitions:
    create: Create workflow definitions
    read: View definitions
    update: Modify definitions
    publish: Publish definitions
    archive: Archive definitions
  executions:
    start: Start workflow execution
    read: View execution status
    cancel: Cancel execution
    retry: Retry failed execution
    
analytics:
  reports:
    create: Create reports
    view: View reports
    export: Export reports
    schedule: Schedule reports
  dashboards:
    create: Create dashboards
    view: View dashboards
    manage: Manage dashboard settings
    share: Share dashboards
    
documents:
  upload: Upload documents
  read: View documents
  update: Modify documents
  delete: Delete documents
  share: Share documents
```

---

## System Components

### Core Components Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        RBAC Service                         │
├──────────────────────────┬──────────────────────────────────┤
│      API Gateway         │         Core Engine              │
├──────────────────────────┼──────────────────────────────────┤
│ • REST API               │ • Permission Registry            │
│ • GraphQL API            │ • Permission Evaluator           │
│ • gRPC Service           │ • Policy Engine                  │
│ • WebSocket Support      │ • Cache Manager                  │
├──────────────────────────┼──────────────────────────────────┤
│     Service Layer        │      Storage Layer               │
├──────────────────────────┼──────────────────────────────────┤
│ • Role Service           │ • PostgreSQL (Primary)           │
│ • Permission Service     │ • Redis (Cache)                  │
│ • Assignment Service     │ • Elasticsearch (Audit)          │
│ • Analytics Service      │ • S3 (Backups)                   │
└──────────────────────────┴──────────────────────────────────┘
```

### Component Descriptions

#### 1. Permission Registry
Central repository for all permission definitions across the platform.

```python
class PermissionRegistry:
    """
    Manages permission definitions and metadata.
    
    Responsibilities:
    - Register new permissions from services
    - Validate permission keys
    - Provide permission discovery
    - Maintain permission metadata
    """
    
    async def register_permission(
        self,
        key: str,
        level: PermissionLevel,
        service: str,
        description: str,
        category: str,
        requires_resource: bool = False,
        metadata: Dict[str, Any] = None
    ) -> Permission:
        """Register a new permission in the system."""
        pass
    
    async def discover_permissions(
        self,
        filters: PermissionFilters = None
    ) -> List[Permission]:
        """Discover available permissions based on filters."""
        pass
```

#### 2. Permission Evaluator
Evaluates permission requests with context awareness.

```python
class PermissionEvaluator:
    """
    Evaluates permission requests against user roles and policies.
    
    Features:
    - Context-aware evaluation
    - Wildcard matching
    - Resource-based checks
    - Policy evaluation
    - Caching for performance
    """
    
    async def evaluate(
        self,
        principal: Principal,
        permission: str,
        resource: Optional[Resource] = None,
        context: Optional[EvaluationContext] = None
    ) -> Decision:
        """
        Evaluate a permission request.
        
        Returns:
            Decision object with allowed/denied and reason
        """
        pass
```

#### 3. Policy Engine
Advanced policy evaluation for complex authorization rules.

```python
class PolicyEngine:
    """
    Evaluates complex policies beyond simple role-permission mapping.
    
    Supports:
    - Attribute-based access control (ABAC)
    - Time-based restrictions
    - Resource-based policies
    - Conditional permissions
    """
    
    async def evaluate_policy(
        self,
        policy: Policy,
        context: PolicyContext
    ) -> PolicyDecision:
        """Evaluate a policy against given context."""
        pass
```

#### 4. Cache Manager
High-performance caching for permission checks.

```python
class CacheManager:
    """
    Manages multi-layer caching for optimal performance.
    
    Cache Layers:
    1. L1: Local in-memory cache (microseconds)
    2. L2: Redis distributed cache (milliseconds)
    3. L3: Database (fallback)
    
    Features:
    - Compiled permission sets
    - TTL management
    - Cache invalidation
    - Warm-up strategies
    """
    
    async def get_compiled_permissions(
        self,
        user_id: UUID,
        context: CacheContext
    ) -> Optional[CompiledPermissions]:
        """Get pre-compiled permissions for user."""
        pass
```

---

## Role Management

### Role Types

#### 1. System Roles
Immutable roles for system administration.

```python
SYSTEM_ROLES = {
    "system_admin": {
        "permissions": ["system.*"],
        "scope": "global",
        "immutable": True,
        "description": "Full system access"
    },
    "system_operator": {
        "permissions": [
            "system.infrastructure.*.read",
            "system.services.health.*",
            "system.services.restart"
        ],
        "scope": "global",
        "immutable": True,
        "description": "System operations management"
    },
    "system_auditor": {
        "permissions": [
            "system.security.audit.*",
            "system.infrastructure.logs.read"
        ],
        "scope": "global",
        "immutable": True,
        "description": "System audit and compliance"
    }
}
```

#### 2. Platform Roles
Roles for platform-level operations.

```python
PLATFORM_ROLES = {
    "account_owner": {
        "permissions": [
            "platform.accounts.*",
            "platform.workspaces.*",
            "platform.users.*",
            "platform.rbac.*"
        ],
        "scope": "account",
        "auto_assign_on": "account_creation",
        "description": "Full account control"
    },
    "account_admin": {
        "permissions": [
            "platform.workspaces.*",
            "platform.users.*",
            "platform.rbac.roles.*"
        ],
        "scope": "account",
        "description": "Account administration"
    },
    "workspace_admin": {
        "permissions": [
            "platform.workspaces.update",
            "platform.workspaces.members.manage",
            "platform.users.read"
        ],
        "scope": "workspace",
        "description": "Workspace management"
    }
}
```

#### 3. Domain Roles
Business-specific roles.

```python
DOMAIN_ROLES = {
    "finance_manager": {
        "permissions": ["finance.*"],
        "scope": "workspace",
        "category": "finance",
        "description": "Full finance module access"
    },
    "capex_approver": {
        "permissions": [
            "finance.capex.proposals.read",
            "finance.capex.proposals.approve",
            "finance.capex.proposals.reject",
            "finance.capex.proposals.comment"
        ],
        "scope": "workspace",
        "category": "finance",
        "approval_limit": 1000000,
        "description": "CapEx proposal approver"
    },
    "workflow_designer": {
        "permissions": [
            "workflows.definitions.*",
            "workflows.executions.read"
        ],
        "scope": "workspace",
        "category": "automation",
        "description": "Workflow design and management"
    }
}
```

### Role Assignment Model

```python
class RoleAssignment:
    """
    Represents a role assignment to a principal.
    
    Attributes:
        id: Unique assignment ID
        principal_type: user | service | api_key
        principal_id: ID of the principal
        role_id: Assigned role ID
        scope_type: global | account | workspace
        scope_id: ID of the scope (if not global)
        granted_by: User who made the assignment
        granted_at: Assignment timestamp
        expires_at: Optional expiration
        conditions: Optional assignment conditions
    """
    
    def is_active(self) -> bool:
        """Check if assignment is currently active."""
        if self.expires_at and datetime.now() > self.expires_at:
            return False
        return self.is_enabled
    
    def matches_scope(self, context: Context) -> bool:
        """Check if assignment matches given context."""
        if self.scope_type == "global":
            return True
        if self.scope_type == "account":
            return context.account_id == self.scope_id
        if self.scope_type == "workspace":
            return context.workspace_id == self.scope_id
        return False
```

---

## API Specifications

### REST API Endpoints

#### Permission Management

```yaml
# Permission Discovery
GET /api/v1/permissions
  Query Parameters:
    - level: system | platform | domain
    - service: Service name
    - category: Permission category
    - search: Text search
  Response: 
    - permissions: Array of permission objects
    - total: Total count
    - metadata: Additional metadata

# Register Permissions (Service-to-Service)
POST /api/v1/permissions/register
  Body:
    - permissions: Array of permission definitions
    - service: Service identifier
    - version: API version
  Response:
    - registered: Count of registered permissions
    - updated: Count of updated permissions
    - errors: Array of errors (if any)

# Validate Permission
POST /api/v1/permissions/validate
  Body:
    - permission_key: Permission to validate
    - context: Validation context
  Response:
    - valid: Boolean
    - errors: Array of validation errors
```

#### Role Management

```yaml
# List Roles
GET /api/v1/roles
  Query Parameters:
    - scope: global | account | workspace
    - category: Role category
    - include_system: Include system roles
  Response:
    - roles: Array of role objects
    - total: Total count

# Create Role
POST /api/v1/roles
  Body:
    - name: Role name
    - description: Role description
    - permissions: Array of permission keys
    - scope: Role scope
    - metadata: Additional metadata
  Response:
    - role: Created role object

# Update Role
PUT /api/v1/roles/{role_id}
  Body:
    - name: Updated name
    - description: Updated description
    - permissions: Updated permissions
  Response:
    - role: Updated role object

# Clone Role
POST /api/v1/roles/{role_id}/clone
  Body:
    - name: New role name
    - description: New description
    - modifications: Permission modifications
  Response:
    - role: Cloned role object

# Assign Permissions to Role
POST /api/v1/roles/{role_id}/permissions
  Body:
    - permissions: Array of permission keys to add
  Response:
    - added: Count of added permissions
    - existing: Count of already assigned permissions

# Remove Permissions from Role
DELETE /api/v1/roles/{role_id}/permissions
  Body:
    - permissions: Array of permission keys to remove
  Response:
    - removed: Count of removed permissions
```

#### User Role Assignments

```yaml
# Get User Roles
GET /api/v1/users/{user_id}/roles
  Query Parameters:
    - scope: Filter by scope
    - include_inherited: Include inherited roles
  Response:
    - roles: Array of role assignments
    - effective_permissions: Computed permissions

# Assign Role to User
POST /api/v1/users/{user_id}/roles
  Body:
    - role_id: Role to assign
    - scope_type: global | account | workspace
    - scope_id: Scope identifier
    - expires_at: Optional expiration
    - conditions: Optional conditions
  Response:
    - assignment: Created assignment object

# Revoke Role from User
DELETE /api/v1/users/{user_id}/roles/{assignment_id}
  Response:
    - revoked: Boolean success indicator
    - revoked_at: Revocation timestamp

# Get User Effective Permissions
GET /api/v1/users/{user_id}/permissions
  Query Parameters:
    - scope_type: Scope to evaluate
    - scope_id: Scope identifier
    - include_denied: Include denied permissions
  Response:
    - permissions: Array of effective permissions
    - denied: Array of denied permissions
    - sources: Permission sources (roles)
```

#### Permission Evaluation

```yaml
# Check Single Permission
POST /api/v1/permissions/check
  Body:
    - principal: Principal identifier
    - permission: Permission key
    - resource: Optional resource
    - context: Evaluation context
  Response:
    - allowed: Boolean result
    - reason: Decision reason
    - policy_results: Applied policies

# Batch Permission Check
POST /api/v1/permissions/check-batch
  Body:
    - principal: Principal identifier
    - permissions: Array of permission keys
    - context: Evaluation context
  Response:
    - results: Map of permission to decision
    - summary: Summary statistics
```

### GraphQL API

```graphql
type Query {
  # Permission queries
  permissions(
    level: PermissionLevel
    service: String
    category: String
    search: String
    limit: Int
    offset: Int
  ): PermissionConnection!
  
  permission(key: String!): Permission
  
  # Role queries
  roles(
    scope: ScopeType
    category: String
    includeSystem: Boolean
  ): [Role!]!
  
  role(id: ID!): Role
  
  # User permission queries
  userRoles(userId: ID!): [RoleAssignment!]!
  userPermissions(
    userId: ID!
    context: EvaluationContext
  ): EffectivePermissions!
  
  # Permission check
  checkPermission(
    principal: PrincipalInput!
    permission: String!
    resource: ResourceInput
    context: ContextInput
  ): PermissionDecision!
}

type Mutation {
  # Role mutations
  createRole(input: CreateRoleInput!): Role!
  updateRole(id: ID!, input: UpdateRoleInput!): Role!
  deleteRole(id: ID!): Boolean!
  cloneRole(id: ID!, name: String!): Role!
  
  # Role permission mutations
  assignPermissionsToRole(
    roleId: ID!
    permissions: [String!]!
  ): Role!
  
  removePermissionsFromRole(
    roleId: ID!
    permissions: [String!]!
  ): Role!
  
  # User role mutations
  assignRoleToUser(
    userId: ID!
    roleId: ID!
    scope: ScopeInput
    expiresAt: DateTime
  ): RoleAssignment!
  
  revokeRoleFromUser(
    userId: ID!
    assignmentId: ID!
  ): Boolean!
}

type Subscription {
  # Real-time permission changes
  permissionChanges(userId: ID!): PermissionChange!
  
  # Role assignment changes
  roleAssignmentChanges(
    scope: ScopeInput
  ): RoleAssignmentChange!
}
```

### gRPC Service Definition

```protobuf
syntax = "proto3";

package rbac.v1;

service RBACService {
  // Permission operations
  rpc CheckPermission(CheckPermissionRequest) returns (CheckPermissionResponse);
  rpc CheckPermissionsBatch(CheckPermissionsBatchRequest) returns (CheckPermissionsBatchResponse);
  rpc RegisterPermissions(RegisterPermissionsRequest) returns (RegisterPermissionsResponse);
  
  // Role operations
  rpc GetUserRoles(GetUserRolesRequest) returns (GetUserRolesResponse);
  rpc AssignRole(AssignRoleRequest) returns (AssignRoleResponse);
  rpc RevokeRole(RevokeRoleRequest) returns (RevokeRoleResponse);
  
  // Permission compilation
  rpc CompilePermissions(CompilePermissionsRequest) returns (CompilePermissionsResponse);
  
  // Streaming operations
  rpc StreamPermissionChanges(StreamPermissionChangesRequest) returns (stream PermissionChange);
}

message CheckPermissionRequest {
  Principal principal = 1;
  string permission = 2;
  Resource resource = 3;
  Context context = 4;
}

message CheckPermissionResponse {
  bool allowed = 1;
  string reason = 2;
  repeated PolicyResult policy_results = 3;
}
```

---

## Integration Patterns

### Service Integration

#### 1. Permission Registration Pattern

Services register their permissions on startup:

```python
# finance_service.py
class FinanceService:
    def __init__(self):
        self.rbac_client = RBACClient()
        
    async def on_startup(self):
        """Register service permissions on startup."""
        permissions = [
            Permission(
                key="finance.capex.proposals.create",
                level=PermissionLevel.DOMAIN,
                service="finance-service",
                description="Create CapEx proposals",
                category="finance",
                requires_resource=False,
                metadata={
                    "resource_type": "capex_proposal",
                    "actions": ["create"],
                    "requires_workspace": True
                }
            ),
            Permission(
                key="finance.capex.proposals.approve",
                level=PermissionLevel.DOMAIN,
                service="finance-service",
                description="Approve CapEx proposals",
                category="finance",
                requires_resource=True,
                metadata={
                    "resource_type": "capex_proposal",
                    "actions": ["approve"],
                    "requires_workspace": True,
                    "requires_amount_check": True
                }
            ),
            # ... more permissions
        ]
        
        result = await self.rbac_client.register_permissions(
            permissions=permissions,
            service="finance-service",
            version="1.0.0"
        )
        
        logger.info(f"Registered {result.registered} permissions")
```

#### 2. Decorator Pattern

Use decorators for clean permission checks:

```python
# decorators.py
def require_permission(permission_key: str, resource_param: str = None):
    """
    Decorator for permission-protected endpoints.
    
    Args:
        permission_key: Required permission
        resource_param: Parameter name containing resource ID
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Extract context from request
            request = kwargs.get('request')
            user = request.user
            
            # Extract resource if specified
            resource = None
            if resource_param:
                resource_id = kwargs.get(resource_param)
                resource = Resource(
                    type=get_resource_type(permission_key),
                    id=resource_id
                )
            
            # Build context
            context = EvaluationContext(
                account_id=user.account_id,
                workspace_id=user.workspace_id,
                request_ip=request.client.host,
                user_agent=request.headers.get('user-agent')
            )
            
            # Check permission
            decision = await rbac_client.check_permission(
                principal=Principal(type="user", id=user.id),
                permission=permission_key,
                resource=resource,
                context=context
            )
            
            if not decision.allowed:
                raise PermissionDenied(
                    permission=permission_key,
                    reason=decision.reason
                )
            
            # Add decision to request for audit
            request.permission_decision = decision
            
            return await func(*args, **kwargs)
        return wrapper
    return decorator

# Usage in endpoints
@router.post("/proposals")
@require_permission("finance.capex.proposals.create")
async def create_proposal(request: Request, data: ProposalData):
    """Create a new CapEx proposal."""
    # Permission already checked by decorator
    return await proposal_service.create(data)

@router.put("/proposals/{proposal_id}")
@require_permission("finance.capex.proposals.update", resource_param="proposal_id")
async def update_proposal(request: Request, proposal_id: UUID, data: ProposalData):
    """Update an existing proposal."""
    # Permission checked with resource context
    return await proposal_service.update(proposal_id, data)
```

#### 3. Programmatic Checks

For complex logic requiring dynamic permission checks:

```python
class ApprovalService:
    async def approve_proposal(
        self,
        user_id: UUID,
        proposal_id: UUID,
        comments: str
    ):
        """Approve a CapEx proposal with dynamic permission checks."""
        
        # Load proposal
        proposal = await self.get_proposal(proposal_id)
        
        # Determine required permission based on amount
        if proposal.amount > 1000000:
            required_permission = "finance.capex.proposals.approve.high_value"
        elif proposal.amount > 100000:
            required_permission = "finance.capex.proposals.approve.medium_value"
        else:
            required_permission = "finance.capex.proposals.approve.low_value"
        
        # Build evaluation context
        context = EvaluationContext(
            account_id=proposal.account_id,
            workspace_id=proposal.workspace_id,
            attributes={
                "amount": proposal.amount,
                "department": proposal.department,
                "urgency": proposal.urgency
            }
        )
        
        # Check permission
        decision = await self.rbac_client.check_permission(
            principal=Principal(type="user", id=user_id),
            permission=required_permission,
            resource=Resource(type="capex_proposal", id=proposal_id),
            context=context
        )
        
        if not decision.allowed:
            # Check if user can delegate
            delegation_decision = await self.rbac_client.check_permission(
                principal=Principal(type="user", id=user_id),
                permission="finance.capex.proposals.delegate",
                resource=Resource(type="capex_proposal", id=proposal_id),
                context=context
            )
            
            if delegation_decision.allowed:
                # Create delegation request
                return await self.create_delegation_request(
                    proposal_id=proposal_id,
                    requester_id=user_id,
                    required_permission=required_permission
                )
            
            raise PermissionDenied(
                f"Cannot approve proposal: {decision.reason}"
            )
        
        # Proceed with approval
        return await self.execute_approval(proposal_id, user_id, comments)
```

#### 4. Service-to-Service Authorization

For microservice communication:

```python
class WorkflowService:
    async def execute_automated_approval(
        self,
        workflow_id: UUID,
        step_id: UUID
    ):
        """Execute automated approval on behalf of user."""
        
        workflow = await self.get_workflow(workflow_id)
        step = workflow.get_step(step_id)
        
        # Service needs to act on behalf of user
        decision = await self.rbac_client.check_delegation(
            principal=Principal(type="service", id="workflow-service"),
            on_behalf_of=Principal(type="user", id=workflow.initiated_by),
            permission="finance.capex.proposals.approve",
            resource=Resource(type="capex_proposal", id=step.target_id),
            delegation_token=workflow.delegation_token
        )
        
        if not decision.allowed:
            raise DelegationDenied(
                f"Service cannot act on behalf of user: {decision.reason}"
            )
        
        # Execute approval with delegation context
        async with self.rbac_client.delegated_context(
            service="workflow-service",
            on_behalf_of=workflow.initiated_by,
            token=workflow.delegation_token
        ):
            return await self.finance_client.approve_proposal(
                proposal_id=step.target_id,
                approval_data=step.approval_data
            )
```

### Frontend Integration

#### 1. Permission-Aware Components

React components that adapt based on permissions:

```typescript
// PermissionGuard component
interface PermissionGuardProps {
  permission: string | string[];
  fallback?: React.ReactNode;
  children: React.ReactNode;
}

export const PermissionGuard: React.FC<PermissionGuardProps> = ({
  permission,
  fallback = null,
  children
}) => {
  const { hasPermission } = usePermissions();
  
  const isAllowed = Array.isArray(permission)
    ? permission.some(p => hasPermission(p))
    : hasPermission(permission);
  
  return isAllowed ? <>{children}</> : <>{fallback}</>;
};

// Usage
<PermissionGuard permission="finance.capex.proposals.create">
  <Button onClick={createProposal}>Create Proposal</Button>
</PermissionGuard>

<PermissionGuard 
  permission={["finance.capex.proposals.approve", "finance.capex.proposals.reject"]}
  fallback={<Text>Approval actions not available</Text>}
>
  <ApprovalActions proposal={proposal} />
</PermissionGuard>
```

#### 2. Permission Hook

Hook for checking permissions in components:

```typescript
// usePermissions hook
export const usePermissions = () => {
  const [permissions, setPermissions] = useState<Set<string>>(new Set());
  const [loading, setLoading] = useState(true);
  const { user } = useAuth();
  
  useEffect(() => {
    if (user) {
      fetchUserPermissions(user.id)
        .then(perms => setPermissions(new Set(perms)))
        .finally(() => setLoading(false));
    }
  }, [user]);
  
  const hasPermission = useCallback((permission: string): boolean => {
    // Check exact match
    if (permissions.has(permission)) return true;
    
    // Check wildcards
    const parts = permission.split('.');
    for (let i = parts.length; i > 0; i--) {
      const wildcard = [...parts.slice(0, i - 1), '*'].join('.');
      if (permissions.has(wildcard)) return true;
    }
    
    return false;
  }, [permissions]);
  
  const hasAnyPermission = useCallback((perms: string[]): boolean => {
    return perms.some(p => hasPermission(p));
  }, [hasPermission]);
  
  const hasAllPermissions = useCallback((perms: string[]): boolean => {
    return perms.every(p => hasPermission(p));
  }, [hasPermission]);
  
  return {
    permissions,
    loading,
    hasPermission,
    hasAnyPermission,
    hasAllPermissions
  };
};
```

---

## Security Model

### Defense in Depth

The RBAC system implements multiple layers of security:

1. **Authentication Layer**
   - JWT token validation
   - Session management
   - Multi-factor authentication support

2. **Authorization Layer**
   - Permission evaluation
   - Role-based checks
   - Resource-based access control

3. **Policy Layer**
   - Attribute-based policies
   - Time-based restrictions
   - Conditional access

4. **Audit Layer**
   - Complete audit trail
   - Tamper-proof logging
   - Real-time monitoring

### Security Principles

#### Principle of Least Privilege
Users are granted only the minimum permissions necessary for their role.

```python
class LeastPrivilegeEnforcer:
    """Enforces least privilege principle."""
    
    async def validate_permission_request(
        self,
        user_id: UUID,
        requested_permissions: List[str],
        justification: str
    ) -> ValidationResult:
        """Validate permission request against least privilege."""
        
        current_permissions = await self.get_user_permissions(user_id)
        user_profile = await self.get_user_profile(user_id)
        
        # Check if permissions align with user's role
        role_appropriate = await self.check_role_alignment(
            user_profile.job_title,
            user_profile.department,
            requested_permissions
        )
        
        if not role_appropriate:
            return ValidationResult(
                approved=False,
                reason="Permissions not appropriate for user role",
                suggestions=self.suggest_appropriate_permissions(user_profile)
            )
        
        # Check for permission creep
        if self.detect_permission_creep(current_permissions, requested_permissions):
            return ValidationResult(
                approved=False,
                reason="Potential permission creep detected",
                requires_review=True
            )
        
        return ValidationResult(approved=True)
```

#### Separation of Duties
Critical operations require multiple approvals.

```python
class SeparationOfDuties:
    """Enforces separation of duties for critical operations."""
    
    CONFLICTING_PERMISSIONS = [
        ("finance.payments.create", "finance.payments.approve"),
        ("finance.budgets.allocate", "finance.budgets.audit"),
        ("users.create", "users.audit")
    ]
    
    async def check_conflicts(
        self,
        user_id: UUID,
        new_permissions: List[str]
    ) -> List[Conflict]:
        """Check for separation of duties conflicts."""
        
        current_permissions = await self.get_user_permissions(user_id)
        all_permissions = current_permissions.union(set(new_permissions))
        
        conflicts = []
        for perm1, perm2 in self.CONFLICTING_PERMISSIONS:
            if perm1 in all_permissions and perm2 in all_permissions:
                conflicts.append(Conflict(
                    permissions=(perm1, perm2),
                    severity="HIGH",
                    description=f"User cannot have both {perm1} and {perm2}"
                ))
        
        return conflicts
```

#### Zero Trust Architecture
Never trust, always verify.

```python
class ZeroTrustVerifier:
    """Implements zero trust verification."""
    
    async def verify_request(
        self,
        request: PermissionRequest
    ) -> VerificationResult:
        """Verify every aspect of the request."""
        
        # Verify principal identity
        if not await self.verify_principal(request.principal):
            return VerificationResult(verified=False, reason="Invalid principal")
        
        # Verify session validity
        if not await self.verify_session(request.session_id):
            return VerificationResult(verified=False, reason="Invalid session")
        
        # Verify request origin
        if not await self.verify_origin(request.origin_ip, request.user_agent):
            return VerificationResult(verified=False, reason="Suspicious origin")
        
        # Verify device trust
        if not await self.verify_device(request.device_id):
            return VerificationResult(verified=False, reason="Untrusted device")
        
        # Verify context consistency
        if not await self.verify_context(request.context):
            return VerificationResult(verified=False, reason="Inconsistent context")
        
        return VerificationResult(verified=True)
```

### Audit Trail

Complete audit logging for all RBAC operations:

```python
class RBACAuditLogger:
    """Comprehensive audit logging for RBAC operations."""
    
    async def log_permission_check(
        self,
        request: PermissionRequest,
        decision: Decision,
        duration_ms: float
    ):
        """Log permission check with full context."""
        
        audit_entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "event_type": "PERMISSION_CHECK",
            "principal": {
                "type": request.principal.type,
                "id": str(request.principal.id),
                "ip_address": request.context.ip_address,
                "user_agent": request.context.user_agent
            },
            "permission": request.permission,
            "resource": {
                "type": request.resource.type if request.resource else None,
                "id": str(request.resource.id) if request.resource else None
            },
            "decision": {
                "allowed": decision.allowed,
                "reason": decision.reason,
                "policies_evaluated": len(decision.policy_results)
            },
            "performance": {
                "duration_ms": duration_ms,
                "cache_hit": decision.from_cache
            },
            "context": {
                "account_id": str(request.context.account_id),
                "workspace_id": str(request.context.workspace_id),
                "session_id": request.context.session_id,
                "request_id": request.context.request_id
            }
        }
        
        # Write to multiple destinations
        await asyncio.gather(
            self.write_to_database(audit_entry),
            self.write_to_elasticsearch(audit_entry),
            self.write_to_siem(audit_entry)
        )
    
    async def log_role_assignment(
        self,
        assignment: RoleAssignment,
        assigned_by: UUID,
        reason: str
    ):
        """Log role assignment changes."""
        
        audit_entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "event_type": "ROLE_ASSIGNMENT",
            "actor": str(assigned_by),
            "target_user": str(assignment.principal_id),
            "role": {
                "id": str(assignment.role_id),
                "name": assignment.role.name,
                "permissions_count": len(assignment.role.permissions)
            },
            "scope": {
                "type": assignment.scope_type,
                "id": str(assignment.scope_id) if assignment.scope_id else None
            },
            "metadata": {
                "reason": reason,
                "expires_at": assignment.expires_at.isoformat() if assignment.expires_at else None,
                "conditions": assignment.conditions
            }
        }
        
        await self.write_audit_entry(audit_entry)
```

---

## Performance Optimization

### Caching Strategy

Multi-layer caching for optimal performance:

```python
class PermissionCache:
    """Multi-layer caching system for permissions."""
    
    def __init__(self):
        # L1: Process memory cache (microseconds)
        self.memory_cache = LRUCache(max_size=10000)
        
        # L2: Redis cache (milliseconds)
        self.redis_cache = RedisCache(
            host="localhost",
            ttl=300,  # 5 minutes
            namespace="rbac:permissions"
        )
        
        # L3: Compiled permissions in PostgreSQL
        self.compiled_cache = CompiledPermissionStore()
    
    async def get_permissions(
        self,
        user_id: UUID,
        context: CacheContext
    ) -> Optional[Set[str]]:
        """Get permissions with cache fallthrough."""
        
        cache_key = self.build_cache_key(user_id, context)
        
        # Check L1 (memory)
        if permissions := self.memory_cache.get(cache_key):
            return permissions
        
        # Check L2 (Redis)
        if permissions := await self.redis_cache.get(cache_key):
            self.memory_cache.set(cache_key, permissions)
            return permissions
        
        # Check L3 (compiled)
        if compiled := await self.compiled_cache.get(user_id, context):
            permissions = compiled.expand()
            await self.redis_cache.set(cache_key, permissions)
            self.memory_cache.set(cache_key, permissions)
            return permissions
        
        # Cache miss - compute permissions
        permissions = await self.compute_permissions(user_id, context)
        
        # Update all cache layers
        await self.update_caches(cache_key, user_id, context, permissions)
        
        return permissions
```

### Permission Compilation

Pre-compute permissions for fast retrieval:

```python
class PermissionCompiler:
    """Compiles and optimizes permission sets."""
    
    async def compile_user_permissions(
        self,
        user_id: UUID,
        context: CompilationContext
    ) -> CompiledPermissions:
        """Compile user permissions for fast evaluation."""
        
        # Get all user roles
        roles = await self.get_user_roles(user_id, context)
        
        # Collect permissions from all roles
        permission_set = set()
        permission_sources = {}
        
        for role in roles:
            for permission in role.permissions:
                permission_set.add(permission)
                permission_sources.setdefault(permission, []).append(role.name)
        
        # Optimize permission set
        optimized = self.optimize_permissions(permission_set)
        
        # Build trie for efficient wildcard matching
        permission_trie = self.build_permission_trie(optimized)
        
        # Create compiled object
        compiled = CompiledPermissions(
            user_id=user_id,
            permissions=optimized,
            sources=permission_sources,
            trie=permission_trie,
            compiled_at=datetime.utcnow(),
            context=context
        )
        
        # Store in database
        await self.store_compiled(compiled)
        
        return compiled
    
    def optimize_permissions(self, permissions: Set[str]) -> Set[str]:
        """Optimize permission set by removing redundancies."""
        
        optimized = set()
        sorted_perms = sorted(permissions)
        
        for perm in sorted_perms:
            # Check if covered by wildcard
            if not self.is_covered_by_wildcard(perm, optimized):
                optimized.add(perm)
        
        return optimized
```

### Batch Operations

Efficient batch permission checking:

```python
class BatchPermissionEvaluator:
    """Handles batch permission operations efficiently."""
    
    async def check_permissions_batch(
        self,
        requests: List[PermissionRequest]
    ) -> Dict[str, Decision]:
        """Check multiple permissions in one operation."""
        
        # Group by user for efficient caching
        by_user = {}
        for request in requests:
            by_user.setdefault(request.principal.id, []).append(request)
        
        # Process each user's permissions
        results = {}
        
        # Use asyncio.gather for parallel processing
        user_results = await asyncio.gather(*[
            self.check_user_permissions(user_id, user_requests)
            for user_id, user_requests in by_user.items()
        ])
        
        # Flatten results
        for user_result in user_results:
            results.update(user_result)
        
        return results
    
    async def check_user_permissions(
        self,
        user_id: UUID,
        requests: List[PermissionRequest]
    ) -> Dict[str, Decision]:
        """Check permissions for a single user."""
        
        # Get compiled permissions once
        compiled = await self.get_compiled_permissions(user_id)
        
        # Evaluate each request
        results = {}
        for request in requests:
            decision = self.evaluate_with_compiled(
                compiled,
                request.permission,
                request.resource,
                request.context
            )
            results[request.id] = decision
        
        return results
```

---

## Migration Strategy

### Phase 1: Current State Enhancement
*Timeline: 2-4 weeks*

1. **Extend Existing Services**
   - Add missing CRUD operations to RoleService
   - Extend PermissionService with management capabilities
   - Create UserRoleService for assignments

2. **Add Permission Registry**
   - Implement in-memory registry
   - Add permission discovery
   - Service registration hooks

3. **Implement Basic Caching**
   - Add Redis cache layer
   - Implement cache invalidation
   - Basic permission compilation

### Phase 2: Modularization
*Timeline: 3-4 weeks*

1. **Extract RBAC Module**
   - Create standalone RBAC package
   - Define clear interfaces
   - Implement dependency injection

2. **Add Advanced Features**
   - Policy engine
   - Delegation support
   - Temporal permissions

3. **Enhance Performance**
   - Implement permission trie
   - Add batch operations
   - Optimize database queries

### Phase 3: Microservice Extraction
*Timeline: 4-6 weeks*

1. **Create RBAC Service**
   - Extract to separate service
   - Implement gRPC interface
   - Add REST/GraphQL APIs

2. **Service Discovery**
   - Implement service registry
   - Add health checks
   - Circuit breaker patterns

3. **Backward Compatibility**
   - Maintain library interface
   - Gradual migration path
   - Feature flags for rollout

### Phase 4: Advanced Features
*Timeline: Ongoing*

1. **Federation Support**
   - Multi-region deployment
   - Cross-region replication
   - Edge authorization

2. **Machine Learning**
   - Anomaly detection
   - Permission recommendations
   - Usage pattern analysis

3. **Advanced Analytics**
   - Permission usage dashboards
   - Compliance reports
   - Security insights

---

## Implementation Guide

### Step 1: Setup Project Structure

```bash
# RBAC service structure
synteraiq-rbac/
├── src/
│   ├── api/
│   │   ├── rest/
│   │   │   ├── permissions.py
│   │   │   ├── roles.py
│   │   │   ├── assignments.py
│   │   │   └── evaluation.py
│   │   ├── grpc/
│   │   │   ├── rbac_service.py
│   │   │   └── proto/
│   │   └── graphql/
│   │       ├── schema.py
│   │       └── resolvers.py
│   ├── core/
│   │   ├── registry/
│   │   │   ├── permission_registry.py
│   │   │   └── discovery.py
│   │   ├── evaluator/
│   │   │   ├── permission_evaluator.py
│   │   │   ├── policy_engine.py
│   │   │   └── context_builder.py
│   │   ├── cache/
│   │   │   ├── cache_manager.py
│   │   │   ├── redis_cache.py
│   │   │   └── memory_cache.py
│   │   └── audit/
│   │       ├── audit_logger.py
│   │       └── audit_queries.py
│   ├── services/
│   │   ├── permission_service.py
│   │   ├── role_service.py
│   │   ├── assignment_service.py
│   │   └── analytics_service.py
│   ├── models/
│   │   ├── entities.py
│   │   ├── requests.py
│   │   └── responses.py
│   └── utils/
│       ├── validators.py
│       ├── converters.py
│       └── helpers.py
├── tests/
│   ├── unit/
│   ├── integration/
│   └── e2e/
├── migrations/
├── docker/
├── k8s/
└── docs/
```

### Step 2: Implement Core Services

Start with the essential services:

```python
# permission_service.py
class EnhancedPermissionService(BaseService):
    """Extended permission service with full management capabilities."""
    
    def __init__(self, session: AsyncSession):
        super().__init__(session)
        self.registry = PermissionRegistry()
        self.evaluator = PermissionEvaluator()
        self.cache = PermissionCache()
        
    async def create_permission(
        self,
        key: str,
        description: str,
        level: PermissionLevel,
        category: str,
        metadata: Dict[str, Any] = None
    ) -> ServiceResult[Permission]:
        """Create a new permission."""
        
        # Validate permission key format
        if not self.validate_permission_key(key):
            return ServiceResult.error_result(
                message=f"Invalid permission key format: {key}",
                errors=["Permission key must match pattern: level.category.resource.action"]
            )
        
        # Check for duplicates
        if await self.registry.exists(key):
            return ServiceResult.error_result(
                message=f"Permission already exists: {key}",
                errors=["DUPLICATE_PERMISSION"]
            )
        
        # Create permission
        permission = Permission(
            key=key,
            description=description,
            level=level,
            category=category,
            metadata=metadata or {},
            created_at=datetime.utcnow()
        )
        
        # Save to database
        await self.repository.create(permission)
        
        # Register in registry
        await self.registry.register(permission)
        
        # Invalidate caches
        await self.cache.invalidate_pattern(f"*{category}*")
        
        return ServiceResult.success_result(
            message=f"Permission created: {key}",
            data=permission
        )
```

### Step 3: Add Router Endpoints

Create comprehensive router endpoints:

```python
# rbac_router.py
from fastapi import APIRouter, Depends, HTTPException, Query, Body
from typing import List, Optional, Dict, Any

router = APIRouter(prefix="/api/v1/rbac", tags=["RBAC"])

# Permission endpoints
@router.get("/permissions")
async def list_permissions(
    level: Optional[PermissionLevel] = Query(None),
    category: Optional[str] = Query(None),
    service: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    """List available permissions with filtering."""
    
    # Check if user can view permissions
    if not await check_permission(current_user, "platform.rbac.permissions.read"):
        raise HTTPException(403, "Insufficient permissions")
    
    service = EnhancedPermissionService(session)
    result = await service.list_permissions(
        level=level,
        category=category,
        service=service,
        search=search,
        page=page,
        page_size=page_size
    )
    
    if not result.success:
        raise HTTPException(500, result.message)
    
    return result.data

@router.post("/permissions")
async def create_permission(
    data: Dict[str, Any] = Body(...),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    """Create a new permission."""
    
    # Check if user can create permissions
    if not await check_permission(current_user, "platform.rbac.permissions.create"):
        raise HTTPException(403, "Insufficient permissions")
    
    service = EnhancedPermissionService(session)
    result = await service.create_permission(**data)
    
    if not result.success:
        raise HTTPException(400, result.message)
    
    return result.data
```

### Step 4: Implement Testing

Comprehensive test coverage:

```python
# test_rbac.py
import pytest
from unittest.mock import Mock, AsyncMock

class TestPermissionEvaluator:
    @pytest.mark.asyncio
    async def test_simple_permission_check(self):
        """Test basic permission evaluation."""
        evaluator = PermissionEvaluator()
        
        # Setup test data
        user = User(id="123", roles=["admin"])
        permission = "platform.users.create"
        
        # Mock role permissions
        evaluator.get_role_permissions = AsyncMock(
            return_value=["platform.users.*"]
        )
        
        # Evaluate permission
        decision = await evaluator.evaluate(
            principal=Principal(type="user", id=user.id),
            permission=permission
        )
        
        assert decision.allowed
        assert decision.reason == "Permission granted via wildcard"
    
    @pytest.mark.asyncio
    async def test_resource_based_permission(self):
        """Test resource-based permission check."""
        evaluator = PermissionEvaluator()
        
        # Setup test data
        user = User(id="123")
        resource = Resource(type="document", id="456", owner_id="123")
        
        # Evaluate permission
        decision = await evaluator.evaluate(
            principal=Principal(type="user", id=user.id),
            permission="documents.read",
            resource=resource,
            context=Context(check_ownership=True)
        )
        
        assert decision.allowed
        assert decision.reason == "Resource owner"
```

---

## Appendix

### A. Permission Naming Convention

```
Format: <level>.<category>.<resource>.<action>

Levels:
- system: Infrastructure and platform operations
- platform: Multi-tenant and account management
- domain: Business-specific features

Categories:
- infrastructure: System infrastructure
- security: Security operations
- accounts: Account management
- workspaces: Workspace operations
- users: User management
- rbac: RBAC management
- finance: Financial operations
- workflows: Workflow management
- analytics: Analytics and reporting

Resources:
- Plural form of the resource type
- e.g., users, roles, permissions, proposals

Actions:
- create: Create new resources
- read: View resources
- update: Modify resources
- delete: Remove resources
- approve: Approve requests
- reject: Reject requests
- export: Export data
- import: Import data
```

### B. Error Codes

```python
class RBACErrorCodes:
    # Permission errors (1xxx)
    PERMISSION_DENIED = "RBAC_1001"
    PERMISSION_NOT_FOUND = "RBAC_1002"
    INVALID_PERMISSION_KEY = "RBAC_1003"
    PERMISSION_CONFLICT = "RBAC_1004"
    
    # Role errors (2xxx)
    ROLE_NOT_FOUND = "RBAC_2001"
    ROLE_ALREADY_EXISTS = "RBAC_2002"
    ROLE_IN_USE = "RBAC_2003"
    INVALID_ROLE_ASSIGNMENT = "RBAC_2004"
    
    # Policy errors (3xxx)
    POLICY_EVALUATION_FAILED = "RBAC_3001"
    INVALID_POLICY = "RBAC_3002"
    POLICY_CONFLICT = "RBAC_3003"
    
    # System errors (9xxx)
    CACHE_ERROR = "RBAC_9001"
    DATABASE_ERROR = "RBAC_9002"
    SERVICE_UNAVAILABLE = "RBAC_9003"
```

### C. Monitoring Metrics

Key metrics to monitor:

```yaml
Permission Checks:
  - rbac_permission_checks_total: Total permission checks
  - rbac_permission_checks_duration: Check duration histogram
  - rbac_permission_denials_total: Total denials
  - rbac_cache_hit_ratio: Cache effectiveness

Role Management:
  - rbac_roles_total: Total roles in system
  - rbac_role_assignments_total: Total assignments
  - rbac_role_changes_total: Role modifications

System Health:
  - rbac_service_health: Service health status
  - rbac_database_connections: Database connection pool
  - rbac_cache_memory_usage: Cache memory consumption
  - rbac_api_request_rate: API request rate

Security:
  - rbac_suspicious_activity_total: Suspicious patterns detected
  - rbac_policy_violations_total: Policy violations
  - rbac_audit_events_total: Audit events generated
```

---

*Document Version: 1.0.0*  
*Last Updated: 2024*  
*Status: Draft*  
*Author: SynteraIQ Architecture Team*