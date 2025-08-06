# Assistants

AI-powered conversational assistants providing domain-specific expertise and workflow guidance across the SynteraIQ Engine platform.

## Overview

Assistants are sophisticated conversational AI interfaces that engage users in natural dialogue while orchestrating complex business processes. They maintain conversation context, provide domain expertise, and seamlessly integrate with underlying agents and services to fulfill user requests.

## Architecture

```
assistants/
├── core/                      # Core assistant infrastructure
│   ├── base_assistant.py     # Base assistant class
│   ├── orchestrator/         # Assistant orchestration
│   ├── registry.py          # Assistant registration
│   └── schemas/             # Request/response schemas
├── finance/                  # Financial domain assistants
│   ├── capex/               # Capital Expenditure assistant
│   ├── opex/                # Operating Expenditure assistant
│   └── procurement/         # Procurement assistant
├── hr/                      # Human Resources assistants
│   ├── recruitment/         # Recruitment assistant
│   ├── performance/         # Performance management
│   └── benefits/            # Benefits administration
├── it/                      # IT domain assistants
│   ├── helpdesk/           # IT helpdesk assistant
│   ├── infrastructure/     # Infrastructure management
│   └── security/           # Security operations
├── legal/                   # Legal domain assistants
│   ├── contracts/          # Contract management
│   ├── compliance/         # Compliance assistant
│   └── ip/                 # Intellectual property
└── tax/                     # Tax domain assistants
    ├── filing/             # Tax filing assistant
    ├── planning/           # Tax planning
    └── audit/              # Tax audit support
```

## Core Concepts

### Assistant vs Agent vs Service

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│  Assistant  │────▶│    Agent    │────▶│   Service   │
│(Conversation)│     │(Task Exec)  │     │(Business)   │
└─────────────┘     └─────────────┘     └─────────────┘
       ▲                    ▲                    ▲
       │                    │                    │
   Stateful            Stateless            Core Logic
   Multi-turn          Single task          Data Access
   Context-aware       Focused              Transactions
```

- **Assistants**: Manage conversations and user interactions
- **Agents**: Execute specific tasks and computations
- **Services**: Handle business logic and data persistence

### Key Characteristics

1. **Conversational**: Natural language interface
2. **Stateful**: Maintains conversation history
3. **Contextual**: Understands domain and user context
4. **Orchestrating**: Coordinates multiple agents/services
5. **Guided**: Helps users through complex workflows
6. **Learning**: Improves from user interactions

## Base Assistant

All assistants inherit from the base assistant class:

```python
from assistants.core.base_assistant import BaseAssistant

class BaseAssistant(ABC):
    """Abstract base class for all assistants."""
    
    async def chat(
        self,
        message: str,
        conversation_id: str,
        user_context: Dict[str, Any]
    ) -> AssistantResponse:
        """Process user message and return response."""
        
    async def start_conversation(
        self,
        user_id: str,
        account_id: str
    ) -> str:
        """Initialize new conversation."""
        
    async def end_conversation(
        self,
        conversation_id: str
    ) -> None:
        """Clean up conversation resources."""
```

## Domain Assistants

### Finance Domain

#### CapEx Assistant (`finance/capex/`)

Manages capital expenditure workflows:

```python
from assistants.finance.capex import CapExAssistant

assistant = CapExAssistant()

# Start new CapEx conversation
conversation_id = await assistant.start_conversation(
    user_id=user.id,
    account_id=account.id
)

# User interaction
response = await assistant.chat(
    message="I need to purchase new servers for $50,000",
    conversation_id=conversation_id,
    user_context={
        "workspace_id": workspace.id,
        "department": "IT"
    }
)

# Assistant response includes:
# - Guided questions for missing information
# - Auto-filled proposal data
# - Budget validation
# - Next steps in approval process
```

**Capabilities:**
- Proposal creation and auto-filling
- Budget analysis and validation
- ROI calculations
- Approval workflow guidance
- Vendor recommendations
- Cost optimization suggestions

#### OpEx Assistant (`finance/opex/`)

Handles operating expenditure management:

```python
from assistants.finance.opex import OpExAssistant

assistant = OpExAssistant()

response = await assistant.chat(
    message="Show me this month's marketing expenses",
    conversation_id=conversation_id,
    user_context={"department": "Marketing"}
)
```

**Capabilities:**
- Expense tracking and categorization
- Budget monitoring and alerts
- Spend analysis and trends
- Cost center management
- Vendor spend analysis

### HR Domain

#### Recruitment Assistant (`hr/recruitment/`)

Streamlines hiring processes:

```python
from assistants.hr.recruitment import RecruitmentAssistant

assistant = RecruitmentAssistant()

response = await assistant.chat(
    message="I need to hire a senior engineer",
    conversation_id=conversation_id,
    user_context={"department": "Engineering"}
)
```

**Capabilities:**
- Job requisition creation
- Candidate screening
- Interview scheduling
- Offer letter generation
- Onboarding coordination

### IT Domain

#### Helpdesk Assistant (`it/helpdesk/`)

Provides IT support:

```python
from assistants.it.helpdesk import HelpdeskAssistant

assistant = HelpdeskAssistant()

response = await assistant.chat(
    message="I can't access the company VPN",
    conversation_id=conversation_id,
    user_context={"device": "MacBook Pro"}
)
```

**Capabilities:**
- Ticket creation and tracking
- Troubleshooting guidance
- Knowledge base search
- Escalation management
- Service request fulfillment

## Conversation Management

### Conversation State

Assistants maintain conversation state including:

```python
class ConversationState:
    conversation_id: str
    user_id: str
    account_id: str
    workspace_id: Optional[str]
    started_at: datetime
    last_activity: datetime
    context: Dict[str, Any]
    message_history: List[Message]
    pending_actions: List[Action]
    collected_data: Dict[str, Any]
```

### Context Awareness

Assistants understand multiple context levels:

1. **User Context**: Role, permissions, preferences
2. **Account Context**: Settings, policies, limits
3. **Workspace Context**: Department, budget, team
4. **Domain Context**: Industry standards, regulations
5. **Conversation Context**: Previous messages, collected data

### Multi-turn Dialogue

Example conversation flow:

```python
# Turn 1
User: "I need to buy new equipment"
Assistant: "I'll help you with that. What type of equipment do you need?"

# Turn 2
User: "10 laptops for the engineering team"
Assistant: "Got it. What's your budget for these laptops?"

# Turn 3
User: "Around $15,000"
Assistant: "I'll prepare a CapEx proposal for 10 laptops with a $15,000 budget. 
           What's the business justification?"

# Turn 4
User: "New team members joining next month"
Assistant: "Perfect! I've created a draft proposal:
           - Item: 10 Engineering Laptops
           - Budget: $15,000
           - Justification: New team member onboarding
           - Suggested vendors: [Dell, Lenovo, Apple]
           Would you like me to submit this for approval?"
```

## Integration with Agents

Assistants orchestrate multiple agents:

```python
class CapExAssistant(BaseAssistant):
    async def process_request(self, message: str):
        # Use various agents
        description = await self.description_agent.generate(message)
        cost_estimate = await self.cost_estimator.estimate(description)
        roi = await self.roi_calculator.calculate(cost_estimate)
        
        # Compile response
        return self.compile_response(description, cost_estimate, roi)
```

## Response Types

### Text Response
```python
TextResponse(
    content="Your proposal has been submitted for approval.",
    type="text"
)
```

### Rich Response
```python
RichResponse(
    content="Here's your expense summary:",
    type="rich",
    data={
        "chart": expense_chart,
        "table": expense_table,
        "actions": ["Download", "Share", "Edit"]
    }
)
```

### Action Response
```python
ActionResponse(
    content="I've prepared the proposal. Ready to submit?",
    type="action",
    actions=[
        {"label": "Submit", "action": "submit_proposal"},
        {"label": "Edit", "action": "edit_proposal"},
        {"label": "Cancel", "action": "cancel"}
    ]
)
```

## Configuration

### Assistant Settings

```python
class AssistantConfig:
    # Conversation settings
    max_conversation_duration: int = 3600  # seconds
    max_idle_time: int = 300  # seconds
    max_message_length: int = 1000
    
    # AI settings
    model: str = "gpt-4"
    temperature: float = 0.7
    max_tokens: int = 500
    
    # Business rules
    require_approval_above: float = 10000
    auto_approve_below: float = 1000
    
    # Features
    enable_auto_complete: bool = True
    enable_suggestions: bool = True
    enable_learning: bool = True
```

## Monitoring & Analytics

### Metrics Tracked

```python
class AssistantMetrics:
    conversations_started: int
    conversations_completed: int
    average_conversation_duration: float
    user_satisfaction_score: float
    tasks_completed: int
    automation_rate: float
    error_rate: float
    response_time_p95: float
```

### Usage Analytics

```python
# Get assistant analytics
analytics = await assistant.get_analytics(
    start_date=datetime(2024, 1, 1),
    end_date=datetime(2024, 12, 31)
)

print(f"Total conversations: {analytics.total_conversations}")
print(f"Completion rate: {analytics.completion_rate}%")
print(f"User satisfaction: {analytics.satisfaction_score}/5")
```

## Best Practices

### 1. Conversation Design
- Keep responses concise and actionable
- Use progressive disclosure for complex information
- Provide clear next steps
- Handle errors gracefully

### 2. Context Management
- Store minimal necessary context
- Clean up stale conversations
- Validate context before use
- Handle context loss gracefully

### 3. Performance
- Cache frequently used data
- Lazy load conversation history
- Implement pagination for long lists
- Use async operations throughout

### 4. Security
- Validate all user inputs
- Check permissions before actions
- Sanitize responses
- Log security-relevant events

### 5. User Experience
- Provide typing indicators
- Show processing status
- Offer quick replies
- Support undo/redo

## Testing

### Unit Tests

```python
async def test_capex_assistant():
    assistant = CapExAssistant()
    
    response = await assistant.chat(
        message="Create proposal for $5000 laptop",
        conversation_id="test-123",
        user_context={"user_id": "user-1"}
    )
    
    assert response.type == "action"
    assert "proposal" in response.content.lower()
```

### Integration Tests

```python
async def test_full_conversation_flow():
    assistant = CapExAssistant()
    conversation_id = await assistant.start_conversation(
        user_id="user-1",
        account_id="account-1"
    )
    
    # Simulate full conversation
    responses = []
    for message in conversation_messages:
        response = await assistant.chat(
            message=message,
            conversation_id=conversation_id
        )
        responses.append(response)
    
    # Verify conversation completed successfully
    assert responses[-1].type == "completion"
```

## Deployment

### Resource Requirements

```yaml
resources:
  cpu: "2"
  memory: "4Gi"
  gpu: "optional"
  
scaling:
  min_replicas: 2
  max_replicas: 10
  target_cpu_utilization: 70
```

### Environment Variables

```bash
# AI Configuration
OPENAI_API_KEY="sk-..."
AI_MODEL="gpt-4"
AI_TEMPERATURE="0.7"

# Assistant Settings
MAX_CONVERSATION_DURATION="3600"
ENABLE_LEARNING="true"
ENABLE_ANALYTICS="true"

# Redis for conversation state
REDIS_URL="redis://localhost:6379"
```

## Future Enhancements

1. **Voice Interface**: Speech-to-text and text-to-speech
2. **Multi-language Support**: Internationalization
3. **Proactive Assistance**: Predictive suggestions
4. **Custom Training**: Domain-specific fine-tuning
5. **Integration Hub**: More third-party integrations
6. **Mobile SDK**: Native mobile assistant support

## Related Documentation

- [Agents Documentation](../agents/README.md)
- [Core Platform Documentation](../core_platform/README.md)
- [API Gateway Documentation](../api_gateway/README.md)