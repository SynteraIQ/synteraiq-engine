# Minimal Autonomous Agents Design

**Date**: October 27, 2025
**Goal**: Design smart, minimal agents that can handle multiple operations autonomously

---

## 🎯 **Vision: Self-Configuring Agents**

Instead of creating 8+ specific agents, create **3-4 smart agents** that can:
- Auto-discover what to do based on inputs
- Call appropriate services/helpers
- Handle multiple operation types
- Be configured via inputs (not hardcoded)

**Like AWS Lambda**: One function, multiple triggers, configured via event data

---

## 🏗️ **Agent Design Patterns**

### **Pattern 1: Generic Entity Agent** (Recommended)

**One agent handles ALL entity operations**:
```python
class GenericEntityAgent(BaseAgent):
    """
    Autonomous agent for entity operations.

    Can handle:
    - validate: Validate entity
    - create: Create entity
    - update: Update entity (including status changes)
    - get: Retrieve entity
    - delete: Delete entity

    Self-configuring based on inputs.
    """

    SUPPORTED_OPERATIONS = {
        "validate": validate_entity,
        "create": create_entity,
        "update": update_entity,
        "update_status": update_entity_status,
        "get": get_entity,
        "delete": delete_entity
    }

    async def execute(self, input: AgentExecutionInput):
        operation = input.inputs.get("operation")  # "validate", "update_status", etc.
        entity_type = input.entity_type  # "CapExProposal", "CrossUtilizationRequest"
        entity_id = input.entity_id

        # Auto-discover service
        service = self._get_service_for_entity(entity_type)

        # Auto-discover method
        method = self.SUPPORTED_OPERATIONS.get(operation)

        if not method:
            return AgentExecutionResult(
                success=False,
                error=f"Unknown operation: {operation}"
            )

        # Execute
        result = await method(service, entity_id, input.inputs)

        return AgentExecutionResult(success=True, outputs=result)
```

**Usage in Workflow**:
```json
{
  "agent_type": "generic_entity_agent",
  "inputs": {
    "operation": "validate",
    "entity_type": "CapExProposal"
  }
}

{
  "agent_type": "generic_entity_agent",
  "inputs": {
    "operation": "update_status",
    "entity_type": "CapExProposal",
    "status": "approved"
  }
}
```

---

### **Pattern 2: Generic Workflow Agent**

**One agent handles workflow-specific operations**:
```python
class GenericWorkflowAgent(BaseAgent):
    """
    Autonomous agent for workflow operations.

    Can handle:
    - create_approval_request
    - create_crossutil_request
    - resolve_approvers
    - match_approval_matrix
    - check_budget
    - transfer_budget

    Self-configuring based on operation type.
    """

    OPERATIONS = {
        "create_approval_request": ApprovalService,
        "create_crossutil_request": CrossUtilizationService,
        "resolve_approvers": ApproverResolutionService,
        "match_approval_matrix": ApprovalMatrixService,
        "check_budget": BudgetCheckHelper,
        "transfer_budget": CrossUtilWorkflowHelper,
    }

    async def execute(self, input: AgentExecutionInput):
        operation = input.inputs.get("operation")

        # Get service class
        service_class = self.OPERATIONS.get(operation)

        # Instantiate and execute
        async with get_async_session_context() as session:
            service = service_class(session)
            result = await self._execute_operation(service, operation, input.inputs)

            return AgentExecutionResult(success=True, outputs=result)
```

---

### **Pattern 3: Smart Dispatcher Agent** (Most Autonomous)

**Agent figures out what to do based on context**:
```python
class SmartDispatcherAgent(BaseAgent):
    """
    Fully autonomous agent that determines:
    - Which service to call
    - Which method to call
    - What parameters to pass

    Based on:
    - Entity type
    - Operation requested
    - Input parameters
    """

    async def execute(self, input: AgentExecutionInput):
        # Auto-discover from input
        entity_type = input.entity_type
        operation = input.inputs.get("operation")

        # Build operation key
        operation_key = f"{entity_type}.{operation}"

        # Dispatch
        handler = OPERATION_HANDLERS.get(operation_key)

        if not handler:
            # Fallback: Try generic handler
            handler = GENERIC_HANDLERS.get(operation)

        if not handler:
            return AgentExecutionResult(
                success=False,
                error=f"No handler for {operation_key}"
            )

        # Execute with auto-parameter mapping
        result = await handler.execute(input)

        return result
```

---

## 🎨 **Recommended Design: 4 Minimal Agents**

### **Agent 1: EntityAgent** (Generic Entity Operations)
**Handles**: validate, create, update, get, delete ANY entity

**Operations**:
```
- validate_proposal
- mark_proposal_approved
- create_crossutil_request
- update_crossutil_status
```

**Implementation**:
```python
# Inputs define what to do
{
  "agent_type": "entity_agent",
  "inputs": {
    "operation": "update_status",
    "status": "approved"
  }
}
```

---

### **Agent 2: WorkflowAgent** (Workflow Operations)
**Handles**: Approval resolution, budget operations, cross-util logic

**Operations**:
```
- resolve_approvers
- match_approval_matrix
- check_budget
- transfer_budgets
- check_spg_needed
```

**Implementation**:
```python
{
  "agent_type": "workflow_agent",
  "inputs": {
    "operation": "resolve_approvers",
    "business_role_code": "HOD",
    "department_id": "{{entity.department_id}}"
  }
}
```

---

### **Agent 3: DataAgent** (Data Operations)
**Handles**: Save selections, fetch data, queries

**Operations**:
```
- save_selections
- fetch_projects
- get_budget_info
```

**Implementation**:
```python
{
  "agent_type": "data_agent",
  "inputs": {
    "operation": "save_selections",
    "data": "{{outputs.previous_step.selections}}"
  }
}
```

---

### **Agent 4: NotificationAgent** (Already Exists?)
**Handles**: Send notifications, emails, alerts

**Operations**:
```
- send_notification
- send_email
- send_escalation
```

---

## 🔧 **Implementation: EntityAgent (Example)**

```python
"""
Generic Entity Agent

Minimal autonomous agent that handles ANY entity operation.
Self-configuring based on inputs.
"""

from uuid import UUID
from typing import Optional, Dict, Any
import logging

from flow.agents.base_agent import BaseAgent
from flow.temporal.models import AgentExecutionInput, AgentExecutionResult
from core_platform.db.async_session import get_async_session_context

logger = logging.getLogger(__name__)


class EntityAgent(BaseAgent):
    """
    Minimal autonomous agent for entity operations.

    Supported operations:
    - validate: Validate entity exists and is in valid state
    - update_status: Update entity status
    - create: Create related entity
    - get: Get entity data

    Self-configures based on:
    - input.entity_type (CapExProposal, CrossUtilizationRequest, etc.)
    - input.inputs.operation (validate, update_status, etc.)
    """

    @property
    def agent_id(self) -> str:
        return "entity_agent"

    @property
    def name(self) -> str:
        return "Generic Entity Agent"

    @property
    def description(self) -> str:
        return "Autonomous agent for entity operations (validate, update, create, get)"

    @property
    def domain(self) -> str:
        return "core"

    @property
    def input_schema(self):
        return {
            "type": "object",
            "properties": {
                "operation": {
                    "type": "string",
                    "enum": ["validate", "update_status", "create", "get"],
                    "description": "Operation to perform"
                },
                "status": {
                    "type": "string",
                    "description": "New status (for update_status operation)"
                },
                "data": {
                    "type": "object",
                    "description": "Additional data for create/update"
                }
            },
            "required": ["operation"]
        }

    @property
    def output_schema(self):
        return {
            "type": "object",
            "properties": {
                "operation": {"type": "string"},
                "entity_type": {"type": "string"},
                "entity_id": {"type": "string"},
                "result": {"type": "object"}
            }
        }

    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        """
        Execute entity operation autonomously.

        Auto-discovers:
        - Which repository to use (based on entity_type)
        - Which operation to perform (based on inputs.operation)
        - What parameters to pass (from inputs)

        No hardcoding - fully data-driven!
        """
        try:
            operation = input.inputs.get("operation")
            entity_type = input.entity_type
            entity_id = input.entity_id

            logger.info(
                f"EntityAgent executing | "
                f"operation={operation} | "
                f"entity_type={entity_type} | "
                f"entity_id={entity_id}"
            )

            async with get_async_session_context() as session:
                # Auto-discover repository
                repo = self._get_repository(session, entity_type)

                if not repo:
                    return AgentExecutionResult(
                        success=False,
                        error=f"No repository found for entity type: {entity_type}"
                    )

                # Execute operation
                if operation == "validate":
                    result = await self._validate_entity(repo, entity_id)

                elif operation == "update_status":
                    new_status = input.inputs.get("status")
                    result = await self._update_status(repo, entity_id, new_status)

                elif operation == "get":
                    result = await self._get_entity(repo, entity_id)

                elif operation == "create":
                    data = input.inputs.get("data", {})
                    result = await self._create_entity(repo, data)

                else:
                    return AgentExecutionResult(
                        success=False,
                        error=f"Unknown operation: {operation}"
                    )

                return AgentExecutionResult(
                    success=True,
                    outputs={
                        "operation": operation,
                        "entity_type": entity_type,
                        "entity_id": str(entity_id) if entity_id else None,
                        "result": result
                    }
                )

        except Exception as e:
            logger.error(f"EntityAgent failed: {str(e)}", exc_info=True)
            return AgentExecutionResult(
                success=False,
                error=f"Entity operation failed: {str(e)}"
            )

    def _get_repository(self, session, entity_type: str):
        """Auto-discover repository based on entity type"""
        REPO_MAP = {
            "CapExProposal": "core_platform.repositories.finance.capex.capex_proposal.CapExProposalRepository",
            "CrossUtilizationRequest": "core_platform.repositories.finance.cross_utilization_request.CrossUtilizationRequestRepository",
            "ApprovalRequest": "core_platform.repositories.workflow.approval_request.ApprovalRequestRepository",
        }

        repo_path = REPO_MAP.get(entity_type)
        if not repo_path:
            return None

        # Dynamic import
        module_path, class_name = repo_path.rsplit(".", 1)
        module = __import__(module_path, fromlist=[class_name])
        repo_class = getattr(module, class_name)

        return repo_class(session)

    async def _validate_entity(self, repo, entity_id: UUID) -> dict:
        """Validate entity exists and is in valid state"""
        entity = await repo.get_by_id(entity_id)

        if not entity:
            raise ValueError(f"Entity {entity_id} not found")

        return {
            "valid": True,
            "entity_id": str(entity.id),
            "status": getattr(entity, 'status', 'unknown')
        }

    async def _update_status(self, repo, entity_id: UUID, new_status: str) -> dict:
        """Update entity status"""
        entity = await repo.get_by_id(entity_id)

        if not entity:
            raise ValueError(f"Entity {entity_id} not found")

        entity.status = new_status
        await repo.update(entity)
        await repo.session.commit()

        return {
            "updated": True,
            "entity_id": str(entity.id),
            "new_status": new_status
        }

    async def _get_entity(self, repo, entity_id: UUID) -> dict:
        """Get entity data"""
        entity = await repo.get_by_id(entity_id)

        if not entity:
            raise ValueError(f"Entity {entity_id} not found")

        # Return basic entity data
        return {
            "id": str(entity.id),
            "status": getattr(entity, 'status', None),
            "name": getattr(entity, 'name', None)
        }

    async def _create_entity(self, repo, data: dict) -> dict:
        """Create entity"""
        # This is more complex - needs entity-specific logic
        # Recommend using specific agents or services for creation
        raise NotImplementedError("Create operation should use specific service")
```

---

## 🎨 **Revised Agent Architecture**

### **4 Minimal Autonomous Agents**

| Agent | Purpose | Operations | Complexity |
|-------|---------|------------|------------|
| **EntityAgent** | Entity CRUD | validate, update_status, get | Low |
| **WorkflowAgent** | Workflow ops | resolve_approvers, match_matrix, check_budget | Medium |
| **DataAgent** | Data ops | save_data, fetch_list, query | Low |
| **NotificationAgent** | Notifications | send_notification, send_email | Low |

---

## 🔧 **EntityAgent - Complete Operations**

```python
OPERATIONS = {
    # Validation
    "validate": {
        "handler": validate_entity,
        "inputs": ["entity_type", "entity_id"],
        "outputs": ["valid", "status"]
    },

    # Status updates
    "update_status": {
        "handler": update_entity_status,
        "inputs": ["entity_type", "entity_id", "status"],
        "outputs": ["updated", "new_status"]
    },

    # Mark states
    "mark_approved": {
        "handler": mark_entity_approved,
        "inputs": ["entity_type", "entity_id", "approver_id"],
        "outputs": ["marked", "approved_at"]
    },

    "mark_rejected": {
        "handler": mark_entity_rejected,
        "inputs": ["entity_type", "entity_id", "rejector_id", "reason"],
        "outputs": ["marked", "rejection_reason"]
    }
}
```

---

## 🔧 **WorkflowAgent - Complete Operations**

```python
OPERATIONS = {
    # Approver resolution
    "resolve_approvers": {
        "service": ApproverResolutionService,
        "method": "resolve_approvers_for_role",
        "inputs": ["business_role_id", "business_role_code", "department_id"],
        "outputs": ["approvers"]
    },

    # Approval matrix
    "match_approval_matrix": {
        "service": ApprovalMatrixService,
        "method": "resolve_approval_chain",
        "inputs": ["account_id", "amount", "is_budgeted"],
        "outputs": ["chain", "levels"]
    },

    # Budget operations
    "check_budget": {
        "helper": BudgetCheckHelper,
        "method": "check_proposal_budget",
        "inputs": ["proposal_id"],
        "outputs": ["has_sufficient", "shortfall"]
    },

    "transfer_budgets": {
        "helper": CrossUtilWorkflowHelper,
        "method": "transfer_budgets",
        "inputs": ["request_id"],
        "outputs": ["total_transferred", "allocations_count"]
    },

    # SPG check
    "check_spg_needed": {
        "logic": "custom",
        "handler": check_if_spg_needed,
        "inputs": ["shortfall", "available_after_hod"],
        "outputs": ["spg_required", "reason"]
    }
}
```

---

## 🔧 **DataAgent - Complete Operations**

```python
OPERATIONS = {
    # Save operations
    "save_selections": {
        "handler": save_crossutil_selections,
        "inputs": ["request_id", "selections"],
        "outputs": ["saved", "count"]
    },

    # Fetch operations
    "fetch_projects": {
        "handler": fetch_projects_with_budget,
        "inputs": ["department_id", "fiscal_year"],
        "outputs": ["projects"]
    },

    # Create operations
    "create_crossutil_request": {
        "service": CrossUtilizationService,
        "method": "create_request",
        "inputs": ["proposal_id", "type", "requesting_department_id"],
        "outputs": ["request_id", "status"]
    }
}
```

---

## 📋 **Workflow Definitions - Simplified**

### **Before (8 specific agents)**:
```json
{"agent_type": "validate_proposal_agent"},
{"agent_type": "check_budget_agent"},
{"agent_type": "match_approval_matrix_agent"},
{"agent_type": "resolve_approvers_agent"},
{"agent_type": "mark_proposal_approved_agent"},
{"agent_type": "create_crossutil_request_agent"},
{"agent_type": "save_crossutil_selections_agent"},
{"agent_type": "check_spg_needed_agent"}
```

### **After (4 autonomous agents)**:
```json
{"agent_type": "entity_agent", "inputs": {"operation": "validate"}},
{"agent_type": "workflow_agent", "inputs": {"operation": "check_budget"}},
{"agent_type": "workflow_agent", "inputs": {"operation": "match_approval_matrix"}},
{"agent_type": "workflow_agent", "inputs": {"operation": "resolve_approvers"}},
{"agent_type": "entity_agent", "inputs": {"operation": "mark_approved"}},
{"agent_type": "data_agent", "inputs": {"operation": "create_crossutil_request"}},
{"agent_type": "data_agent", "inputs": {"operation": "save_selections"}},
{"agent_type": "workflow_agent", "inputs": {"operation": "check_spg_needed"}}
```

---

## 💡 **Benefits**

### **Developer Experience**
- ✅ Create 4 agents instead of 20+
- ✅ Add new operations without new agents
- ✅ Configuration-driven, not code-driven

### **Maintenance**
- ✅ Single place to update common logic
- ✅ Consistent error handling
- ✅ Consistent logging

### **Flexibility**
- ✅ Easy to add new entity types
- ✅ Easy to add new operations
- ✅ No code changes for new workflows

### **Scalability**
- ✅ Works for CapEx, HR, Procurement, Engineering
- ✅ Reusable across all playbooks
- ✅ Generic pattern

---

## 🎯 **Implementation Priority**

### **Phase 1: Critical (MVP) - 2 hours**

**1. EntityAgent** (1 hour)
- Operations: validate, update_status, mark_approved
- Handles: CapExProposal, CrossUtilizationRequest
- Pattern: Auto-discover repo, execute operation

**2. WorkflowAgent** (1 hour)
- Use existing enhanced agents as methods:
  - resolve_approvers → ResolveApproversAgent.execute()
  - check_budget → BudgetCheckAgent.execute()
  - transfer_budgets → BudgetTransferAgent.execute()
- Pattern: Dispatch to existing agents

### **Phase 2: Complete (Later) - 2 hours**

**3. DataAgent** (1 hour)
- Operations: save_selections, create_crossutil_request, fetch_projects
- Pattern: Call services directly

**4. NotificationAgent** (1 hour)
- Operations: send_notification, send_email, send_escalation
- Pattern: Use NotificationService

---

## 📝 **Recommended Approach**

### **Option A: Create 4 Autonomous Agents** (Recommended)
- More future-proof
- Easier to extend
- Cleaner workflow definitions
- **Time**: 4 hours

### **Option B: Create Specific Agents**
- Simpler to understand
- More explicit
- Traditional approach
- **Time**: 3 hours (but need 8+ agents)

### **Option C: Hybrid**
- Keep enhanced agents (Budget, Transfer, Resolver) ✅
- Create EntityAgent for CRUD operations
- Create DataAgent for data operations
- **Time**: 2 hours
- **Best of both worlds!**

---

## 🎯 **My Recommendation: Option C (Hybrid)**

**Keep what works**:
- ✅ BudgetCheckAgent (enhanced)
- ✅ BudgetTransferAgent (enhanced)
- ✅ ResolveApproversAgent (enhanced)

**Create minimal agents for**:
- EntityAgent → validate, update_status, mark_approved
- DataAgent → save_selections, create_crossutil_request

**Why**:
- Uses existing work
- Adds minimal autonomous agents only where needed
- Fast to implement (2 hours)
- Clean and maintainable

---

**Shall I implement Option C (Hybrid)?** Create EntityAgent and DataAgent while keeping the 3 enhanced agents we already built? 🚀

