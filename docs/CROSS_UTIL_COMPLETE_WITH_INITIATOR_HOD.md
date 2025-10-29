# Cross-Utilization: Complete Flow with Initiator HOD & Dry Run

**Key Insights:**
1. Initiator's HOD should approve cross-util request FIRST
2. Initiator's submission should be shown as a step
3. Dry run = Workflow Definition (template with placeholders)
4. Actual execution = Workflow Instance (real steps with real people)

---

## 🎯 Corrected Complete Flow

### External Cross-Utilization - COMPLETE SEQUENCE:

```
┌─────────────────────────────────────────────────────────────┐
│ STEP 0: Initiator Submits Request (Implicit Step)          │
├─────────────────────────────────────────────────────────────┤
│ Actor: Department A Initiator                               │
│ Action: Creates proposal with 50L shortfall                 │
│ Status: Completed (automatically)                           │
│                                                              │
│ Result: Proposal created with cross-util request            │
└─────────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────────┐
│ STEP 1: Initiator's HOD - Approve Cross-Util Request       │
├─────────────────────────────────────────────────────────────┤
│ Actor: Department A HOD                                     │
│ Action: Reviews initiator's proposal & shortfall            │
│                                                              │
│ Question: "Should we request budget from other departments?"│
│                                                              │
│ Options:                                                     │
│ ✓ Approve → Send to SPG for allocation                     │
│ ✗ Reject → Proposal rejected (insufficient budget)         │
│                                                              │
│ WHY THIS IS FIRST:                                          │
│ - HOD knows their department's needs                        │
│ - HOD can reject if not worth pursuing                      │
│ - No point involving SPG if HOD doesn't want cross-util    │
│ - Reduces SPG's workload                                    │
└─────────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────────┐
│ STEP 2: SPG - Allocate Budget Sources                      │
├─────────────────────────────────────────────────────────────┤
│ Actor: SPG SPOC                                              │
│ Action: After HOD approval, SPG finds budget sources        │
│                                                              │
│ - Selects: Engineering Dept (20L) + IT Dept (30L)          │
│ - Submits allocation                                         │
│                                                              │
│ Result: Dynamic steps injected (placeholder replaced)       │
└─────────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────────┐
│ STEP 3-N: Donor HODs Approve (Dynamic)                     │
├─────────────────────────────────────────────────────────────┤
│ Step 3: Engineering HOD approves giving 20L                 │
│ Step 4: IT HOD approves giving 30L                          │
└─────────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────────┐
│ STEP N+1 to N+M: Cross-Util Senior Approvals (Dynamic)     │
├─────────────────────────────────────────────────────────────┤
│ Based on 50L shortfall amount & approval matrix:           │
│ - VP approves cross-util                                    │
│ - EVP approves cross-util                                   │
│ - Deputy CEO approves cross-util                            │
│ - CEO approves cross-util                                   │
└─────────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────────┐
│ STEP M+1 onwards: Main Proposal Approval                    │
├─────────────────────────────────────────────────────────────┤
│ Based on 200L proposal amount & approval matrix:           │
│ - Department A HOD approves proposal                        │
│ - VP approves proposal                                      │
│ - EVP approves proposal                                     │
│ - Deputy CEO approves proposal                              │
│ - CEO approves proposal                                     │
└─────────────────────────────────────────────────────────────┘
```

---

## 🎭 Dry Run vs Actual Execution

### Concept: Workflow Definition vs Workflow Instance

```
┌──────────────────────────────────────────────────────────┐
│ WORKFLOW DEFINITION (Template/Dry Run)                   │
├──────────────────────────────────────────────────────────┤
│ - Created at: Proposal submission time                    │
│ - Contains: Placeholder steps                             │
│ - Shows: What WILL happen                                 │
│ - Purpose: User preview / "dry run"                       │
│ - Versioned: Can be updated without affecting instances   │
│                                                            │
│ Example:                                                   │
│ 1. Initiator submits                                      │
│ 2. Initiator HOD approves                                 │
│ 3. SPG allocates                                          │
│ 4. [PLACEHOLDER] Donor department approvals (2-5 steps)   │
│ 5. [PLACEHOLDER] Senior approvals (1-4 steps)             │
│ 6. Main approval chain (3-5 steps)                        │
│                                                            │
│ User sees: "Estimated 8-15 steps depending on allocation" │
└──────────────────────────────────────────────────────────┘
                          ↓ (When execution starts)
┌──────────────────────────────────────────────────────────┐
│ WORKFLOW INSTANCE (Actual Execution)                      │
├──────────────────────────────────────────────────────────┤
│ - Created at: Workflow execution time                     │
│ - Contains: Real steps with real assignees                │
│ - Shows: What IS happening                                │
│ - Purpose: Track actual progress                          │
│ - Mutable: Steps added/updated dynamically                │
│                                                            │
│ Example (after SPG allocates):                            │
│ 1. ✓ Initiator submitted                                 │
│ 2. ✓ Dept A HOD approved cross-util                      │
│ 3. ✓ SPG allocated (Eng 20L, IT 30L)                     │
│ 4. ⏳ Engineering HOD approval (John Smith)               │
│ 5. ⏸️ IT HOD approval (Jane Doe)                          │
│ 6. ⏸️ VP cross-util approval (Bob Wilson)                 │
│ 7. ⏸️ EVP cross-util approval (Alice Brown)               │
│ 8. ⏸️ CEO cross-util approval (Tom White)                 │
│ 9. ⏸️ Dept A HOD proposal approval (Mary Johnson)         │
│ 10-13. ⏸️ VP/EVP/DyCEO/CEO proposal approvals            │
│                                                            │
│ User sees: "Step 4 of 13 (31% complete)"                  │
└──────────────────────────────────────────────────────────┘
```

---

## 🗄️ Database Schema: Definition vs Instance

### Table 1: `workflow_definitions` (Template/Dry Run)

```sql
CREATE TABLE workflow_definitions (
    id UUID PRIMARY KEY,
    name VARCHAR(255),
    version INTEGER DEFAULT 1,
    playbook_id UUID,
    proposal_type VARCHAR(50), -- 'capex', 'opex', etc.
    has_cross_util BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP,

    -- Template structure (JSON)
    template JSONB,
    -- Example:
    -- {
    --   "steps": [
    --     {"id": "initiator_submit", "type": "system", "name": "Initiator Submits"},
    --     {"id": "initiator_hod", "type": "approval", "role": "HOD"},
    --     {"id": "spg", "type": "approval", "role": "SPG"},
    --     {"id": "donor_placeholder", "type": "placeholder", "estimated": "2-5 steps"},
    --     {"id": "senior_placeholder", "type": "placeholder", "estimated": "1-4 steps"},
    --     {"id": "main_approval", "type": "approval_chain", "source": "approval_matrix"}
    --   ]
    -- }
);
```

### Table 2: `workflows` (Instance/Execution)

```sql
CREATE TABLE workflows (
    id UUID PRIMARY KEY,
    definition_id UUID REFERENCES workflow_definitions(id),
    proposal_id UUID REFERENCES proposals(id),
    status VARCHAR(50), -- 'pending', 'in_progress', 'completed', 'rejected'
    current_step_id UUID,
    started_at TIMESTAMP,
    completed_at TIMESTAMP
);
```

### Table 3: `workflow_steps` (Instance Steps)

```sql
CREATE TABLE workflow_steps (
    id UUID PRIMARY KEY,
    workflow_id UUID REFERENCES workflows(id),
    step_id VARCHAR(255), -- Links to definition step_id
    step_name VARCHAR(255),
    step_type VARCHAR(50), -- 'approval', 'placeholder', 'system', 'automated'
    sequence INTEGER,
    status VARCHAR(50),
    assigned_to_id UUID,
    is_placeholder BOOLEAN DEFAULT FALSE,
    is_from_template BOOLEAN DEFAULT TRUE, -- FALSE if dynamically injected
    context JSONB,
    -- ... other fields
);
```

---

## 🔄 How Dry Run Works

### At Proposal Submission:

```python
def create_workflow_for_proposal(proposal):
    """Create workflow from definition (dry run)"""

    # 1. Get workflow definition template
    definition = get_workflow_definition(
        playbook_id=proposal.playbook_id,
        has_cross_util=proposal.has_cross_util
    )

    # 2. Create workflow instance
    workflow = Workflow(
        id=uuid4(),
        definition_id=definition.id,
        proposal_id=proposal.id,
        status='pending'
    )

    # 3. Materialize steps from template
    sequence = 1

    for template_step in definition.template['steps']:

        if template_step['type'] == 'placeholder':
            # Create placeholder step (dry run indicator)
            step = WorkflowStep(
                id=uuid4(),
                workflow_id=workflow.id,
                step_id=template_step['id'],
                step_name=template_step['name'],
                step_type='placeholder',
                sequence=sequence,
                status='not_started',
                is_placeholder=True,
                is_from_template=True,
                context={
                    'estimated_steps': template_step.get('estimated', 'TBD'),
                    'description': template_step.get('description'),
                    'will_be_replaced': True
                }
            )

        elif template_step['type'] == 'approval':
            # Create real approval step with assignee
            assignee = resolve_assignee(template_step['role'], proposal)

            step = WorkflowStep(
                id=uuid4(),
                workflow_id=workflow.id,
                step_id=template_step['id'],
                step_name=template_step['name'],
                step_type='approval',
                sequence=sequence,
                status='pending',
                assigned_to_id=assignee.id if assignee else None,
                is_from_template=True
            )

        workflow.steps.append(step)
        sequence += 1

    return workflow
```

### User Views Dry Run:

```typescript
// Frontend shows workflow with placeholders

<WorkflowPanel>
  <div className="mb-4 p-3 bg-blue-50 border border-blue-200 rounded">
    <div className="flex items-center gap-2 text-blue-800">
      <InfoIcon className="h-4 w-4" />
      <span className="font-semibold">Workflow Preview (Dry Run)</span>
    </div>
    <p className="text-sm text-blue-700 mt-1">
      This shows the estimated workflow. Actual steps will be finalized
      as approvals progress. Placeholders will be replaced with real
      approval steps.
    </p>
  </div>

  {steps.map(step => (
    step.is_placeholder ? (
      <PlaceholderStepCard step={step} />
    ) : (
      <RealStepCard step={step} />
    )
  ))}

  <div className="mt-4 text-sm text-gray-600">
    <strong>Estimated total steps:</strong> 8-15
    <span className="text-xs ml-2">(depends on SPG allocation)</span>
  </div>
</WorkflowPanel>
```

---

## ✅ Revised Workflow Definition Template

### External Cross-Util Template:

```json
{
  "name": "CapEx Approval with External Cross-Utilization",
  "version": 1,
  "steps": [
    {
      "id": "initiator_submit",
      "type": "system",
      "name": "Initiator: Submit Proposal",
      "description": "Proposal submitted by initiator",
      "auto_complete": true,
      "sequence": 1
    },
    {
      "id": "initiator_hod_cross_util",
      "type": "approval",
      "name": "Initiator HOD: Approve Cross-Utilization Request",
      "role": "HOD",
      "department": "initiator_department",
      "description": "HOD approves requesting budget from other departments",
      "sequence": 2,
      "metadata": {
        "is_cross_util_step": true,
        "approval_type": "cross_util_initiation"
      }
    },
    {
      "id": "spg_allocate",
      "type": "approval",
      "name": "SPG: Allocate Budget Sources",
      "role": "SPG",
      "description": "SPG selects projects from donor departments",
      "sequence": 3,
      "metadata": {
        "is_cross_util_step": true,
        "cross_util_action": "allocate_budget_sources",
        "triggers_dynamic_injection": true
      }
    },
    {
      "id": "donor_hods_placeholder",
      "type": "placeholder",
      "name": "Pending: Donor Department HODs Approval",
      "sequence": 4,
      "estimated_steps": "2-5 steps",
      "description": "Donor department HODs will approve budget transfers",
      "replaced_by": "dynamic_donor_hod_steps",
      "depends_on": "spg_allocate"
    },
    {
      "id": "cross_util_senior_placeholder",
      "type": "placeholder",
      "name": "Pending: Cross-Util Senior Approvals",
      "sequence": 5,
      "estimated_steps": "0-4 steps",
      "description": "Senior leadership approvals based on shortfall amount",
      "replaced_by": "dynamic_cross_util_senior_steps",
      "depends_on": "donor_hods_placeholder"
    },
    {
      "id": "main_approval_chain",
      "type": "approval_chain",
      "name": "Proposal Approval Chain",
      "source": "approval_matrix",
      "sequence": 6,
      "description": "Standard approval chain for proposal amount",
      "metadata": {
        "amount_type": "proposal_amount"
      }
    }
  ]
}
```

---

## 🎨 UI: Dry Run Toggle

### Show Both Views:

```typescript
// ProposalDetailPage.tsx

const [showDryRun, setShowDryRun] = useState(false);

<div className="mb-4 flex items-center justify-between">
  <h2 className="text-lg font-semibold">Approval Workflow</h2>

  <div className="flex items-center gap-3">
    <span className="text-sm text-gray-600">View:</span>
    <Tabs value={showDryRun ? 'preview' : 'actual'}>
      <TabsList>
        <TabsTrigger
          value="actual"
          onClick={() => setShowDryRun(false)}
        >
          Actual Progress
        </TabsTrigger>
        <TabsTrigger
          value="preview"
          onClick={() => setShowDryRun(true)}
        >
          Preview (Dry Run)
        </TabsTrigger>
      </TabsList>
    </Tabs>
  </div>
</div>

{showDryRun ? (
  <WorkflowPreview definition={workflowDefinition} />
) : (
  <WorkflowInstance workflow={workflowInstance} />
)}
```

---

## 💡 Benefits of This Approach

### 1. Initiator HOD First ✅
```
Why: HOD can reject early if not worth pursuing
Saves: SPG time, donor HOD time, senior leadership time
```

### 2. Show Initiator Submission ✅
```
Transparency: User sees complete journey
Audit: Clear who initiated and when
```

### 3. Dry Run / Preview ✅
```
User clarity: "What will happen?"
Expectation setting: "8-15 steps depending on allocation"
No surprises: Users know what's coming
```

### 4. Versioned Definitions ✅
```
Upgradability: Change workflow without affecting in-flight proposals
Testing: Can preview new workflow versions
Rollback: Can revert to previous version
```

---

## 🔧 Implementation Changes

### Additional Work Required:

1. **Add Initiator HOD Step** (30 min)
   - Add to workflow definition
   - Create approval endpoint
   - UI for initiator HOD approval

2. **Add Initiator Submit Step** (15 min)
   - Auto-complete system step
   - Show in timeline

3. **Workflow Definitions Table** (1 hour)
   - Create table
   - Seed with templates
   - Link workflows to definitions

4. **Dry Run UI Toggle** (30 min)
   - Add preview/actual tabs
   - Render placeholders nicely

**Total additional time: ~2.5 hours**

---

## 🎯 Revised Implementation Timeline

```
Original: 5-6 hours (with placeholders)
New: 7-8 hours (+ initiator HOD + dry run UI)

Still doable today if we start now!
```

---

## ✅ Benefits Worth The Time

1. **More complete flow** - Initiator HOD makes sense
2. **Better UX** - Dry run preview is professional
3. **Easier to explain** - Customer will love the preview feature
4. **Future-proof** - Workflow definitions enable versioning

---

**Should we implement the complete version with:**
- ✅ Initiator HOD as first approval
- ✅ Initiator submit as step 0
- ✅ Dry run preview toggle

**Or stick with simpler version for speed?**

Your call! The complete version is more impressive for Monday demo! 🎯

