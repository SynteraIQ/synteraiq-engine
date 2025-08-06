# SynteraIQ CapEx Demo Flow

## Complete Demo Workflow

### 1. **AOP Upload** 📤
- User uploads Annual Operating Plan (AOP) Excel/CSV file
- **Entities Used:**
  - `FileUpload` - Tracks uploaded file
  - `UploadProcessingResult` - Processing status
  - `AOPProject` - Parsed AOP projects

### 2. **Create Proposal** 📝
- User creates a new CapEx proposal from AOP data
- **Entities Used:**
  - `CapExProposal` - Main proposal entity
  - `User` - Proposal creator
  - `Organization` - Organization context

### 3. **Autofill** 🤖
- AI agents automatically populate proposal fields
- **Entities Used:**
  - `AgentResult` - Tracks each agent's processing
  - `Assistant` - CapEx assistant configuration
  - `ConversationSession` - AI interaction session

### 4. **Approval Workflow** ✅
- Multi-level approval process initiated
- **Entities Used:**
  - `ApprovalWorkflow` - Workflow definition
  - `ApprovalRequest` - Specific approval instance
  - `Approval` - Individual approval records
  - `ApprovalStatus` - Approval state tracking

### 5. **Temporal Integration** ⏱️
- Workflow orchestration via Temporal
- **Integration Points:**
  - Approval timeout handling
  - Parallel approval coordination
  - Workflow state management

### 6. **Analytics** 📊
- Real-time approval analytics
- **Data Points:**
  - Approval turnaround time
  - Bottleneck identification
  - Approval success rates
  - Department-wise metrics

### 7. **Chat Interface** 💬
- Interactive AI assistant for queries
- **Entities Used:**
  - `ChatMessage` - Message history
  - `ConversationMessage` - AI conversations
  - `AIResponse` - Structured AI responses

## Demo Scenarios

### Scenario 1: Happy Path
1. Upload AOP with 5 projects
2. Create proposal for "IT Infrastructure Upgrade"
3. Autofill populates: cost estimates, ROI, justification
4. Approval workflow: Manager → Director → VP → CFO
5. All approve within 24 hours
6. Analytics show 100% on-time approval
7. Chat: "What's the status of my IT proposal?"

### Scenario 2: Approval with Discussion
1. Upload AOP with budget constraints
2. Create proposal for "New Manufacturing Equipment"
3. Autofill suggests high ROI
4. Director requests more details via chat
5. User provides clarification
6. Approval proceeds with comments
7. Analytics show communication improved approval rate

### Scenario 3: Temporal Escalation
1. Create urgent proposal
2. Manager doesn't respond in 48 hours
3. Temporal automatically escalates to Director
4. Director approves
5. Analytics show escalation pattern
6. Chat: "Why was my approval escalated?"

## Entity Relationships for Demo

```
AOP Upload → AOPProject → CapExProposal
                              ↓
                        ApprovalRequest
                              ↓
                    ApprovalWorkflow Steps
                              ↓
                    Individual Approvals
                              ↓
                         Analytics
                              ↓
                      Chat Interface
```

## Key Features to Highlight

1. **Intelligent Autofill**: Show how AI agents extract and populate data
2. **Flexible Workflow**: Demonstrate parallel vs sequential approvals
3. **Real-time Analytics**: Live dashboard updates
4. **Conversational AI**: Natural language queries about approvals
5. **Temporal Reliability**: Automatic retries and escalations

## Demo Data Setup

```sql
-- Pre-loaded demo data:
-- 1 Account: "Acme Corporation"
-- 2 Organizations: "IT Division", "Manufacturing"
-- 5 Users: Admin, Manager, Director, VP, CFO
-- 3 Approval Workflows: Standard, Fast-track, Board-level
-- Sample AOP with 10 projects
```

## Success Metrics

- Time from upload to proposal: < 30 seconds
- Autofill accuracy: > 90%
- Approval completion: < 72 hours
- Chat response time: < 2 seconds
- Zero manual data entry required
