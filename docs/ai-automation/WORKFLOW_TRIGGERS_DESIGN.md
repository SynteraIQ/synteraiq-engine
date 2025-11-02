# Workflow Triggers Design (GitHub-Style)

**Date**: October 26, 2025
**Inspiration**: GitHub Actions triggers (on push, on PR, on issue, etc.)

---

## 🎯 **Vision: Event-Driven Workflow Automation**

Just like GitHub Actions start automatically when you push code, our workflows should start automatically when business events happen.

```yaml
# GitHub Actions Style
on:
  push:
    branches: [main]
  pull_request:
    types: [opened, synchronize]

# Our Style
on:
  proposal.submitted:
    conditions:
      - amount > 100000
      - department: Marketing
  proposal.saved_as_draft:
    conditions:
      - budget_status: unbudgeted
```

---

## 🏗️ **Architecture Design**

### **Option A: Database Triggers (PostgreSQL)**
```sql
-- Database-level trigger
CREATE TRIGGER auto_start_workflow_on_proposal_submit
AFTER UPDATE ON capex_proposals
FOR EACH ROW
WHEN (NEW.status = 'submitted' AND OLD.status = 'draft')
EXECUTE FUNCTION start_approval_workflow();
```

**Pros**: Fast, automatic, database-enforced
**Cons**: Logic in DB, hard to test, limited flexibility

### **Option B: Event Emitter Pattern (Recommended)**
```python
# In ProposalService.submit_proposal()
proposal.status = "submitted"
await proposal_repo.update(proposal)

# Emit event
await event_emitter.emit(
    event_type="proposal.submitted",
    entity_type="CapExProposal",
    entity_id=proposal.id,
    entity_data=proposal,
    account_id=proposal.account_id,
    workspace_id=proposal.workspace_id
)

# Trigger system listens
# If matching trigger found → Start workflow
```

**Pros**: Testable, flexible, clean code
**Cons**: Requires event system

### **Option C: Direct Service Call (Simplest)**
```python
# In ProposalService.submit_proposal()
proposal.status = "submitted"
await proposal_repo.update(proposal)

# Directly start workflow
workflow_trigger = WorkflowTriggerService(session)
await workflow_trigger.trigger_on_event(
    event="proposal.submitted",
    entity=proposal
)
```

**Pros**: Simple, KISS, direct
**Cons**: Tight coupling

---

## 💡 **Recommended: Hybrid Approach**

Combine **Option B** (events) + **Option C** (direct) for flexibility:

```python
# Option 1: Event-driven (for complex triggers)
@event_listener("proposal.submitted")
async def on_proposal_submitted(event):
    await WorkflowTriggerService.evaluate_and_start(event)

# Option 2: Direct (for simple cases)
await workflow_trigger.start_workflow_for_proposal(proposal_id)
```

---

## 📋 **Trigger Configuration Design**

### **Database Schema**

```sql
-- Workflow triggers (like GitHub Actions .yml files)
CREATE TABLE workflow_triggers (
    id UUID PRIMARY KEY,
    account_id UUID NOT NULL,
    workspace_id UUID,  -- NULL = account-level
    playbook_id UUID,   -- NULL = applies to all playbooks

    -- Trigger identification
    name VARCHAR(255) NOT NULL,
    description TEXT,
    is_active BOOLEAN DEFAULT TRUE,

    -- Event configuration
    event_type VARCHAR(100) NOT NULL,  -- "proposal.submitted", "proposal.saved_as_draft"
    entity_type VARCHAR(100) NOT NULL, -- "CapExProposal"

    -- Conditions (JSON)
    conditions JSONB,  -- {"amount": {"gte": 100000}, "department": {"eq": "Marketing"}}

    -- Action: Which workflow to start
    workflow_definition_id UUID NOT NULL REFERENCES workflow_definitions(id),

    -- Priority (if multiple triggers match)
    priority INTEGER DEFAULT 0,

    -- Metadata
    created_by UUID,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),

    CONSTRAINT unique_trigger_per_event UNIQUE (account_id, event_type, entity_type, name)
);

-- Trigger execution history
CREATE TABLE workflow_trigger_executions (
    id UUID PRIMARY KEY,
    trigger_id UUID REFERENCES workflow_triggers(id),
    event_type VARCHAR(100),
    entity_type VARCHAR(100),
    entity_id UUID,

    -- Result
    workflow_run_id UUID,  -- NULL if conditions didn't match
    matched BOOLEAN,
    started BOOLEAN,

    -- Timing
    evaluated_at TIMESTAMP DEFAULT NOW(),

    -- Debugging
    evaluation_details JSONB  -- {"conditions_met": true, "condition_results": [...]}
);
```

---

## 🎨 **Trigger Examples**

### **Example 1: Auto-start approval for high-value proposals**
```json
{
  "name": "High Value Proposal Approval",
  "event_type": "proposal.submitted",
  "entity_type": "CapExProposal",
  "conditions": {
    "amount": {"gte": 500000},  // >= ₹5L
    "budget_status": {"in": ["budgeted", "unbudgeted"]}
  },
  "workflow_definition_id": "capex_approval_standard_v1"
}
```

### **Example 2: Auto-start cross-util for unbudgeted**
```json
{
  "name": "Unbudgeted Proposal - Cross-Util Required",
  "event_type": "proposal.submitted",
  "entity_type": "CapExProposal",
  "conditions": {
    "budget_status": {"eq": "unbudgeted"}
  },
  "workflow_definition_id": "capex_with_crossutil_v1"
}
```

### **Example 3: Department-specific workflow**
```json
{
  "name": "IT Department - Special Approval Flow",
  "event_type": "proposal.submitted",
  "entity_type": "CapExProposal",
  "conditions": {
    "department_name": {"eq": "IT"},
    "amount": {"gte": 100000}
  },
  "workflow_definition_id": "it_dept_approval_v1",
  "priority": 10  // Higher priority than generic triggers
}
```

### **Example 4: Save draft - auto-validate**
```json
{
  "name": "Draft Validation Workflow",
  "event_type": "proposal.saved_as_draft",
  "entity_type": "CapExProposal",
  "conditions": {},  // Always trigger
  "workflow_definition_id": "proposal_validation_v1"
}
```

---

## 🔧 **Service Implementation**

### **WorkflowTriggerService**

```python
class WorkflowTriggerService(BaseService):
    """
    Service for managing and evaluating workflow triggers.

    Responsibilities:
    - Evaluate triggers on events
    - Match conditions
    - Start workflows automatically
    - Track execution history
    """

    def __init__(self, session: AsyncSession):
        super().__init__(session)
        self.trigger_repo = WorkflowTriggerRepository(session)
        self.workflow_executor = WorkflowExecutor(session)

    async def evaluate_and_start(
        self,
        event_type: str,
        entity_type: str,
        entity_id: UUID,
        entity_data: Dict[str, Any],
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        playbook_id: Optional[UUID] = None
    ) -> List[UUID]:
        """
        Evaluate triggers and start matching workflows.

        GitHub Actions equivalent:
        - Reads all .github/workflows/*.yml files
        - Checks which ones match the event
        - Runs matching workflows

        Our equivalent:
        - Reads all workflow_triggers for account
        - Checks which ones match the event + conditions
        - Starts matching workflows

        Returns:
            List of started workflow_run_ids
        """
        logger.info(
            f"Evaluating triggers | "
            f"event={event_type} | "
            f"entity={entity_type}:{entity_id}"
        )

        # 1. Get all active triggers for this event
        triggers = await self.trigger_repo.find_by_event(
            account_id=account_id,
            event_type=event_type,
            entity_type=entity_type,
            workspace_id=workspace_id,
            playbook_id=playbook_id,
            is_active=True
        )

        if not triggers:
            logger.info("No triggers found for this event")
            return []

        logger.info(f"Found {len(triggers)} potential trigger(s)")

        # 2. Evaluate each trigger's conditions
        matched_triggers = []

        for trigger in triggers:
            is_match = await self._evaluate_conditions(
                trigger.conditions,
                entity_data
            )

            if is_match:
                matched_triggers.append(trigger)
                logger.info(f"✅ Trigger matched: {trigger.name}")
            else:
                logger.debug(f"⊗ Trigger not matched: {trigger.name}")

        if not matched_triggers:
            logger.info("No triggers matched conditions")
            return []

        # 3. Sort by priority (highest first)
        matched_triggers.sort(key=lambda t: t.priority, reverse=True)

        # 4. Start workflows for matched triggers
        started_workflows = []

        for trigger in matched_triggers:
            try:
                # Start workflow
                workflow_run_id = await self.workflow_executor.execute(
                    workflow_definition_id=trigger.workflow_definition_id,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    entity_data=entity_data,
                    workspace_id=workspace_id,
                    account_id=account_id,
                    triggered_by="automatic",
                    trigger_id=trigger.id
                )

                started_workflows.append(workflow_run_id)

                # Record execution
                await self._record_trigger_execution(
                    trigger_id=trigger.id,
                    event_type=event_type,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    workflow_run_id=workflow_run_id,
                    matched=True,
                    started=True
                )

                logger.info(
                    f"🚀 Workflow started | "
                    f"trigger={trigger.name} | "
                    f"workflow_run={workflow_run_id}"
                )

            except Exception as e:
                logger.error(
                    f"Failed to start workflow for trigger {trigger.name}: {str(e)}"
                )

                # Record failed execution
                await self._record_trigger_execution(
                    trigger_id=trigger.id,
                    event_type=event_type,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    workflow_run_id=None,
                    matched=True,
                    started=False,
                    error=str(e)
                )

        logger.info(f"✅ Started {len(started_workflows)} workflow(s)")

        return started_workflows

    async def _evaluate_conditions(
        self,
        conditions: Dict[str, Any],
        entity_data: Dict[str, Any]
    ) -> bool:
        """
        Evaluate trigger conditions against entity data.

        Condition Operators:
        - eq: Equal
        - ne: Not equal
        - gt, gte: Greater than (or equal)
        - lt, lte: Less than (or equal)
        - in: Value in list
        - contains: String contains
        - regex: Regex match

        Example conditions:
        {
          "amount": {"gte": 100000},
          "department_name": {"eq": "Marketing"},
          "budget_status": {"in": ["budgeted", "unbudgeted"]}
        }
        """
        if not conditions:
            return True  # No conditions = always match

        for field, condition in conditions.items():
            # Get field value from entity
            field_value = self._get_field_value(entity_data, field)

            # Evaluate condition
            if not self._evaluate_single_condition(field_value, condition):
                return False  # Any condition fails = no match

        return True  # All conditions pass = match

    def _evaluate_single_condition(
        self,
        actual_value: Any,
        condition: Dict[str, Any]
    ) -> bool:
        """Evaluate a single condition"""
        # condition = {"gte": 100000} or {"eq": "Marketing"}

        for operator, expected_value in condition.items():
            if operator == "eq":
                return actual_value == expected_value
            elif operator == "ne":
                return actual_value != expected_value
            elif operator == "gt":
                return actual_value > expected_value
            elif operator == "gte":
                return actual_value >= expected_value
            elif operator == "lt":
                return actual_value < expected_value
            elif operator == "lte":
                return actual_value <= expected_value
            elif operator == "in":
                return actual_value in expected_value
            elif operator == "contains":
                return expected_value in str(actual_value)
            else:
                logger.warning(f"Unknown operator: {operator}")
                return False

        return True
```

---

## 🎬 **Integration with Proposal Service**

### **Current Flow**
```python
# ProposalService.create_proposal()
proposal = CapExProposal(...)
await proposal_repo.create(proposal)
await session.commit()

return ServiceResult.success_result(proposal)
```

### **Enhanced Flow**
```python
# ProposalService.create_proposal()
proposal = CapExProposal(...)
await proposal_repo.create(proposal)
await session.commit()

# ✅ NEW: Auto-trigger workflows
if proposal.status == "submitted":
    await self._trigger_workflows_on_submit(proposal)

return ServiceResult.success_result(proposal)

# ===== NEW METHOD =====
async def _trigger_workflows_on_submit(self, proposal: CapExProposal):
    """Trigger workflows when proposal is submitted"""
    trigger_service = WorkflowTriggerService(self.session)

    workflow_run_ids = await trigger_service.evaluate_and_start(
        event_type="proposal.submitted",
        entity_type="CapExProposal",
        entity_id=proposal.id,
        entity_data={
            "amount": float(proposal.amount),
            "budget_status": proposal.budget_status,
            "department_id": str(proposal.department_id) if proposal.department_id else None,
            "department_name": proposal.department.name if proposal.department else None,
            "fiscal_year": proposal.fiscal_year,
            "playbook_id": str(proposal.playbook_id) if proposal.playbook_id else None
        },
        account_id=proposal.account_id,
        workspace_id=proposal.workspace_id,
        playbook_id=proposal.playbook_id
    )

    if workflow_run_ids:
        # Link first workflow to proposal
        proposal.workflow_run_id = workflow_run_ids[0]
        await self.proposal_repo.update(proposal)

        logger.info(f"🚀 Started {len(workflow_run_ids)} workflow(s) for proposal")
```

---

## 📚 **Trigger Configuration Examples**

### **Trigger 1: Standard CapEx Approval (All Budgeted)**
```json
{
  "name": "Standard CapEx Approval - Budgeted",
  "description": "Auto-start approval workflow for budgeted proposals",
  "event_type": "proposal.submitted",
  "entity_type": "CapExProposal",
  "conditions": {
    "budget_status": {"eq": "budgeted"}
  },
  "workflow_definition_id": "capex_approval_standard_v1",
  "priority": 10,
  "is_active": true
}
```

### **Trigger 2: CapEx with Cross-Util (Unbudgeted)**
```json
{
  "name": "CapEx with Cross-Utilization",
  "description": "Auto-start cross-util workflow for unbudgeted proposals",
  "event_type": "proposal.submitted",
  "entity_type": "CapExProposal",
  "conditions": {
    "budget_status": {"eq": "unbudgeted"}
  },
  "workflow_definition_id": "capex_with_crossutil_v1",
  "priority": 20,  // Higher priority
  "is_active": true
}
```

### **Trigger 3: High-Value Proposals (Enhanced Scrutiny)**
```json
{
  "name": "High-Value Enhanced Approval",
  "description": "Special workflow for proposals > ₹20L",
  "event_type": "proposal.submitted",
  "entity_type": "CapExProposal",
  "conditions": {
    "amount": {"gte": 2000000},  // >= ₹20L
    "budget_status": {"in": ["budgeted", "unbudgeted"]}
  },
  "workflow_definition_id": "high_value_approval_v1",
  "priority": 30,  // Highest priority (overrides others)
  "is_active": true
}
```

### **Trigger 4: Department-Specific (IT Projects)**
```json
{
  "name": "IT Department Approval Flow",
  "description": "Special approval chain for IT department",
  "event_type": "proposal.submitted",
  "entity_type": "CapExProposal",
  "conditions": {
    "department_name": {"eq": "IT"},
    "amount": {"gte": 100000}
  },
  "workflow_definition_id": "it_dept_approval_v1",
  "priority": 15,
  "is_active": true
}
```

### **Trigger 5: Draft Auto-Validation**
```json
{
  "name": "Draft Validation Check",
  "description": "Auto-validate when saving as draft (background)",
  "event_type": "proposal.saved_as_draft",
  "entity_type": "CapExProposal",
  "conditions": {},  // Always trigger
  "workflow_definition_id": "proposal_validation_v1",
  "priority": 0,  // Low priority
  "is_active": true
}
```

---

## 🔀 **Trigger Priority & Conflict Resolution**

### **Scenario: Multiple Triggers Match**

```
Event: proposal.submitted
Entity: CapExProposal (amount=₹25L, dept=IT, unbudgeted)

Matched Triggers:
1. "High-Value Enhanced Approval" (priority=30) ✅
2. "IT Department Approval Flow" (priority=15)
3. "CapEx with Cross-Utilization" (priority=20)

Resolution Strategy Options:
A) Run HIGHEST priority only (recommended)
B) Run ALL matched triggers (parallel workflows)
C) Run ALL in priority order (sequential)
```

**Recommended: Option A** (Highest priority wins)
```python
# Sort by priority
matched_triggers.sort(key=lambda t: t.priority, reverse=True)

# Start only the first (highest priority)
trigger = matched_triggers[0]
workflow_run_id = await workflow_executor.execute(...)

# Log others as "skipped due to priority"
for skipped in matched_triggers[1:]:
    logger.info(f"Skipped trigger '{skipped.name}' (lower priority)")
```

---

## 🎯 **Event Types (GitHub Actions Style)**

### **Proposal Events**
```
proposal.created         # When first created
proposal.saved_as_draft  # Saved but not submitted
proposal.submitted       # Submitted for approval
proposal.approved        # Final approval
proposal.rejected        # Rejected
proposal.updated         # Any field updated
```

### **Cross-Util Events**
```
cross_util.requested     # Request created
cross_util.hod_edited    # HOD selected sources
cross_util.spg_approved  # SPG approved
cross_util.completed     # Transfer done
```

### **Approval Events**
```
approval.assigned        # Approval assigned to user
approval.approved        # User approved
approval.rejected        # User rejected
approval.timeout         # Approval timed out
```

---

## 🚀 **Implementation Plan**

### **Phase 1: Core Trigger System** (3-4 hours)
1. Create `workflow_triggers` table migration
2. Create `WorkflowTrigger` entity
3. Create `WorkflowTriggerRepository`
4. Create `WorkflowTriggerService` with condition evaluation
5. Create `workflow_trigger_executions` table for history

### **Phase 2: Proposal Integration** (1-2 hours)
1. Modify `ProposalService.create_proposal()`
2. Modify `ProposalService.update_proposal()` (for status changes)
3. Add `_trigger_workflows_on_event()` helper
4. Test with real proposals

### **Phase 3: Trigger Management UI** (2-3 hours)
1. Create trigger CRUD API endpoints
2. Create React hooks (useFetchTriggers, useCreateTrigger, etc.)
3. Create trigger management page (list, create, edit, delete)
4. Create condition builder UI (visual or JSON editor)

### **Phase 4: Default Triggers** (30 min)
1. Seed default triggers for CapEx (budgeted vs unbudgeted)
2. Create migration to insert defaults
3. Document trigger catalog

---

## 🎨 **UI/UX Design**

### **Trigger Management Page**
```
┌─────────────────────────────────────────────────────────────┐
│ Workflow Triggers                                  [+ Create]│
├─────────────────────────────────────────────────────────────┤
│                                                               │
│ ┌─────────────────────────────────────────────────────────┐ │
│ │ 📋 Standard CapEx Approval - Budgeted       Priority: 10│ │
│ │ Event: proposal.submitted | Active: ✅                  │ │
│ │ Conditions: budget_status = "budgeted"                  │ │
│ │ Workflow: capex_approval_standard_v1                   │ │
│ │ [Edit] [Delete] [View History]                         │ │
│ └─────────────────────────────────────────────────────────┘ │
│                                                               │
│ ┌─────────────────────────────────────────────────────────┐ │
│ │ 💰 High-Value Enhanced Approval         Priority: 30   │ │
│ │ Event: proposal.submitted | Active: ✅                  │ │
│ │ Conditions: amount >= ₹20L                             │ │
│ │ Workflow: high_value_approval_v1                       │ │
│ │ [Edit] [Delete] [View History]                         │ │
│ └─────────────────────────────────────────────────────────┘ │
│                                                               │
└─────────────────────────────────────────────────────────────┘
```

### **Create Trigger Dialog**
```
┌─────────────────────────────────────────────┐
│ Create Workflow Trigger                     │
├─────────────────────────────────────────────┤
│ Name: [Standard CapEx Approval]             │
│                                             │
│ Event Type:                                 │
│ [Proposal Submitted ▼]                      │
│                                             │
│ Entity Type:                                │
│ [CapEx Proposal ▼]                          │
│                                             │
│ Conditions:                                 │
│ ┌─────────────────────────────────────────┐ │
│ │ + Add Condition                         │ │
│ │                                         │ │
│ │ [amount] [>=] [100000]         [Remove]│ │
│ │ [budget_status] [=] [budgeted] [Remove]│ │
│ └─────────────────────────────────────────┘ │
│                                             │
│ Workflow to Start:                          │
│ [CapEx Approval Standard v1 ▼]             │
│                                             │
│ Priority: [10]                              │
│                                             │
│ [Cancel] [Create Trigger]                   │
└─────────────────────────────────────────────┘
```

---

## 🔍 **Trigger Evaluation Logic**

### **Condition Evaluation Engine**
```python
def _evaluate_conditions(conditions, entity_data):
    """
    Evaluate conditions like GitHub Actions:

    GitHub:
      if: github.event_name == 'push' && github.ref == 'refs/heads/main'

    Ours:
      if: amount >= 100000 && department == 'Marketing'
    """

    for field, condition in conditions.items():
        field_value = get_nested_field(entity_data, field)

        for operator, expected in condition.items():
            if operator == "eq" and field_value != expected:
                return False
            elif operator == "gte" and field_value < expected:
                return False
            elif operator == "in" and field_value not in expected:
                return False
            # ... more operators

    return True  # All passed
```

---

## 💾 **Data Model**

### **WorkflowTrigger Entity**
```python
class WorkflowTrigger(Base, StandardEntityMixin):
    __tablename__ = "workflow_triggers"

    account_id: UUID
    workspace_id: Optional[UUID]
    playbook_id: Optional[UUID]

    name: str
    description: Optional[str]
    is_active: bool = True

    # Event matching
    event_type: str  # "proposal.submitted"
    entity_type: str  # "CapExProposal"

    # Condition matching (JSON)
    conditions: dict  # {"amount": {"gte": 100000}}

    # Action
    workflow_definition_id: UUID  # FK to workflow_definitions

    # Priority (for conflict resolution)
    priority: int = 0

    # Relationships
    workflow_definition: relationship("WorkflowDefinition")
```

---

## 🎯 **Recommendation for GMR**

### **Phase 1: KISS Implementation** (Recommended for MVP)
**Start Simple**:
1. Create 2 default triggers:
   - Budgeted proposals → Standard approval workflow
   - Unbudgeted proposals → Cross-util + approval workflow
2. Hardcode trigger logic in `ProposalService` for now
3. No trigger management UI yet

```python
# Simple implementation
async def _auto_start_workflow(self, proposal: CapExProposal):
    """Auto-start workflow based on budget status"""

    if proposal.status != "submitted":
        return  # Only trigger on submission

    # Determine workflow
    if proposal.budget_status == "budgeted":
        workflow_def_name = "CapEx Standard Approval"
    elif proposal.budget_status == "unbudgeted":
        workflow_def_name = "CapEx with Cross-Utilization"
    else:
        logger.warning(f"Unknown budget status: {proposal.budget_status}")
        return

    # Find workflow definition
    workflow_def = await self.workflow_repo.find_by_name(workflow_def_name)

    if not workflow_def:
        logger.error(f"Workflow definition not found: {workflow_def_name}")
        return

    # Start workflow
    executor = WorkflowExecutor(self.session)
    workflow_run_id = await executor.execute(
        workflow_definition_id=workflow_def.id,
        entity_type="CapExProposal",
        entity_id=proposal.id,
        entity_data=proposal,
        workspace_id=proposal.workspace_id,
        account_id=proposal.account_id
    )

    # Link to proposal
    proposal.workflow_run_id = workflow_run_id
    await self.proposal_repo.update(proposal)
```

### **Phase 2: Full Trigger System** (Future)
1. Create trigger database tables
2. Implement WorkflowTriggerService
3. Create trigger management UI
4. Support complex conditions
5. Support multiple triggers

---

## 📊 **Comparison: Simple vs Full**

| Feature | Phase 1 (KISS) | Phase 2 (Full) |
|---------|----------------|----------------|
| Trigger definition | Hardcoded in service | Database table |
| Condition evaluation | If/else logic | Generic engine |
| Management UI | None | Full CRUD |
| Flexibility | Low | High |
| Complexity | Low | Medium |
| Time to implement | 1-2 hours | 6-8 hours |
| Good for | MVP, 2-3 triggers | Production, many triggers |

---

## 🎯 **Recommendation**

**Start with Phase 1 (KISS)**:
- Hardcode 2 triggers in ProposalService
- Get workflow auto-start working
- Test end-to-end
- Validate the flow

**Then Phase 2** (when needed):
- More trigger types needed
- Customer wants custom triggers
- Need trigger management

---

## 📝 **Next Steps**

**Option A: KISS (Recommended)**
1. Modify ProposalService to auto-start workflows
2. Create 2 workflow definitions (budgeted vs unbudgeted)
3. Test end-to-end
4. **Time**: 2-3 hours

**Option B: Full System**
1. Create trigger tables and entities
2. Create WorkflowTriggerService
3. Integrate with ProposalService
4. Create management UI
5. **Time**: 6-8 hours

**Which approach do you prefer?** KISS or Full?

My recommendation: **KISS for now** - Get it working, then enhance.

