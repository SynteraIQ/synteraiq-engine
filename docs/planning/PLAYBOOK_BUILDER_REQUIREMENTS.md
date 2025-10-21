# Playbook Builder - Product Requirements

## 🎯 Goal

**Enable users (non-developers) to build custom playbooks like UCR through a visual interface**

---

## 🛠️ What We Need to Build

### 1. Playbook Builder UI (Low-Code Platform)

```
Playbook Builder:
├── Form Designer (drag-and-drop)
├── Workflow Designer (visual)
├── AI Agent Configuration
├── Integration Setup
└── Template Manager
```

---

## 📋 Feature Requirements

### Feature 1: Form Designer (Entity Builder)

**Goal**: Let users define what data to collect

```typescript
Form Designer UI:
┌─────────────────────────────────────────┐
│ Create Form: UCR Request                │
├─────────────────────────────────────────┤
│                                         │
│ Form Fields:                            │
│ ┌─────────────────────────────────┐   │
│ │ 1. Tenant Name                  │   │
│ │    Type: Text                   │   │
│ │    Required: Yes                │   │
│ │    [Edit] [Delete]              │   │
│ ├─────────────────────────────────┤   │
│ │ 2. Service Type                 │   │
│ │    Type: Select                 │   │
│ │    Options: Power, Water        │   │
│ │    [Edit] [Delete]              │   │
│ ├─────────────────────────────────┤   │
│ │ 3. Estimated Load               │   │
│ │    Type: Number                 │   │
│ │    Unit: kW                     │   │
│ │    [Edit] [Delete]              │   │
│ └─────────────────────────────────┘   │
│                                         │
│ [+ Add Field]                          │
│                                         │
│ Available Field Types:                 │
│ ○ Text  ○ Number  ○ Date              │
│ ○ Select  ○ File  ○ Rich Text         │
│ ○ Reference (to other entity)          │
└─────────────────────────────────────────┘
```

**Backend**: Generates entity schema dynamically
```json
{
  "entity": "ucr_requests",
  "fields": [
    {"name": "tenant_name", "type": "text", "required": true},
    {"name": "service_type", "type": "select", "options": ["power", "water"]},
    {"name": "estimated_load", "type": "number", "unit": "kW"}
  ]
}
```

---

### Feature 2: Workflow Designer (Visual Process Builder)

**Goal**: Let users design approval/process workflows

```typescript
Workflow Designer UI:
┌─────────────────────────────────────────┐
│ Workflow: UCR Approval & Installation   │
├─────────────────────────────────────────┤
│                                         │
│ Trigger: When UCR Request is submitted │
│                                         │
│ Steps: [Drag to reorder]               │
│                                         │
│ ┌─────────────────────────────────┐   │
│ │ Step 1: Technical Review        │   │
│ │ Assign to: P&E Technical Team   │   │
│ │ Actions: Approve | Reject       │   │
│ │ SLA: 3 days                     │   │
│ │ [Edit] [Delete]                 │   │
│ └─────────────────────────────────┘   │
│           ↓                             │
│ ┌─────────────────────────────────┐   │
│ │ Step 2: Manager Approval        │   │
│ │ Condition: If load > 100 kW     │   │
│ │ Assign to: P&E Manager          │   │
│ │ [Edit] [Delete]                 │   │
│ └─────────────────────────────────┘   │
│           ↓                             │
│ ┌─────────────────────────────────┐   │
│ │ Step 3: Schedule Installation   │   │
│ │ Action: Create work order       │   │
│ │ [Edit] [Delete]                 │   │
│ └─────────────────────────────────┘   │
│                                         │
│ [+ Add Step]                           │
└─────────────────────────────────────────┘
```

**Backend**: Generates workflow definition
```json
{
  "workflow": "UCR Approval",
  "trigger": "ucr_request.submitted",
  "steps": [
    {
      "name": "Technical Review",
      "assignee": {"type": "role", "value": "pe_technical"},
      "actions": ["approve", "reject"],
      "sla_days": 3
    },
    {
      "name": "Manager Approval",
      "condition": "estimated_load > 100",
      "assignee": {"type": "role", "value": "pe_manager"}
    }
  ]
}
```

---

### Feature 3: AI Agent Configuration

**Goal**: Let users configure AI assistant

```typescript
AI Agent Config UI:
┌─────────────────────────────────────────┐
│ Configure AI Agent                      │
├─────────────────────────────────────────┤
│                                         │
│ Agent Name: UCR Assistant              │
│                                         │
│ Model: [gpt-4 ▼]                       │
│                                         │
│ Instructions:                           │
│ ┌─────────────────────────────────┐   │
│ │ You are a utility connection    │   │
│ │ request assistant for GMR.      │   │
│ │                                 │   │
│ │ Help users with:                │   │
│ │ - Filling forms                 │   │
│ │ - Estimating requirements       │   │
│ │ - Checking status               │   │
│ └─────────────────────────────────┘   │
│                                         │
│ Knowledge Base:                         │
│ [📄 Upload Documents]                  │
│ - Utility rate card.pdf                │
│ - Technical specs.pdf                  │
│                                         │
│ Tools:                                  │
│ ☑ Calculator                           │
│ ☑ Document Search                      │
│ ☑ Status Checker                       │
│                                         │
│ [Test Agent] [Save]                    │
└─────────────────────────────────────────┘
```

---

### Feature 4: Trigger Configuration

**Goal**: Define what starts workflows or actions

```typescript
Trigger Config UI:
┌─────────────────────────────────────────┐
│ Triggers                                │
├─────────────────────────────────────────┤
│                                         │
│ Trigger 1: On Request Submitted        │
│ Event: ucr_request.submitted           │
│ Actions:                                │
│   → Start workflow: UCR Approval       │
│   → Send email: Request submitted      │
│                                         │
│ Trigger 2: On Installation Complete    │
│ Event: ucr_request.installed           │
│ Actions:                                │
│   → Create billing record              │
│   → Start monitoring                   │
│                                         │
│ [+ Add Trigger]                        │
└─────────────────────────────────────────┘
```

---

### Feature 5: Integration Setup

**Goal**: Connect to external systems

```typescript
Integration Config UI:
┌─────────────────────────────────────────┐
│ Integrations                            │
├─────────────────────────────────────────┤
│                                         │
│ Available Integrations:                 │
│                                         │
│ ┌─────────────┐ ┌─────────────┐       │
│ │   Email     │ │   Slack     │       │
│ │  [Connect]  │ │  [Connect]  │       │
│ └─────────────┘ └─────────────┘       │
│                                         │
│ ┌─────────────┐ ┌─────────────┐       │
│ │    SAP      │ │ Custom API  │       │
│ │  [Connect]  │ │  [Connect]  │       │
│ └─────────────┘ └─────────────┘       │
│                                         │
│ Connected:                              │
│ ✓ Email Notifications                  │
│   Last used: 2 mins ago                │
│   [Configure] [Disconnect]             │
│                                         │
└─────────────────────────────────────────┘
```

---

## 🎯 Complete User Journey: Building UCR Playbook

### Step 1: Create New Playbook
```
User: Admin clicks "Create Playbook"
System: Opens Playbook Builder wizard
```

### Step 2: Basic Info
```
┌─────────────────────────────────────────┐
│ Step 1: Basic Information               │
├─────────────────────────────────────────┤
│ Playbook Name: UCR                      │
│ Description: Utility Connection Request │
│ Category: Operations                    │
│ Icon: [Select Icon ▼]                  │
│                                         │
│ [Next →]                                │
└─────────────────────────────────────────┘
```

### Step 3: Design Form
```
User: Drags fields, configures types
System: Generates form schema
Output: ucr_requests entity definition
```

### Step 4: Design Workflow
```
User: Adds steps, sets assignees, SLA
System: Generates workflow definition
Output: UCR Approval workflow
```

### Step 5: Configure AI
```
User: Writes instructions, uploads docs
System: Configures AI agent
Output: UCR Assistant ready
```

### Step 6: Setup Triggers
```
User: Defines events and actions
System: Registers triggers
Output: Auto-start workflows on events
```

### Step 7: Add Integrations
```
User: Connects email, billing system
System: Configures integrations
Output: Automated notifications, billing
```

### Step 8: Publish
```
User: Clicks "Publish Playbook"
System:
  1. Creates playbook record in DB
  2. Generates entity table (ucr_requests)
  3. Registers workflows
  4. Activates AI agent
  5. Enables triggers

Result: UCR Playbook is live! ✅
```

---

## 🏗️ Technical Architecture

### Backend Components

```python
# 1. Playbook Registry Service
class PlaybookRegistryService:
    async def register_playbook(self, manifest: dict):
        # Store in playbooks table
        # Generate entity table
        # Register workflows
        # Activate AI agent

    async def update_playbook(self, playbook_id, manifest: dict):
        # Update manifest
        # Migrate entity table if schema changed

    async def delete_playbook(self, playbook_id):
        # Soft delete
        # Archive data

# 2. Dynamic Entity Service
class DynamicEntityService:
    async def create_entity_table(self, entity_name: str, fields: list):
        # Generate CREATE TABLE SQL
        # Execute migration

    async def add_field(self, entity_name: str, field: dict):
        # ALTER TABLE ADD COLUMN

    async def get_entity_data(self, entity_name: str, filters: dict):
        # Dynamic query builder

# 3. Workflow Engine
class WorkflowEngine:
    async def start_workflow(self, workflow_def: dict, entity_id: UUID):
        # Create workflow_run
        # Execute first step

    async def complete_step(self, workflow_run_id: UUID, action: str):
        # Move to next step
        # Check conditions
        # Assign next assignee

# 4. Trigger Engine
class TriggerEngine:
    async def fire_event(self, event: str, entity_id: UUID):
        # Find triggers for this event
        # Execute actions (start workflow, send email, etc.)

    async def register_trigger(self, trigger_def: dict):
        # Store trigger definition
```

---

### Frontend Components

```typescript
// 1. Playbook Builder
<PlaybookBuilder>
  <BasicInfoStep />
  <FormDesigner />
  <WorkflowDesigner />
  <AIAgentConfig />
  <TriggerConfig />
  <IntegrationSetup />
  <ReviewPublish />
</PlaybookBuilder>

// 2. Form Designer
<FormDesigner>
  <FieldPalette />  // Drag from here
  <FieldCanvas />   // Drop here
  <FieldEditor />   // Configure field
</FormDesigner>

// 3. Workflow Designer
<WorkflowDesigner>
  <StepPalette />
  <WorkflowCanvas />  // Visual flow
  <StepEditor />
  <ConditionBuilder />
</WorkflowDesigner>

// 4. AI Agent Config
<AIAgentConfig>
  <ModelSelector />
  <InstructionsEditor />
  <KnowledgeUploader />
  <ToolSelector />
  <TestChat />  // Test agent before publishing
</AIAgentConfig>
```

---

## 📊 Database Schema

```sql
-- Playbooks table
CREATE TABLE playbooks (
    id UUID PRIMARY KEY,
    account_id UUID,  -- NULL = native, UUID = custom
    name VARCHAR(255),
    slug VARCHAR(100),
    category VARCHAR(50),
    manifest JSONB,  -- Complete definition
    status VARCHAR(50),  -- draft, active, archived
    created_by UUID,
    created_at TIMESTAMP,
    published_at TIMESTAMP
);

-- Dynamic entities (created at runtime)
-- Example: ucr_requests table generated from manifest

-- Workflow runs
CREATE TABLE workflow_runs (
    id UUID PRIMARY KEY,
    playbook_id UUID REFERENCES playbooks(id),
    entity_type VARCHAR(100),
    entity_id UUID,
    current_step VARCHAR(100),
    status VARCHAR(50),
    data JSONB
);
```

---

## 🚀 Implementation Phases

### Phase 1: Core Builder (4 weeks)
- ✅ Playbook registry service
- ✅ Form designer UI
- ✅ Basic workflow designer
- ✅ Publish playbook

### Phase 2: Advanced Features (4 weeks)
- ✅ AI agent configuration
- ✅ Trigger system
- ✅ Integration marketplace
- ✅ Dynamic entity generation

### Phase 3: Polish (2 weeks)
- ✅ Templates (pre-built playbook templates)
- ✅ Playbook marketplace
- ✅ Version control
- ✅ Testing tools

**Total: 10 weeks**

---

## ✅ Success Criteria

**User can build UCR playbook without writing code:**
1. ✅ Design form visually
2. ✅ Create workflow with drag-and-drop
3. ✅ Configure AI agent
4. ✅ Setup integrations
5. ✅ Publish → Playbook goes live
6. ✅ Users can create UCR requests
7. ✅ Workflows run automatically
8. ✅ AI assistant helps users

---

## 🎯 Summary

**What we're building**: Low-code Playbook Builder

**Why**: Let non-developers (like GMR) build custom playbooks (like UCR)

**How**: Visual tools for forms, workflows, AI, integrations

**Result**: Complete playbook live in hours, not months!

---

This is a **true low-code platform** for enterprise AI! 🚀

