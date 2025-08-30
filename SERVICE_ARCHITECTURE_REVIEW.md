# Service Architecture Review

## Current State Analysis

### Service Categories

1. **Core Services** (9 services)
   - Account, User, Workspace, Role, Permission, RBAC
   - Department, Membership
   - Authentication

2. **Finance/CapEx Services** (8 services)
   - Proposal Service
   - AOP (Annual Operating Plan) Services
   - Attachment/Autofill Services
   - Dashboard Service

3. **Workflow Services** (13 services)
   - Execution, Query, Approval
   - Definition, Template, Authoring
   - Audit, TAT, Matrix
   - Initialization, Submission

4. **Infrastructure Services** (7 services)
   - BaseService, ServiceFactory, ServiceRegistry
   - Token, Audit, Health Check, Chat

## Architecture Principles

### ✅ GOOD Patterns (To Keep)

1. **BaseService Abstract Class**
   - Common functionality for all services
   - Consistent initialization
   - Rate limiting support
   - Audit integration

2. **Service Composition**
   - Services use other services (not repositories directly in many cases)
   - Example: ApprovalService uses WorkflowExecutionService

3. **Clean Dependencies**
   - Services depend on repositories
   - No direct database access
   - Transaction management at service layer

### ❌ PROBLEMS Identified

1. **Service Proliferation**
   - Too many workflow services (13!)
   - Overlapping responsibilities
   - Unclear boundaries

2. **Inconsistent Patterns**
   - Some services access entities directly
   - Some services duplicate logic
   - Mixed responsibility levels

3. **Missing Service Composition**
   - Services reimplementing logic instead of composing
   - Direct repository access when should use other services

## Proposed Service Architecture

### Core Services (Keep as-is, minimal API)

```python
# User Management
UserService         # User CRUD, profile management
RoleService         # Role management
PermissionService   # Permission checks
RbacService         # Role-based access control

# Organization
AccountService      # Account management
WorkspaceService    # Workspace management
DepartmentService   # Department management

# Authentication
AuthService         # Login, logout, token management
```

### Finance Services (Consolidate)

```python
# Proposal Management (MAIN SERVICE)
ProposalService:
    - create_proposal()
    - update_proposal()
    - submit_proposal()
    - get_proposal()
    - list_proposals()
    - Uses: WorkflowService, AOPService, AttachmentService

# AOP Management (SUPPORT SERVICE)
AOPService:
    - get_project()
    - list_projects()
    - upload_aop_data()
    - validate_budget()

# Attachment Management (SUPPORT SERVICE)
AttachmentService:
    - attach_file()
    - get_attachments()
    - process_for_autofill()
```

### Workflow Services (CONSOLIDATE HEAVILY)

```python
# Main Workflow Service (FACADE)
WorkflowService:
    - start_workflow()
    - get_workflow_status()
    - get_workflow_history()
    - Uses: ExecutionService, QueryService

# Execution Service (INTERNAL)
WorkflowExecutionService:
    - execute_step()
    - handle_decision()
    - process_timeout()

# Query Service (INTERNAL)
WorkflowQueryService:
    - get_pending_approvals()
    - get_workflow_metrics()
    - get_workflow_progress()

# Approval Service (BUSINESS LOGIC)
ApprovalService:
    - list_approvals()      # For UI
    - approve()             # Business action
    - reject()              # Business action
    - delegate()            # Business action
    - Uses: WorkflowService, ProposalService
```

## Refactoring Plan

### Phase 1: Service Consolidation

1. **Merge Workflow Services**
   - Combine 13 services into 4
   - Clear separation of concerns
   - Remove duplicate code

2. **Create Service Facades**
   - WorkflowService as main entry point
   - Hide internal complexity
   - Clean public API

### Phase 2: Dependency Cleanup

1. **Remove Direct Entity Access**
   - Services should use repositories
   - No raw SQL in services
   - Consistent data access patterns

2. **Service Composition**
   - Services use other services
   - No repository duplication
   - Clear dependency hierarchy

### Phase 3: API Minimization

1. **Reduce Public Methods**
   - Only expose what's needed
   - Internal methods marked private
   - Clear service contracts

2. **Standardize Response Formats**
   - Consistent return types
   - Use DTOs/dictionaries
   - No entity exposure

## Service Interaction Patterns

### Good Pattern Example:

```python
class ApprovalService:
    def __init__(self, session):
        self.session = session
        self.workflow_service = WorkflowService(session)
        self.proposal_service = ProposalService(session)
        
    async def list_approvals(self, user_id: UUID) -> List[Dict]:
        # Get proposals
        proposals = await self.proposal_service.list_user_proposals(user_id)
        
        # Enrich with workflow data
        for proposal in proposals:
            if proposal.workflow_run_id:
                workflow_data = await self.workflow_service.get_workflow_progress(
                    proposal.workflow_run_id
                )
                proposal.update(workflow_data)
        
        return proposals
```

### Service Layers:

```
┌─────────────────────────────────────┐
│         Router Layer                 │
│   (HTTP endpoints, auth, validation) │
└─────────────┬───────────────────────┘
              │
┌─────────────▼───────────────────────┐
│      Business Services              │
│  (ProposalService, ApprovalService) │
└─────────────┬───────────────────────┘
              │
┌─────────────▼───────────────────────┐
│      Support Services               │
│  (WorkflowService, AOPService)      │
└─────────────┬───────────────────────┘
              │
┌─────────────▼───────────────────────┐
│      Core Services                  │
│  (UserService, RbacService)         │
└─────────────┬───────────────────────┘
              │
┌─────────────▼───────────────────────┐
│      Repositories                   │
│  (Data access layer)                │
└─────────────┬───────────────────────┘
              │
┌─────────────▼───────────────────────┐
│      Database                       │
└─────────────────────────────────────┘
```

## Implementation Priority

1. **High Priority** (Do First)
   - Consolidate workflow services
   - Clean up ApprovalService
   - Remove service duplication

2. **Medium Priority**
   - Standardize service responses
   - Improve service composition
   - Add service facades

3. **Low Priority** (Can Wait)
   - Optimize performance
   - Add caching layer
   - Advanced features

## Success Metrics

- [ ] No service has more than 10 public methods
- [ ] All services inherit from BaseService
- [ ] No direct entity access in routers
- [ ] Clear service hierarchy
- [ ] Consistent response formats
- [ ] No duplicate business logic
- [ ] Services compose other services
- [ ] Clean dependency injection