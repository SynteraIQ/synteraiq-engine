# Approval List Enrichment Design

**Purpose:** Provide approvers with rich context to make informed decisions quickly

---

## Core Principle

**Approver needs to know:**
1. What needs approval (proposal details)
2. Why it's assigned to me (my role, step info)
3. How urgent it is (SLA, TAT, priority)
4. Where we are (workflow progress, previous approvals)
5. What comes next (next approvers)

---

## Enriched Approval Response Structure

```typescript
{
  // === APPROVAL METADATA (Core) ===
  id: "approval_uuid",
  workflow_run_id: "workflow_uuid",
  step_run_id: "step_uuid",
  assigned_to: "user_uuid",
  assigned_at: "2025-11-04T10:00:00Z",
  status: "pending",  // pending, approved, rejected

  // === MY ROLE (Why assigned to me) ===
  my_role: {
    type: "business_role",              // user, role, business_role
    business_role_code: "HOD",
    business_role_name: "Head of Department",
    level: 1,
    level_name: "Level 1: Department Head"
  },

  // === PROPOSAL (What to approve) ===
  proposal: {
    id: "proposal_uuid",
    proposal_no: "S_&_V-2025-002",
    name: "Unbudgeted-S&V",
    description: "adadasdasdadadadasdasdsadsadsadadad",

    // Financial
    amount: 300000,                     // Absolute rupees
    amount_display: "₹3.00 L",
    currency: "Lacs",
    category: "unbudgeted",
    category_label: "Unbudgeted",

    // Priority & Urgency
    priority: "medium",
    priority_display: "Medium",
    is_urgent: false,

    // Department
    department_id: "dept_uuid",
    department_name: "S & V",

    // Submitter
    submitted_by: "user_uuid",
    submitted_by_name: "Roja Rani",
    submitted_at: "2025-11-05T00:47:10Z",
    submitted_at_display: "05/11/2025",
    submitted_at_relative: "6 minutes ago",

    // Meta
    has_attachments: false,
    attachment_count: 0,
    justification: "asdsadadadasdadsadadasdsa"
  },

  // === WORKFLOW CONTEXT (Where we are) ===
  workflow: {
    workflow_run_id: "uuid",
    current_step: "approval_level_1",
    current_step_name: "Level 1: HOD",

    // Progress
    total_steps: 3,
    completed_steps: 1,           // Trigger completed
    pending_steps: 2,
    progress_percentage: 33,

    // My position
    is_current_step: true,        // ✅ I'm the current approver
    my_step_sequence: 1,

    // Timeline
    workflow_started_at: "2025-11-04T10:00:00Z",
    workflow_started_relative: "2 hours ago",
    estimated_completion: "2025-11-06T10:00:00Z",  // Based on SLA

    // Status
    workflow_status: "running",
    sla_status: "on_track"        // on_track, at_risk, breached
  },

  // === TIMELINE (Who did what) ===
  timeline: {
    // Previous approvals
    previous_approvals: [
      {
        step_name: "Proposal Submitted",
        step_type: "trigger",
        actor_name: "Roja Rani",
        completed_at: "2025-11-04T10:00:00Z",
        completed_at_relative: "2 hours ago",
        decision: null  // Trigger has no decision
      }
    ],

    // Next approvals (who comes after me)
    next_approvals: [
      {
        step_name: "Level 2: CFO",
        business_role: "CFO",
        estimated_start: "2025-11-05T12:00:00Z"
      }
    ]
  },

  // === SLA & URGENCY ===
  sla: {
    due_at: "2025-11-07T10:00:00Z",
    due_at_display: "07/11/2025 10:00 AM",
    due_at_relative: "2 days from now",
    hours_remaining: 48,
    sla_hours: 72,
    is_overdue: false,
    is_at_risk: false,              // < 25% time remaining
    urgency_level: "normal"         // critical, high, normal, low
  },

  // === ACTIONS (What I can do) ===
  available_actions: [
    "approve",
    "reject",
    "request_info",
    "hold",
    "delegate"
  ],

  // === METADATA (For sorting/filtering) ===
  tags: ["unbudgeted", "medium_priority", "hod_approval"],
  search_text: "S_&_V-2025-002 Unbudgeted-S&V Roja Rani"
}
```

---

## UI Display Patterns

### **List View (Compact)**

```
┌────────────────────────────────────────────────────────────────┐
│ 🟡 S_&_V-2025-002  •  Unbudgeted-S&V                    ₹3.0L  │
│                                                                 │
│ 👤 Roja Rani (S & V)  •  6 minutes ago                        │
│ 📊 Step 1 of 3: HOD Approval  •  ⏱️ 48h remaining              │
│                                                                 │
│ [Approve] [Reject] [More ▼]                                    │
└────────────────────────────────────────────────────────────────┘
```

**Key info visible:**
- Proposal number + name
- Amount (prominent)
- Submitter + when
- My step + progress
- Time remaining
- Quick actions

---

### **Expanded View (Details)**

```
┌────────────────────────────────────────────────────────────────┐
│ S_&_V-2025-002  •  Unbudgeted-S&V                              │
├────────────────────────────────────────────────────────────────┤
│ 💰 Amount: ₹3.00 Lacs (Unbudgeted)                            │
│ 🏢 Department: S & V                                           │
│ 📅 Submitted: 05/11/2025 by Roja Rani                         │
│                                                                 │
│ Justification:                                                  │
│ "asdsadadadasdadsadadasdsa"                                    │
│                                                                 │
│ ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━  │
│                                                                 │
│ Workflow Progress (33%)                                         │
│ ✅ Proposal Submitted  •  Roja Rani  •  2 hours ago           │
│ 🔵 HOD Approval (You)  •  Pending  •  Assigned 2 hours ago    │
│ ⏸️  CFO Approval  •  Waiting                                   │
│                                                                 │
│ ⏱️ SLA: 48 hours remaining (Due: 07/11 10:00 AM)              │
│                                                                 │
│ [✅ Approve] [❌ Reject] [⏸️ Put on Hold] [💬 Request Info]   │
└────────────────────────────────────────────────────────────────┘
```

---

## Backend Implementation

### **Approval Mapper Enhancement**

```python
# api_gateway/mappers/finance/capex/approval.py

class ApprovalMapper:

    @staticmethod
    async def enrich_approval_for_list(
        approval: ApprovalRequest,
        session: AsyncSession
    ) -> Dict[str, Any]:
        """
        Enrich approval with proposal, workflow, and timeline data.

        Fetches:
        - Proposal details (amount, department, submitter)
        - Workflow run (progress, current step)
        - Step runs (previous approvals, next approvals)
        - SLA calculation
        """
        enriched = {
            "id": str(approval.id),
            "status": approval.status,
            "assigned_at": approval.assigned_at,
            "assigned_at_relative": get_relative_time(approval.assigned_at),
        }

        # 1. Fetch proposal
        proposal = await get_proposal(approval.entity_id)
        if proposal:
            enriched["proposal"] = {
                "id": str(proposal.id),
                "proposal_no": proposal.proposal_no,
                "name": proposal.name,
                "amount": float(proposal.amount),
                "amount_display": format_currency(proposal.amount, proposal.currency),
                "category": proposal.category,
                "department_name": proposal.department_name,
                "submitted_by_name": proposal.submitted_by_name,
                "submitted_at_relative": get_relative_time(proposal.submitted_at),
                "priority": proposal.priority,
                "has_attachments": proposal.attachment_count > 0
            }

        # 2. Fetch workflow run
        workflow_run = await get_workflow_run(approval.workflow_run_id)
        if workflow_run:
            enriched["workflow"] = {
                "progress_percentage": workflow_run.progress_percentage,
                "current_step": workflow_run.current_step,
                "total_steps": get_total_steps(workflow_run),
                "is_current_step": (approval.step_run_id == workflow_run.current_step)
            }

        # 3. Fetch previous approvals
        previous_steps = await get_previous_step_runs(approval.workflow_run_id)
        enriched["timeline"] = {
            "previous_approvals": [
                {
                    "step_name": step.step_name,
                    "actor_name": get_user_name(step.actor_id),
                    "completed_at_relative": get_relative_time(step.completed_at)
                }
                for step in previous_steps if step.status == 'completed'
            ]
        }

        # 4. Calculate SLA
        enriched["sla"] = calculate_sla(approval, workflow_run)

        return enriched
```

---

## Service Layer

```python
# core_platform/services/finance/capex/approval/approval_service.py

async def list_user_approvals(
    self,
    user_id: UUID,
    workspace_id: Optional[UUID] = None,
    ...
) -> ServiceResult[Dict[str, Any]]:
    """List approvals with enriched data."""

    # 1. Get approvals from repository
    approvals = await self._approval_repo.find_by_assignee(
        user_id=user_id,
        ...
    )

    # 2. Batch fetch related data
    proposal_ids = [a.entity_id for a in approvals]
    workflow_run_ids = [a.workflow_run_id for a in approvals]

    proposals_map = await self._batch_fetch_proposals(proposal_ids)
    workflow_runs_map = await self._batch_fetch_workflow_runs(workflow_run_ids)
    step_runs_map = await self._batch_fetch_step_runs(workflow_run_ids)

    # 3. Enrich each approval
    enriched_approvals = []
    for approval in approvals:
        proposal = proposals_map.get(approval.entity_id)
        workflow_run = workflow_runs_map.get(approval.workflow_run_id)
        step_runs = step_runs_map.get(approval.workflow_run_id, [])

        enriched = {
            **approval_to_dict(approval),
            "proposal": enrich_proposal_summary(proposal),
            "workflow": enrich_workflow_progress(workflow_run, step_runs),
            "timeline": build_approval_timeline(step_runs),
            "sla": calculate_sla_info(approval, workflow_run)
        }
        enriched_approvals.append(enriched)

    return ServiceResult.success_result(
        data=enriched_approvals,
        ...
    )
```

---

## Specific Enrichments

### **1. Proposal Summary (Essential Fields Only)**

```python
{
  "proposal": {
    "id": "...",
    "proposal_no": "S_&_V-2025-002",
    "name": "Unbudgeted-S&V",
    "description": "adadasdasdadadadasdasdsadsadsadadad",  // Truncated to 200 chars

    // Financial (MOST IMPORTANT for approver)
    "amount": 300000,
    "amount_display": "₹3.00 L",
    "category": "unbudgeted",
    "is_budgeted": false,

    // Context
    "department_name": "S & V",
    "priority": "medium",
    "priority_display": "Medium 🟡",

    // Submitter (Who is asking)
    "submitted_by_name": "Roja Rani",
    "submitted_at_relative": "6 minutes ago",

    // Attachments (Are there docs to review?)
    "has_attachments": false,
    "attachment_count": 0,

    // Justification (Why they need it)
    "justification": "asdsadadadasdadsadadasdsa"
  }
}
```

---

### **2. Workflow Progress (Where we are)**

```python
{
  "workflow": {
    // Overall progress
    "progress_percentage": 33,
    "total_steps": 3,
    "completed_steps": 1,
    "pending_steps": 2,

    // Current state
    "current_step_name": "Level 1: HOD Approval",
    "is_my_turn": true,              // ✅ Am I the current approver?

    // Workflow metadata
    "workflow_type": "capex_approval",
    "started_at_relative": "2 hours ago",

    // Visual indicator
    "steps_summary": "✅ Submitted → 🔵 HOD (You) → ⏸️ CFO"
  }
}
```

---

### **3. Approval Timeline (Who did what)**

```python
{
  "timeline": {
    // Who already approved
    "previous_approvals": [
      {
        "step_name": "Proposal Submitted",
        "step_type": "trigger",
        "actor_name": "Roja Rani",
        "actor_role": "Submitter",
        "completed_at": "2025-11-04T10:00:00Z",
        "completed_at_relative": "2 hours ago",
        "decision": null,           // Trigger has no decision
        "icon": "🚀"
      }
    ],

    // Who comes after me
    "next_approvals": [
      {
        "step_name": "Level 2: CFO Approval",
        "business_role": "CFO",
        "business_role_name": "Chief Financial Officer",
        "approvers": ["John Doe", "Jane Smith"],  // Who will review
        "sla_hours": 48
      }
    ],

    // Full approval chain
    "approval_chain": [
      "Submitter (Roja Rani)",
      "HOD (You) ← Current",
      "CFO (John Doe, Jane Smith)",
      "CEO (final)"
    ]
  }
}
```

---

### **4. SLA & Urgency (How urgent)**

```python
{
  "sla": {
    // Deadline
    "due_at": "2025-11-07T10:00:00Z",
    "due_at_display": "07/11/2025 10:00 AM",
    "due_at_relative": "2 days from now",

    // Time tracking
    "hours_remaining": 48,
    "hours_total": 72,
    "sla_percentage": 67,          // 48/72 = 67% time left

    // Status
    "is_overdue": false,
    "is_at_risk": false,           // < 25% time remaining
    "urgency_level": "normal",     // critical, high, normal, low

    // Visual indicator
    "sla_color": "green",          // green, yellow, orange, red
    "sla_icon": "⏱️"
  }
}
```

---

### **5. Contextual Actions (What I can do)**

```python
{
  "actions": {
    "available": [
      {
        "action": "approve",
        "label": "Approve",
        "icon": "✅",
        "variant": "primary",
        "requires_comments": false
      },
      {
        "action": "reject",
        "label": "Reject",
        "icon": "❌",
        "variant": "destructive",
        "requires_comments": true     // Must provide reason
      },
      {
        "action": "hold",
        "label": "Put on Hold",
        "icon": "⏸️",
        "variant": "secondary",
        "requires_comments": true
      },
      {
        "action": "request_info",
        "label": "Request More Info",
        "icon": "💬",
        "variant": "secondary",
        "requires_comments": true
      }
    ],

    "can_delegate": true,          // Based on approval matrix config
    "can_escalate": false
  }
}
```

---

## Performance Optimization

### **Batch Fetching Strategy**

```python
# Instead of N+1 queries
for approval in approvals:
    proposal = await get_proposal(approval.entity_id)  # ❌ N queries

# Batch fetch
proposal_ids = [a.entity_id for a in approvals]
proposals = await batch_fetch_proposals(proposal_ids)  # ✅ 1 query
proposals_map = {p.id: p for p in proposals}

for approval in approvals:
    proposal = proposals_map.get(approval.entity_id)  # ✅ Dictionary lookup
```

**Batches needed:**
1. Proposals (by entity_id)
2. Workflow runs (by workflow_run_id)
3. Step runs (by workflow_run_id)
4. Users (for actor names)
5. Departments (for department names)

**Total queries:** 5 (regardless of list size!)

---

## API Response Size

**Current (minimal):**
```json
{
  "id": "...",
  "status": "pending",
  "entity_id": "..."
}
```
**Size:** ~200 bytes per approval

**Enriched (recommended):**
```json
{
  "id": "...",
  "proposal": {...},
  "workflow": {...},
  "timeline": {...},
  "sla": {...}
}
```
**Size:** ~3KB per approval

**For 20 approvals:**
- Current: 4KB
- Enriched: 60KB
- Acceptable for web/mobile

---

## Implementation Plan

### **Phase 1: Core Enrichment** (2 hours)
1. Add proposal summary
2. Add workflow progress
3. Update approval mapper

### **Phase 2: Timeline** (1 hour)
4. Add previous approvals
5. Add next approvals
6. Build approval chain

### **Phase 3: SLA** (1 hour)
7. Calculate SLA deadline
8. Determine urgency level
9. Add visual indicators

### **Phase 4: Actions** (30 minutes)
10. List available actions
11. Add permission checks

---

## Quick Win: Minimal Enrichment First

**Just add the essentials:**

```python
{
  "id": "...",
  "status": "pending",

  // Essential proposal info
  "proposal_no": "S_&_V-2025-002",
  "proposal_name": "Unbudgeted-S&V",
  "amount_display": "₹3.00 L",
  "submitted_by_name": "Roja Rani",
  "submitted_at_relative": "6 minutes ago",

  // Essential workflow info
  "my_step_name": "Level 1: HOD",
  "progress_percentage": 33,
  "hours_remaining": 48
}
```

**Size:** ~500 bytes
**Effort:** 30 minutes
**Value:** High (80% of user needs)

---

## Your Call

**Which approach?**

1. **Quick win** - Add essentials (30 min)
2. **Full enrichment** - Complete design (4 hours)
3. **Just document for now** - Implement later

What would you like?

