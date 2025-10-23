<!-- b7c780cd-ad4a-444f-8aff-3072391a32e1 068e76f4-bd57-463b-9bb4-7478adca2c5d -->
# Proposal Workflow Integration Plan

## Overview

Implement complete proposal-workflow lifecycle: Draft proposals → Customize workflow in React Flow builder → Validate & finalize workflow → Submit proposal → Track approvals with notifications.

## Architecture Decisions (Confirmed)

- **Workflow Creation**: Frontend-only customization, create `WorkflowDefinition` on finalization (1b)
- **Workflow-Proposal**: Auto-linked when finalized, one workflow per proposal (2a)
- **Builder Scope**: Backend provides roles/users, frontend React Flow outputs JSON with assignments
- **Validation**: Schema validation before saving WorkflowDefinition

## File Changes Required

### 1. API Endpoints - Workflow Builder Support

**File: `api_gateway/routers/workflow/builder.py`** (NEW)

Create new router for workflow builder operations:

- `GET /workflows/builder/node-types` - Available node types (approval, notification, conditional, etc.)
- `GET /workflows/builder/agent-types` - Available agents for each node type
- `GET /workflows/builder/roles` - Available roles in workspace for assignment
- `GET /workflows/builder/users` - Available users in workspace for assignment
- `POST /workflows/builder/validate` - Validate workflow schema from React Flow JSON
- `GET /workflows/builder/templates` - Get workflow templates (budgeted/unbudgeted)

### 2. API Endpoints - Workflow Definition Management

**File: `api_gateway/routers/workflow/definition.py`** (MODIFY)

Add new endpoints:

- `POST /workflows/definitions/from-template` - Create draft workflow from template for proposal
- `PUT /workflows/definitions/{id}/finalize` - Finalize workflow (validates + sets to PUBLISHED)
- `GET /workflows/definitions/{id}/validation-status` - Check if workflow is ready for proposal submission

### 3. API Endpoints - Proposal Workflow Integration

**File: `api_gateway/routers/finance/capex/proposal.py`** (MODIFY - lines 708-790)

Enhance `submit_proposal` endpoint:

- Add validation to check workflow exists and is finalized
- Return clear error if workflow not ready
- Link proposal to workflow_definition_id

Add new endpoints:

- `GET /proposals/{id}/workflow` - Get workflow definition for proposal
- `POST /proposals/{id}/workflow/create-from-template` - Create workflow from template
- `GET /proposals/{id}/workflow/status` - Real-time workflow execution status

### 4. Backend Services - Workflow Builder Service

**File: `core_platform/services/workflow/builder_service.py`** (NEW)

Create service to support React Flow builder:

```python
class WorkflowBuilderService(BaseService):
    async def get_node_types(self) -> List[Dict]:
        """Return available node types with metadata for React Flow"""
        
    async def get_agent_types_for_node(self, node_type: str) -> List[Dict]:
        """Return available agents for a node type"""
        
    async def get_workspace_roles(self, workspace_id: UUID) -> List[Dict]:
        """Return roles available for assignment"""
        
    async def get_workspace_users(self, workspace_id: UUID) -> List[Dict]:
        """Return users available for assignment"""
        
    async def validate_workflow_schema(self, workflow_json: Dict) -> ServiceResult:
        """Validate React Flow JSON against workflow schema"""
        
    async def transform_react_flow_to_definition(self, react_flow_json: Dict) -> Dict:
        """Convert React Flow JSON to WorkflowDefinition format"""
```

### 5. Backend Services - Workflow Authoring Enhancement

**File: `core_platform/services/workflow/authoring/authoring_service.py`** (MODIFY)

Add methods:

- `create_from_template(template_id, proposal_id)` - Clone template for proposal
- `finalize_workflow(workflow_id)` - Validate and publish workflow
- `validate_for_submission(workflow_id)` - Check if ready for proposal submission

### 6. Backend Services - Proposal Service Enhancement

**File: `core_platform/services/finance/capex/proposal_service.py`** (MODIFY - lines 1260-1480)

Enhance `submit_proposal` method:

```python
# Add before submission
workflow_valid = await self._validate_proposal_workflow(proposal_id)
if not workflow_valid:
    return ServiceResult.error_result(
        message="Cannot submit proposal without finalized workflow",
        errors=["WORKFLOW_NOT_READY"]
    )
```

Add new method:

```python
async def _validate_proposal_workflow(self, proposal_id: UUID) -> bool:
    """Check if proposal has valid workflow for submission"""
```

### 7. Database Schema - Link Proposal to Workflow Definition

**File: `core_platform/entities/finance/capex/capex_proposal.py`** (MODIFY)

Add field:

```python
workflow_definition_id: Optional[UUID] = Field(None, foreign_key="workflow_definitions.id")
```

**File: `alembic/versions/add_proposal_workflow_link.py`** (NEW)

Create migration to add `workflow_definition_id` column to `capex_proposals` table.

### 8. Workflow Templates Seed Data

**File: `scripts/seed_workflow_templates.py`** (NEW)

Create seed script for default templates:

- Budgeted Approval Template (3-level approval: Manager → Director → Executive)
- Unbudgeted Approval Template (2-level approval: Manager → Executive)

Templates stored in `workflow_definitions` table with `is_template=True` flag.

### 9. Validators - Workflow Schema Validation

**File: `api_gateway/validators/workflow/schema_validator.py`** (NEW)

Create validator for React Flow workflow JSON:

- Validate node structure
- Check for orphaned nodes
- Validate role assignments
- Check for cycles
- Ensure start/end nodes exist

### 10. Frontend Data Models

**File: `api_gateway/contracts/workflow/builder_contracts.py`** (NEW)

Define response contracts:

```python
class NodeTypeResponse:
    """Available node type for React Flow palette"""
    
class AgentTypeResponse:
    """Agent configuration for node"""
    
class WorkspaceRoleResponse:
    """Role available for assignment"""
    
class WorkspaceUserResponse:
    """User available for assignment"""
    
class ValidationResponse:
    """Workflow validation result"""
```

## API Flow Summary

### Phase 1: Proposal Creation (Draft)

```
POST /proposals
→ Create proposal in "draft" status
→ No workflow yet, user can edit proposal freely
```

### Phase 2: Workflow Builder

```
# User opens workflow builder in frontend
GET /workflows/builder/templates?category=budgeted
→ Returns template JSON for React Flow

GET /workflows/builder/node-types
→ Returns [{type: "approval", label: "Approval Node", ...}, ...]

GET /workflows/builder/roles
→ Returns [{id: "uuid", name: "Manager", ...}, ...]

GET /workflows/builder/users  
→ Returns [{id: "uuid", name: "John Doe", email: "...", ...}, ...]
```

### Phase 3: Workflow Validation & Finalization

```
# User customizes workflow in React Flow
POST /workflows/builder/validate
Body: {react_flow_json: {...}}
→ Returns {valid: true, errors: []}

# User finalizes workflow
POST /workflows/definitions/from-template
Body: {
  template_id: "uuid",
  proposal_id: "uuid", 
  react_flow_json: {...}
}
→ Creates WorkflowDefinition in PUBLISHED status
→ Links to proposal

PUT /workflows/definitions/{id}/finalize
→ Final validation + publish
```

### Phase 4: Proposal Submission

```
POST /proposals/{id}/submit
→ Validates workflow is finalized
→ Changes proposal status to "pending_approval"
→ Starts workflow execution via Temporal
→ Creates WorkflowRun record

# Real-time status
GET /proposals/{id}/workflow/status
→ Returns current step, progress, approval status
```

### Phase 5: Approval Processing

```
# Approver receives notification
GET /workflows/runs/{run_id}/pending-approvals
→ Returns steps awaiting approval

POST /workflows/runs/{run_id}/steps/{step_id}/approve
Body: {decision: "approved", comments: "..."}
→ Sends Temporal signal
→ Workflow progresses
→ Notifications sent

# Track progress
GET /proposals/{id}/workflow-status (existing endpoint - line 1114)
→ Enhanced with approval history
```

## Workflow Schema Validation Rules

1. **Structure Validation**:

   - Must have exactly one START node
   - Must have exactly one END node
   - All nodes must be reachable from START
   - No cycles (approval workflows are DAGs)

2. **Approval Node Validation**:

   - Must have at least one role OR user assigned
   - Timeout must be > 0
   - Valid notification settings

3. **Edge Validation**:

   - All edges must connect valid nodes
   - No dangling edges
   - Conditional edges must have valid rule expressions

4. **Role/User Validation**:

   - All assigned roles must exist in workspace
   - All assigned users must be active

## Example React Flow JSON Structure

```json
{
  "nodes": [
    {
      "id": "start_1",
      "type": "start",
      "position": {"x": 100, "y": 100},
      "data": {"label": "Start"}
    },
    {
      "id": "approval_1",
      "type": "approval",
      "position": {"x": 300, "y": 100},
      "data": {
        "label": "Manager Approval",
        "agent_type": "approval",
        "inputs": {
          "assigned_roles": ["manager_role_uuid"],
          "assigned_users": [],
          "timeout_hours": 72,
          "notify_via": ["email", "in_app"]
        }
      }
    },
    {
      "id": "end_1",
      "type": "end",
      "position": {"x": 500, "y": 100},
      "data": {"label": "Complete"}
    }
  ],
  "edges": [
    {"id": "e1", "source": "start_1", "target": "approval_1"},
    {"id": "e2", "source": "approval_1", "target": "end_1"}
  ]
}
```

## Success Criteria

1. ✓ User can create proposal in draft without workflow
2. ✓ User receives node types, roles, and users for React Flow builder
3. ✓ User can validate workflow schema before saving
4. ✓ User cannot submit proposal without finalized workflow
5. ✓ Workflow starts automatically on proposal submission
6. ✓ Approvers receive notifications (in-app + email)
7. ✓ Approval signals update workflow state in real-time
8. ✓ Proposal status reflects workflow progress

## Testing Strategy

1. **Unit Tests**: Workflow schema validation logic
2. **Integration Tests**: Proposal-workflow linking and validation
3. **E2E Test**: Full flow from draft proposal → workflow builder → submission → approvals (extend existing `test_three_approval_workflow_e2e.py`)

### To-dos

- [ ] Create workflow builder API endpoints (node types, roles, users, validation)
- [ ] Add workflow definition finalization and template cloning endpoints
- [ ] Add workflow_definition_id to proposals and validation logic
- [ ] Implement WorkflowBuilderService with React Flow support
- [ ] Create workflow schema validator for React Flow JSON
- [ ] Create seed script for budgeted/unbudgeted workflow templates
- [ ] Define API contracts for builder responses
- [ ] Create database migration for proposal-workflow link
- [ ] Extend E2E test to include workflow builder flow