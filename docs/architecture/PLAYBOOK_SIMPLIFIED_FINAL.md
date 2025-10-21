# Playbook Architecture - Simplified Final Design

## 🎯 What is a Playbook?

**Playbook = Complete Product Bundle**

```
Playbook Components:
├── Forms (entities/data structures)
├── Workflows (process automation)
├── Templates (optional - document templates)
├── Triggers (events that start workflows)
├── Integrations (external systems)
├── AI Agents (assistants)
├── Prompts (AI instructions)
└── Models (AI model selection)
```

**Think of it like**: Shopify App, Salesforce AppExchange App, or ChatGPT GPT

---

## 🏪 Two Distribution Models

### 1. Marketplace Playbooks (Public)
**Can be used across enterprises → Listed in marketplace**

```
Public Marketplace:
├── CapEx Management (by SynteraIQ)
│   ├── 500+ installs
│   ├── 4.8★ rating
│   └── Free / $99/month
│
├── PO Tracker (by SynteraIQ)
│   ├── 200+ installs
│   ├── 4.5★ rating
│   └── $49/month
│
└── Budget Planning (by Partner)
    ├── 150+ installs
    ├── 4.7★ rating
    └── $79/month
```

**Example**: GMR builds "Airport Operations" playbook → Other airports can install it from marketplace

---

### 2. Private Playbooks (Account-specific)
**Only visible to specific account**

```
GMR Private Playbooks:
├── UCR System (custom for GMR)
├── Correspondence Management (custom for GMR)
├── Space Allocation (custom for GMR)
└── ... (internal use only)
```

**Example**: GMR builds "UCR" playbook for their specific needs → Only GMR can see/use it

---

## 📊 Database Schema

### 1. Playbook Templates (Can be public or private)

```sql
playbook_templates
├── id UUID PRIMARY KEY
├── name VARCHAR(255)
├── slug VARCHAR(100)
├── created_by_account_id UUID -- Which account created this
├── visibility VARCHAR(50) -- 'public' or 'private'
│   -- public: Listed in marketplace (all accounts can install)
│   -- private: Only visible to created_by_account_id
│
├── category VARCHAR(50) -- 'finance', 'operations', 'hr', etc.
├── description TEXT
├── icon VARCHAR(50)
├── version VARCHAR(20) -- '1.0.0', '1.1.0', etc.
│
├── pricing_model VARCHAR(50) -- 'free', 'paid', 'freemium'
├── price_monthly DECIMAL(10,2)
│
├── install_count INTEGER -- How many accounts installed
├── rating DECIMAL(3,2) -- Average rating (0-5)
├── review_count INTEGER
│
├── is_verified BOOLEAN -- Verified by SynteraIQ
├── is_featured BOOLEAN -- Featured in marketplace
│
├── manifest JSONB -- Complete playbook definition
│   ├── forms: [{...}]
│   ├── workflows: [{...}]
│   ├── templates: [{...}]
│   ├── triggers: [{...}]
│   ├── integrations: [{...}]
│   ├── ai_agents: [{...}]
│   ├── prompts: [{...}]
│   └── models: [{...}]
│
├── created_at TIMESTAMP
└── updated_at TIMESTAMP

-- Example: Public playbook
INSERT INTO playbook_templates VALUES
('uuid-1', 'CapEx Management', 'capex', 'synteraiq-account', 'public', 'finance',
 'Complete CapEx solution', 'DollarSign', '1.0.0', 'free', 0, 500, 4.8, 120,
 true, true, {...manifest...}, now(), now());

-- Example: Private playbook
INSERT INTO playbook_templates VALUES
('uuid-2', 'UCR System', 'ucr', 'gmr-account', 'private', 'operations',
 'Utility Connection Request system', 'Zap', '1.0.0', null, null, 0, 0, 0,
 false, false, {...manifest...}, now(), now());
```

---

### 2. Playbook Installations (Workspace instances)

```sql
playbook_installations
├── id UUID PRIMARY KEY
├── playbook_template_id UUID -- Which template was installed
├── account_id UUID -- Which account installed
├── workspace_id UUID -- Which workspace
├── installed_by UUID -- Which user installed
├── installed_at TIMESTAMP
│
├── status VARCHAR(50) -- 'active', 'inactive', 'suspended'
├── version VARCHAR(20) -- Which version installed
│
├── customizations JSONB -- User's customizations
│   ├── ai_agent_overrides: {...}
│   ├── workflow_overrides: {...}
│   ├── form_customizations: {...}
│   └── settings: {...}
│
├── usage_stats JSONB
│   ├── total_records: 0
│   ├── active_users: 0
│   └── last_used_at: timestamp
│
└── created_at TIMESTAMP

-- Example: GMR installs CapEx playbook
INSERT INTO playbook_installations VALUES
('uuid-1', 'capex-template-id', 'gmr-account', 'ghai-workspace', 'user-id',
 now(), 'active', '1.0.0', {...customizations...}, {...usage...}, now());
```

---

### 3. Playbook Components (Stored in manifest JSONB)

#### Forms (Entity Definitions)
```json
{
  "forms": [
    {
      "id": "proposal_form",
      "name": "Proposal Form",
      "entity": "proposals",  // Maps to database table
      "fields": [
        {"name": "title", "type": "text", "required": true},
        {"name": "amount", "type": "number", "required": true},
        {"name": "department_id", "type": "reference", "entity": "departments"}
      ]
    }
  ]
}
```

#### Workflows
```json
{
  "workflows": [
    {
      "id": "approval_workflow",
      "name": "3-Tier Approval",
      "trigger": "proposal.submitted",  // Event-based trigger
      "steps": [
        {"action": "notify", "role": "manager"},
        {"action": "wait_for_approval", "role": "manager"},
        {"action": "notify", "role": "director"},
        {"action": "wait_for_approval", "role": "director"}
      ]
    }
  ]
}
```

#### Triggers (Event-based)
```json
{
  "triggers": [
    {
      "id": "on_proposal_submitted",
      "event": "proposal.submitted",
      "actions": [
        {"type": "start_workflow", "workflow_id": "approval_workflow"},
        {"type": "send_notification", "template": "proposal_submitted"}
      ]
    },
    {
      "id": "on_po_uploaded",
      "event": "document.uploaded",
      "conditions": {"category": "purchase_order"},
      "actions": [
        {"type": "extract_dates", "ai_agent": "po_extractor"},
        {"type": "schedule_alert", "days_before": 15}
      ]
    }
  ]
}
```

#### Templates (Optional)
```json
{
  "templates": [
    {
      "id": "proposal_template",
      "name": "Proposal Template",
      "type": "document",
      "content": "..."
    }
  ]
}
```

#### Integrations
```json
{
  "integrations": [
    {
      "id": "erp_integration",
      "name": "SAP ERP",
      "type": "oauth",
      "endpoints": [
        {"method": "POST", "path": "/purchase_requisition", "action": "create_pr"}
      ]
    },
    {
      "id": "email_integration",
      "name": "Email Notifications",
      "type": "smtp",
      "config": {...}
    }
  ]
}
```

#### AI Agents
```json
{
  "ai_agents": [
    {
      "id": "capex_assistant",
      "name": "CapEx Assistant",
      "model": "gpt-4",
      "instructions": "You are a CapEx expert...",
      "tools": ["calculator", "document_search"],
      "temperature": 0.7
    }
  ]
}
```

#### Prompts
```json
{
  "prompts": [
    {
      "id": "extract_po_dates",
      "name": "Extract PO Dates",
      "template": "Extract the expiry date from this purchase order: {{document}}",
      "model": "gpt-4"
    }
  ]
}
```

---

## 🔄 How It Works

### Step 1: Create Playbook Template

```
Developer (SynteraIQ or GMR):
1. Create new playbook
2. Define forms (entities)
3. Design workflows
4. Configure triggers
5. Add AI agents
6. Write prompts
7. Set up integrations
8. Choose visibility: public or private
9. Publish to marketplace (if public)
```

---

### Step 2: Install Playbook

```
User (GMR Admin):
1. Browse marketplace or private playbooks
2. Click "Install" on CapEx Management
3. Select workspace: GHAI
4. Playbook installed with all components
5. Can customize AI agent, workflows, etc.
6. Start using immediately
```

---

### Step 3: Use Playbook

```
End User (GMR Employee):
1. Open GHAI workspace
2. See installed playbooks: CapEx, PO Tracker, etc.
3. Click "CapEx Management"
4. Create new proposal (using form)
5. Submit → Trigger fires
6. Workflow starts (approval process)
7. AI agent available for help
8. Integrations sync with ERP
```

---

## 🏗️ Simplified Architecture

```
┌─────────────────────────────────────────────┐
│         Playbook Marketplace                │
│  (Public playbooks, anyone can install)     │
├─────────────────────────────────────────────┤
│ CapEx Management (SynteraIQ)     [Install] │
│ PO Tracker (SynteraIQ)           [Install] │
│ Budget Planning (Partner)        [Install] │
│ Airport Ops (GMR - published)    [Install] │
└─────────────────────────────────────────────┘

┌─────────────────────────────────────────────┐
│         Private Playbooks (GMR only)        │
├─────────────────────────────────────────────┤
│ UCR System                        [Install] │
│ Correspondence Mgmt               [Install] │
│ Space Allocation                  [Install] │
└─────────────────────────────────────────────┘

                    ↓ Install

┌─────────────────────────────────────────────┐
│         GMR Account > GHAI Workspace        │
├─────────────────────────────────────────────┤
│ Installed Playbooks:                        │
│ ├── CapEx Management (from marketplace)    │
│ ├── PO Tracker (from marketplace)          │
│ └── UCR System (private)                   │
│                                             │
│ Each playbook has:                          │
│ ├── Forms (entity data)                    │
│ ├── Workflows (running processes)          │
│ ├── Triggers (event listeners)             │
│ ├── AI Agents (active assistants)          │
│ └── Integrations (connected systems)       │
└─────────────────────────────────────────────┘
```

---

## 📊 Entity Relationships

```sql
-- All playbook data is scoped to installation

-- Proposals (form data)
proposals
├── playbook_installation_id UUID  ← Which playbook instance?
├── workspace_id UUID
├── data JSONB  ← Defined by playbook's form schema
└── ...

-- Workflow Runs (active workflows)
workflow_runs
├── playbook_installation_id UUID  ← Which playbook's workflow?
├── trigger_event VARCHAR(100)
├── status VARCHAR(50)
└── ...

-- Chat Sessions (AI agent conversations)
chat_sessions
├── playbook_installation_id UUID  ← Which playbook's AI?
├── user_id UUID
├── messages JSONB
└── ...

-- Documents (uploaded files)
documents
├── playbook_installation_id UUID  ← Which playbook?
├── workspace_id UUID
└── ...
```

---

## 🎯 Key Benefits

### 1. **Marketplace Model** ✅
```
Like Shopify App Store or Salesforce AppExchange:
- Developers build playbooks
- Users browse and install
- Rate and review
- Monetization possible
```

### 2. **Public vs Private** ✅
```
Public:
- SynteraIQ builds: CapEx, Budget, Field Ops
- Partners build: Industry-specific solutions
- Listed in marketplace
- Anyone can install

Private:
- GMR builds: UCR, Correspondence, etc.
- Internal use only
- Not listed publicly
- Can be promoted to marketplace later
```

### 3. **Complete Product Bundle** ✅
```
One playbook = Everything needed:
✅ Forms (data structures)
✅ Workflows (automation)
✅ Triggers (event handling)
✅ AI (assistants)
✅ Integrations (systems)

Install once → Everything works
```

### 4. **Customizable** ✅
```
After installation:
- Customize AI prompts
- Adjust workflows
- Modify forms
- Configure integrations
- Override settings
```

### 5. **Versioning** ✅
```
Playbook updates:
v1.0.0 → v1.1.0 → v2.0.0

Users can:
- Stay on current version
- Upgrade to new version
- Rollback if needed
```

---

## 🚀 Implementation Phases

### Phase 1: Core Playbook System (4 weeks)

**PR 1-2: Playbook Templates Table**
- Create `playbook_templates` table
- Support public/private visibility
- Store complete manifest (JSONB)

**PR 3-4: Playbook Installations Table**
- Create `playbook_installations` table
- Link to workspace
- Track customizations

**PR 5-6: Add playbook_installation_id to entities**
```sql
ALTER TABLE proposals ADD COLUMN playbook_installation_id UUID;
ALTER TABLE workflow_runs ADD COLUMN playbook_installation_id UUID;
ALTER TABLE documents ADD COLUMN playbook_installation_id UUID;
```

**PR 7-8: Playbook Service**
```python
class PlaybookService:
    async def create_template(manifest, visibility='private')
    async def install_playbook(template_id, workspace_id)
    async def get_marketplace_playbooks()
    async def get_private_playbooks(account_id)
```

---

### Phase 2: Playbook Builder (3 weeks)

**PR 9-11: Form Builder**
- Define entity schemas
- Visual form designer
- Field types and validations

**PR 12-14: Workflow Builder**
- Visual workflow designer
- Trigger configuration
- Action steps

**PR 15-17: AI Agent Configuration**
- Model selection
- Prompt editor
- Tool configuration

---

### Phase 3: Marketplace (3 weeks)

**PR 18-20: Marketplace UI**
- Browse playbooks
- Search and filter
- Install flow

**PR 21-23: Ratings & Reviews**
- User reviews
- Rating system
- Usage stats

---

## 📱 UI Structure

### Marketplace Page

```
┌─────────────────────────────────────────────┐
│ 🏪 Playbook Marketplace                     │
├─────────────────────────────────────────────┤
│ [Search] [Filter: Category ▼] [Sort ▼]     │
│                                             │
│ Featured                                    │
│ ┌─────────┐ ┌─────────┐ ┌─────────┐       │
│ │ CapEx   │ │ Budget  │ │ Field   │       │
│ │ 4.8★    │ │ 4.7★    │ │ 4.5★    │       │
│ │ Free    │ │ $79/mo  │ │ $99/mo  │       │
│ │[Install]│ │[Install]│ │[Install]│       │
│ └─────────┘ └─────────┘ └─────────┘       │
│                                             │
│ Popular                                     │
│ ...                                         │
│                                             │
│ Private Playbooks                           │
│ ┌─────────┐ ┌─────────┐                   │
│ │ UCR     │ │ Corresp.│                   │
│ │ Custom  │ │ Custom  │                   │
│ │[Install]│ │[Install]│                   │
│ └─────────┘ └─────────┘                   │
└─────────────────────────────────────────────┘
```

---

### Playbook Builder

```
┌─────────────────────────────────────────────┐
│ Create New Playbook                         │
├─────────────────────────────────────────────┤
│ Basic Info                                  │
│ ├── Name: [PO Tracker with Alerts]         │
│ ├── Category: [AI Automation ▼]            │
│ ├── Visibility: ○ Public ● Private         │
│ └── Description: [...]                     │
│                                             │
│ Forms (Entities)                            │
│ ├── [+ Add Form]                           │
│ └── PO Form                                │
│     ├── file (file)                        │
│     ├── vendor (text)                      │
│     └── expiry_date (date)                 │
│                                             │
│ Workflows                                   │
│ ├── [+ Add Workflow]                       │
│ └── PO Processing                          │
│     1. Extract dates (AI)                  │
│     2. Schedule alert                      │
│     3. Send notification                   │
│                                             │
│ Triggers                                    │
│ ├── [+ Add Trigger]                        │
│ └── On PO Uploaded                         │
│     → Start "PO Processing" workflow       │
│                                             │
│ AI Agents                                   │
│ ├── [+ Add Agent]                          │
│ └── PO Assistant                           │
│     Model: gpt-4                           │
│     Instructions: [...]                    │
│                                             │
│ Integrations                                │
│ ├── [+ Add Integration]                    │
│ └── Email Notifications                    │
│                                             │
│ [Save as Draft] [Publish]                  │
└─────────────────────────────────────────────┘
```

---

## ✅ Summary

**Playbook = Complete Product** (like Shopify App)

**Components**:
- Forms (entities)
- Workflows (automation)
- Templates (optional)
- Triggers (events)
- Integrations (systems)
- AI Agents (assistants)
- Prompts (instructions)
- Models (AI selection)

**Distribution**:
- **Public**: Marketplace (all accounts can install)
- **Private**: Account-specific (internal use)

**Value**:
- Build once, use everywhere
- Marketplace ecosystem
- Monetization opportunity
- Complete solutions in a box

**Timeline**: ~10 weeks for MVP

---

Perfect! 🎯

This is the **final, simplified Playbook architecture** - a true Enterprise AI Platform with marketplace!

