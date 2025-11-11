# Cross-Utilization Same Department - Dynamic Workflow Design

**Feature:** Cross-Utilization Within Same Department with Dynamic Workflow Steps
**Version:** 1.0
**Date:** 2025-01-07
**Status:** Design Phase
**Timeline:** 2 Days Implementation

---

## Table of Contents

1. [Executive Summary](#executive-summary)
2. [Current State Analysis](#current-state-analysis)
3. [Design Goals](#design-goals)
4. [Dynamic Workflow Architecture](#dynamic-workflow-architecture)
5. [Workflow Steps Generation](#workflow-steps-generation)
6. [Preview Functionality](#preview-functionality)
7. [Implementation Plan](#implementation-plan)
8. [API Specifications](#api-specifications)
9. [Database Schema](#database-schema)
10. [Testing Strategy](#testing-strategy)

---

## 1. Executive Summary

### Problem Statement

Currently, cross-utilization requests within the same department require manual workflow configuration. When a proposal triggers cross-utilization (due to insufficient departmental budget), the system needs to:

1. **Dynamically generate approval workflow steps** based on:
   - Amount requested
   - Number of donor projects/HODs involved
   - Strategic significance (whether SPG approval is needed)
   - Approval matrix configuration

2. **Provide preview capability** so users can:
   - See the complete approval flow before initiating
   - Understand who will approve and in what sequence
   - Estimate approval timeline
   - Make informed decisions about allocation strategy

### Solution Overview

Design and implement a **Dynamic Workflow Generation Engine** that:

- ✅ Analyzes cross-utilization request parameters
- ✅ Queries approval matrix and business role mappings
- ✅ Generates optimal workflow step sequence
- ✅ Provides real-time preview before execution
- ✅ Integrates seamlessly with Temporal workflow engine
- ✅ Handles edge cases (multiple donor HODs, conditional SPG, etc.)

### Success Criteria

1. **Accuracy:** Generated workflow matches 100% with approval matrix rules
2. **Performance:** Preview generated in <500ms
3. **Flexibility:** Supports internal and external cross-util scenarios
4. **Usability:** Clear, actionable preview for users
5. **Maintainability:** Configuration-driven, no hardcoded workflows

---

## 2. Current State Analysis

### 2.1 Existing Flow (From Analysis)

**Current Internal Cross-Util Flow:**

```
1. User creates proposal (₹50L)
2. System detects: dept.available_budget (₹30L) < proposal.amount
3. System creates CrossUtilizationRequest (shortfall: ₹20L)
4. Requesting HOD allocates from AOP projects:
   - Project A: ₹12L
   - Project B: ₹8L
5. Donor HOD(s) approve allocations:
   - Project A HOD approves ₹12L
   - Project B HOD approves ₹8L
6. [CONDITIONAL] SPG approval if shortfall > dept.available_budget
7. Budget transfer executes
8. Proposal approval chain continues
```

### 2.2 Current Gaps

#### Gap 1: No Dynamic Workflow Generation
- **Current:** Static sample workflows in JSON files
- **Issue:** Doesn't adapt to actual allocations
- **Example:** If HOD allocates from 3 projects, workflow doesn't know to create 3 donor HOD approval steps

#### Gap 2: No Preview Capability
- **Current:** User allocates blindly
- **Issue:** No visibility into approval complexity
- **Example:** User doesn't know if their allocation will trigger SPG approval

#### Gap 3: Missing Fields in Entity
- **Current:** `requesting_department_id`, `fiscal_year`, `source_project_id` referenced but missing
- **Issue:** Runtime errors when executing transfers
- **Fix Required:** Add missing fields to entities

#### Gap 4: Donor HOD Resolution
- **Current:** Service knows to get donor HOD but workflow doesn't orchestrate it
- **Issue:** Multiple donor HODs need sequential or parallel approval - no coordination
- **Example:** Project A HOD and Project B HOD both need to approve - who goes first?

---

## 3. Design Goals

### 3.1 Primary Goals

1. **Dynamic Workflow Generation**
   - Generate workflow steps AFTER HOD allocates budget sources
   - Adapt to actual number of allocations (1 to N donor projects)
   - Apply approval matrix rules dynamically
   - Handle conditional logic (SPG approval threshold)

2. **Preview Before Execution**
   - Show complete approval flow before starting workflow
   - Display: approvers, sequence, estimated timeline
   - Allow user to adjust allocations if flow is too complex
   - Commit to workflow only after user confirms

3. **Approval Orchestration**
   - Coordinate multiple donor HOD approvals efficiently
   - Support both sequential and parallel approval strategies
   - Handle rejection scenarios (which steps to skip/revert)
   - Maintain audit trail of all decisions

### 3.2 Non-Goals (Out of Scope)

- ❌ External cross-utilization (different playbook/complexity)
- ❌ AI-powered allocation suggestions (Phase 2)
- ❌ Batch cross-utilization (Phase 2)
- ❌ Budget pool management (Phase 2)

---

## 4. Dynamic Workflow Architecture

### 4.1 High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                     CROSS-UTIL WORKFLOW ENGINE                   │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
         ┌─────────────────────────────────────────┐
         │   1. ALLOCATION ANALYSIS                │
         │   - Parse HOD selections                │
         │   - Extract donor projects/departments   │
         │   - Calculate totals and thresholds      │
         └──────────────┬──────────────────────────┘
                        ▼
         ┌─────────────────────────────────────────┐
         │   2. APPROVER RESOLUTION                │
         │   - Resolve requesting HOD               │
         │   - Resolve each donor HOD               │
         │   - Resolve SPG (if threshold met)       │
         │   - Apply approval matrix rules          │
         └──────────────┬──────────────────────────┘
                        ▼
         ┌─────────────────────────────────────────┐
         │   3. WORKFLOW STEP GENERATION           │
         │   - Create validation step               │
         │   - Create donor HOD approval steps      │
         │   - Create conditional SPG step          │
         │   - Create transfer execution step       │
         │   - Add error handling steps             │
         └──────────────┬──────────────────────────┘
                        ▼
         ┌─────────────────────────────────────────┐
         │   4. PREVIEW GENERATION                 │
         │   - Format for UI display                │
         │   - Calculate estimated timeline         │
         │   - Identify critical path               │
         │   - Generate warnings/recommendations    │
         └──────────────┬──────────────────────────┘
                        ▼
         ┌─────────────────────────────────────────┐
         │   5. WORKFLOW EXECUTION (Optional)      │
         │   - Convert to Temporal workflow def     │
         │   - Start workflow with generated steps  │
         │   - Monitor progress                     │
         │   - Handle step callbacks                │
         └─────────────────────────────────────────┘
```

### 4.2 Component Responsibilities

#### WorkflowGenerationEngine
**Purpose:** Core engine for dynamic workflow creation

**Responsibilities:**
- Parse cross-util request and allocations
- Apply business rules and approval matrix
- Generate workflow definition
- Provide preview data

**Key Methods:**
```python
class WorkflowGenerationEngine:
    async def generate_workflow(
        self,
        request_id: UUID,
        allocations: List[CrossUtilizationAllocation]
    ) -> WorkflowDefinition:
        """Generate complete workflow definition"""

    async def preview_workflow(
        self,
        request_id: UUID,
        allocations: List[CrossUtilizationAllocation]
    ) -> WorkflowPreview:
        """Generate preview without executing"""

    async def execute_workflow(
        self,
        request_id: UUID,
        workflow_def: WorkflowDefinition
    ) -> WorkflowExecutionResult:
        """Execute generated workflow via Temporal"""
```

#### ApproverResolver
**Purpose:** Resolve actual users for approval roles

**Responsibilities:**
- Query business role assignments
- Resolve department HODs
- Resolve strategic approvers (SPG)
- Handle fallback scenarios (no assignee found)

**Key Methods:**
```python
class ApproverResolver:
    async def resolve_department_hod(
        self,
        department_id: UUID,
        workspace_id: UUID
    ) -> UserReference:
        """Get HOD for a department"""

    async def resolve_strategic_approver(
        self,
        workspace_id: UUID,
        approval_level: str = "SPG"
    ) -> UserReference:
        """Get SPG or other strategic approver"""

    async def resolve_multiple_hods(
        self,
        department_ids: List[UUID],
        workspace_id: UUID
    ) -> List[UserReference]:
        """Get HODs for multiple departments"""
```

#### WorkflowPreviewFormatter
**Purpose:** Format workflow definition for user display

**Responsibilities:**
- Convert technical workflow to user-friendly preview
- Calculate timeline estimates
- Identify conditional steps
- Generate warnings and recommendations

**Key Methods:**
```python
class WorkflowPreviewFormatter:
    def format_for_display(
        self,
        workflow_def: WorkflowDefinition
    ) -> WorkflowPreviewResponse:
        """Format workflow for UI display"""

    def calculate_timeline(
        self,
        workflow_def: WorkflowDefinition
    ) -> TimelineEstimate:
        """Estimate approval timeline"""

    def identify_critical_path(
        self,
        workflow_def: WorkflowDefinition
    ) -> List[WorkflowStep]:
        """Find steps on critical path"""
```

---

## 5. Workflow Steps Generation

### 5.1 Step Generation Algorithm

**Input:**
- `cross_util_request` - The request entity
- `allocations` - List of CrossUtilizationAllocation entities
- `approval_matrix` - Approval matrix for workspace
- `playbook_config` - Cross-util configuration

**Algorithm:**

```python
async def generate_workflow_steps(
    request: CrossUtilizationRequest,
    allocations: List[CrossUtilizationAllocation],
    approval_matrix: ApprovalMatrix,
    playbook_config: PlaybookConfig
) -> List[WorkflowStep]:

    steps = []
    step_counter = 1

    # Step 1: Validation
    steps.append(
        WorkflowStep(
            step_id=f"validate_crossutil_{step_counter}",
            step_number=step_counter,
            step_type="activity",
            activity_name="validate_cross_util_request",
            description="Validate cross-utilization request",
            inputs={
                "request_id": str(request.id),
                "request_type": request.type
            },
            required=True,
            can_skip=False
        )
    )
    step_counter += 1

    # Step 2: Donor HOD Approvals (Multiple steps if multiple donors)
    unique_donor_depts = set()
    for allocation in allocations:
        donor_dept_id = allocation.donor_department_id
        if donor_dept_id not in unique_donor_depts:
            unique_donor_depts.add(donor_dept_id)

            # Resolve donor HOD
            donor_hod = await approver_resolver.resolve_department_hod(
                department_id=donor_dept_id,
                workspace_id=request.workspace_id
            )

            # Create approval step
            steps.append(
                WorkflowStep(
                    step_id=f"donor_hod_approval_{donor_dept_id}_{step_counter}",
                    step_number=step_counter,
                    step_type="human_task",
                    task_type="approval",
                    assigned_to_user_id=donor_hod.user_id,
                    assigned_to_role=donor_hod.role_code,
                    description=f"Donor HOD Approval: {allocation.donor_name}",
                    inputs={
                        "allocation_ids": [
                            str(a.id) for a in allocations
                            if a.donor_department_id == donor_dept_id
                        ],
                        "donor_department_id": str(donor_dept_id),
                        "total_amount": sum(
                            a.allocated_amount for a in allocations
                            if a.donor_department_id == donor_dept_id
                        )
                    },
                    required=True,
                    can_skip=False,
                    timeout_minutes=2880,  # 2 days
                    escalation_config={
                        "escalate_after_minutes": 1440,  # 1 day
                        "escalate_to_role": "GM"
                    }
                )
            )
            step_counter += 1

    # Step 3: Check if SPG approval is needed
    total_requested = request.requested_amount
    requesting_dept = await dept_repo.get(request.requesting_department_id)
    spg_threshold = playbook_config.get("cross_utilization", {}).get(
        "approval_threshold",
        Decimal("500000")
    )

    needs_spg = total_requested > requesting_dept.available_budget

    if needs_spg:
        # Resolve SPG
        spg_approver = await approver_resolver.resolve_strategic_approver(
            workspace_id=request.workspace_id,
            approval_level="SPG"
        )

        steps.append(
            WorkflowStep(
                step_id=f"spg_approval_{step_counter}",
                step_number=step_counter,
                step_type="human_task",
                task_type="approval",
                assigned_to_user_id=spg_approver.user_id,
                assigned_to_role=spg_approver.role_code,
                description="Strategic Planning Group Approval",
                inputs={
                    "request_id": str(request.id),
                    "requested_amount": str(total_requested),
                    "available_budget": str(requesting_dept.available_budget),
                    "shortfall": str(total_requested - requesting_dept.available_budget)
                },
                required=True,
                can_skip=False,
                timeout_minutes=2880,  # 2 days
                escalation_config={
                    "escalate_after_minutes": 1440,
                    "escalate_to_role": "CFO"
                },
                condition={
                    "type": "amount_threshold",
                    "threshold": str(spg_threshold),
                    "current_value": str(total_requested)
                }
            )
        )
        step_counter += 1

    # Step 4: Execute Budget Transfers
    steps.append(
        WorkflowStep(
            step_id=f"transfer_budgets_{step_counter}",
            step_number=step_counter,
            step_type="activity",
            activity_name="transfer_budgets",
            description="Execute budget transfers",
            inputs={
                "request_id": str(request.id),
                "allocation_ids": [str(a.id) for a in allocations]
            },
            required=True,
            can_skip=False
        )
    )
    step_counter += 1

    # Step 5: Update statuses
    steps.append(
        WorkflowStep(
            step_id=f"update_status_{step_counter}",
            step_number=step_counter,
            step_type="activity",
            activity_name="update_cross_util_status",
            description="Mark cross-utilization as completed",
            inputs={
                "request_id": str(request.id),
                "status": "completed"
            },
            required=True,
            can_skip=False
        )
    )

    return steps
```

### 5.2 Step Types

#### Activity Steps (Automated)
- **validate_cross_util_request** - Validates request data
- **transfer_budgets** - Executes budget transfers
- **update_cross_util_status** - Updates request status
- **send_notifications** - Notifies stakeholders

#### Human Task Steps (Manual Approval)
- **donor_hod_approval** - Donor department HOD approves allocation
- **spg_approval** - Strategic approver reviews strategic alignment
- **requesting_hod_review** - Requesting HOD reviews allocations

#### Conditional Steps
- Steps that execute only if certain conditions are met
- Example: SPG approval only if amount > threshold
- Evaluated at workflow runtime

### 5.3 Step Dependencies

```
validate_crossutil_1
    │
    ├──> donor_hod_approval_dept1_2 ──┐
    ├──> donor_hod_approval_dept2_3 ──┤
    └──> donor_hod_approval_dept3_4 ──┤
                                       ├──> [CONDITIONAL] spg_approval_5
                                       │
                                       └──> transfer_budgets_6
                                            │
                                            └──> update_status_7
```

**Parallel vs Sequential:**
- Donor HOD approvals: **Parallel** (all can approve simultaneously)
- SPG approval: **Sequential** (only after ALL donor HODs approve)
- Transfer: **Sequential** (only after ALL approvals complete)

---

## 6. Preview Functionality

### 6.1 Preview Requirements

**User Stories:**

1. **As a Requesting HOD**, I want to see the complete approval flow before I allocate budget sources, so I can choose the path of least resistance.

2. **As a Requesting HOD**, I want to know if my allocation will trigger SPG approval, so I can adjust amounts if needed.

3. **As a Requesting HOD**, I want to see estimated approval timeline, so I can communicate with stakeholders.

4. **As a Finance Manager**, I want to see all pending cross-util requests and their approval status, so I can expedite bottlenecks.

### 6.2 Preview Response Format

```json
{
  "request_id": "uuid",
  "request_status": "allocated",
  "workflow_preview": {
    "total_steps": 5,
    "approval_steps": 3,
    "automated_steps": 2,
    "estimated_duration_days": 3,
    "critical_path": [
      "donor_hod_approval_dept1_2",
      "donor_hod_approval_dept2_3",
      "spg_approval_4",
      "transfer_budgets_5"
    ],
    "steps": [
      {
        "step_number": 1,
        "step_id": "validate_crossutil_1",
        "step_type": "activity",
        "description": "Validate cross-utilization request",
        "estimated_duration_minutes": 5,
        "required": true,
        "can_skip": false,
        "status": "pending"
      },
      {
        "step_number": 2,
        "step_id": "donor_hod_approval_dept1_2",
        "step_type": "human_task",
        "task_type": "approval",
        "description": "Donor HOD Approval: IT Department - Project Alpha",
        "assigned_to": {
          "user_id": "uuid",
          "user_name": "John Doe",
          "role_code": "HOD",
          "department_name": "IT"
        },
        "allocation_details": {
          "allocation_id": "uuid",
          "donor_project_name": "Project Alpha",
          "donor_department_name": "IT",
          "allocated_amount": "₹12,00,000"
        },
        "estimated_duration_minutes": 1440,
        "timeout_minutes": 2880,
        "required": true,
        "can_skip": false,
        "status": "pending",
        "parallel_with": ["donor_hod_approval_dept2_3"]
      },
      {
        "step_number": 3,
        "step_id": "donor_hod_approval_dept2_3",
        "step_type": "human_task",
        "task_type": "approval",
        "description": "Donor HOD Approval: Finance Department - Budget Reserve",
        "assigned_to": {
          "user_id": "uuid",
          "user_name": "Jane Smith",
          "role_code": "HOD",
          "department_name": "Finance"
        },
        "allocation_details": {
          "allocation_id": "uuid",
          "donor_project_name": "Budget Reserve",
          "donor_department_name": "Finance",
          "allocated_amount": "₹8,00,000"
        },
        "estimated_duration_minutes": 1440,
        "timeout_minutes": 2880,
        "required": true,
        "can_skip": false,
        "status": "pending",
        "parallel_with": ["donor_hod_approval_dept1_2"]
      },
      {
        "step_number": 4,
        "step_id": "spg_approval_4",
        "step_type": "human_task",
        "task_type": "approval",
        "description": "Strategic Planning Group Approval",
        "assigned_to": {
          "user_id": "uuid",
          "user_name": "Sarah Johnson",
          "role_code": "SPG",
          "department_name": null
        },
        "condition": {
          "type": "amount_threshold",
          "description": "Required because requested amount (₹20,00,000) exceeds department available budget (₹10,00,000)",
          "threshold": "₹5,00,000",
          "current_value": "₹20,00,000",
          "met": true
        },
        "estimated_duration_minutes": 1440,
        "timeout_minutes": 2880,
        "required": true,
        "can_skip": false,
        "status": "pending",
        "depends_on": ["donor_hod_approval_dept1_2", "donor_hod_approval_dept2_3"]
      },
      {
        "step_number": 5,
        "step_id": "transfer_budgets_5",
        "step_type": "activity",
        "description": "Execute budget transfers",
        "estimated_duration_minutes": 10,
        "required": true,
        "can_skip": false,
        "status": "pending",
        "depends_on": ["spg_approval_4"]
      }
    ],
    "warnings": [
      {
        "type": "spg_approval_required",
        "message": "This allocation will require SPG approval due to amount exceeding department budget",
        "severity": "medium",
        "recommendation": "Consider reducing allocation or splitting across multiple requests"
      }
    ],
    "recommendations": [
      {
        "type": "parallel_approvals",
        "message": "2 donor HOD approvals will run in parallel, potentially saving 1 day",
        "impact": "positive"
      }
    ],
    "timeline_summary": {
      "best_case_days": 2,
      "typical_case_days": 3,
      "worst_case_days": 5,
      "breakdown": [
        {
          "phase": "Donor HOD Approvals",
          "duration_days": 1,
          "note": "Parallel approvals from IT and Finance HODs"
        },
        {
          "phase": "SPG Approval",
          "duration_days": 1,
          "note": "Strategic review"
        },
        {
          "phase": "Budget Transfer",
          "duration_days": 0,
          "note": "Automated"
        }
      ]
    }
  }
}
```

### 6.3 Preview Generation Flow

```
User Allocates Budget Sources
    │
    ▼
POST /cross-utilization/{request_id}/allocate-from-projects
    │
    ├──> Save Allocations (status: pending)
    │
    └──> Generate Workflow Preview
         │
         ├──> Analyze Allocations
         │    - Count unique donor departments
         │    - Calculate total amount
         │    - Check thresholds
         │
         ├──> Resolve Approvers
         │    - Get donor HODs
         │    - Get SPG (if needed)
         │
         ├──> Generate Steps
         │    - Create approval steps
         │    - Create activity steps
         │    - Apply conditions
         │
         ├──> Calculate Timeline
         │    - Estimate each step duration
         │    - Identify parallel paths
         │    - Sum critical path
         │
         └──> Format Response
              - User-friendly descriptions
              - Warnings & recommendations
              - Return to user
```

**User Can:**
1. **Review Preview** - See complete flow
2. **Adjust Allocations** - Modify to simplify flow
3. **Confirm & Execute** - Start workflow
4. **Cancel** - Discard allocations

---

## 7. Implementation Plan

### Day 1: Core Engine & Preview

#### Morning (4 hours)
**Task 1.1: Entity Fixes**
- Add missing fields to `CrossUtilizationRequest`:
  - `requesting_department_id` (UUID, nullable)
  - `fiscal_year` (Integer)
- Add migration script
- Test entity creation/retrieval

**Task 1.2: Approver Resolver Service**
- Create `ApproverResolver` class
- Implement `resolve_department_hod()`
- Implement `resolve_strategic_approver()`
- Implement `resolve_multiple_hods()`
- Unit tests for resolver

#### Afternoon (4 hours)
**Task 1.3: Workflow Generation Engine (Part 1)**
- Create `WorkflowGenerationEngine` class
- Implement `_analyze_allocations()` - Extract donor info
- Implement `_resolve_approvers()` - Get users for roles
- Implement `_generate_steps()` - Create workflow steps
- Unit tests for step generation

**Task 1.4: Preview Formatter**
- Create `WorkflowPreviewFormatter` class
- Implement `format_for_display()` - Format steps for UI
- Implement `calculate_timeline()` - Estimate durations
- Implement `identify_critical_path()` - Find dependencies
- Unit tests for formatter

### Day 2: Integration & API

#### Morning (4 hours)
**Task 2.1: Workflow Generation Engine (Part 2)**
- Implement `generate_workflow()` - Main entry point
- Implement `preview_workflow()` - Preview without execution
- Implement `execute_workflow()` - Start Temporal workflow
- Integration tests with real allocations

**Task 2.2: API Endpoint for Preview**
- Add `GET /cross-utilization/{request_id}/preview` endpoint
- Integrate with WorkflowGenerationEngine
- Add response formatting
- API tests

#### Afternoon (4 hours)
**Task 2.3: Update Allocation Endpoint**
- Modify `POST /{request_id}/allocate-from-projects`
- Auto-generate preview after allocations saved
- Include preview in response
- Update API contract

**Task 2.4: Temporal Workflow Definition**
- Create dynamic workflow function
- Accept generated steps as input
- Execute steps in correct order
- Handle parallel execution
- Handle conditional steps
- Error handling & retries

### Testing & Documentation (Ongoing)
- Unit tests for all new classes/methods
- Integration tests for end-to-end flow
- API tests for new endpoints
- Update API documentation
- Update design document with actual implementation details

---

## 8. API Specifications

### 8.1 Allocate from Projects (Enhanced)

**Endpoint:** `POST /cross-utilization/{request_id}/allocate-from-projects`

**Request:**
```json
{
  "allocations": [
    {
      "donor_project_id": "uuid",
      "allocated_amount": 1200000
    },
    {
      "donor_project_id": "uuid",
      "allocated_amount": 800000
    }
  ],
  "allocated_by": "uuid",
  "allocated_by_role": "HOD",
  "notes": "Allocating from IT and Finance department projects"
}
```

**Response (Enhanced with Preview):**
```json
{
  "request_id": "uuid",
  "allocations": [
    {
      "id": "uuid",
      "donor_project_id": "uuid",
      "donor_project_name": "Project Alpha",
      "donor_department_id": "uuid",
      "donor_department_name": "IT",
      "allocated_amount": 1200000,
      "status": "pending"
    },
    {
      "id": "uuid",
      "donor_project_id": "uuid",
      "donor_project_name": "Budget Reserve",
      "donor_department_id": "uuid",
      "donor_department_name": "Finance",
      "allocated_amount": 800000,
      "status": "pending"
    }
  ],
  "request_status": "allocated",
  "workflow_preview": {
    // Full preview object (see section 6.2)
  }
}
```

### 8.2 Get Workflow Preview

**Endpoint:** `GET /cross-utilization/{request_id}/preview`

**Query Params:**
- `include_warnings` (optional, default: true)
- `include_recommendations` (optional, default: true)

**Response:**
```json
{
  "request_id": "uuid",
  "request_status": "allocated",
  "workflow_preview": {
    // Full preview object (see section 6.2)
  }
}
```

### 8.3 Execute Workflow

**Endpoint:** `POST /cross-utilization/{request_id}/execute`

**Request:**
```json
{
  "confirmed_by": "uuid",
  "notes": "Confirmed after reviewing preview"
}
```

**Response:**
```json
{
  "request_id": "uuid",
  "workflow_id": "temporal-workflow-id",
  "workflow_run_id": "temporal-run-id",
  "status": "running",
  "started_at": "2025-01-07T10:30:00Z",
  "steps": [
    {
      "step_id": "validate_crossutil_1",
      "status": "completed",
      "completed_at": "2025-01-07T10:30:05Z"
    },
    {
      "step_id": "donor_hod_approval_dept1_2",
      "status": "pending",
      "assigned_to": {
        "user_id": "uuid",
        "user_name": "John Doe"
      }
    }
  ]
}
```

### 8.4 Get Available Projects

**Endpoint:** `GET /cross-utilization/available-projects`

**Query Params:**
- `department_id` (optional) - Filter to specific department
- `min_available_budget` (optional) - Minimum budget required

**Response:**
```json
{
  "projects": [
    {
      "project_id": "uuid",
      "project_name": "Project Alpha",
      "project_no": "AOP-2025-001",
      "department_id": "uuid",
      "department_name": "IT",
      "total_budget": 50000000,
      "allocated_amount": 30000000,
      "reserved": 5000000,
      "available_budget": 15000000
    }
  ],
  "total_available": 15000000
}
```

---

## 9. Database Schema

### 9.1 Entity Updates

#### CrossUtilizationRequest (Updated)

```python
class CrossUtilizationRequest(BaseEntity):
    # ... existing fields ...

    # NEW FIELDS
    requesting_department_id: Mapped[UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("departments.id"),
        nullable=True,
        comment="Department requesting budget (denormalized for performance)"
    )

    fiscal_year: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Fiscal year for budget transfer"
    )

    # NEW: Workflow tracking
    workflow_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        comment="Temporal workflow ID"
    )

    workflow_run_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        comment="Temporal workflow run ID"
    )

    workflow_status: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
        comment="Current workflow status"
    )

    workflow_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    workflow_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )
```

#### CrossUtilizationAllocation (No changes needed)

Already has all necessary fields:
- `donor_project_id` (correct - not source_project_id)
- `donor_department_id`
- `donor_budget_id`

### 9.2 New Tables (Optional - For Advanced Features)

#### WorkflowStepExecution (Optional - for detailed tracking)

```python
class WorkflowStepExecution(BaseEntity):
    __tablename__ = "workflow_step_executions"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    # Reference
    request_id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cross_utilization_requests.id"),
        nullable=False
    )

    # Step info
    step_id: Mapped[str] = mapped_column(String(255), nullable=False)
    step_number: Mapped[int] = mapped_column(Integer, nullable=False)
    step_type: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=True)

    # Execution
    status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="pending"
    )  # pending, in_progress, completed, failed, skipped

    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    # Approver (if human task)
    assigned_to_user_id: Mapped[UUID | None] = mapped_column(
        UUID(as_uuid=True),
        nullable=True
    )

    assigned_to_role: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )

    # Result
    outcome: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True
    )  # approved, rejected, auto_completed

    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Metadata
    input_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    output_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
```

---

## 10. Testing Strategy

### 10.1 Unit Tests

**Test: ApproverResolver**
```python
class TestApproverResolver:
    async def test_resolve_department_hod_success(self):
        """Test successful HOD resolution"""

    async def test_resolve_department_hod_no_assignee(self):
        """Test fallback when no HOD assigned"""

    async def test_resolve_multiple_hods(self):
        """Test resolving HODs for multiple departments"""

    async def test_resolve_spg(self):
        """Test SPG approver resolution"""
```

**Test: WorkflowGenerationEngine**
```python
class TestWorkflowGenerationEngine:
    async def test_generate_steps_single_donor(self):
        """Test workflow with 1 donor department"""

    async def test_generate_steps_multiple_donors(self):
        """Test workflow with multiple donor departments"""

    async def test_generate_steps_with_spg(self):
        """Test workflow with SPG approval required"""

    async def test_generate_steps_without_spg(self):
        """Test workflow without SPG approval"""

    async def test_parallel_approvals(self):
        """Test parallel donor HOD approvals"""
```

**Test: WorkflowPreviewFormatter**
```python
class TestWorkflowPreviewFormatter:
    def test_format_for_display(self):
        """Test preview formatting"""

    def test_calculate_timeline(self):
        """Test timeline calculation"""

    def test_identify_critical_path(self):
        """Test critical path identification"""

    def test_warnings_generation(self):
        """Test warning generation for SPG threshold"""
```

### 10.2 Integration Tests

**Test: End-to-End Preview Generation**
```python
class TestCrossUtilPreviewE2E:
    async def test_allocate_and_preview(self):
        """
        1. Create cross-util request
        2. Allocate from 2 projects
        3. Verify preview generated
        4. Verify correct approvers resolved
        5. Verify timeline calculated
        """

    async def test_preview_with_spg_trigger(self):
        """
        Test preview when allocation triggers SPG approval
        """

    async def test_execute_workflow_from_preview(self):
        """
        1. Generate preview
        2. Execute workflow
        3. Verify workflow started in Temporal
        4. Verify first step executed
        """
```

### 10.3 API Tests

**Test: API Endpoints**
```python
class TestCrossUtilAPI:
    async def test_allocate_returns_preview(self):
        """POST /allocate returns preview in response"""

    async def test_get_preview_endpoint(self):
        """GET /preview returns workflow preview"""

    async def test_execute_endpoint(self):
        """POST /execute starts workflow"""

    async def test_available_projects_endpoint(self):
        """GET /available-projects returns donors"""
```

### 10.4 Temporal Workflow Tests

**Test: Dynamic Workflow Execution**
```python
class TestTemporalDynamicWorkflow:
    async def test_execute_generated_workflow(self):
        """Execute workflow with generated steps"""

    async def test_parallel_donor_approvals(self):
        """Verify donor HODs can approve in parallel"""

    async def test_conditional_spg_execution(self):
        """Verify SPG step executes only when needed"""

    async def test_workflow_rejection_handling(self):
        """Verify budget release on rejection"""
```

---

## 11. Flow Diagrams

### 11.1 Overall Flow

```mermaid
sequenceDiagram
    participant User as Requesting HOD
    participant API as API Gateway
    participant Engine as Workflow Engine
    participant Resolver as Approver Resolver
    participant Temporal as Temporal
    participant DB as Database

    User->>API: POST /allocate-from-projects
    API->>DB: Save allocations (pending)
    API->>Engine: Generate preview
    Engine->>DB: Get allocations
    Engine->>Resolver: Resolve approvers
    Resolver->>DB: Query business roles
    Resolver-->>Engine: Approvers list
    Engine->>Engine: Generate steps
    Engine->>Engine: Calculate timeline
    Engine-->>API: Workflow preview
    API-->>User: Allocations + Preview

    User->>User: Review preview
    User->>API: POST /execute
    API->>Engine: Execute workflow
    Engine->>Temporal: Start workflow
    Temporal->>Temporal: Execute steps
    Temporal-->>API: Workflow started
    API-->>User: Workflow execution result
```

### 11.2 Step Generation Logic

```mermaid
flowchart TD
    Start([Allocate Budget Sources]) --> Parse[Parse Allocations]
    Parse --> Count[Count Unique Donor Depts]

    Count --> GenVal[Generate Validation Step]
    GenVal --> LoopDonor{For Each Donor Dept}

    LoopDonor -->|More depts| ResolveHOD[Resolve Donor HOD]
    ResolveHOD --> CreateApproval[Create Approval Step]
    CreateApproval --> LoopDonor

    LoopDonor -->|Done| CheckSPG{Amount > Threshold?}
    CheckSPG -->|Yes| ResolveSPG[Resolve SPG]
    ResolveSPG --> CreateSPGStep[Create SPG Step]
    CreateSPGStep --> GenTransfer[Generate Transfer Step]

    CheckSPG -->|No| GenTransfer
    GenTransfer --> GenUpdate[Generate Update Step]
    GenUpdate --> End([Return Steps])
```

### 11.3 Preview Display Flow

```mermaid
flowchart LR
    Steps[Generated Steps] --> Format[Format for Display]
    Format --> Timeline[Calculate Timeline]
    Timeline --> Critical[Identify Critical Path]
    Critical --> Warnings[Generate Warnings]
    Warnings --> Recommendations[Generate Recommendations]
    Recommendations --> Response[Preview Response]
    Response --> UI[Display to User]
```

---

## 12. Success Metrics

### 12.1 Performance Metrics

- **Preview Generation:** < 500ms (95th percentile)
- **Workflow Execution Start:** < 2 seconds
- **Database Queries:** < 10 queries for preview generation
- **API Response Time:** < 1 second end-to-end

### 12.2 Accuracy Metrics

- **Approver Resolution:** 100% accuracy (correct HODs identified)
- **SPG Trigger:** 100% accuracy (correct conditional logic)
- **Timeline Estimation:** Within 20% of actual duration
- **Critical Path:** 100% accuracy (correct dependencies)

### 12.3 Usability Metrics

- **User Understanding:** Users understand preview without help (measured via user testing)
- **Adjustment Rate:** % of users who adjust allocations after seeing preview
- **Confirmation Rate:** % of previews that lead to workflow execution
- **Error Rate:** < 1% of workflows fail due to incorrect step generation

---

## 13. Risks & Mitigation

### 13.1 Technical Risks

**Risk 1: Temporal Integration Complexity**
- **Impact:** High
- **Probability:** Medium
- **Mitigation:**
  - Start with simple sequential workflow
  - Add parallelism in Phase 2
  - Extensive integration testing
  - Temporal playground for testing

**Risk 2: Approver Resolution Failures**
- **Impact:** High
- **Probability:** Low
- **Mitigation:**
  - Comprehensive fallback logic
  - Alert admins if no approver found
  - Allow manual approver assignment
  - Extensive test coverage for edge cases

**Risk 3: Performance Degradation**
- **Impact:** Medium
- **Probability:** Low
- **Mitigation:**
  - Database query optimization
  - Caching of approver lookups
  - Async processing for preview
  - Load testing before release

### 13.2 Business Risks

**Risk 1: Complex Workflows Discourage Usage**
- **Impact:** Medium
- **Probability:** Medium
- **Mitigation:**
  - Clear warnings in preview
  - Suggest simpler alternatives
  - Provide allocation recommendations
  - User training and documentation

**Risk 2: Timeline Estimates Inaccurate**
- **Impact:** Low
- **Probability:** Medium
- **Mitigation:**
  - Use historical data for estimates
  - Show ranges (best/typical/worst case)
  - Update estimates based on actual durations
  - Don't promise exact dates

---

## 14. Future Enhancements (Phase 2+)

### 14.1 AI-Powered Allocation Suggestions

**Feature:** Recommend optimal budget sources

**Input:**
- Requested amount
- Department context
- Historical allocation patterns

**Output:**
- Suggested projects to pull from
- Optimal amounts from each
- Predicted approval success rate

### 14.2 Batch Cross-Utilization

**Feature:** Handle multiple requests in one approval cycle

**Use Case:** Finance team reviews all pending cross-util requests weekly

**Benefits:**
- Reduced approval overhead
- Better strategic visibility
- Batch budget transfers

### 14.3 What-If Analysis

**Feature:** Preview different allocation strategies

**Use Case:** HOD wants to compare:
- Option A: Pull from 1 big project (triggers SPG)
- Option B: Pull from 3 small projects (no SPG)

**Benefits:**
- Informed decision making
- Optimize approval path
- Risk assessment

### 14.4 Approval Timeline Tracking

**Feature:** Track actual vs estimated timelines

**Benefits:**
- Improve future estimates
- Identify bottlenecks
- Approver performance metrics
- Predictive analytics

---

## 15. Conclusion

This design document provides a comprehensive blueprint for implementing dynamic workflow generation and preview for cross-utilization within the same department. The solution is:

- **Dynamic:** Adapts to actual allocations
- **Transparent:** Clear preview before execution
- **Efficient:** Parallel approvals where possible
- **Maintainable:** Configuration-driven, not hardcoded
- **Scalable:** Handles 1 to N donor departments

**Next Steps:**
1. Review and approve design
2. Begin Day 1 implementation
3. Daily standup for progress tracking
4. User testing after Day 2
5. Production deployment

---

**Prepared By:** Claude AI
**Date:** 2025-01-07
**Version:** 1.0
**Status:** Ready for Review & Implementation
