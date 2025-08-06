# Demo Flow Entity Relationships

## Entity Flow Diagram

```mermaid
graph TD
    %% Upload Flow
    User[User] -->|uploads| FileUpload[FileUpload]
    FileUpload -->|processed by| UploadProcessingResult[UploadProcessingResult]
    UploadProcessingResult -->|contains| AgentResult[AgentResult]
    UploadProcessingResult -->|creates| AOPProject[AOPProject]

    %% Proposal Creation
    AOPProject -->|reference for| CapExProposal[CapExProposal]
    User -->|creates| CapExProposal

    %% Autofill
    CapExProposal -->|processed by| Assistant[Assistant]
    Assistant -->|creates| ConversationSession[ConversationSession]
    ConversationSession -->|generates| AIResponse[AI Autofill Data]

    %% Approval Workflow
    CapExProposal -->|triggers| ApprovalRequest[ApprovalRequest]
    ApprovalRequest -->|follows| ApprovalWorkflow[ApprovalWorkflow]
    ApprovalWorkflow -->|has| ApprovalWorkflowStep[ApprovalWorkflowStep]
    ApprovalRequest -->|creates| Approval[Approval]
    Approval -->|has status| ApprovalStatus[ApprovalStatus]

    %% Chat Interface
    User -->|chats via| ChatMessage[ChatMessage]
    ChatMessage -->|in| ConversationSession
    ConversationSession -->|tracks| ConversationMessage[ConversationMessage]

    %% Analytics (derived from above)
    Approval -->|feeds| Analytics[Analytics Dashboard]
    ApprovalRequest -->|feeds| Analytics

    style FileUpload fill:#e1f5fe
    style CapExProposal fill:#fff3e0
    style ApprovalWorkflow fill:#f3e5f5
    style ChatMessage fill:#e8f5e9
    style Analytics fill:#fce4ec
```

## Key Entity Details for Demo

### 1. Upload Phase
```python
FileUpload:
  - filename: "AOP_2024.xlsx"
  - upload_type: "aop_import"
  - status: "completed"

AOPProject (created from upload):
  - project_name: "IT Infrastructure Upgrade"
  - budget_amount: 500000
  - department: "IT"
```

### 2. Proposal Creation
```python
CapExProposal:
  - proposal_id: "CAPEX-2024-001"
  - title: "IT Infrastructure Upgrade"
  - requested_amount: 450000
  - aop_project_id: <linked to AOPProject>
  - justification: <AI-generated>
```

### 3. Autofill Process
```python
AgentResult:
  - agent_name: "cost_estimator"
  - quality_score: 0.95
  - insights: {"estimated_cost": 450000, "confidence": "high"}

ConversationSession:
  - assistant_type: "capex"
  - context_data: {"proposal_id": "CAPEX-2024-001"}
```

### 4. Approval Flow
```python
ApprovalWorkflow:
  - name: "Standard CapEx Approval"
  - approval_levels: ["MANAGER", "DIRECTOR", "VP", "CFO"]

ApprovalRequest:
  - title: "Approval for IT Infrastructure Upgrade"
  - current_step: 2
  - status: "in_progress"

Approval (per level):
  - level: "MANAGER"
  - status: "APPROVED"
  - decision_notes: "Good ROI, aligns with strategy"
```

### 5. Chat Interactions
```python
ChatMessage:
  - content: "What's the status of my IT proposal?"
  - message_type: "user"

ConversationMessage:
  - content: "Your IT Infrastructure Upgrade proposal (CAPEX-2024-001)
             is currently at Director level approval. Manager approved
             2 hours ago. Expected completion: within 24 hours."
  - message_type: "assistant"
```

## Demo Queries

### Status Check Query
```sql
SELECT
    cp.proposal_id,
    cp.title,
    ar.status as approval_status,
    ar.current_step,
    aw.name as workflow_name
FROM capex_proposals cp
JOIN approval_requests ar ON ar.id = cp.id  -- simplified
JOIN approval_workflows aw ON aw.id = ar.workflow_id
WHERE cp.proposal_id = 'CAPEX-2024-001';
```

### Analytics Query
```sql
SELECT
    DATE(a.created_at) as approval_date,
    COUNT(*) as total_approvals,
    AVG(EXTRACT(EPOCH FROM (a.updated_at - a.created_at))/3600) as avg_hours,
    SUM(CASE WHEN a.status = 'APPROVED' THEN 1 ELSE 0 END) as approved_count
FROM approvals a
GROUP BY DATE(a.created_at)
ORDER BY approval_date DESC;
```

### Chat History Query
```sql
SELECT
    cm.content,
    cm.message_type,
    cm.created_at,
    cm.ai_model,
    cm.confidence_score
FROM chat_messages cm
WHERE cm.session_id IN (
    SELECT session_id
    FROM conversation_sessions
    WHERE context_data->>'proposal_id' = 'CAPEX-2024-001'
)
ORDER BY cm.created_at;
```
