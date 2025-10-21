# Enterprise AI Platform Architecture

## 🎯 The Real Vision

You're building an **Enterprise AI Platform** where customers can:
1. Use **pre-built solutions** (CapEx, Budget, Field Ops) ← **Templates**
2. Build **custom use cases** (12+ examples provided) ← **Projects**

**This is like Salesforce + ChatGPT Projects combined!**

---

## 📊 The 12 Use Cases

| # | Use Case | Department | Type |
|---|----------|------------|------|
| 1 | **CapEx to PR** | SPG | Business Process Automation |
| 2 | **PO Tracker with Alerts** | P&C | AI Automation |
| 3 | **UCR (Utility Connection)** | P&E | Business Process Automation |
| 4 | **Correspondence Management** | SPG | AI Automation |
| 5 | **Conversational Analytics (AODB)** | APOC | AI Automation |
| 6 | **Cash-flow Reports** | Finance | AI Automation |
| 7 | **Disruption Alerts** | APOC | AI Automation |
| 8 | **SAP Receivables Automation** | Non-Aero | AI Automation |
| 9 | **NFA Creation** | P&C | AI Automation |
| 10 | **Space Allocation + HOTO** | Aero | Business Process Automation |
| 11 | **Vendor Recommendations** | P&C | AI Automation |
| 12 | **TPSP NOC Workflow** | BE | Business Process Automation |

**Key Insight**: These are NOT CapEx/Budget/Field Ops. These are **CUSTOM** use cases!

---

## 🏗️ The Right Architecture

### Two-Tier System

```
Tier 1: Pre-built Solutions (Templates)
├── CapEx Solution (ready to use)
├── Budget Solution (ready to use)
└── Field Ops Solution (ready to use)

Tier 2: Custom Use Cases (Projects)
├── CapEx to PR (custom)
├── PO Tracker (custom)
├── UCR (custom)
├── Correspondence Management (custom)
├── ... (8 more custom use cases)
└── (Unlimited custom projects)
```

---

## 🎯 Core Concept: "Project"

### What is a Project?

```
Project = A complete AI-powered business solution
├── AI Agent (domain-specific)
├── Workflows (approval chains, processes)
├── Forms (data collection)
├── Documents (knowledge base)
├── Connectors (integrations)
└── Analytics (dashboards, reports)
```

**Every use case is a Project!**

---

## 📊 Database Schema

### 1. Project Templates (System-wide)

```sql
project_templates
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

-- Examples:
-- Pre-built solutions
('capex', 'CapEx Management', 'capex', 'pre_built', ...),
('budget', 'Budget Planning', 'budget', 'pre_built', ...),

-- Starter templates (for custom use cases)
('process_automation', 'Business Process Automation', 'starter', ...),
('ai_assistant', 'AI Assistant', 'starter', ...),
('document_workflow', 'Document Workflow', 'starter', ...);
```

---

### 2. Projects (Workspace Instances)

```sql
projects
├── id UUID PRIMARY KEY
├── account_id UUID NOT NULL
├── workspace_id UUID NOT NULL
├── name VARCHAR(255) -- "CapEx to PR", "PO Tracker", etc.
├── slug VARCHAR(100)
├── created_from_template VARCHAR(50) -- 'capex' or null
├── department_id UUID -- Which dept owns this project
├── priority INTEGER -- 1-12 from your list
├── type VARCHAR(50) -- 'business_process', 'ai_automation'
├── status VARCHAR(50) -- 'active', 'inactive', 'in_development'
├── description TEXT
│
├── ai_agent_config JSONB
│   ├── model: "gpt-4"
│   ├── instructions: "You are a CapEx assistant..."
│   ├── knowledge_file_ids: []
│   └── tools: []
│
├── workflow_config JSONB
│   ├── enabled_workflows: []
│   └── custom_workflows: []
│
├── form_config JSONB
│   ├── custom_forms: []
│   └── form_templates: []
│
├── connector_config JSONB
│   ├── erp_integration: {}
│   ├── email_notifications: {}
│   └── custom_apis: []
│
├── analytics_config JSONB
│   ├── dashboards: []
│   └── reports: []
│
├── settings JSONB
├── created_by UUID
├── created_at TIMESTAMP
└── updated_at TIMESTAMP

-- Examples:
('uuid-1', 'GHAI CapEx', 'capex', 'SPG', 1, 'business_process', ...),
('uuid-2', 'PO Tracker with Alerts', null, 'P&C', 2, 'ai_automation', ...),
('uuid-3', 'UCR System', null, 'P&E', 3, 'business_process', ...);
```

---

### 3. Project Data (All entities reference project_id)

```sql
-- Instead of hardcoded "capex" entities, everything is project-based

-- Proposals (could be CapEx proposals, UCR requests, etc.)
proposals
├── id UUID
├── project_id UUID  ← Which project does this belong to?
├── workspace_id UUID
├── department_id UUID
├── title VARCHAR(500)
├── data JSONB  ← Flexible schema per project
├── status VARCHAR(50)
└── ...

-- Workflows (project-specific)
workflow_runs
├── id UUID
├── project_id UUID  ← Which project's workflow?
├── entity_type VARCHAR(50)
├── entity_id UUID
├── current_step INTEGER
└── ...

-- Documents (project-specific knowledge base)
documents
├── id UUID
├── project_id UUID  ← Which project's docs?
├── workspace_id UUID
├── category VARCHAR(50)
└── ...

-- Forms (project-specific forms)
form_submissions
├── id UUID
├── project_id UUID  ← Which project's form?
├── form_id UUID
├── data JSONB
└── ...

-- AI Chat Sessions (project-specific AI agent)
chat_sessions
├── id UUID
├── project_id UUID  ← Which project's AI agent?
├── user_id UUID
├── messages JSONB
└── ...
```

---

## 🎯 User Journey

### Scenario 1: Using Pre-built Solution (CapEx)

```
1. Admin creates workspace "GHAI"
2. User clicks "New Project"
3. Selects "CapEx Management" template
4. Project created with:
   ✅ Pre-configured AI agent (CapEx expert)
   ✅ Pre-built workflows (approval process)
   ✅ Pre-built forms (proposal form)
   ✅ Pre-loaded documents (CapEx policies)
   ✅ Pre-configured connectors (ERP)
5. User can customize or use as-is
6. Start creating proposals!
```

---

### Scenario 2: Building Custom Use Case (PO Tracker)

```
1. User clicks "New Project"
2. Selects "AI Automation" starter template
3. Names it "PO Tracker with Alerts"
4. Configures:
   ✅ AI Agent: "You are a PO tracking assistant..."
   ✅ Workflow: "Upload PO → Extract dates → Set alerts"
   ✅ Form: "PO Upload Form (file, expiry date, vendor)"
   ✅ Connector: "Email notifications"
5. AI helps build the workflow
6. Project goes live!
```

---

### Scenario 3: Building Custom Use Case (UCR)

```
1. User clicks "New Project"
2. Selects "Business Process Automation" template
3. Names it "Utility Connection Request"
4. Configures:
   ✅ Forms: "UCR Request Form (tenant, service type, power/water)"
   ✅ Workflow: "Request → Approval → Installation → Billing"
   ✅ AI Agent: "Calculate monthly billing, detect anomalies"
   ✅ Analytics: "Monthly consumption dashboard"
5. Customize fields, approval steps
6. Deploy!
```

---

## 📊 UI Structure

### Main Navigation

```
Account: GMR
Workspace: GHAI

┌─────────────────────────────────────┐
│ 🏠 Home                             │
│ 📊 Projects                         │  ← Main section
│   ├── CapEx Management (pre-built) │
│   ├── PO Tracker (custom)          │
│   ├── UCR System (custom)          │
│   ├── Correspondence Mgmt (custom) │
│   └── + New Project                │
│                                     │
│ 👥 Team                             │
│ ⚙️  Settings                        │
└─────────────────────────────────────┘
```

---

### Project Page

```
Project: PO Tracker with Alerts
Department: P&C
Priority: #2
Type: AI Automation

┌────────────────────────────────────────┐
│ 📊 Overview                            │
│ ├── 45 POs tracked                    │
│ ├── 12 alerts sent this week          │
│ └── 3 POs expiring soon               │
│                                        │
│ 🤖 AI Agent                            │
│ ├── Chat with PO Assistant            │
│ └── Ask about PO status                │
│                                        │
│ 📋 Forms                               │
│ ├── Upload PO Form                    │
│ └── Configure Alert Form              │
│                                        │
│ 📁 Documents                           │
│ ├── Uploaded POs (45)                 │
│ └── Alert History                     │
│                                        │
│ ⚡ Workflows                           │
│ ├── PO Processing Workflow            │
│ └── Alert Generation Workflow         │
│                                        │
│ 🔗 Connectors                          │
│ ├── Email Notifications (active)      │
│ └── Slack Alerts (inactive)           │
│                                        │
│ ⚙️  Settings                           │
│ └── Configure project settings         │
└────────────────────────────────────────┘
```

---

## 🔧 Project Builder

### AI-Powered Project Creation

```typescript
function ProjectBuilder() {
  return (
    <Wizard>
      {/* Step 1: Choose Template */}
      <Step title="Choose Template">
        <TemplateGrid>
          <TemplateCard name="CapEx Management" category="pre_built" />
          <TemplateCard name="Budget Planning" category="pre_built" />
          <TemplateCard name="Business Process" category="starter" />
          <TemplateCard name="AI Automation" category="starter" />
          <TemplateCard name="Start from Scratch" category="custom" />
        </TemplateGrid>
      </Step>

      {/* Step 2: Describe Use Case (AI helps) */}
      <Step title="Describe Your Use Case">
        <AIAssistant>
          <Textarea
            placeholder="Describe what you want to build..."
            hint="AI will suggest workflows, forms, and configurations"
          />
        </AIAssistant>
      </Step>

      {/* Step 3: Configure AI Agent */}
      <Step title="Configure AI Agent">
        <AgentConfig>
          <Input label="Agent Name" />
          <Textarea label="Instructions" />
          <FileUpload label="Knowledge Files" />
          <ToolSelector label="Enable Tools" />
        </AgentConfig>
      </Step>

      {/* Step 4: Design Workflows */}
      <Step title="Design Workflows">
        <WorkflowBuilder>
          <DragAndDrop>
            {/* Visual workflow builder */}
          </DragAndDrop>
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
          <Connector name="ERP (SAP)" />
          <Connector name="Slack" />
          <Connector name="Custom API" />
        </ConnectorGrid>
      </Step>

      {/* Step 7: Review & Launch */}
      <Step title="Review & Launch">
        <ProjectSummary />
        <Button>Launch Project</Button>
      </Step>
    </Wizard>
  );
}
```

---

## ✅ Benefits of Project-Based Architecture

### 1. **Handles Both Pre-built AND Custom** ✅
```
Pre-built Solutions:
✅ CapEx (ready to use)
✅ Budget (ready to use)
✅ Field Ops (ready to use)

Custom Use Cases:
✅ PO Tracker (built from scratch)
✅ UCR System (built from scratch)
✅ Any of the 12 use cases
✅ Unlimited custom projects
```

### 2. **Flexible & Scalable** ✅
```
Each project is independent:
- Own AI agent
- Own workflows
- Own forms
- Own knowledge base
- Own connectors
```

### 3. **Department-Specific** ✅
```
Projects can be assigned to departments:
- PO Tracker → P&C
- UCR → P&E
- Correspondence → SPG
- etc.
```

### 4. **AI-Powered Builder** ✅
```
AI helps users build custom projects:
1. User describes use case
2. AI suggests workflows
3. AI generates forms
4. AI configures agent
5. User customizes
6. Deploy!
```

### 5. **True Enterprise Platform** ✅
```
Like Salesforce:
- Pre-built apps (Sales Cloud, Service Cloud)
- Custom apps (build your own)

Like ChatGPT:
- Projects with custom GPTs
- Full customization

= SynteraIQ Platform!
```

---

## 🎯 Implementation Phases

### Phase 1: Projects Foundation (3 weeks)

**PR 1: Create project_templates table**
```sql
CREATE TABLE project_templates (...);
INSERT INTO project_templates VALUES
('capex', 'CapEx Management', 'pre_built', ...),
('business_process', 'Business Process Automation', 'starter', ...),
('ai_automation', 'AI Automation', 'starter', ...);
```

**PR 2: Create projects table**
```sql
CREATE TABLE projects (...);
```

**PR 3: Add project_id to entities**
```sql
ALTER TABLE proposals ADD COLUMN project_id UUID REFERENCES projects(id);
ALTER TABLE workflows ADD COLUMN project_id UUID;
ALTER TABLE documents ADD COLUMN project_id UUID;
-- etc.
```

**PR 4: ProjectService + Repository**
```python
class ProjectService:
    async def create_from_template(template_id, name, workspace_id)
    async def create_custom(name, config, workspace_id)
    async def get_user_projects(user_id, workspace_id)
```

---

### Phase 2: Project Builder UI (3 weeks)

**PR 5-7: Project creation wizard**
- Template selection
- AI-powered configuration
- Launch project

**PR 8-10: Project management UI**
- Project dashboard
- Project settings
- Project analytics

---

### Phase 3: AI-Powered Builder (4 weeks)

**PR 11-15: AI features**
- AI suggests workflows based on description
- AI generates forms
- AI configures agent
- AI recommends connectors

---

## 📊 Final Architecture

```
Account
├── Workspaces (data isolation)
│   └── Projects (use cases)
│       ├── Pre-built (CapEx, Budget, Field Ops)
│       └── Custom (12+ use cases)
│           ├── AI Agent
│           ├── Workflows
│           ├── Forms
│           ├── Documents
│           └── Connectors
│
├── Departments (budget tracking)
│   └── Own specific projects
│
└── Users & Roles (permissions)
    └── Access to specific projects
```

---

## ✅ Summary

### The Vision: **Enterprise AI Platform**

**Not just CapEx software. A platform to build ANY business use case!**

**Architecture**:
- ✅ Projects (not Playbooks)
- ✅ Templates (pre-built solutions)
- ✅ Custom projects (unlimited use cases)
- ✅ AI-powered builder
- ✅ Department-specific
- ✅ Workspace-isolated

**Timeline**: ~10 weeks for MVP
**Value**: Handle all 12 use cases + unlimited custom

---

**This is the RIGHT architecture!** 🎯

Now Playbooks → Projects makes complete sense!

