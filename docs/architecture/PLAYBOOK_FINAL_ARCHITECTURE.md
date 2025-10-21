# Playbook Architecture - Final Design

## 🎯 What is a Playbook?

**Playbook = A complete AI-powered business solution**

```
Playbook Components:
├── AI Agent (domain-specific assistant)
├── Workflows (approval chains, processes)
├── Forms (data collection)
├── Documents (knowledge base)
├── Connectors (integrations)
└── Analytics (dashboards, reports)
```

**Examples**:
- ✅ CapEx Playbook (pre-built)
- ✅ PO Tracker Playbook (custom)
- ✅ UCR Playbook (custom)
- ✅ Any of 12+ use cases

---

## 🏗️ Two Types of Playbooks

### 1. Pre-built Playbooks (Templates)
**Built by SynteraIQ, ready to use**

```
Pre-built Playbooks:
├── CapEx Management
│   ├── Pre-configured AI Agent (CapEx expert)
│   ├── Pre-built Workflows (3-tier approval)
│   ├── Pre-built Forms (proposal, SOW)
│   ├── Pre-loaded Documents (policies, guides)
│   └── Pre-configured Connectors (ERP, Accounting)
│
├── Budget Planning
│   ├── Budget Planning AI Agent
│   ├── Budget Approval Workflow
│   ├── Budget Forms
│   └── Financial System Integration
│
└── Field Operations
    ├── Field Operations AI Agent
    ├── Work Order Workflow
    ├── Inspection Forms
    └── IoT Integration
```

**Use Case**: Customer wants CapEx → Deploy pre-built CapEx Playbook → Start using immediately

---

### 2. Custom Playbooks (Built by Customers)
**Built by customers for their specific needs**

```
Custom Playbooks (Examples):
├── PO Tracker with Alerts (P&C Department)
├── UCR (Utility Connection Request) (P&E Department)
├── Correspondence Management (SPG Department)
├── Conversational Analytics (APOC Department)
├── Cash-flow Reports (Finance Department)
├── Disruption Alerts (APOC Department)
├── SAP Receivables Automation (Non-Aero)
├── NFA Creation (P&C Department)
├── Space Allocation + HOTO (Aero Department)
├── Vendor Recommendations (P&C Department)
├── TPSP NOC Workflow (BE Department)
└── ... (unlimited custom playbooks)
```

**Use Case**: Customer has unique process → Build custom playbook → Deploy → Use

---

## 📊 Database Schema

### 1. Playbook Templates (System-wide)

```sql
playbook_templates
├── id VARCHAR(50) PRIMARY KEY
├── name VARCHAR(255)
├── slug VARCHAR(100)
├── category VARCHAR(50) -- 'pre_built' or 'starter'
├── description TEXT
├── icon VARCHAR(50)
├── type VARCHAR(50) -- 'business_process', 'ai_automation'
├── default_config JSONB
│   ├── ai_agent_config
│   ├── workflow_templates
│   ├── form_templates
│   ├── document_templates
│   └── connector_templates
├── is_system BOOLEAN
├── created_by UUID
├── created_at TIMESTAMP
└── updated_at TIMESTAMP

-- Pre-built playbooks
INSERT INTO playbook_templates VALUES
('capex', 'CapEx Management', 'capex', 'pre_built', 'Capital Expenditure Management', 'DollarSign', 'business_process', {...}, true, ...),
('budget', 'Budget Planning', 'budget', 'pre_built', 'Budget Planning & Allocation', 'PieChart', 'business_process', {...}, true, ...),
('field', 'Field Operations', 'field-ops', 'pre_built', 'Field Operations Management', 'Wrench', 'business_process', {...}, true, ...);

-- Starter templates (for building custom playbooks)
INSERT INTO playbook_templates VALUES
('business_process', 'Business Process Automation', 'process-starter', 'starter', 'Build custom business process', 'Workflow', 'business_process', {...}, true, ...),
('ai_automation', 'AI Automation', 'ai-starter', 'starter', 'Build AI-powered automation', 'Bot', 'ai_automation', {...}, true, ...),
('blank', 'Start from Scratch', 'blank', 'starter', 'Build completely custom playbook', 'Plus', 'custom', {...}, true, ...);
```

---

### 2. Playbooks (Workspace Instances)

```sql
playbooks
├── id UUID PRIMARY KEY
├── account_id UUID NOT NULL
├── workspace_id UUID NOT NULL
├── name VARCHAR(255) -- "PO Tracker with Alerts"
├── slug VARCHAR(100)
├── created_from_template VARCHAR(50) -- 'capex' or null
├── department_id UUID -- Which dept owns this playbook
├── priority INTEGER
├── type VARCHAR(50) -- 'business_process', 'ai_automation'
├── status VARCHAR(50) -- 'active', 'inactive', 'in_development'
├── description TEXT
│
├── ai_agent_config JSONB
│   ├── model: "gpt-4"
│   ├── instructions: "You are a PO tracking assistant..."
│   ├── knowledge_file_ids: [...]
│   ├── tools: [...]
│   └── temperature: 0.7
│
├── workflow_config JSONB
│   ├── enabled_workflows: [...]
│   └── custom_workflows: [...]
│
├── form_config JSONB
│   ├── custom_forms: [...]
│   └── form_templates: [...]
│
├── connector_config JSONB
│   ├── erp_integration: {...}
│   ├── email_notifications: {...}
│   ├── slack_integration: {...}
│   └── custom_apis: [...]
│
├── analytics_config JSONB
│   ├── dashboards: [...]
│   └── reports: [...]
│
├── settings JSONB
├── created_by UUID
├── created_at TIMESTAMP
└── updated_at TIMESTAMP

-- Examples:
INSERT INTO playbooks VALUES
('uuid-1', account_id, workspace_id, 'GHAI CapEx', 'ghai-capex', 'capex', dept_id, 1, 'business_process', 'active', ...),
('uuid-2', account_id, workspace_id, 'PO Tracker with Alerts', 'po-tracker', null, dept_id, 2, 'ai_automation', 'active', ...),
('uuid-3', account_id, workspace_id, 'UCR System', 'ucr', null, dept_id, 3, 'business_process', 'active', ...);
```

---

### 3. Playbook Data (All entities reference playbook_id)

```sql
-- Proposals (could be CapEx proposals, UCR requests, PO records, etc.)
proposals
├── id UUID PRIMARY KEY
├── playbook_id UUID NOT NULL  ← Which playbook?
├── workspace_id UUID NOT NULL
├── department_id UUID
├── title VARCHAR(500)
├── data JSONB  ← Flexible schema per playbook
├── status VARCHAR(50)
├── created_by UUID
└── ...

-- Workflow Runs (playbook-specific)
workflow_runs
├── id UUID PRIMARY KEY
├── playbook_id UUID NOT NULL  ← Which playbook's workflow?
├── workflow_definition_id UUID
├── entity_type VARCHAR(50)
├── entity_id UUID
└── ...

-- Documents (playbook-specific knowledge base)
documents
├── id UUID PRIMARY KEY
├── playbook_id UUID NOT NULL  ← Which playbook's docs?
├── workspace_id UUID
├── category VARCHAR(50)
└── ...

-- Forms (playbook-specific forms)
form_submissions
├── id UUID PRIMARY KEY
├── playbook_id UUID NOT NULL  ← Which playbook's form?
├── form_id UUID
├── data JSONB
└── ...

-- Chat Sessions (playbook-specific AI agent)
chat_sessions
├── id UUID PRIMARY KEY
├── playbook_id UUID NOT NULL  ← Which playbook's AI?
├── user_id UUID
├── messages JSONB
└── ...

-- Templates (playbook-specific)
templates
├── id UUID PRIMARY KEY
├── playbook_id UUID NOT NULL  ← Which playbook?
├── name VARCHAR(255)
├── type VARCHAR(50)
├── content JSONB
└── ...

-- Workflows (playbook-specific)
workflow_definitions
├── id UUID PRIMARY KEY
├── playbook_id UUID NOT NULL  ← Which playbook?
├── name VARCHAR(255)
├── steps JSONB
└── ...
```

---

## 🎯 Complete Hierarchy

```
Account (GMR)
├── Workspaces (GHAI, GEMS)
│   └── Playbooks (Use Cases)
│       ├── CapEx Management (from pre-built template)
│       │   ├── Proposals
│       │   ├── Approvals
│       │   ├── Projects
│       │   ├── AI Agent (CapEx Assistant)
│       │   ├── Workflows (3-tier approval)
│       │   └── Documents (policies, guides)
│       │
│       ├── PO Tracker (custom playbook)
│       │   ├── PO Records
│       │   ├── AI Agent (PO Assistant)
│       │   ├── Workflows (PO processing)
│       │   ├── Forms (PO upload)
│       │   └── Alerts (email notifications)
│       │
│       └── UCR System (custom playbook)
│           ├── Connection Requests
│           ├── AI Agent (UCR Assistant)
│           ├── Workflows (approval + billing)
│           ├── Forms (request form)
│           └── Analytics (consumption dashboard)
│
└── Departments (SPG, P&C, P&E, etc.)
    └── Own specific playbooks
```

---

## 🚀 User Journey

### Journey 1: Deploy Pre-built Playbook

```
1. User navigates to workspace "GHAI"
2. Clicks "New Playbook"
3. Selects "CapEx Management" (pre-built)
4. Playbook deployed with:
   ✅ AI Agent configured
   ✅ Workflows ready
   ✅ Forms ready
   ✅ Documents loaded
5. User starts creating proposals immediately!
```

---

### Journey 2: Build Custom Playbook

```
1. User clicks "New Playbook"
2. Selects "AI Automation" starter
3. Describes use case: "Track POs and send alerts"
4. AI suggests:
   ✅ Workflow: Upload → Extract → Alert
   ✅ Form: PO Upload (file, vendor, expiry)
   ✅ Connector: Email notifications
   ✅ AI Agent: PO tracking assistant
5. User customizes and deploys
6. Custom "PO Tracker" playbook is live!
```

---

## 📱 UI Structure

### Main Navigation

```
Account: GMR Airport
Workspace: GHAI

┌─────────────────────────────────────┐
│ 🏠 Home                             │
│                                     │
│ 📚 Playbooks                        │
│   ├── CapEx Management             │  ← Pre-built
│   ├── PO Tracker                   │  ← Custom
│   ├── UCR System                   │  ← Custom
│   ├── Correspondence Mgmt          │  ← Custom
│   └── + New Playbook               │
│                                     │
│ 👥 Team                             │
│ ⚙️  Settings                        │
└─────────────────────────────────────┘
```

---

### Playbook Page

```
Playbook: PO Tracker with Alerts
Department: P&C
Type: AI Automation
Status: Active

┌────────────────────────────────────────┐
│ Tabs:                                  │
│ [Overview] [AI Agent] [Forms]          │
│ [Documents] [Workflows] [Connectors]   │
│ [Analytics] [Settings]                 │
└────────────────────────────────────────┘

📊 Overview Tab:
├── 45 POs tracked
├── 12 alerts sent this week
└── 3 POs expiring soon

🤖 AI Agent Tab:
├── Chat with PO Assistant
├── Ask about PO status
└── Configure agent behavior

📋 Forms Tab:
├── PO Upload Form
├── Configure Alert Form
└── Create new form

📁 Documents Tab:
├── Uploaded POs (45)
├── Alert History
└── Upload new documents

⚡ Workflows Tab:
├── PO Processing Workflow
├── Alert Generation Workflow
└── Create custom workflow

🔗 Connectors Tab:
├── Email Notifications (active)
├── Slack Alerts (inactive)
└── Add new connector

📊 Analytics Tab:
├── PO Tracking Dashboard
├── Alert Performance Report
└── Custom analytics
```

---

## 🛠️ Playbook Builder

### AI-Powered Playbook Creation

```typescript
function PlaybookBuilder() {
  return (
    <Wizard>
      {/* Step 1: Choose Template */}
      <Step title="Choose Template">
        <div className="grid grid-cols-3 gap-4">
          {/* Pre-built */}
          <TemplateCard
            name="CapEx Management"
            category="pre_built"
            description="Complete CapEx solution"
          />
          <TemplateCard
            name="Budget Planning"
            category="pre_built"
          />
          <TemplateCard
            name="Field Operations"
            category="pre_built"
          />

          {/* Starters */}
          <TemplateCard
            name="Business Process"
            category="starter"
            description="Build custom process"
          />
          <TemplateCard
            name="AI Automation"
            category="starter"
          />
          <TemplateCard
            name="Start from Scratch"
            category="custom"
          />
        </div>
      </Step>

      {/* Step 2: Describe Your Use Case */}
      <Step title="Describe Your Playbook">
        <AIChat>
          <Message role="assistant">
            Tell me about your use case. I'll help you build it!
          </Message>
          <Input
            placeholder="e.g., Track purchase orders and send alerts..."
          />
        </AIChat>
        {/* AI suggests configuration based on description */}
      </Step>

      {/* Step 3: Configure AI Agent */}
      <Step title="Configure AI Agent">
        <Form>
          <Input label="Agent Name" placeholder="PO Tracking Assistant" />
          <Textarea label="Instructions" placeholder="You are an AI assistant that..." />
          <FileUpload label="Knowledge Files" />
          <Select label="Model" options={['gpt-4', 'gpt-4-turbo', 'claude-3']} />
        </Form>
      </Step>

      {/* Step 4: Design Workflows */}
      <Step title="Design Workflows">
        <WorkflowBuilder>
          {/* Visual drag-and-drop workflow builder */}
        </WorkflowBuilder>
      </Step>

      {/* Step 5: Create Forms */}
      <Step title="Create Forms">
        <FormBuilder>
          {/* Drag-and-drop form builder */}
        </FormBuilder>
      </Step>

      {/* Step 6: Connect Systems */}
      <Step title="Connect Systems">
        <ConnectorGrid>
          <Connector name="Email" />
          <Connector name="Slack" />
          <Connector name="ERP (SAP)" />
          <Connector name="Custom API" />
        </ConnectorGrid>
      </Step>

      {/* Step 7: Review & Launch */}
      <Step title="Review & Launch">
        <PlaybookSummary>
          <h3>Your Playbook: PO Tracker with Alerts</h3>
          <ul>
            <li>✅ AI Agent configured</li>
            <li>✅ 2 workflows created</li>
            <li>✅ 2 forms added</li>
            <li>✅ Email connector enabled</li>
          </ul>
        </PlaybookSummary>
        <Button>Launch Playbook</Button>
      </Step>
    </Wizard>
  );
}
```

---

## 🔄 Migration: Current → New Architecture

### Current State (Hardcoded)
```
All workspaces have:
- CapEx features (hardcoded)
- No way to add custom use cases
- Templates/workflows mixed together
```

### New State (Playbook-based)
```
Each workspace has:
- Multiple playbooks (CapEx, PO Tracker, UCR, etc.)
- Each playbook is independent
- Each playbook has own AI agent, workflows, forms
```

### Migration Steps

**Step 1: Create playbook_templates table**
- Seed with pre-built playbooks (CapEx, Budget, Field Ops)
- Seed with starter templates (Business Process, AI Automation)

**Step 2: Create playbooks table**
- Migrate existing CapEx data to CapEx playbook instances

**Step 3: Add playbook_id to all entities**
```sql
ALTER TABLE proposals ADD COLUMN playbook_id UUID REFERENCES playbooks(id);
ALTER TABLE workflows ADD COLUMN playbook_id UUID;
ALTER TABLE documents ADD COLUMN playbook_id UUID;
ALTER TABLE templates ADD COLUMN playbook_id UUID;
-- etc.
```

**Step 4: Migrate existing data**
```sql
-- Create default CapEx playbook for each workspace
INSERT INTO playbooks (workspace_id, name, created_from_template, ...)
SELECT id, 'CapEx Management', 'capex', ...
FROM workspaces;

-- Link existing proposals to CapEx playbook
UPDATE proposals SET playbook_id = (
  SELECT id FROM playbooks
  WHERE workspace_id = proposals.workspace_id
  AND created_from_template = 'capex'
);
```

---

## ✅ Benefits

### 1. **Handles Both Pre-built AND Custom** ✅
```
Pre-built: CapEx, Budget, Field Ops (ready to use)
Custom: PO Tracker, UCR, etc. (build anything)
```

### 2. **Each Playbook is Independent** ✅
```
CapEx Playbook:
- Own AI agent
- Own workflows
- Own data

PO Tracker Playbook:
- Different AI agent
- Different workflows
- Different data
```

### 3. **Department-Specific** ✅
```
P&C Department:
- PO Tracker Playbook
- NFA Creation Playbook
- Vendor Recommendations Playbook

SPG Department:
- CapEx to PR Playbook
- Correspondence Management Playbook
```

### 4. **Unlimited Scalability** ✅
```
Build unlimited playbooks:
- 12 custom use cases provided
- Can build 100+ more
- Each workspace can have 50+ playbooks
```

### 5. **True Enterprise AI Platform** ✅
```
Like Salesforce: Pre-built apps + Custom apps
Like ChatGPT: Projects with custom GPTs
= SynteraIQ Platform! 🚀
```

---

## 📊 Summary

**Playbook = Complete AI-powered business solution**

**Two Types**:
1. Pre-built Playbooks (CapEx, Budget, Field Ops)
2. Custom Playbooks (PO Tracker, UCR, 12+ use cases)

**Architecture**:
```
playbook_templates (system-wide definitions)
playbooks (workspace instances)
All entities reference playbook_id
```

**Benefits**:
- Handle pre-built AND custom use cases
- AI-powered playbook builder
- Department-specific
- Unlimited scalability
- True enterprise platform

**Timeline**: ~10 weeks for MVP

---

Perfect! 🎯

This is the **final architecture** for SynteraIQ Enterprise AI Platform using "Playbook" terminology!

