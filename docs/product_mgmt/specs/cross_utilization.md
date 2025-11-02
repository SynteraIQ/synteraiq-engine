# Cross-Utilization – Technical Specification

## Purpose
Enables budget reallocation from existing projects to new proposals when budget is insufficient.

**Key Principles:**
- Generic, role-based workflow (no hardcoded approvers)
- Uses BudgetAllocation as universal budget entity
- Dynamic role resolution via BusinessRole + RoleMap
- Two types: Internal (same dept) & External (cross-dept)

---

## Architecture Integration

### Playbook Framework
```
Playbook: CapEx
  ├── BusinessRoles: HOD, SPG, Finance Manager
  ├── RoleMap: Dynamic user assignments
  └── Workflows:
      ├── CapEx Proposal
      └── Cross-Utilization (this spec)
```

### Role Resolution
```python
# Never hardcode users!
❌ approver_id = "neha@gmr.com"

# Always resolve dynamically
✅ approver = resolve_role(
    account_id=account.id,
    role_code="HOD",
    department_id=dept.id
)
```

---

## Business Rules

### Internal Cross-Utilization
1. Initiator (any user with proposal permissions) submits request
2. System resolves **HOD role** for initiator's department dynamically
3. HOD reviews and selects budget sources (projects) from **own department**
4. HOD can **edit amounts** from each budget source
5. HOD can **add/remove** budget sources
6. System validates: `total_allocated === requested_amount`
7. **Strategic Approver involved ONLY IF**: `requested_amount > department.available_budget`
8. Budget remains within same department

### External Cross-Utilization
1. Initiator submits request from **different department**
2. System resolves **HOD role** for **source department** dynamically
3. Source HOD reviews and selects budget sources from **their department**
4. Source HOD can **edit amounts** from each budget source
5. Source HOD can **add/remove** budget sources
6. System validates: `total_allocated === requested_amount`
7. **Strategic Approver ALWAYS involved** for cross-department transfers
8. Strategic Approver's role: Find/optimize budget allocation
9. Budget ownership transfers from source dept to requesting dept

### Role Resolution (Generic)
```python
# Roles are configured via BusinessRole + RoleMap
# Common roles for cross-utilization:
# - Department approver (e.g., HOD, Department Manager)
# - Strategic approver (e.g., SPG, Finance Head, CFO)
# - Budget controller (optional)

# System resolves at runtime:
dept_approver = resolve_role(
    role_code=config.department_approver_role,  # e.g., "HOD"
    department_id=dept.id
)

strategic_approver = resolve_role(
    role_code=config.strategic_approver_role,   # e.g., "SPG" or "CFO"
    workspace_id=workspace.id
)
```

---

## Data Model

### BudgetAllocation (Existing - Reference)
```python
class BudgetAllocation(BaseEntity, StandardEntityMixin):
    """
    Universal budget tracking entity.
    Used for departments, projects, proposals, workspaces, etc.
    """
    __tablename__ = "budget_allocations"

    # Identification
    account_id: Mapped[UUID]
    workspace_id: Mapped[Optional[UUID]]
    fiscal_year: Mapped[int]                # 2024, 2025

    # Polymorphic - what this budget is for
    allocation_type: Mapped[str]            # 'department' | 'project' | 'proposal' | 'workspace'
    entity_type: Mapped[str]                # 'Department' | 'AOPProject' | 'CapExProposal'
    entity_id: Mapped[UUID]                 # Foreign key to the entity

    # Budget tracking
    allocated_amount: Mapped[Decimal]       # Original allocation
    available_amount: Mapped[Decimal]       # Current available
    spent_amount: Mapped[Decimal]           # Already spent
    committed_amount: Mapped[Decimal]       # Reserved/pending

    # Status
    status: Mapped[str]                     # 'active' | 'locked' | 'closed'

    # Metadata
    currency: Mapped[str] = mapped_column(String(3), default='INR')
    notes: Mapped[Optional[str]]
```

### CrossUtilizationRequest
```python
class CrossUtilizationRequest(BaseEntity, StandardEntityMixin):
    """
    Generic cross-utilization request.
    Can be triggered by ANY entity type (Proposal, Initiative, Project, etc.)
    """
    __tablename__ = "cross_utilization_requests"

    # Core identifiers
    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), nullable=False)
    workspace_id: Mapped[Optional[UUID]] = mapped_column(ForeignKey("workspaces.id"), nullable=True)

    # Polymorphic trigger entity (GENERIC!)
    triggering_entity_type: Mapped[str] = mapped_column(String(100), nullable=False)
    # Examples: 'CapExProposal', 'Initiative', 'HRRequest', 'ProcurementRequest'

    triggering_entity_id: Mapped[UUID] = mapped_column(nullable=False)
    # The actual ID of the entity (proposal_id, initiative_id, etc.)

    # Playbook context
    playbook_id: Mapped[UUID] = mapped_column(ForeignKey("playbooks.id"), nullable=False)

    # Request type
    type: Mapped[str] = mapped_column(String(20), nullable=False)  # 'internal' | 'external'

    # Requesting entity (who needs the budget)
    requesting_entity_type: Mapped[str] = mapped_column(String(50), nullable=False)
    # 'Department', 'Workspace', 'User', 'Project', 'Account', etc.

    requesting_entity_id: Mapped[UUID] = mapped_column(nullable=False)
    # ID of the requesting entity

    # NOTE: Generic requesting entity!
    # Can be:
    # - Department (most common)
    # - Workspace (cross-dept initiatives)
    # - User (personal budgets)
    # - Project (project-to-project transfers)
    # - Account (account-level programs)
    #
    # Approver routing determined by:
    # - request.type (internal/external)
    # - requesting_entity_type (dept/workspace/account)
    # - Playbook configuration (role mappings)

    # Initiator
    initiated_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)

    # Budget details
    requested_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    total_allocated: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=0)  # Sum of allocations

    # Justification
    justification: Mapped[Optional[str]] = mapped_column(Text)

    # Simple status (this is a workflow activity, not standalone approval)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default='draft'
    )  # 'draft' | 'submitted' | 'allocated' | 'approved' | 'rejected' | 'transferred'

    # Note: CrossUtilization is part of larger workflow (e.g., CapEx Proposal)
    # - Approvals tracked via workflow_runs.approval_requests
    # - This entity just tracks budget allocation details
    # - Workflow orchestrates the approval flow

    # Relationships
    allocations: Mapped[list["CrossUtilizationAllocation"]] = relationship(
        "CrossUtilizationAllocation",
        back_populates="request",
        cascade="all, delete-orphan"
    )
    playbook: Mapped["Playbook"] = relationship("Playbook")

    # Note: No direct FK to triggering entity (polymorphic)
    # Use triggering_entity_type + triggering_entity_id to query
```

### CrossUtilizationAllocation
```python
class CrossUtilizationAllocation(BaseEntity, StandardEntityMixin):
    """
    Links cross-utilization requests to budget sources.
    Uses BudgetAllocation as the universal budget entity.
    """
    __tablename__ = "cross_utilization_allocations"

    # Parent request
    cross_utilization_request_id: Mapped[UUID] = mapped_column(
        ForeignKey("cross_utilization_requests.id", ondelete="CASCADE"),
        nullable=False
    )

    # Budget references (KEY: uses BudgetAllocation!)
    donor_budget_id: Mapped[UUID] = mapped_column(
        ForeignKey("budget_allocations.id"),
        nullable=False
    )  # Source budget (project, department, etc.)

    receiver_budget_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("budget_allocations.id"),
        nullable=True
    )  # Destination budget (proposal) - set after approval

    # Allocation details
    allocated_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)

    # Status tracking
    status: Mapped[str] = mapped_column(
        String(20),
        default='pending'
    )  # 'pending' | 'committed' | 'transferred' | 'cancelled'

    # Denormalized for UI performance
    donor_name: Mapped[Optional[str]] = mapped_column(String(255))
    donor_code: Mapped[Optional[str]] = mapped_column(String(50))
    donor_available_budget: Mapped[Optional[Decimal]]

    # Audit
    allocated_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    allocated_at: Mapped[datetime] = mapped_column(default=lambda: datetime.utcnow())
    transferred_at: Mapped[Optional[datetime]]

    # Relationships
    request: Mapped["CrossUtilizationRequest"] = relationship(
        "CrossUtilizationRequest",
        back_populates="allocations"
    )
    donor_budget: Mapped["BudgetAllocation"] = relationship(
        "BudgetAllocation",
        foreign_keys=[donor_budget_id]
    )
    receiver_budget: Mapped[Optional["BudgetAllocation"]] = relationship(
        "BudgetAllocation",
        foreign_keys=[receiver_budget_id]
    )
```

---

## Design Decisions

### Field Analysis: Generic Requesting Entity

| Field | Type | Purpose | Status | Reasoning |
|-------|------|---------|--------|-----------|
| `requesting_entity_type` | String (required) | What type needs budget | ✅ **Keep** | Generic: Department, Workspace, User, etc. |
| `requesting_entity_id` | UUID (required) | Which entity needs budget | ✅ **Keep** | Generic: Any entity ID |
| `source_department_id` | ~~UUID~~ | ~~Primary source dept~~ | ❌ **Removed** | Redundant and limiting |

#### Why Generic Requesting Entity?

**Problem with `requesting_department_id`:**
```python
# ❌ Limits requesters to departments only
requesting_department_id = IT

# But requesters can be:
- Departments (most common)
- Workspaces (cross-dept initiatives)
- Users (personal budgets)
- Projects (project-to-project transfers)
- Account (account-level programs)
- External partners (future)

# One field can't capture this flexibility
```

**Solution: Polymorphic Requesting Entity**
```python
# ✅ Generic requesting entity
requesting_entity_type = "Department"
requesting_entity_id = IT_dept_id

# Or:
requesting_entity_type = "Workspace"
requesting_entity_id = Delhi_Airport_id

# Or:
requesting_entity_type = "User"
requesting_entity_id = user_id

# Or:
requesting_entity_type = "Project"
requesting_entity_id = project_id
```

#### Better Solution: Derive from Allocations

**Truth is in the allocations:**
```python
# Allocations can reference ANY budget source
allocations = [
    {donor_budget_id: project_budget_1},      # Project (Ops dept)
    {donor_budget_id: project_budget_2},      # Project (Marketing dept)
    {donor_budget_id: workspace_pool_budget}, # Workspace (no dept)
    {donor_budget_id: account_reserve_budget} # Account (no dept)
]

# Query sources dynamically
sources = [
    BudgetAllocation.get(alloc.donor_budget_id)
    for alloc in allocations
]

# Get involved departments
involved_depts = unique([
    budget.entity.department_id
    for budget in sources
    if budget.entity_type == 'AOPProject'
])
```

#### Approval Routing (Generic Requesting Entity)

**Internal Request:**
```python
request.type = 'internal'
request.requesting_entity_type = 'Department'
request.requesting_entity_id = IT_dept_id

# Route to requesting entity's approver
if requesting_entity_type == 'Department':
    approver = resolve_role(
        role_code="HOD",
        department_id=requesting_entity_id
    )
elif requesting_entity_type == 'Workspace':
    approver = resolve_role(
        role_code="WORKSPACE_MANAGER",
        workspace_id=requesting_entity_id
    )
elif requesting_entity_type == 'User':
    approver = resolve_role(
        role_code="USER_BUDGET_APPROVER",
        user_id=requesting_entity_id
    )
# etc.
```

**External Request:**
```python
request.type = 'external'
# Any requesting entity type

# Always route to Strategic Approver
approver = resolve_role(
    role_code="SPG",
    workspace_id=workspace.id
)
# Strategic approver can allocate from ANYWHERE
# to ANY requesting entity
```

#### Benefits of Generic Design

- ✅ Not limiting to departments (requesters)
- ✅ Not limiting to departments (sources)
- ✅ Supports workspace/account budgets
- ✅ Supports user-level budgets
- ✅ Supports project-to-project transfers
- ✅ Supports multi-source allocations
- ✅ Simpler model (polymorphic fields)
- ✅ Clearer semantics (entity type drives routing)
- ✅ More flexible for custom playbooks
- ✅ Future-proof (external partners, etc.)

---

## Polymorphic Design Pattern

### Why Polymorphic?
Cross-utilization is a **reusable capability** that can be triggered by:
- CapEx Proposals (finance playbook)
- HR Hiring Requests (HR playbook)
- Procurement Orders (procurement playbook)
- Project Initiatives (operations playbook)
- **ANY custom playbook entity**

### How It Works
```python
# Instead of hardcoded FK:
proposal_id: UUID  # ❌ Only works for CapEx

# Use polymorphic pattern:
triggering_entity_type: str  # ✅ Works for anything
triggering_entity_id: UUID
```

### Examples Across Playbooks

#### CapEx Playbook
```python
CrossUtilizationRequest(
    triggering_entity_type='CapExProposal',
    triggering_entity_id=proposal.id,
    playbook_id=capex_playbook.id,
    ...
)
```

#### HR Playbook
```python
CrossUtilizationRequest(
    triggering_entity_type='HiringRequest',
    triggering_entity_id=hiring_req.id,
    playbook_id=hr_playbook.id,
    ...
)
```

#### Custom Playbook
```python
CrossUtilizationRequest(
    triggering_entity_type='ProjectInitiative',
    triggering_entity_id=initiative.id,
    playbook_id=custom_playbook.id,
    ...
)
```

### Query Pattern
```python
# Get all cross-util requests for a specific entity
requests = CrossUtilizationRequest.query.filter(
    triggering_entity_type='CapExProposal',
    triggering_entity_id=proposal.id
).all()

# Get the triggering entity (dynamic)
if request.triggering_entity_type == 'CapExProposal':
    entity = await CapExProposal.get(request.triggering_entity_id)
elif request.triggering_entity_type == 'HiringRequest':
    entity = await HiringRequest.get(request.triggering_entity_id)
# ... etc
```

### Benefits
- ✅ Reusable across all playbooks
- ✅ No schema changes for new playbooks
- ✅ Consistent cross-utilization logic
- ✅ Single table for all requests
- ✅ Easy to audit and report

---

## Workflows

### Internal Cross-Utilization Workflow

```
┌─────────────────────────────────────────────────────────┐
│ 1. User Creates Entity (e.g., CapEx Proposal)          │
│    - Amount: ₹50L                                       │
│    - Department Budget: ₹30L (via BudgetAllocation)     │
│    - Shortfall: ₹20L                                    │
│    - Entity Type: 'CapExProposal'                       │
└─────────────────────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────────────────────┐
│ 2. User Submits Internal Cross-Util Request            │
│    - triggering_entity_type: 'CapExProposal' (generic!) │
│    - triggering_entity_id: proposal.id                  │
│    - type: 'internal'                                   │
│    - requesting_entity_type: 'Department'               │
│    - requesting_entity_id: IT_dept_id                   │
│    - requested_amount: ₹20L                             │
│    - playbook_id: CapEx                                 │
│    - status: 'pending_first_level_approver'             │
│                                                         │
│    Note: Fully generic!                                 │
│    Sources determined by allocations later.             │
└─────────────────────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────────────────────┐
│ 3. Trigger Workflow Activity (Part of Larger Workflow) │
│    # Cross-Utilization is a workflow activity           │
│    # within CapEx Proposal workflow                     │
│                                                         │
│    request.status = 'submitted'                         │
│    await workflow_service.trigger_activity(             │
│        workflow_run_id=proposal.workflow_run_id,        │
│        activity_type='cross_utilization',               │
│        activity_data={                                  │
│            'request_id': request.id,                    │
│            'type': request.type,                        │
│            'requesting_entity_type': ...,               │
│            'requesting_entity_id': ...,                 │
│            'requested_amount': ...                      │
│        }                                                │
│    )                                                    │
│                                                         │
│    # Workflow will create ApprovalRequests dynamically  │
│    # based on playbook configuration                    │
└─────────────────────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────────────────────┐
│ 4. Approver Reviews & Allocates Budgets                │
│    # For INTERNAL: Query dept budgets                   │
│    if request.type == 'internal':                       │
│        budgets = BudgetAllocation.query.filter(         │
│            department_id=request.requesting_dept,       │
│            available_amount > 0                         │
│        )  # Projects, dept reserves, etc.               │
│                                                         │
│    # For EXTERNAL: Query ALL available budgets          │
│    else:                                                │
│        budgets = BudgetAllocation.query.filter(         │
│            workspace_id=workspace.id,                   │
│            available_amount > 0                         │
│        )  # Any source: projects, depts, workspace      │
│                                                         │
│    # Approver selects ANY budgets (flexible!):          │
│    allocations = [                                      │
│        {donor_budget_id: project_A_budget, amount: ₹10L},│
│        {donor_budget_id: workspace_pool, amount: ₹3L},  │
│        {donor_budget_id: project_B_budget, amount: ₹7L} │
│    ]                                                    │
│    Total: ₹20L ✅                                       │
│    Sources: Project (Ops), Workspace, Project (IT)      │
└─────────────────────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────────────────────┐
│ 5. Workflow Handles Approval & Routing                 │
│    # Workflow orchestrates approvals                    │
│    approval_request = ApprovalRequest.get_for_activity(request.id)│
│    approval_request.status = 'approved'                 │
│    approval_request.decided_by = approver.id            │
│    approval_request.comment = comments                  │
│                                                         │
│    # Mark activity complete                             │
│    request.status = 'allocated'                         │
│                                                         │
│    # Workflow determines next steps                     │
│    # - May create additional approval requests          │
│    # - May proceed to final approval                    │
│    # - May trigger budget transfer                      │
│    workflow.signal('cross_utilization_allocated')       │
└─────────────────────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────────────────────┐
│ 6. Budget Transfer (BudgetAllocation Updates)          │
│    # For each allocation:                               │
│    for alloc in allocations:                            │
│        # 1. Reduce donor budget                         │
│        donor = BudgetAllocation.get(alloc.donor_budget_id)│
│        donor.available_amount -= alloc.amount           │
│        donor.committed_amount += alloc.amount           │
│                                                         │
│        # 2. Create/update receiver budget               │
│        receiver = BudgetAllocation.create(              │
│            entity_type='CapExProposal',                 │
│            entity_id=proposal.id,                       │
│            allocated_amount=alloc.amount                │
│        )                                                │
│        alloc.receiver_budget_id = receiver.id           │
│        alloc.status = 'transferred'                     │
│                                                         │
│    # 3. Update request                                  │
│    request.status = 'approved'                          │
└─────────────────────────────────────────────────────────┘
```

### External Cross-Utilization Workflow

```
┌─────────────────────────────────────────────────────────┐
│ 1. User Creates Entity (e.g., CapEx Proposal)          │
│    - Amount: ₹50L                                       │
│    - IT Department Budget: ₹30L (BudgetAllocation)      │
│    - Shortfall: ₹20L                                    │
│    - Entity Type: 'CapExProposal'                       │
└─────────────────────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────────────────────┐
│ 2. User Submits External Cross-Util Request            │
│    - triggering_entity_type: 'CapExProposal' (generic!) │
│    - triggering_entity_id: proposal.id                  │
│    - type: 'external'                                   │
│    - requesting_entity_type: 'Department'               │
│    - requesting_entity_id: IT_dept_id                   │
│    - requested_amount: ₹20L                             │
│    - playbook_id: CapEx                                 │
│    - status: 'pending'                                  │
│                                                         │
│    Note: No source specified!                           │
│    Approver decides sources.                            │
└─────────────────────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────────────────────┐
│ 3. Trigger Workflow Activity (External)                 │
│    # External always goes to higher authority           │
│    # Configuration from playbook manifest               │
│    role_code = playbook.manifest['cross_utilization']['next_level_approver_role']│
│                                                         │
│    request.status = 'submitted'                         │
│    await workflow_service.trigger_activity(             │
│        workflow_run_id=proposal.workflow_run_id,        │
│        activity_type='cross_utilization_external',      │
│        activity_data={                                  │
│            'request_id': request.id,                    │
│            'type': 'external',                          │
│            'role_code': role_code                       │
│        }                                                │
│    )                                                    │
│                                                         │
│    # Workflow will create ApprovalRequest for role_code│
│    # and resolve to user (e.g., Manish Verma - SPG)    │
└─────────────────────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────────────────────┐
│ 4. Next-Level Approver Reviews & Allocates             │
│    # Query ALL available budgets (full flexibility!)    │
│    budgets = BudgetAllocation.query.filter(             │
│        workspace_id=workspace.id,                       │
│        available_amount > 0                             │
│    )  # Projects, depts, workspace, account reserves    │
│                                                         │
│    # Strategic approver can allocate from ANYWHERE:     │
│    allocations = [                                      │
│        {donor_budget_id: ops_proj_x, amount: ₹8L},     │ Ops dept
│        {donor_budget_id: mkt_proj_y, amount: ₹5L},     │ Marketing dept
│        {donor_budget_id: workspace_pool, amount: ₹7L}  │ Workspace
│    ]                                                    │
│    Total: ₹20L ✅                                       │
│    Multi-source: Operations + Marketing + Workspace!    │
│                                                         │
│    # Approve the step                                   │
│    current_step = ApprovalStep.get_current(request.id)  │
│    current_step.status = 'approved'                     │
│    current_step.approved_by = approver.id               │
│    current_step.approved_at = now()                     │
│                                                         │
│    # All steps complete (external has single step)      │
│    request.status = 'approved'                          │
│    execute_budget_transfer()                            │
└─────────────────────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────────────────────┐
│ 5. Budget Transfer (BudgetAllocation Updates)          │
│    for alloc in allocations:                            │
│        # Reduce donor (Operations projects)             │
│        donor = BudgetAllocation.get(alloc.donor_budget_id)│
│        donor.available_amount -= alloc.amount           │
│        donor.committed_amount += alloc.amount           │
│                                                         │
│        # Create receiver (IT proposal)                  │
│        receiver = BudgetAllocation.create(              │
│            entity_type='CapExProposal',                 │
│            entity_id=proposal.id,                       │
│            allocated_amount=alloc.amount                │
│        )                                                │
│        alloc.receiver_budget_id = receiver.id           │
│        alloc.status = 'transferred'                     │
│                                                         │
│    request.status = 'approved'                          │
└─────────────────────────────────────────────────────────┘
```

---

## Playbook Configuration

### Manifest Structure

Cross-utilization configuration is stored in `Playbook.manifest` JSONB field:

```python
# Example: CapEx Playbook
playbook.manifest = {
    "forms": [...],
    "workflows": [...],

    # Cross-Utilization Configuration
    "cross_utilization": {
        "enabled": True,

        # Role configuration (BusinessRole codes)
        "first_level_approver_role": "HOD",        # Department/entity approver
        "next_level_approver_role": "SPG",         # Strategic/higher authority

        # Business rules
        "max_allocation_per_project": 0.5,         # Max 50% of project budget
        "min_project_age_days": 30,                # Project must be 30+ days old
        "approval_threshold": 500000,              # Over this → needs next level

        # Allowed budget sources
        "allowed_source_types": [
            "AOPProject",
            "DepartmentBudget",
            "WorkspaceBudget"
        ],

        # Request types
        "allow_internal": True,   # Same requesting entity
        "allow_external": True,   # Cross-entity

        # Notifications
        "notifications": {
            "on_request": ["requester", "first_level_approver"],
            "on_approval": ["requester", "finance_team"],
            "on_rejection": ["requester", "initiator"],
            "on_transfer": ["all_stakeholders"]
        },

        # UI configuration
        "ui": {
            "show_allocation_breakdown": True,
            "require_justification": True,
            "min_justification_length": 50
        }
    }
}
```

### Required BusinessRoles
**These must be created and mapped for cross-utilization to work:**

```python
# 1. Department Approver Role
BusinessRole(
    account_id=account.id,
    playbook_id=capex_playbook.id,
    code="HOD",                          # Or "DEPT_MANAGER", "BUDGET_OWNER"
    name="Head of Department",
    category="finance",
    scope="department"                   # Department-level role
)

# 2. Strategic Approver Role
BusinessRole(
    account_id=account.id,
    playbook_id=capex_playbook.id,
    code="SPG",                          # Or "CFO", "FINANCE_HEAD"
    name="Strategic Planning Group",
    category="finance",
    scope="global"                       # Account/workspace-level role
)
```

### RoleMap Examples
**Users must be assigned to these roles:**

```python
# Department approvers (per department)
RoleMap(
    account_id=account.id,
    business_role_id=hod_role.id,
    user_id=neha.id,
    department_id=IT,
    workspace_id=workspace.id
)

RoleMap(
    account_id=account.id,
    business_role_id=hod_role.id,
    user_id=rajesh.id,
    department_id=Operations,
    workspace_id=workspace.id
)

# Strategic approver (global)
RoleMap(
    account_id=account.id,
    business_role_id=spg_role.id,
    user_id=manish.id,
    workspace_id=workspace.id
)
```

### Playbook Config Schema
```python
# Stored in Playbook.settings or separate PlaybookConfig table
{
    "cross_utilization": {
        "enabled": true,
        "first_level_approver_role": "HOD",     # BusinessRole code
        "next_level_approver_role": "SPG",      # BusinessRole code
        "strategic_approval_threshold": null,   # If null, use available budget check
        "allow_internal": true,
        "allow_external": true,
        "max_allocation_per_project": 0.5       # Max 50% of project budget
    }
}
```

---

## API Contracts

### Create Cross-Utilization Request
```http
POST /api/v1/cross-utilization

{
  "triggering_entity_type": "CapExProposal",
  "triggering_entity_id": "uuid",
  "playbook_id": "uuid",
  "type": "internal" | "external",
  "requesting_entity_type": "Department" | "Workspace" | "User" | "Project" | "Account",
  "requesting_entity_id": "uuid",
  "requested_amount": 2000000,
  "justification": "Critical infrastructure upgrade needed..."
}

# Note: Fully generic!
# - requesting_entity_type: What type needs budget
# - requesting_entity_id: Which specific entity
# - Sources determined by allocations (any budget type)
# - Routing determined by type + entity_type

Response:
{
  "id": "uuid",
  "triggering_entity_type": "CapExProposal",
  "triggering_entity_id": "uuid",
  "playbook_id": "uuid",
  "type": "internal",
  "requesting_entity_type": "Department",
  "requesting_entity_id": "uuid",
  "requested_amount": 2000000,
  "justification": "Critical infrastructure upgrade needed...",
  "status": "submitted",
  "workflow_run_id": "uuid",  # Reference to parent workflow
  "created_at": "2024-01-15T10:30:00Z"
}

# Note: Approvals tracked in workflow_runs.approval_requests
# Query those for approval status/history
```

**Note**: API path is now generic `/cross-utilization` instead of `/finance/capex/cross-utilization`
to support all playbooks!

### List Available Projects (for HOD)
```http
GET /api/v1/finance/capex/cross-utilization/{id}/available-projects

Response:
{
  "projects": [
    {
      "id": "uuid",
      "name": "Office Renovation",
      "code": "IT-2024-001",
      "available_budget": 1500000,
      "total_budget": 5000000,
      "spent": 3500000
    },
    ...
  ]
}
```

### HOD Allocate Budget
```http
POST /api/v1/finance/capex/cross-utilization/{id}/allocate

{
  "allocations": [
    {
      "source_project_id": "uuid",
      "allocated_amount": 1000000
    },
    {
      "source_project_id": "uuid",
      "allocated_amount": 300000
    }
  ]
}

Response:
{
  "total_allocated": 1300000,
  "requested_amount": 2000000,
  "is_valid": false,
  "shortfall": 700000
}
```

### HOD Approve
```http
POST /api/v1/finance/capex/cross-utilization/{id}/approve-hod

{
  "comments": "Approved with allocations from projects A, B, C"
}

Response:
{
  "status": "pending_spg" | "approved",
  "requires_spg_approval": true | false,
  "next_approver": {
    "role": "SPG",
    "user": {
      "id": "uuid",
      "name": "Manish Verma"
    }
  }
}
```

### SPG Approve/Reject
```http
POST /api/v1/finance/capex/cross-utilization/{id}/approve-spg

{
  "decision": "approved" | "rejected",
  "comments": "Strategic alignment confirmed..."
}

Response:
{
  "status": "approved" | "rejected",
  "budget_transferred": 2000000,
  "source_department": "Operations",
  "target_department": "IT"
}
```

---

## Business Logic

### Entity Resolution Service (Polymorphic Helper)

```python
class EntityResolverService:
    """
    Helper service to resolve polymorphic entity references.
    Maps entity_type to actual repository/model.
    """

    # Registry of entity types
    ENTITY_REGISTRY = {
        'CapExProposal': {
            'model': CapExProposal,
            'repository': 'capex_proposal_repo',
            'department_field': 'department_id',
            'amount_field': 'amount'
        },
        'HiringRequest': {
            'model': HiringRequest,
            'repository': 'hiring_request_repo',
            'department_field': 'department_id',
            'amount_field': 'budget_requested'
        },
        'ProcurementOrder': {
            'model': ProcurementOrder,
            'repository': 'procurement_repo',
            'department_field': 'requesting_department_id',
            'amount_field': 'total_amount'
        }
        # ... extensible for custom playbooks
    }

    async def get_entity(
        self,
        entity_type: str,
        entity_id: UUID
    ):
        """
        Dynamically fetch the entity based on type.
        """
        if entity_type not in self.ENTITY_REGISTRY:
            raise ValueError(f"Unknown entity type: {entity_type}")

        config = self.ENTITY_REGISTRY[entity_type]
        repo = getattr(self, config['repository'])
        return await repo.get_by_id(entity_id)

    async def get_entity_department(
        self,
        entity_type: str,
        entity_id: UUID
    ) -> UUID:
        """
        Get the department ID from any entity type.
        """
        entity = await self.get_entity(entity_type, entity_id)
        config = self.ENTITY_REGISTRY[entity_type]
        return getattr(entity, config['department_field'])

    async def get_entity_amount(
        self,
        entity_type: str,
        entity_id: UUID
    ) -> Decimal:
        """
        Get the amount/budget from any entity type.
        """
        entity = await self.get_entity(entity_type, entity_id)
        config = self.ENTITY_REGISTRY[entity_type]
        return getattr(entity, config['amount_field'])
```

### Role Resolution Service (Generic)

```python
class RoleResolverService:
    """
    Generic service for resolving BusinessRoles to actual Users.
    Used by all workflows - never hardcode users!
    """

    async def resolve_role(
        self,
        account_id: UUID,
        role_code: str,
        workspace_id: UUID | None = None,
        department_id: UUID | None = None
    ) -> User | None:
        """
        Dynamically resolve a BusinessRole to a User.

        Resolution order:
        1. Most specific: department + workspace match
        2. Workspace match only
        3. Global (no workspace/dept)

        Returns None if no mapping found.
        """
        # Get business role
        business_role = await self.business_role_repo.find_by_code(
            account_id=account_id,
            code=role_code
        )

        if not business_role:
            raise ValueError(f"BusinessRole '{role_code}' not found")

        # Query RoleMap with preference order
        role_map = await self.role_map_repo.find_active_mapping(
            account_id=account_id,
            business_role_id=business_role.id,
            workspace_id=workspace_id,
            department_id=department_id,
            prefer_most_specific=True
        )

        if not role_map:
            return None  # Unassigned role

        return await self.user_repo.get_by_id(role_map.user_id)
```

### Cross-Utilization Service

```python
class CrossUtilizationService:

    def __init__(self, role_resolver: RoleResolverService, budget_service: BudgetService):
        self.role_resolver = role_resolver
        self.budget_service = budget_service

    async def create_request(
        self,
        triggering_entity_type: str,
        triggering_entity_id: UUID,
        playbook_id: UUID,
        type: str,
        requesting_department_id: UUID,
        source_department_id: UUID,
        requested_amount: Decimal,
        justification: str,
        initiated_by: UUID
    ) -> CrossUtilizationRequest:
        """
        Creates a generic cross-utilization request.
        Works for ANY entity type (CapExProposal, HiringRequest, etc.)

        Args:
            triggering_entity_type: Type of entity (e.g., 'CapExProposal', 'HiringRequest')
            triggering_entity_id: ID of the specific entity
            playbook_id: Which playbook this belongs to
            type: 'internal' or 'external'
            requesting_department_id: Department requesting budget
            source_department_id: Department providing budget
            requested_amount: Amount needed
            justification: Business reason
            initiated_by: User who initiated
        """
        # Get playbook for config
        playbook = await self.get_playbook(playbook_id)

        # Get account/workspace context from playbook
        account_id = playbook.account_id
        workspace_id = playbook.workspace_id

        # Create request (simple data entity)
        request = CrossUtilizationRequest(
            account_id=account_id,
            workspace_id=workspace_id,
            triggering_entity_type=triggering_entity_type,
            triggering_entity_id=triggering_entity_id,
            playbook_id=playbook_id,
            type=type,
            requesting_entity_type=requesting_entity_type,
            requesting_entity_id=requesting_entity_id,
            requested_amount=requested_amount,
            justification=justification,
            initiated_by=initiated_by,
            status='draft'
        )
        await self.save(request)

        # Note: Workflow orchestration happens separately
        # The parent workflow (e.g., CapEx Proposal) will trigger
        # cross-utilization as an activity and manage approvals

        return request

    async def calculate_additional_approval_requirement(
        self,
        request_id: UUID
    ) -> bool:
        """
        Determines if next-level approval is required.

        Rules:
        - External: Always True
        - Internal: True if requested_amount > entity.available_budget
        """
        request = await self.get_request(request_id)

        # External always requires next-level approval
        if request.type == 'external':
            return True

        # Internal: Check entity budget via BudgetAllocation
        entity_budget = await self.budget_service.get_entity_budget(
            entity_type=request.requesting_entity_type,
            entity_id=request.requesting_entity_id,
            fiscal_year=datetime.now().year
        )

        return request.requested_amount > entity_budget.available_amount

    async def validate_allocations(
        self,
        request_id: UUID
    ) -> tuple[bool, str]:
        """
        Validates that total allocations match requested amount.

        Returns: (is_valid, error_message)
        """
        request = await self.get_request(request_id)
        allocations = await self.get_allocations(request_id)

        total = sum(a.allocated_amount for a in allocations)

        if total < request.requested_amount:
            shortfall = request.requested_amount - total
            return False, f"Shortfall: ₹{shortfall:,.0f}"

        if total > request.requested_amount:
            excess = total - request.requested_amount
            return False, f"Excess allocation: ₹{excess:,.0f}"

        return True, ""

    async def allocate_budgets(
        self,
        request_id: UUID,
        allocations: list[dict],
        allocated_by: UUID
    ):
        """
        Approver allocates budgets from available sources.

        This is called as part of workflow activity approval.
        Workflow handles the approval routing, this just records the allocations.
        """
        request = await self.get_request(request_id)

        # 1. Validate total
        total = sum(a['allocated_amount'] for a in allocations)
        if total != request.requested_amount:
            raise ValidationError(f"Total allocated ({total}) must equal requested ({request.requested_amount})")

        # 2. Create allocation records
        for alloc_data in allocations:
            donor_budget = await self.budget_service.get_budget(alloc_data['donor_budget_id'])

            # Validate donor has enough budget
            if donor_budget.available_amount < alloc_data['allocated_amount']:
                raise ValidationError(f"Insufficient budget in {donor_budget.entity_id}")

            CrossUtilizationAllocation.create(
                cross_utilization_request_id=request.id,
                donor_budget_id=alloc_data['donor_budget_id'],
                allocated_amount=alloc_data['allocated_amount'],
                donor_name=donor_budget.entity.name,  # Denormalized
                donor_code=donor_budget.entity.code,
                donor_available_budget=donor_budget.available_amount,
                allocated_by=allocated_by,
                status='pending'
            )

        request.total_allocated = total
        request.status = 'allocated'
        await self.save(request)

        # Note: Workflow handles approval routing and next steps
        # This service just manages the allocation data

    async def apply_budget_transfer(
        self,
        request_id: UUID
    ):
        """
        Executes the budget transfer after final approval.
        Uses BudgetAllocation as the universal budget entity.

        Steps:
        1. Reduce donor budgets (projects)
        2. Create receiver budgets (proposal)
        3. Update allocation records
        4. Create audit trail
        """
        request = await self.get_request(request_id)
        allocations = await self.get_allocations(request_id)

        async with self.transaction():
            # For each allocation
            for alloc in allocations:
                # 1. Reduce donor budget (BudgetAllocation)
                donor_budget = await self.budget_allocation_repo.get_by_id(alloc.donor_budget_id)
                donor_budget.available_amount -= alloc.allocated_amount
                donor_budget.committed_amount += alloc.allocated_amount
                await self.budget_allocation_repo.update(donor_budget)

                # 2. Create receiver budget (BudgetAllocation for proposal)
                receiver_budget = await self.budget_allocation_repo.create(
                    account_id=request.account_id,
                    workspace_id=request.workspace_id,
                    fiscal_year=datetime.now().year,
                    allocation_type='proposal',
                    entity_type='CapExProposal',
                    entity_id=request.proposal_id,
                    allocated_amount=alloc.allocated_amount,
                    available_amount=alloc.allocated_amount,
                    spent_amount=0,
                    committed_amount=0,
                    status='active',
                    currency='INR',
                    notes=f"Cross-utilization from {donor_budget.entity_id}"
                )

                # 3. Link allocation to receiver
                alloc.receiver_budget_id = receiver_budget.id
                alloc.status = 'transferred'
                alloc.transferred_at = datetime.utcnow()
                await self.allocation_repo.update(alloc)

            # 4. Update request status
            request.status = 'approved'
            await self.save(request)

            # 5. Audit trail
            await self.audit_service.log_budget_transfer(request, allocations)

---

## UI Mockups

### 1. Proposal Creation - Budget Shortfall Detection
```
┌─────────────────────────────────────────────────────────┐
│ CapEx Proposal: Server Infrastructure Upgrade           │
├─────────────────────────────────────────────────────────┤
│ Department: IT                                          │
│ Amount: ₹50,00,000                                      │
│                                                         │
│ ⚠️ Budget Check:                                        │
│ Department Budget: ₹30,00,000                           │
│ Shortfall: ₹20,00,000                                   │
│                                                         │
│ Options:                                                │
│ ○ Request Internal Cross-Utilization                    │
│   (from IT department projects)                         │
│                                                         │
│ ○ Request External Cross-Utilization                    │
│   (from another department)                             │
│                                                         │
│ [Continue] [Cancel]                                     │
└─────────────────────────────────────────────────────────┘
```

### 2. Internal Cross-Util Request Form
```
┌─────────────────────────────────────────────────────────┐
│ Internal Cross-Utilization Request                      │
├─────────────────────────────────────────────────────────┤
│ From: IT Department Projects                            │
│ Amount Needed: ₹20,00,000                               │
│                                                         │
│ Justification:                                          │
│ ┌─────────────────────────────────────────────────────┐ │
│ │ Critical infrastructure upgrade required for Q4     │ │
│ │ product launch. Current budget exhausted due to     │ │
│ │ emergency network repairs in Q3.                    │ │
│ └─────────────────────────────────────────────────────┘ │
│                                                         │
│ This request will be sent to:                           │
│ 👤 Neha Iyer (IT HOD)                                   │
│                                                         │
│ [Cancel]  [Submit Request]                              │
└─────────────────────────────────────────────────────────┘
```

### 3. External Cross-Util Request Form
```
┌─────────────────────────────────────────────────────────┐
│ External Cross-Utilization Request                      │
├─────────────────────────────────────────────────────────┤
│ Request Budget From:                                    │
│ [Select Department ▼] Operations                        │
│                                                         │
│ Amount Needed: ₹20,00,000                               │
│                                                         │
│ Justification:                                          │
│ ┌─────────────────────────────────────────────────────┐ │
│ │ Critical infrastructure upgrade...                  │ │
│ └─────────────────────────────────────────────────────┘ │
│                                                         │
│ This request will be sent to:                           │
│ 👤 Rajesh Kumar (Operations HOD)                        │
│ Then: 👤 Manish Verma (SPG) for final approval          │
│                                                         │
│ [Cancel]  [Submit Request]                              │
└─────────────────────────────────────────────────────────┘
```

### 4. HOD Review - Project Selection
```
┌─────────────────────────────────────────────────────────┐
│ Cross-Utilization Request #CU-2024-001                  │
├─────────────────────────────────────────────────────────┤
│ From: John Doe (IT Department)                          │
│ Proposal: Server Infrastructure Upgrade                 │
│ Requested: ₹20,00,000                                   │
│                                                         │
│ Justification:                                          │
│ Critical infrastructure upgrade required for Q4         │
│ product launch...                                       │
│                                                         │
├─────────────────────────────────────────────────────────┤
│ Select Projects to Allocate Budget From:                │
│                                                         │
│ [Search projects...]                                    │
│                                                         │
│ ┌─────────────────────────────────────────────────────┐ │
│ │ ☑ IT-2024-001: Office Renovation                    │ │
│ │    Budget: ₹50L │ Spent: ₹35L │ Available: ₹15L     │ │
│ │    Allocate: [₹10,00,000] ← Editable                │ │
│ └─────────────────────────────────────────────────────┘ │
│                                                         │
│ ┌─────────────────────────────────────────────────────┐ │
│ │ ☑ IT-2024-005: Equipment Purchase                   │ │
│ │    Budget: ₹25L │ Spent: ₹15L │ Available: ₹10L     │ │
│ │    Allocate: [₹5,00,000] ← Editable                 │ │
│ └─────────────────────────────────────────────────────┘ │
│                                                         │
│ ┌─────────────────────────────────────────────────────┐ │
│ │ ☐ IT-2024-008: Software Licenses                    │ │
│ │    Budget: ₹20L │ Spent: ₹8L │ Available: ₹12L      │ │
│ │    Allocate: [0] ← Can add                          │ │
│ └─────────────────────────────────────────────────────┘ │
│                                                         │
│ [+ Add More Projects]                                   │
│                                                         │
├─────────────────────────────────────────────────────────┤
│ Summary:                                                │
│ Requested:  ₹20,00,000                                  │
│ Allocated:  ₹15,00,000                                  │
│ Shortfall:  ₹5,00,000 ⚠️                                │
│                                                         │
│ ⚠️ Total allocated must equal requested amount          │
│                                                         │
│ Comments (optional):                                    │
│ ┌─────────────────────────────────────────────────────┐ │
│ │                                                     │ │
│ └─────────────────────────────────────────────────────┘ │
│                                                         │
│ [Reject Request]  [Approve] ← Disabled until ✅         │
└─────────────────────────────────────────────────────────┘
```

### 5. SPG Review
```
┌─────────────────────────────────────────────────────────┐
│ Cross-Utilization Request #CU-2024-001                  │
├─────────────────────────────────────────────────────────┤
│ Type: External Cross-Utilization                        │
│ From: IT Department → Operations Department             │
│ Amount: ₹20,00,000                                      │
│                                                         │
│ Approved by: Rajesh Kumar (Operations HOD)              │
│ Date: Dec 24, 2024 3:45 PM                              │
│                                                         │
├─────────────────────────────────────────────────────────┤
│ Budget Allocation Details:                              │
│                                                         │
│ Source Projects (Operations):                           │
│ • OPS-2024-003: ₹8,00,000                               │
│ • OPS-2024-007: ₹5,00,000                               │
│ • OPS-2024-012: ₹7,00,000                               │
│ Total: ₹20,00,000 ✅                                    │
│                                                         │
├─────────────────────────────────────────────────────────┤
│ Strategic Analysis:                                     │
│                                                         │
│ Operations Department:                                  │
│ Current Budget: ₹120,00,000                             │
│ After Transfer: ₹100,00,000                             │
│ Utilization: 83% → 85%                                  │
│                                                         │
│ IT Department:                                          │
│ Current Budget: ₹30,00,000                              │
│ After Transfer: ₹50,00,000                              │
│ Utilization: 60% → 100%                                 │
│                                                         │
├─────────────────────────────────────────────────────────┤
│ SPG Decision:                                           │
│                                                         │
│ ○ Approve Transfer                                      │
│ ○ Reject Request                                        │
│                                                         │
│ Comments:                                               │
│ ┌─────────────────────────────────────────────────────┐ │
│ │ Strategic alignment confirmed. IT infrastructure    │ │
│ │ upgrade is critical for Q4 goals...                 │ │
│ └─────────────────────────────────────────────────────┘ │
│                                                         │
│ [Cancel]  [Submit Decision]                             │
└─────────────────────────────────────────────────────────┘
```

---

## Migration Plan

### Phase 1: Database Schema
```sql
-- Tables
CREATE TABLE cross_utilization_requests (...);
CREATE TABLE cross_utilization_allocations (...);

-- Indexes
CREATE INDEX idx_cu_requests_status ON cross_utilization_requests(status);
CREATE INDEX idx_cu_requests_proposal ON cross_utilization_requests(proposal_id);
CREATE INDEX idx_cu_allocations_request ON cross_utilization_allocations(cross_utilization_request_id);

-- Add to CapExProposal
ALTER TABLE capex_proposals
ADD COLUMN has_cross_utilization BOOLEAN DEFAULT FALSE;
```

### Phase 2: Backend Services
- `CrossUtilizationService`
- `BudgetCalculationService` (enhancements)
- Role resolution integration

### Phase 3: API Endpoints
- CRUD for cross-utilization requests
- Project availability queries
- HOD allocation management
- SPG approval workflow

### Phase 4: Frontend UI
- Budget shortfall detection
- Request creation forms
- HOD review interface
- SPG approval interface
- Status tracking

### Phase 5: Integration
- Link to proposal workflow
- Budget audit trails
- Notifications
- Reporting

---

## Testing Scenarios

### Internal - No SPG
```
Given: IT dept budget = ₹50L
When: Request ₹15L internal cross-util
Then: Goes to IT HOD only
And: SPG not involved
```

### Internal - With SPG
```
Given: IT dept budget = ₹30L
When: Request ₹40L internal cross-util
Then: Goes to IT HOD
And: Then goes to SPG (amount > available)
```

### External - Always SPG
```
Given: IT requests ₹20L from Operations
When: Operations HOD approves
Then: Must go to SPG
And: SPG reviews cross-dept transfer
```

### Validation - Insufficient Allocation
```
Given: Requested ₹20L
When: HOD allocates ₹18L
Then: Show error "Shortfall: ₹2L"
And: Disable approve button
```

### Validation - Excess Allocation
```
Given: Requested ₹20L
When: HOD allocates ₹22L
Then: Show error "Excess: ₹2L"
And: Disable approve button
```

---

## Success Metrics

1. **Budget Utilization**: % of department budgets effectively utilized
2. **Approval Time**: Avg time from request to final approval
3. **Cross-Util Rate**: % of proposals using cross-utilization
4. **SPG Efficiency**: Approval rate and time for SPG reviews
5. **Budget Accuracy**: Variance between allocated and actual usage

---

## Future Enhancements

1. **AI Budget Optimizer**: Suggest optimal project allocations
2. **Predictive Analytics**: Forecast cross-utilization needs
3. **Batch Transfers**: Multiple requests in one review
4. **Budget Pools**: Shared reserves for common needs
5. **Dynamic Thresholds**: Auto-adjust strategic approval trigger based on history

---

## Summary: Generic & Extensible Design

### Key Design Principles

#### 1. **No Hardcoding - Everything is Dynamic**
```python
# ❌ Never do this
if user.email == "neha@gmr.com":
    approve()

# ✅ Always do this
approver = resolve_role("HOD", department_id=dept.id)
if current_user.id == approver.id:
    approve()
```

#### 2. **BudgetAllocation is Universal**
```python
# Everything uses BudgetAllocation:
- Department budgets
- Project budgets (donors)
- Proposal budgets (receivers)
- Workspace budgets
- Account budgets

# Benefits:
✅ Single source of truth
✅ Consistent tracking
✅ Easy audit trail
✅ Polymorphic queries
```

#### 3. **Playbook Drives Configuration**
```python
# Playbook settings define behavior
{
    "cross_utilization": {
        "first_level_approver_role": "HOD",    # ← Configurable!
        "next_level_approver_role": "SPG",     # ← Configurable!
        "strategic_approval_threshold": null    # ← Can be amount-based
    }
}

# For different industries:
# - Healthcare: "DEPT_HEAD", "MEDICAL_DIRECTOR"
# - Manufacturing: "PLANT_MANAGER", "COO"
# - Education: "DEAN", "PROVOST"
```

#### 4. **RoleMap Enables Flexibility**
```python
# Same role code, different users per context
RoleMap("HOD", dept=IT) → Neha
RoleMap("HOD", dept=Ops) → Rajesh
RoleMap("HOD", dept=HR) → Priya

# Users can change without code changes
# Just update RoleMap table!
```

### Entity Relationship Summary

```
┌──────────────────────────────────────────────────────┐
│                   FOUNDATION                         │
└──────────────────────────────────────────────────────┘
   Playbook (CapEx)
       ├── BusinessRole (HOD, SPG)
       └── RoleMap (User assignments)

┌──────────────────────────────────────────────────────┐
│                  BUDGET LAYER                        │
└──────────────────────────────────────────────────────┘
   BudgetAllocation (Universal)
       ├── Department budgets
       ├── Project budgets (donors)
       └── Proposal budgets (receivers)

┌──────────────────────────────────────────────────────┐
│             CROSS-UTILIZATION LAYER                  │
└──────────────────────────────────────────────────────┘
   CrossUtilizationRequest
       └── CrossUtilizationAllocation[]
              ├── donor_budget_id → BudgetAllocation
              └── receiver_budget_id → BudgetAllocation
```

### Generic Workflow Pattern

```python
# This pattern works for ANY playbook (HR, Tax, Procurement)

# 1. User initiates request
request = create_request(playbook_id, ...)

# 2. System resolves first approver (from playbook manifest)
role_code = playbook.manifest['cross_utilization']['first_level_approver_role']
approver = resolve_role(role_code, context...)

# 3. Approver reviews and takes action
# (allocation, decision, etc.)

# 4. System determines next step (from playbook manifest)
if needs_next_level:
    next_role_code = playbook.manifest['cross_utilization']['next_level_approver_role']
    next_approver = resolve_role(next_role_code, context...)
    notify(next_approver)
else:
    execute_action()

# 5. No hardcoded emails, no hardcoded roles, no hardcoded rules!
```

### Why This Design Scales

| Aspect | Traditional (Hardcoded) | Our Design (Generic) |
|--------|-------------------------|----------------------|
| **New Department** | Change code | Add RoleMap entry |
| **New Approver** | Change code | Update RoleMap |
| **New Role** | Change code | Add BusinessRole |
| **New Playbook** | Copy-paste code | Configure & reuse |
| **New Industry** | Rewrite system | Configure roles |
| **Audit** | Hard to trace | Full trail in DB |
| **Testing** | Mock specific users | Mock role resolver |

### Usage Examples Across Playbooks

#### Example 1: CapEx Proposal (Finance)
```python
# User creates CapEx proposal
proposal = CapExProposal.create(
    amount=5000000,
    department_id=it_dept.id,
    ...
)

# Trigger cross-utilization
cu_request = await cu_service.create_request(
    triggering_entity_type='CapExProposal',  # ← Generic!
    triggering_entity_id=proposal.id,
    playbook_id=capex_playbook.id,
    type='internal',
    requesting_department_id=it_dept.id,
    source_department_id=it_dept.id,
    requested_amount=2000000,
    justification="Server upgrade needed",
    initiated_by=current_user.id
)
```

#### Example 2: HR Hiring Request
```python
# User creates hiring request
hiring = HiringRequest.create(
    positions=5,
    budget_requested=3000000,
    department_id=sales_dept.id,
    ...
)

# Trigger cross-utilization
cu_request = await cu_service.create_request(
    triggering_entity_type='HiringRequest',  # ← Different entity!
    triggering_entity_id=hiring.id,
    playbook_id=hr_playbook.id,
    type='external',
    requesting_department_id=sales_dept.id,
    source_department_id=marketing_dept.id,
    requested_amount=1000000,
    justification="Urgent sales team expansion",
    initiated_by=current_user.id
)
```

#### Example 3: Custom Playbook
```python
# Custom playbook for "Innovation Fund"
innovation_request = InnovationProposal.create(
    idea="AI-powered customer service",
    budget_needed=4000000,
    ...
)

# Trigger cross-utilization
cu_request = await cu_service.create_request(
    triggering_entity_type='InnovationProposal',  # ← Custom entity!
    triggering_entity_id=innovation_request.id,
    playbook_id=innovation_playbook.id,
    type='internal',
    requesting_department_id=rd_dept.id,
    source_department_id=rd_dept.id,
    requested_amount=2000000,
    justification="Innovation fund allocation",
    initiated_by=current_user.id
)
```

### Adding New Entity Types

**Step 1**: Register in EntityResolverService
```python
ENTITY_REGISTRY['MyCustomEntity'] = {
    'model': MyCustomEntity,
    'repository': 'my_custom_repo',
    'department_field': 'owning_department_id',
    'amount_field': 'requested_budget'
}
```

**Step 2**: Use it!
```python
cu_request = await cu_service.create_request(
    triggering_entity_type='MyCustomEntity',  # ← Just works!
    triggering_entity_id=entity.id,
    ...
)
```

No code changes needed in CrossUtilizationService! 🎉

### Implementation Checklist

**Foundation (Required for All Playbooks):**
- [ ] Create `business_roles` table (if not exists)
- [ ] Create `role_maps` table (if not exists)
- [ ] Create `budget_allocations` table (if not exists)
- [ ] Implement `RoleResolverService`
- [ ] Implement `EntityResolverService` (polymorphic helper)
- [ ] Implement `BudgetService` (BudgetAllocation CRUD)

**Cross-Utilization Specific:**
- [ ] Create `cross_utilization_requests` table
- [ ] Create `cross_utilization_allocations` table
- [ ] Implement `CrossUtilizationService`
- [ ] Build generic UI components
- [ ] Integration tests

**Per Playbook Configuration:**
- [ ] Seed Playbook with cross-util config
- [ ] Seed BusinessRoles for playbook
- [ ] Create RoleMaps for users
- [ ] Register entity type in ENTITY_REGISTRY
- [ ] Customize UI for playbook's entity (optional)

---

## Ready for Implementation! 🚀

This design is:
- ✅ **Generic** - Works for any playbook/industry
- ✅ **Flexible** - No hardcoded users or roles
- ✅ **Scalable** - Add new roles/playbooks via config
- ✅ **Auditable** - Full trail in database
- ✅ **Maintainable** - Change users without code changes
- ✅ **Testable** - Mock role resolver, predictable behavior

