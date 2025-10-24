# Cross-Utilization Workflow System - Design Document

## Table of Contents
1. [Overview](#overview)
2. [Core Design Principles](#core-design-principles)
3. [Data Model Design](#data-model-design)
4. [Role-Based Approval System](#role-based-approval-system)
5. [Workflow Engine Architecture](#workflow-engine-architecture)
6. [Rules Engine Design](#rules-engine-design)
7. [Integration Points](#integration-points)

---

## Overview

### Purpose
Design a **generic, configurable** cross-budget utilization system that handles intra- and inter-departmental budget reallocations with role-based approvals, without hardcoding specific roles like SPG, HOD, or CEO.

### Key Requirements
- **Generic Role System**: No hardcoded roles - all approvers configured via rules
- **Flexible Approval Chains**: Dynamic routing based on request type, amount, departments involved
- **Multi-Scenario Support**: Within-dept, cross-dept, and mixed-mode budget transfers
- **Audit Trail**: Complete tracking of all decisions, comments, meetings
- **Temporal Integration**: Long-running workflows with human approvals
- **Notification System**: Email alerts for all stakeholders

---

## Core Design Principles

### 1. **No Hardcoded Roles**
❌ Bad: `if role == 'SPG'` or `if role == 'HOD'`
✅ Good: `if step.role_type == 'COORDINATOR'` or `if step.requires_role('budget_approver')`

**Approach**: Use role types and permissions, not role names:
- `COORDINATOR` role type (could be SPG, Finance Team, etc.)
- `DEPARTMENT_HEAD` role type (could be HOD, Manager, Director)
- `EXECUTIVE_APPROVER` role type (could be CEO, CFO, VP)
- `BUDGET_OWNER` role type (department that owns the budget)

### 2. **Rule-Driven Approval Routing**
Instead of hardcoded logic, use a rules engine:

```json
{
  "workflow_type": "cross_budget_utilization",
  "approval_rules": [
    {
      "condition": "request.type == 'within_department'",
      "approval_chain": [
        {"role_type": "DEPARTMENT_HEAD", "department": "source"},
        {"role_type": "EXECUTIVE_APPROVER", "level": 1}
      ]
    },
    {
      "condition": "request.type == 'cross_department'",
      "approval_chain": [
        {"role_type": "COORDINATOR", "team": "budget_office"},
        {"role_type": "DEPARTMENT_HEAD", "department": "donor", "multiple": true},
        {"role_type": "EXECUTIVE_APPROVER", "level": 1}
      ]
    }
  ],
  "amount_thresholds": [
    {"min": 0, "max": 500000, "approver_level": 2},
    {"min": 500000, "max": 2000000, "approver_level": 1},
    {"min": 2000000, "approver_level": 0}
  ]
}
```

### 3. **Configurable Workflow Steps**
Each step in the workflow should be data-driven:

```json
{
  "id": "step_1",
  "name": "Budget Coordination Review",
  "type": "approval",
  "assignee_resolution": {
    "strategy": "role_based",
    "role_type": "COORDINATOR",
    "department": null,
    "fallback": "account_admin"
  },
  "actions": ["approve", "reject", "request_meeting", "request_info"],
  "sla_hours": 48,
  "required": true
}
```

---

## Data Model Design

### 1. **CrossUtilizationRequest** Entity

```python
class CrossUtilizationRequest(BaseEntity, TenantScopedMixin, WorkspaceScopedMixin):
    """
    Represents a request to reallocate budget across projects/departments.
    Generic design - not tied to specific roles or departments.
    """

    __tablename__ = "cross_utilization_requests"

    # Request Type
    request_type = Column(
        String(50),
        nullable=False,
        comment="Type: within_department, cross_department, mixed"
    )

    # Source Information (who is requesting)
    requesting_department_id = Column(UUID(as_uuid=True), ForeignKey('departments.id'))
    requesting_user_id = Column(UUID(as_uuid=True), ForeignKey('users.id'))

    # Target Information
    target_project_id = Column(UUID(as_uuid=True), nullable=True)
    target_description = Column(Text, comment="Purpose of the requested funds")

    # Amount
    requested_amount = Column(Numeric(precision=20, scale=2), nullable=False)
    currency = Column(String(3), default="INR")

    # Status
    status = Column(
        String(50),
        default="draft",
        comment="draft, submitted, under_review, pending_approvals, approved, rejected, cancelled"
    )

    # Justification
    business_justification = Column(Text, nullable=False)
    expected_outcomes = Column(Text)
    urgency_level = Column(String(20), comment="normal, high, critical")

    # Linked Workflow
    workflow_run_id = Column(UUID(as_uuid=True), ForeignKey('workflow_runs.id'))

    # Metadata
    metadata = Column(JSON, default=dict, comment="Additional flexible data")
```

### 2. **BudgetSource** Entity (Many-to-One with Request)

```python
class BudgetSource(BaseEntity):
    """
    Represents a source of funds for a cross-utilization request.
    A request can have multiple sources (mixed mode).
    """

    __tablename__ = "budget_sources"

    # Link to request
    request_id = Column(UUID(as_uuid=True), ForeignKey('cross_utilization_requests.id'))

    # Source Type
    source_type = Column(
        String(50),
        nullable=False,
        comment="internal_surplus, donor_department, central_fund, other"
    )

    # Source Details
    source_department_id = Column(UUID(as_uuid=True), ForeignKey('departments.id'))
    source_project_id = Column(UUID(as_uuid=True), nullable=True)
    source_budget_allocation_id = Column(UUID(as_uuid=True), ForeignKey('budget_allocations.id'))

    # Amount from this source
    amount = Column(Numeric(precision=20, scale=2), nullable=False)
    currency = Column(String(3), default="INR")

    # Approval tracking for this source
    approval_status = Column(
        String(50),
        default="pending",
        comment="pending, approved, rejected"
    )
    approved_by_user_id = Column(UUID(as_uuid=True), ForeignKey('users.id'))
    approved_at = Column(DateTime)
    rejection_reason = Column(Text)

    # Metadata
    notes = Column(Text, comment="Notes about this budget source")
```

### 3. **ApprovalStep** Extension

Extend existing `StepRun` entity with additional fields for cross-utilization:

```python
# Add to StepRun.context JSON field:
{
  "assignee_resolution": {
    "strategy": "role_based",  # or "user_based", "department_based"
    "role_type": "COORDINATOR",
    "department_id": "uuid-here",
    "resolved_user_ids": ["uuid1", "uuid2"],  # Computed at runtime
    "fallback_user_id": "uuid"
  },
  "approval_metadata": {
    "budget_source_id": "uuid",  # If this step is for a specific donor
    "requires_meeting": false,
    "meeting_scheduled_at": null,
    "clarifications_requested": []
  }
}
```

### 4. **WorkflowStepComment** Entity

```python
class WorkflowStepComment(BaseEntity):
    """
    Comments/questions on a workflow step (approval).
    """

    __tablename__ = "workflow_step_comments"

    step_run_id = Column(UUID(as_uuid=True), ForeignKey('step_runs.id'))
    user_id = Column(UUID(as_uuid=True), ForeignKey('users.id'))

    comment_type = Column(
        String(50),
        comment="question, clarification, internal_note, meeting_note"
    )

    comment_text = Column(Text, nullable=False)

    # If this is a question requiring answer
    requires_response = Column(Boolean, default=False)
    response_text = Column(Text)
    responded_by_user_id = Column(UUID(as_uuid=True), ForeignKey('users.id'))
    responded_at = Column(DateTime)

    # Parent comment for threading
    parent_comment_id = Column(UUID(as_uuid=True), ForeignKey('workflow_step_comments.id'))
```

### 5. **WorkflowMeeting** Entity

```python
class WorkflowMeeting(BaseEntity):
    """
    Tracks meetings requested as part of workflow approvals.
    """

    __tablename__ = "workflow_meetings"

    step_run_id = Column(UUID(as_uuid=True), ForeignKey('step_runs.id'))
    workflow_run_id = Column(UUID(as_uuid=True), ForeignKey('workflow_runs.id'))

    # Meeting details
    meeting_type = Column(String(50), comment="approval_discussion, clarification, review")
    requested_by_user_id = Column(UUID(as_uuid=True), ForeignKey('users.id'))

    scheduled_at = Column(DateTime)
    duration_minutes = Column(Integer)
    location = Column(String(255), comment="Physical location or meeting link")

    # Participants
    participants = Column(JSON, comment="Array of user_ids")

    # Status
    status = Column(
        String(50),
        default="requested",
        comment="requested, scheduled, completed, cancelled"
    )

    # Outcome
    meeting_notes = Column(Text)
    meeting_outcome = Column(
        String(50),
        comment="proceed_with_approval, request_changes, reject, defer"
    )
    outcome_recorded_by_user_id = Column(UUID(as_uuid=True), ForeignKey('users.id'))
    outcome_recorded_at = Column(DateTime)
```

---

## Role-Based Approval System

### 1. **Role Types** (Not Specific Roles)

Instead of hardcoding "SPG" or "HOD", define **role types** that can be assigned to any role:

```python
# In constants.py or enum
class WorkflowRoleType(str, Enum):
    """Generic role types for workflow approvals"""
    COORDINATOR = "coordinator"  # Budget office, SPG, Finance Team
    DEPARTMENT_HEAD = "department_head"  # HOD, Manager, Director
    EXECUTIVE_APPROVER = "executive_approver"  # CEO, CFO, VP
    BUDGET_OWNER = "budget_owner"  # Person responsible for budget line
    REVIEWER = "reviewer"  # Can review but not approve
    OBSERVER = "observer"  # Gets notifications but no action
```

### 2. **Permission-Based Assignment**

Use existing RBAC system with specific permissions:

```python
# Permissions for cross-utilization workflows
PERMISSION_COORDINATE_BUDGET_TRANSFERS = "budget:coordinate_transfers"
PERMISSION_APPROVE_DEPT_TRANSFER = "budget:approve_department_transfer"
PERMISSION_APPROVE_EXECUTIVE = "budget:approve_executive"
PERMISSION_APPROVE_DONOR_TRANSFER = "budget:approve_as_donor"
```

### 3. **Assignee Resolution Strategy**

Generic algorithm to resolve who should approve a step:

```python
class AssigneeResolver:
    """
    Resolves assignees for workflow steps based on configurable rules.
    """

    async def resolve_assignees(
        self,
        step_definition: Dict[str, Any],
        context: Dict[str, Any]
    ) -> List[UUID]:
        """
        Resolve assignees based on step configuration.

        Args:
            step_definition: Step config with assignee_resolution strategy
            context: Workflow context (request details, departments, etc.)

        Returns:
            List of user IDs who can action this step
        """
        strategy = step_definition.get("assignee_resolution", {})
        strategy_type = strategy.get("strategy")

        if strategy_type == "role_based":
            return await self._resolve_by_role(strategy, context)
        elif strategy_type == "department_based":
            return await self._resolve_by_department(strategy, context)
        elif strategy_type == "user_based":
            return await self._resolve_by_user(strategy, context)
        elif strategy_type == "permission_based":
            return await self._resolve_by_permission(strategy, context)
        else:
            return await self._resolve_fallback(strategy, context)

    async def _resolve_by_role(
        self,
        strategy: Dict[str, Any],
        context: Dict[str, Any]
    ) -> List[UUID]:
        """
        Resolve based on role type.

        Example strategy:
        {
            "strategy": "role_based",
            "role_type": "COORDINATOR",
            "department": null  # or "source" or "donor" or specific UUID
        }
        """
        role_type = strategy.get("role_type")
        dept_ref = strategy.get("department")

        # Get department context
        department_id = self._resolve_department_reference(dept_ref, context)

        # Query users with this role type
        # This would query user_roles table where:
        # - role has role_type == role_type
        # - if department_id specified, role is scoped to that department
        # - user is active

        users = await self._get_users_with_role_type(
            role_type=role_type,
            department_id=department_id,
            account_id=context["account_id"]
        )

        return [u.id for u in users]

    async def _resolve_by_department(
        self,
        strategy: Dict[str, Any],
        context: Dict[str, Any]
    ) -> List[UUID]:
        """
        Resolve based on department hierarchy.

        Example: Get department head (manager_id from departments table)
        {
            "strategy": "department_based",
            "department": "source",  # or "donor" or UUID
            "position": "head"  # or "manager", "deputy"
        }
        """
        dept_ref = strategy.get("department")
        position = strategy.get("position", "head")

        department_id = self._resolve_department_reference(dept_ref, context)
        department = await self._dept_repo.get_by_id(department_id)

        if not department:
            return []

        if position == "head" and department.manager_id:
            return [department.manager_id]

        # Could extend to support deputy, team members, etc.
        return []

    def _resolve_department_reference(
        self,
        dept_ref: Any,
        context: Dict[str, Any]
    ) -> Optional[UUID]:
        """
        Resolve department reference from strategy config.

        dept_ref can be:
        - "source" -> context["requesting_department_id"]
        - "donor" -> context["donor_department_id"]
        - "target" -> context["target_department_id"]
        - UUID string -> that department
        - null -> no department filter
        """
        if dept_ref == "source":
            return context.get("requesting_department_id")
        elif dept_ref == "donor":
            return context.get("donor_department_id")
        elif dept_ref == "target":
            return context.get("target_department_id")
        elif isinstance(dept_ref, str):
            try:
                return UUID(dept_ref)
            except ValueError:
                return None
        return None
```

### 4. **Multi-Approver Support**

For steps requiring multiple approvals (e.g., multiple donor HODs):

```python
# In step definition
{
  "id": "donor_approvals",
  "name": "Donor Department Approvals",
  "type": "approval",
  "assignee_resolution": {
    "strategy": "department_based",
    "department": "donor",  # Special: resolves to ALL donors
    "position": "head",
    "multiple": true,  # Indicates this step has multiple assignees
    "approval_mode": "all"  # "all" = all must approve, "any" = any one can approve
  }
}
```

---

## Workflow Engine Architecture

### 1. **Workflow Definition Structure**

Generic workflow definition for cross-utilization:

```json
{
  "id": "cross_utilization_v1",
  "name": "Cross-Budget Utilization Workflow",
  "version": "1.0",
  "workflow_type": "cross_budget_utilization",

  "steps": [
    {
      "id": "step_1_coordination",
      "name": "Budget Coordination Review",
      "type": "approval",
      "description": "Budget office reviews request and identifies funding sources",
      "assignee_resolution": {
        "strategy": "role_based",
        "role_type": "COORDINATOR"
      },
      "actions": ["approve", "reject", "request_meeting", "request_info"],
      "sla_hours": 48,
      "required": true,
      "conditional": {
        "show_if": "request.type != 'within_department'"
      }
    },
    {
      "id": "step_2_donor_approvals",
      "name": "Donor Department Approvals",
      "type": "approval",
      "description": "Donor department heads approve transfer of surplus funds",
      "assignee_resolution": {
        "strategy": "role_based",
        "role_type": "DEPARTMENT_HEAD",
        "department": "donor",
        "multiple": true
      },
      "actions": ["approve", "reject", "request_meeting", "request_info"],
      "sla_hours": 72,
      "required": true,
      "conditional": {
        "show_if": "request.has_donor_sources == true"
      }
    },
    {
      "id": "step_3_executive_approval",
      "name": "Executive Approval",
      "type": "approval",
      "description": "Final executive approval for budget reallocation",
      "assignee_resolution": {
        "strategy": "role_based",
        "role_type": "EXECUTIVE_APPROVER",
        "level": 1  # Top level executive
      },
      "actions": ["approve", "reject", "request_meeting"],
      "sla_hours": 96,
      "required": true
    }
  ],

  "transitions": {
    "step_1_approved": {
      "from": "step_1_coordination",
      "to": "step_2_donor_approvals",
      "condition": "step_1.action == 'approve' AND request.has_donor_sources"
    },
    "step_1_to_executive": {
      "from": "step_1_coordination",
      "to": "step_3_executive_approval",
      "condition": "step_1.action == 'approve' AND NOT request.has_donor_sources"
    },
    "step_2_approved": {
      "from": "step_2_donor_approvals",
      "to": "step_3_executive_approval",
      "condition": "all_approved(step_2)"
    }
  },

  "rules": {
    "amount_based_routing": {
      "enabled": true,
      "thresholds": [
        {
          "min": 0,
          "max": 2000000,
          "modify_step": "step_3_executive_approval",
          "assignee_resolution": {
            "role_type": "EXECUTIVE_APPROVER",
            "level": 2
          }
        },
        {
          "min": 2000000,
          "modify_step": "step_3_executive_approval",
          "assignee_resolution": {
            "role_type": "EXECUTIVE_APPROVER",
            "level": 1
          }
        }
      ]
    }
  }
}
```

### 2. **Temporal Workflow Structure**

```python
@workflow.defn
class CrossUtilizationWorkflow:
    """
    Generic workflow for cross-budget utilization approvals.
    Handles all three scenarios: within-dept, cross-dept, mixed.
    """

    def __init__(self):
        self.workflow_run_id = ""
        self.request_id = ""
        self.current_step_index = 0
        self.approval_decisions = {}  # step_id -> decision
        self.meeting_requests = {}    # step_id -> meeting details
        self.clarification_requests = {}  # step_id -> clarification details

    @workflow.run
    async def run(self, input_data: CrossUtilWorkflowInput) -> WorkflowResult:
        """
        Execute cross-utilization approval workflow.
        """
        self.workflow_run_id = input_data.workflow_run_id
        self.request_id = input_data.request_id

        # Load workflow definition
        workflow_def = await workflow.execute_activity(
            get_workflow_definition_activity,
            args=[input_data.workflow_definition_id],
            start_to_close_timeout=timedelta(seconds=30)
        )

        # Process each step
        for step in workflow_def["steps"]:
            # Check if step should be executed (conditional logic)
            if not await self._should_execute_step(step, input_data.context):
                workflow.logger.info(f"Skipping step {step['id']} - condition not met")
                continue

            # Execute step
            result = await self._execute_step(step, input_data.context)

            if result.status == "rejected":
                # Workflow rejected at this step
                return WorkflowResult(
                    status="rejected",
                    rejected_at_step=step["id"],
                    final_decision=result
                )

            # Store approval decision
            self.approval_decisions[step["id"]] = result

        # All steps approved
        return WorkflowResult(
            status="approved",
            approvals=self.approval_decisions
        )

    async def _execute_step(
        self,
        step: Dict[str, Any],
        context: Dict[str, Any]
    ) -> StepResult:
        """
        Execute a single approval step.
        """
        step_id = step["id"]

        # Resolve assignees
        assignees = await workflow.execute_activity(
            resolve_step_assignees_activity,
            args=[step, context],
            start_to_close_timeout=timedelta(seconds=30)
        )

        # Create step run record
        await workflow.execute_activity(
            create_step_run_activity,
            args=[self.workflow_run_id, step, assignees],
            start_to_close_timeout=timedelta(seconds=30)
        )

        # Send notifications to assignees
        await workflow.execute_activity(
            send_approval_request_notifications_activity,
            args=[step_id, assignees, context],
            start_to_close_timeout=timedelta(seconds=30)
        )

        # Wait for approval decision (with timeout/SLA)
        decision = await self._wait_for_approval_with_sla(step, assignees)

        return decision

    async def _wait_for_approval_with_sla(
        self,
        step: Dict[str, Any],
        assignees: List[UUID]
    ) -> StepResult:
        """
        Wait for approval decision with SLA reminders.
        """
        step_id = step["id"]
        sla_hours = step.get("sla_hours", 72)

        # Set up SLA timer
        sla_timer = workflow.create_timer(timedelta(hours=sla_hours))

        while True:
            # Wait for either approval signal or SLA timer
            result = await workflow.wait_condition(
                lambda: step_id in self.approval_decisions or sla_timer.is_done()
            )

            if step_id in self.approval_decisions:
                # Decision received
                decision = self.approval_decisions[step_id]

                # Handle special cases
                if decision.action == "request_meeting":
                    await self._handle_meeting_request(step_id, decision)
                    # Continue waiting for actual approval after meeting
                    continue

                elif decision.action == "request_info":
                    await self._handle_clarification_request(step_id, decision)
                    # Continue waiting for actual approval after info provided
                    continue

                else:
                    # Approve or reject
                    return decision

            elif sla_timer.is_done():
                # SLA exceeded - send reminder
                await workflow.execute_activity(
                    send_sla_reminder_activity,
                    args=[step_id, assignees],
                    start_to_close_timeout=timedelta(seconds=30)
                )

                # Reset timer for next reminder
                sla_timer = workflow.create_timer(timedelta(hours=24))

    @workflow.signal
    async def approval_decision(self, decision_data: Dict[str, Any]):
        """
        Handle approval decision signal from approver.
        """
        step_id = decision_data["step_id"]
        self.approval_decisions[step_id] = StepResult(**decision_data)

    @workflow.signal
    async def meeting_completed(self, meeting_data: Dict[str, Any]):
        """
        Handle meeting completion signal.
        """
        step_id = meeting_data["step_id"]
        # Meeting completed - approver can now make decision
        # Remove from pending meetings
        self.meeting_requests.pop(step_id, None)

    @workflow.signal
    async def clarification_provided(self, clarification_data: Dict[str, Any]):
        """
        Handle clarification provided signal.
        """
        step_id = clarification_data["step_id"]
        # Info provided - approver can now make decision
        # Remove from pending clarifications
        self.clarification_requests.pop(step_id, None)

    async def _handle_meeting_request(
        self,
        step_id: str,
        decision: StepResult
    ):
        """
        Handle when approver requests a meeting.
        """
        # Create meeting record
        await workflow.execute_activity(
            create_meeting_activity,
            args=[self.workflow_run_id, step_id, decision],
            start_to_close_timeout=timedelta(seconds=30)
        )

        # Notify initiator
        await workflow.execute_activity(
            send_meeting_request_notification_activity,
            args=[self.request_id, step_id, decision],
            start_to_close_timeout=timedelta(seconds=30)
        )

        # Track meeting
        self.meeting_requests[step_id] = decision

    async def _handle_clarification_request(
        self,
        step_id: str,
        decision: StepResult
    ):
        """
        Handle when approver requests clarification.
        """
        # Create comment record
        await workflow.execute_activity(
            create_comment_activity,
            args=[self.workflow_run_id, step_id, decision],
            start_to_close_timeout=timedelta(seconds=30)
        )

        # Notify initiator
        await workflow.execute_activity(
            send_clarification_request_notification_activity,
            args=[self.request_id, step_id, decision],
            start_to_close_timeout=timedelta(seconds=30)
        )

        # Track clarification
        self.clarification_requests[step_id] = decision
```

---

## Rules Engine Design

### 1. **Rule Evaluation System**

```python
class WorkflowRulesEngine:
    """
    Evaluates workflow rules to determine routing and approvals.
    """

    async def evaluate_approval_chain(
        self,
        request: CrossUtilizationRequest,
        workflow_definition: WorkflowDefinition
    ) -> List[StepDefinition]:
        """
        Determine which steps should execute for this request.
        """
        steps = workflow_definition.steps
        rules = workflow_definition.rules

        # Evaluate conditional steps
        active_steps = []
        for step in steps:
            if await self._should_include_step(step, request, rules):
                # Apply any rule modifications
                modified_step = await self._apply_rules_to_step(step, request, rules)
                active_steps.append(modified_step)

        return active_steps

    async def _should_include_step(
        self,
        step: Dict[str, Any],
        request: CrossUtilizationRequest,
        rules: Dict[str, Any]
    ) -> bool:
        """
        Check if step should be included based on conditions.
        """
        condition = step.get("conditional", {}).get("show_if")
        if not condition:
            return True

        # Evaluate condition
        context = {
            "request": {
                "type": request.request_type,
                "amount": float(request.requested_amount),
                "has_donor_sources": await self._has_donor_sources(request)
            }
        }

        return self._evaluate_expression(condition, context)

    async def _apply_rules_to_step(
        self,
        step: Dict[str, Any],
        request: CrossUtilizationRequest,
        rules: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Apply amount-based or other rules to modify step config.
        """
        step = step.copy()

        # Amount-based routing
        if rules.get("amount_based_routing", {}).get("enabled"):
            thresholds = rules["amount_based_routing"]["thresholds"]
            amount = float(request.requested_amount)

            for threshold in thresholds:
                if threshold["min"] <= amount < threshold.get("max", float('inf')):
                    if threshold.get("modify_step") == step["id"]:
                        # Apply modifications
                        if "assignee_resolution" in threshold:
                            step["assignee_resolution"].update(
                                threshold["assignee_resolution"]
                            )
                    break

        return step

    def _evaluate_expression(
        self,
        expression: str,
        context: Dict[str, Any]
    ) -> bool:
        """
        Safely evaluate a conditional expression.
        Uses a simple expression evaluator (not eval for security).
        """
        # Implementation would use a safe expression parser
        # For example: simpleeval library or custom parser
        # For now, pseudocode:

        # Parse expression like "request.type == 'cross_department'"
        # Support: ==, !=, AND, OR, NOT, >, <, >=, <=
        # Access context variables safely

        pass  # Implementation details
```

### 2. **Dynamic Threshold Configuration**

```python
# Store in workflow_definitions.settings JSON:
{
  "approval_thresholds": {
    "currency": "INR",
    "levels": [
      {
        "name": "Level 3 - VP",
        "min_amount": 0,
        "max_amount": 500000,
        "role_type": "EXECUTIVE_APPROVER",
        "role_level": 3
      },
      {
        "name": "Level 2 - Deputy CEO",
        "min_amount": 500000,
        "max_amount": 1500000,
        "role_type": "EXECUTIVE_APPROVER",
        "role_level": 2
      },
      {
        "name": "Level 1 - CEO",
        "min_amount": 1500000,
        "max_amount": null,  # No upper limit
        "role_type": "EXECUTIVE_APPROVER",
        "role_level": 1
      }
    ]
  }
}
```

---

## Integration Points

### 1. **Notification System Design**

```python
class WorkflowNotificationService:
    """
    Handles all notifications for workflow events.
    Generic - not tied to specific roles.
    """

    async def notify_approval_assigned(
        self,
        step_run: StepRun,
        assignees: List[User],
        context: Dict[str, Any]
    ):
        """
        Notify assignees that they have an approval task.
        """
        for user in assignees:
            await self._send_email(
                to=user.email,
                template="approval_assigned",
                context={
                    "user_name": user.first_name,
                    "step_name": step_run.step_name,
                    "request_id": context["request_id"],
                    "requesting_department": context["requesting_department_name"],
                    "amount": context["amount"],
                    "link": self._generate_approval_link(step_run.id)
                }
            )

    async def notify_approval_decision(
        self,
        step_run: StepRun,
        decision: str,
        stakeholders: List[User]
    ):
        """
        Notify stakeholders of an approval decision.
        """
        template = f"approval_{decision}"  # approval_approved, approval_rejected

        for user in stakeholders:
            await self._send_email(
                to=user.email,
                template=template,
                context={
                    "user_name": user.first_name,
                    "step_name": step_run.step_name,
                    "approver_name": step_run.actor.full_name if step_run.actor else "System",
                    "decision": decision,
                    "comments": step_run.result.get("comments", "")
                }
            )
```

### 2. **API Design**

```python
# Router endpoints
POST   /api/v1/cross-utilization/requests          # Create request
GET    /api/v1/cross-utilization/requests          # List requests
GET    /api/v1/cross-utilization/requests/{id}     # Get request details
PUT    /api/v1/cross-utilization/requests/{id}     # Update request (draft only)
POST   /api/v1/cross-utilization/requests/{id}/submit  # Submit for approval
DELETE /api/v1/cross-utilization/requests/{id}     # Cancel request

# Approval actions
POST   /api/v1/cross-utilization/requests/{id}/steps/{step_id}/approve
POST   /api/v1/cross-utilization/requests/{id}/steps/{step_id}/reject
POST   /api/v1/cross-utilization/requests/{id}/steps/{step_id}/request-meeting
POST   /api/v1/cross-utilization/requests/{id}/steps/{step_id}/request-info
POST   /api/v1/cross-utilization/requests/{id}/steps/{step_id}/provide-info

# Budget source management
POST   /api/v1/cross-utilization/requests/{id}/sources  # Add budget source
DELETE /api/v1/cross-utilization/requests/{id}/sources/{source_id}
```

---

## Next Steps

1. ✅ **Review this design** - Validate approach with stakeholders
2. **Define database migrations** - Create new tables
3. **Implement core entities** - CrossUtilizationRequest, BudgetSource, etc.
4. **Build rules engine** - Expression evaluator and rule application
5. **Implement Temporal workflows** - CrossUtilizationWorkflow
6. **Create notification templates** - Email templates for all events
7. **Build API endpoints** - CRUD + approval actions
8. **Frontend integration** - ReactFlow builder + approval UI

---

## Open Questions

1. **Role Configuration**: How should roles be assigned the workflow role types (COORDINATOR, DEPARTMENT_HEAD, etc.)?
   - Add a `workflow_role_type` field to roles table?
   - Use permission mappings?

2. **Multi-Approval Logic**: For donor HOD approvals, should they be:
   - Sequential (one after another)?
   - Parallel (all at once)?
   - Configurable per workflow?

3. **Fallback Handling**: If no user has the required role type, what should happen?
   - Escalate to account admin?
   - Notify system admins?
   - Block workflow?

4. **Rule Complexity**: How complex should rule expressions be?
   - Simple comparisons only?
   - Support complex logic (nested AND/OR)?
   - Use existing rule engine library?

5. **Temporal vs Database**: Should workflow state be:
   - Primarily in Temporal (database as backup)?
   - Primarily in database (Temporal for orchestration only)?
   - Hybrid approach?
