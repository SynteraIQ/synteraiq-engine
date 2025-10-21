# Playbook Architecture - KISS Model (Keep It Simple)

## 🎯 Start Simple: 4 Playbooks

### Native Playbooks (Built by SynteraIQ)
1. **CapEx to PR** - Already exists! ✅
2. **PO Tracker with Alerts** - Build next

### Custom Playbooks (Built by GMR)
3. **UCR (Utility Connection Request)**
4. **Correspondence Management**

---

## 📊 Database Schema (Simple!)

### 1. Playbooks Table

```sql
playbooks
├── id UUID PRIMARY KEY
├── account_id UUID -- Which account owns this (NULL = SynteraIQ native)
├── name VARCHAR(255) -- "CapEx to PR", "PO Tracker", "UCR", etc.
├── slug VARCHAR(100)
├── description TEXT
├── icon VARCHAR(50)
├── type VARCHAR(50) -- 'native' or 'custom'
├── status VARCHAR(50) -- 'active', 'draft', 'archived'
│
├── manifest JSONB -- Everything defined here
│   ├── forms: [{entity: "proposals", fields: [...]}]
│   ├── workflows: [{name: "Approval", steps: [...]}]
│   ├── triggers: [{event: "proposal.submitted", actions: [...]}]
│   ├── ai_agent: {model: "gpt-4", instructions: "..."}
│   ├── prompts: [{...}]
│   ├── integrations: [{name: "SAP", ...}]
│   └── templates: [{type: "document", ...}]  -- Document templates
│
├── created_by UUID
├── created_at TIMESTAMP
└── updated_at TIMESTAMP

-- Example: Native playbooks (built by SynteraIQ)
INSERT INTO playbooks VALUES
('uuid-1', NULL, 'CapEx to PR', 'capex', 'Capital Expenditure to Purchase Requisition', 'DollarSign', 'native', 'active', {...manifest...}, 'synteraiq-user', now(), now()),
('uuid-2', NULL, 'PO Tracker with Alerts', 'po-tracker', 'Track POs and send expiry alerts', 'FileText', 'native', 'active', {...manifest...}, 'synteraiq-user', now(), now());

-- Example: Custom playbooks (built by GMR)
INSERT INTO playbooks VALUES
('uuid-3', 'gmr-account-id', 'UCR', 'ucr', 'Utility Connection Request', 'Zap', 'custom', 'active', {...manifest...}, 'gmr-user', now(), now()),
('uuid-4', 'gmr-account-id', 'Correspondence Management', 'correspondence', 'Manage regulatory correspondence', 'Mail', 'custom', 'active', {...manifest...}, 'gmr-user', now(), now());
```

---

### 2. Playbook Instances Table (Installations)

```sql
playbook_instances
├── id UUID PRIMARY KEY
├── playbook_id UUID -- Which playbook
├── workspace_id UUID -- Which workspace
├── name VARCHAR(255) -- Custom name: "GHAI CapEx", "GEMS CapEx"
├── status VARCHAR(50) -- 'active', 'inactive'
│
├── config JSONB -- Workspace-specific customizations
│   ├── ai_overrides: {temperature: 0.8}
│   ├── workflow_overrides: {...}
│   └── settings: {...}
│
├── installed_by UUID
├── installed_at TIMESTAMP
└── ...

-- Example: GHAI workspace installs CapEx playbook
INSERT INTO playbook_instances VALUES
('instance-1', 'uuid-1', 'ghai-workspace', 'GHAI CapEx', 'active', {...config...}, 'admin-user', now());

-- Example: GHAI workspace installs custom UCR playbook
INSERT INTO playbook_instances VALUES
('instance-2', 'uuid-3', 'ghai-workspace', 'GHAI UCR System', 'active', {...config...}, 'admin-user', now());
```

---

### 3. All Entities Reference playbook_instance_id

```sql
-- Generic entity table (flexible schema per playbook)
entities
├── id UUID PRIMARY KEY
├── playbook_instance_id UUID -- Which playbook instance
├── workspace_id UUID
├── entity_type VARCHAR(100) -- 'proposal', 'po', 'ucr_request', etc.
├── data JSONB -- Flexible data based on playbook's form definition
├── status VARCHAR(50)
├── created_by UUID
├── created_at TIMESTAMP
└── updated_at TIMESTAMP

-- OR keep specific tables with playbook_instance_id:

proposals
├── id UUID
├── playbook_instance_id UUID  ← Which playbook instance
├── workspace_id UUID
├── title VARCHAR(500)
├── amount DECIMAL
└── ...

po_records  -- For PO Tracker playbook
├── id UUID
├── playbook_instance_id UUID
├── workspace_id UUID
├── vendor VARCHAR(255)
├── expiry_date DATE
└── ...

ucr_requests  -- For UCR playbook
├── id UUID
├── playbook_instance_id UUID
├── workspace_id UUID
├── tenant VARCHAR(255)
├── service_type VARCHAR(50)
└── ...
```

---

## 🎯 The 4 Playbooks in Detail

### 1. CapEx to PR (Native) ✅

**Already exists!**

```json
{
  "id": "capex",
  "name": "CapEx to PR",
  "type": "native",
  "manifest": {
    "forms": [
      {
        "entity": "proposals",
        "fields": [
          {"name": "title", "type": "text"},
          {"name": "amount", "type": "number"},
          {"name": "department_id", "type": "reference"}
        ]
      }
    ],
    "workflows": [
      {
        "name": "3-Tier Approval",
        "trigger": "proposal.submitted",
        "steps": [
          {"action": "notify", "role": "manager"},
          {"action": "wait_for_approval"},
          {"action": "notify", "role": "director"},
          {"action": "wait_for_approval"}
        ]
      }
    ],
    "triggers": [
      {
        "event": "proposal.approved",
        "actions": [
          {"type": "create_pr", "integration": "sap_erp"}
        ]
      }
    ],
    "ai_agent": {
      "model": "gpt-4",
      "instructions": "You are a CapEx expert assistant..."
    },
    "integrations": [
      {"name": "SAP ERP", "type": "oauth"}
    ]
  }
}
```

---

### 2. PO Tracker with Alerts (Native) 🆕

**To be built by SynteraIQ**

```json
{
  "id": "po-tracker",
  "name": "PO Tracker with Alerts",
  "type": "native",
  "manifest": {
    "forms": [
      {
        "entity": "po_records",
        "fields": [
          {"name": "file", "type": "file"},
          {"name": "vendor", "type": "text"},
          {"name": "expiry_date", "type": "date"},
          {"name": "amount", "type": "number"}
        ]
      }
    ],
    "workflows": [
      {
        "name": "PO Processing",
        "trigger": "po.uploaded",
        "steps": [
          {"action": "extract_dates", "ai_prompt": "extract_po_dates"},
          {"action": "schedule_alert", "days_before": 15},
          {"action": "send_notification"}
        ]
      }
    ],
    "triggers": [
      {
        "event": "po.expiring_soon",
        "actions": [
          {"type": "send_email", "template": "po_expiry_alert"}
        ]
      }
    ],
    "ai_agent": {
      "model": "gpt-4",
      "instructions": "You are a PO tracking assistant..."
    },
    "prompts": [
      {
        "id": "extract_po_dates",
        "template": "Extract expiry date from: {{document}}"
      }
    ],
    "integrations": [
      {"name": "Email", "type": "smtp"}
    ]
  }
}
```

---

### 3. UCR (Custom by GMR) 🆕

**To be built by GMR**

```json
{
  "id": "ucr",
  "name": "UCR (Utility Connection Request)",
  "type": "custom",
  "account_id": "gmr-account-id",
  "manifest": {
    "forms": [
      {
        "entity": "ucr_requests",
        "fields": [
          {"name": "tenant_name", "type": "text"},
          {"name": "service_type", "type": "select", "options": ["power", "water"]},
          {"name": "location", "type": "text"},
          {"name": "estimated_load", "type": "number"}
        ]
      }
    ],
    "workflows": [
      {
        "name": "UCR Approval & Installation",
        "trigger": "ucr.submitted",
        "steps": [
          {"action": "technical_review"},
          {"action": "approval"},
          {"action": "schedule_installation"},
          {"action": "setup_billing"}
        ]
      }
    ],
    "triggers": [
      {
        "event": "ucr.installed",
        "actions": [
          {"type": "start_billing", "frequency": "monthly"}
        ]
      }
    ],
    "ai_agent": {
      "model": "gpt-4",
      "instructions": "You are a UCR assistant for GMR Airport..."
    },
    "integrations": [
      {"name": "Billing System", "type": "api"}
    ]
  }
}
```

---

### 4. Correspondence Management (Custom by GMR) 🆕

**To be built by GMR**

```json
{
  "id": "correspondence",
  "name": "Correspondence Management",
  "type": "custom",
  "account_id": "gmr-account-id",
  "manifest": {
    "forms": [
      {
        "entity": "correspondence",
        "fields": [
          {"name": "from_email", "type": "email"},
          {"name": "subject", "type": "text"},
          {"name": "body", "type": "richtext"},
          {"name": "regulatory_agency", "type": "text"}
        ]
      }
    ],
    "workflows": [
      {
        "name": "Correspondence Processing",
        "trigger": "email.received",
        "steps": [
          {"action": "extract_queries", "ai_prompt": "breakdown_email"},
          {"action": "assign_to_dept"},
          {"action": "collect_responses"},
          {"action": "draft_reply", "ai_prompt": "draft_response"},
          {"action": "get_approvals"},
          {"action": "send_reply"}
        ]
      }
    ],
    "ai_agent": {
      "model": "gpt-4",
      "instructions": "You are a correspondence management assistant..."
    },
    "prompts": [
      {
        "id": "breakdown_email",
        "template": "Break down this email into distinct queries: {{email_body}}"
      },
      {
        "id": "draft_response",
        "template": "Draft a professional response to: {{query}}"
      }
    ],
    "integrations": [
      {"name": "Email", "type": "smtp"}
    ]
  }
}
```

---

## 🚀 Implementation Priority

### Phase 1: Foundation (Week 1-2)
```
✅ playbooks table
✅ playbook_instances table
✅ Add playbook_instance_id to entities
✅ Migrate existing CapEx to playbook model
```

### Phase 2: Playbook #2 - PO Tracker (Week 3-4)
```
🆕 Build PO Tracker playbook
   - Define manifest
   - Create po_records entity
   - Build workflows
   - Configure AI prompts
   - Set up email integration
✅ Test with GMR
```

### Phase 3: Custom Playbook Builder (Week 5-6)
```
🆕 Playbook Builder UI
   - Form designer
   - Workflow designer
   - AI agent configuration
   - Integration setup
✅ GMR builds UCR playbook
```

### Phase 4: Playbook #3 & #4 (Week 7-8)
```
🆕 GMR builds UCR (with guidance)
🆕 GMR builds Correspondence Mgmt (with guidance)
✅ Test and refine builder
```

---

## 📱 Simple UI

### Workspace View

```
Workspace: GHAI

┌─────────────────────────────────────┐
│ 📚 My Playbooks                     │
├─────────────────────────────────────┤
│                                     │
│ ┌──────────┐ ┌──────────┐         │
│ │ CapEx    │ │ UCR      │         │
│ │ to PR    │ │ System   │         │
│ │ Native   │ │ Custom   │         │
│ │ [Open]   │ │ [Open]   │         │
│ └──────────┘ └──────────┘         │
│                                     │
│ [+ Add Playbook]                   │
│   ├── Install from Library         │
│   └── Build New Playbook           │
└─────────────────────────────────────┘
```

---

### Add Playbook Dialog

```
┌─────────────────────────────────────┐
│ Add Playbook to GHAI                │
├─────────────────────────────────────┤
│                                     │
│ Native Playbooks (by SynteraIQ)    │
│ ┌──────────┐ ┌──────────┐         │
│ │ CapEx    │ │ PO       │         │
│ │ to PR    │ │ Tracker  │         │
│ │[Installed]│ │[Install] │         │
│ └──────────┘ └──────────┘         │
│                                     │
│ Custom Playbooks (by GMR)          │
│ ┌──────────┐ ┌──────────┐         │
│ │ UCR      │ │ Corresp. │         │
│ │ System   │ │ Mgmt     │         │
│ │[Install] │ │[Install] │         │
│ └──────────┘ └──────────┘         │
│                                     │
│ [Build New Playbook]               │
└─────────────────────────────────────┘
```

---

## ✅ Success Metrics

### MVP Success (8 weeks)
- ✅ 2 Native playbooks working (CapEx ✅, PO Tracker 🆕)
- ✅ 2 Custom playbooks built by GMR (UCR, Correspondence)
- ✅ Playbook builder functional
- ✅ All 4 playbooks in production

### Future (12 use cases)
- 2 Native (CapEx, PO Tracker) ✅
- 10 Custom (GMR builds remaining use cases)

---

## 🎯 Summary

**KISS Approach**:
1. Start with 4 playbooks
2. 2 Native (CapEx exists, build PO Tracker)
3. 2 Custom (GMR builds with builder tool)
4. Simple database schema
5. 8-week timeline

**Database**:
- `playbooks` (definitions)
- `playbook_instances` (installations)
- Entities reference `playbook_instance_id`

**No complexity**:
- ❌ No marketplace yet
- ❌ No versioning yet
- ❌ No ratings yet
- ✅ Just playbooks + instances
- ✅ Native vs Custom
- ✅ Build and install

Perfect starting point! 🚀

