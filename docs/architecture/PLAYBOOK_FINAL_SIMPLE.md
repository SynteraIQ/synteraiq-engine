# Playbook Architecture - Final Simplified Model

## 🎯 Core Concept

**Playbook = A template/configuration that defines a complete business solution**

- You **build** it (draft)
- You **test** it
- You **publish** it (active)
- Users **use** it

**CapEx is just a published playbook!**

---

## 📊 Database Schema (Ultra Simple)

### One Table: Playbooks

```sql
CREATE TABLE playbooks (
    id UUID PRIMARY KEY,
    account_id UUID,  -- NULL = native (by SynteraIQ), UUID = custom (by account)

    -- Basic Info
    name VARCHAR(255),  -- 'CapEx to PR', 'PO Tracker', 'UCR'
    slug VARCHAR(100),  -- 'capex', 'po-tracker', 'ucr'
    description TEXT,
    icon VARCHAR(50),
    category VARCHAR(50),  -- 'finance', 'operations', 'hr'

    -- Lifecycle
    status VARCHAR(50) DEFAULT 'draft',  -- 'draft', 'published', 'archived'
    version VARCHAR(20) DEFAULT '1.0.0',

    -- Complete Definition
    manifest JSONB,
    -- {
    --   "forms": [{...}],
    --   "workflows": [{...}],
    --   "triggers": [{...}],
    --   "ai_agent": {...},
    --   "prompts": [{...}],
    --   "integrations": [{...}],
    --   "templates": [{...}]
    -- }

    -- Metadata
    created_by UUID,
    created_at TIMESTAMP,
    updated_at TIMESTAMP,
    published_at TIMESTAMP,
    published_by UUID,

    UNIQUE(account_id, slug)
);

CREATE INDEX idx_playbooks_account ON playbooks(account_id);
CREATE INDEX idx_playbooks_status ON playbooks(status);
CREATE INDEX idx_playbooks_slug ON playbooks(slug);
```

---

## 🎯 Example: CapEx Playbook (Published)

### Current State
```sql
-- CapEx is a published playbook (native, by SynteraIQ)
SELECT * FROM playbooks WHERE slug = 'capex';

Result:
{
  "id": "capex-playbook-id",
  "account_id": NULL,  -- Native playbook
  "name": "CapEx to PR",
  "slug": "capex",
  "status": "published",  -- ✅ Active!
  "version": "1.0.0",
  "manifest": {
    "forms": [
      {
        "entity": "proposals",
        "fields": [
          {"name": "title", "type": "text", "required": true},
          {"name": "amount", "type": "number", "required": true},
          {"name": "department_id", "type": "reference"},
          {"name": "justification", "type": "richtext"}
        ]
      }
    ],
    "workflows": [
      {
        "id": "approval_workflow",
        "name": "3-Tier Approval",
        "trigger": "proposal.submitted",
        "steps": [
          {
            "name": "Manager Approval",
            "assignee": {"type": "role", "value": "manager"},
            "actions": ["approve", "reject", "request_info"],
            "sla_days": 3
          },
          {
            "name": "Director Approval",
            "condition": "amount > 100000",
            "assignee": {"type": "role", "value": "director"},
            "actions": ["approve", "reject"],
            "sla_days": 5
          },
          {
            "name": "CFO Approval",
            "condition": "amount > 500000",
            "assignee": {"type": "role", "value": "cfo"},
            "actions": ["approve", "reject"],
            "sla_days": 7
          }
        ]
      }
    ],
    "triggers": [
      {
        "event": "proposal.submitted",
        "actions": [
          {"type": "start_workflow", "workflow_id": "approval_workflow"},
          {"type": "send_email", "template": "proposal_submitted"}
        ]
      },
      {
        "event": "proposal.approved",
        "actions": [
          {"type": "create_pr", "integration": "sap_erp"},
          {"type": "send_email", "template": "proposal_approved"}
        ]
      }
    ],
    "ai_agent": {
      "name": "CapEx Assistant",
      "model": "gpt-4",
      "instructions": "You are a CapEx expert assistant for capital expenditure proposals. Help users create proposals, estimate costs, and navigate the approval process.",
      "tools": ["calculator", "document_search", "proposal_analyzer"],
      "temperature": 0.7
    },
    "prompts": [
      {
        "id": "analyze_proposal",
        "template": "Analyze this CapEx proposal and provide recommendations: {{proposal_data}}"
      },
      {
        "id": "estimate_roi",
        "template": "Calculate ROI for: Investment: {{amount}}, Expected returns: {{returns}}, Period: {{period}}"
      }
    ],
    "integrations": [
      {
        "id": "sap_erp",
        "name": "SAP ERP",
        "type": "oauth",
        "endpoints": [
          {
            "action": "create_pr",
            "method": "POST",
            "url": "/api/purchase_requisitions"
          }
        ]
      },
      {
        "id": "email",
        "name": "Email Notifications",
        "type": "smtp"
      }
    ],
    "templates": [
      {
        "id": "proposal_template",
        "name": "Standard Proposal Template",
        "type": "document",
        "format": "docx"
      },
      {
        "id": "sow_template",
        "name": "Statement of Work Template",
        "type": "document",
        "format": "pdf"
      }
    ]
  },
  "created_by": "synteraiq-admin",
  "published_at": "2024-01-15T10:00:00Z"
}
```

---

## 🛠️ Building a New Playbook: UCR Example

### Step 1: Create Draft

```sql
INSERT INTO playbooks (
    id,
    account_id,
    name,
    slug,
    description,
    status,
    manifest,
    created_by
) VALUES (
    gen_random_uuid(),
    'gmr-account-id',  -- Custom playbook by GMR
    'UCR (Utility Connection Request)',
    'ucr',
    'Manage utility connection requests for airport tenants',
    'draft',  -- ⚠️ Not published yet!
    '{}'::jsonb,  -- Empty manifest, will build it
    'admin-user-id'
);
```

---

### Step 2: Build Form (in Playbook Builder UI)

User designs form → Updates manifest:

```sql
UPDATE playbooks
SET manifest = jsonb_set(
    manifest,
    '{forms}',
    '[{
        "entity": "ucr_requests",
        "fields": [
            {"name": "tenant_name", "type": "text", "required": true},
            {"name": "service_type", "type": "select", "options": ["power", "water"]},
            {"name": "estimated_load", "type": "number"},
            {"name": "location", "type": "text"}
        ]
    }]'::jsonb
)
WHERE slug = 'ucr';
```

---

### Step 3: Build Workflow

User designs workflow → Updates manifest:

```sql
UPDATE playbooks
SET manifest = jsonb_set(
    manifest,
    '{workflows}',
    '[{
        "id": "ucr_approval",
        "name": "UCR Approval & Installation",
        "trigger": "ucr_request.submitted",
        "steps": [
            {
                "name": "Technical Review",
                "assignee": {"type": "role", "value": "pe_technical"},
                "sla_days": 3
            },
            {
                "name": "Manager Approval",
                "condition": "estimated_load > 100",
                "assignee": {"type": "role", "value": "pe_manager"},
                "sla_days": 2
            },
            {
                "name": "Schedule Installation",
                "assignee": {"type": "role", "value": "installation_team"}
            }
        ]
    }]'::jsonb
)
WHERE slug = 'ucr';
```

---

### Step 4: Configure AI Agent

```sql
UPDATE playbooks
SET manifest = jsonb_set(
    manifest,
    '{ai_agent}',
    '{
        "name": "UCR Assistant",
        "model": "gpt-4",
        "instructions": "You are a utility connection request assistant for GMR Airport...",
        "tools": ["calculator", "status_checker"]
    }'::jsonb
)
WHERE slug = 'ucr';
```

---

### Step 5: Add Triggers

```sql
UPDATE playbooks
SET manifest = jsonb_set(
    manifest,
    '{triggers}',
    '[
        {
            "event": "ucr_request.submitted",
            "actions": [
                {"type": "start_workflow", "workflow_id": "ucr_approval"},
                {"type": "send_email", "template": "ucr_submitted"}
            ]
        },
        {
            "event": "ucr_request.installed",
            "actions": [
                {"type": "create_billing_record"},
                {"type": "start_monitoring"}
            ]
        }
    ]'::jsonb
)
WHERE slug = 'ucr';
```

---

### Step 6: Publish!

```sql
-- Publish the playbook
UPDATE playbooks
SET
    status = 'published',
    published_at = now(),
    published_by = 'admin-user-id'
WHERE slug = 'ucr';

-- Now it's live! ✅
```

---

## 📋 Entities Reference Playbook

```sql
-- Proposals table (references playbook)
CREATE TABLE proposals (
    id UUID PRIMARY KEY,
    account_id UUID NOT NULL,
    workspace_id UUID,
    playbook_slug VARCHAR(50),  -- 'capex', 'ucr', 'po-tracker', etc.

    -- Data fields (flexible)
    data JSONB,  -- Stores all form fields dynamically

    -- OR specific columns for known playbooks:
    title VARCHAR(500),
    amount DECIMAL(15,2),
    department_id UUID,
    -- ... other fields

    -- Workflow state
    workflow_status VARCHAR(50),
    current_step VARCHAR(100),
    assigned_to UUID,

    -- Audit
    created_by UUID,
    created_at TIMESTAMP,
    updated_at TIMESTAMP
);

CREATE INDEX idx_proposals_playbook ON proposals(playbook_slug);

-- UCR Requests table (references playbook)
CREATE TABLE ucr_requests (
    id UUID PRIMARY KEY,
    account_id UUID NOT NULL,
    workspace_id UUID,
    playbook_slug VARCHAR(50) DEFAULT 'ucr',

    -- UCR-specific fields
    tenant_name VARCHAR(255),
    service_type VARCHAR(20),
    estimated_load DECIMAL(10,2),
    location VARCHAR(255),

    -- Workflow state
    workflow_status VARCHAR(50),
    current_step VARCHAR(100),

    -- Audit
    created_by UUID,
    created_at TIMESTAMP
);
```

---

## 🎯 How It All Works

### User Creates a Proposal (CapEx Playbook)

```python
# User submits CapEx proposal
proposal_service.create_proposal(
    account_id=account_id,
    workspace_id=workspace_id,
    playbook_slug='capex',  # References CapEx playbook
    data={
        'title': 'New Server Purchase',
        'amount': 250000,
        'department_id': 'IT'
    }
)

# System automatically:
# 1. Gets CapEx playbook manifest
playbook = await playbook_repo.get_by_slug('capex')

# 2. Validates data against form definition
validate_against_form(data, playbook.manifest['forms'])

# 3. Saves proposal
proposal = Proposal(
    playbook_slug='capex',
    data=data,
    workflow_status='pending'
)
await proposal_repo.save(proposal)

# 4. Fires trigger
await trigger_engine.fire('proposal.submitted', proposal.id)

# 5. Trigger starts workflow (from playbook manifest)
workflow = playbook.manifest['workflows'][0]
await workflow_engine.start(workflow, proposal.id)

# 6. AI agent is available for help
ai_agent = playbook.manifest['ai_agent']
# User can chat with CapEx Assistant
```

---

## 📊 Playbook Lifecycle Summary

```
┌─────────────────────────────────────┐
│ 1. Create Playbook                  │
│    status = 'draft'                 │
│    manifest = {}                    │
└─────────────────────────────────────┘
            ↓
┌─────────────────────────────────────┐
│ 2. Build/Design                     │
│    → Add forms                      │
│    → Design workflows               │
│    → Configure AI                   │
│    → Add triggers                   │
│    → Setup integrations             │
│    (Keep updating manifest)         │
└─────────────────────────────────────┘
            ↓
┌─────────────────────────────────────┐
│ 3. Test                             │
│    → Test workflows                 │
│    → Test AI agent                  │
│    → Create test data               │
└─────────────────────────────────────┘
            ↓
┌─────────────────────────────────────┐
│ 4. Publish                          │
│    status = 'published'             │
│    published_at = now()             │
└─────────────────────────────────────┘
            ↓
┌─────────────────────────────────────┐
│ 5. Use (Like CapEx Today)           │
│    → Users create entities          │
│    → Workflows run                  │
│    → AI assists                     │
│    → Triggers fire                  │
└─────────────────────────────────────┘
            ↓
┌─────────────────────────────────────┐
│ 6. Update (Optional)                │
│    → Create v1.1.0                  │
│    → Make changes                   │
│    → Publish new version            │
└─────────────────────────────────────┘
```

---

## 🎨 UI: Playbook List

```
┌─────────────────────────────────────────┐
│ Playbooks                               │
├─────────────────────────────────────────┤
│                                         │
│ Published (Ready to Use)                │
│ ┌──────────┐ ┌──────────┐             │
│ │ CapEx    │ │ Budget   │             │
│ │ to PR    │ │ Planning │             │
│ │ v1.0.0   │ │ v1.2.0   │             │
│ │ [Use]    │ │ [Use]    │             │
│ └──────────┘ └──────────┘             │
│                                         │
│ Draft (In Progress)                     │
│ ┌──────────┐ ┌──────────┐             │
│ │ UCR      │ │ PO       │             │
│ │ System   │ │ Tracker  │             │
│ │ Draft    │ │ Draft    │             │
│ │ [Edit]   │ │ [Edit]   │             │
│ └──────────┘ └──────────┘             │
│                                         │
│ [+ Create New Playbook]                │
└─────────────────────────────────────────┘
```

---

## ✅ Complete Model Summary

### One Playbook Table
- Stores everything (forms, workflows, AI, etc.) in `manifest` JSONB
- `status` controls lifecycle (draft → published)
- `account_id` determines ownership (NULL = native, UUID = custom)

### Entities Reference Playbook
- Via `playbook_slug` column
- Validates against playbook's form definition
- Uses playbook's workflows, AI, triggers

### No Complexity
- ❌ No playbook_templates table
- ❌ No playbook_instances table
- ❌ No playbook_access table (for now)
- ✅ Just playbooks + entities
- ✅ Simple and clean!

### CapEx is Just:
- A published playbook with status = 'published'
- That users are actively using
- With all the workflows, AI, integrations configured

---

**Perfect! This is the simplest possible model that works!** 🎯

