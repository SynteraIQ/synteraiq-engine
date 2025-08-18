# Enhanced Chat System with Hierarchical Agents

## Overview

The Enhanced Chat System implements a sophisticated hierarchical agent architecture designed specifically for enterprise CapEx management. The system features specialized IQ agents that provide domain-specific expertise, context-aware responses, and intelligent routing based on user queries.

## Architecture

### Hierarchical Structure

```
Domain (Finance)
    ↓
Advisor (CapEx)
    ↓
IQ Agents
├── AOP_IQ (Annual Operating Plan Intelligence)
├── PROPOSALS_IQ (Proposal Creation & Management)
├── PROJECTS_IQ (Project Tracking & Analysis)
├── RBAC_IQ (Access Control & Security)
└── APPROVALS_IQ (Workflow & Decision Support)
```

### Core Components

1. **Agent Registry** (`agent_registry.py`)
   - Defines agent hierarchy and capabilities
   - Manages agent selection based on query analysis
   - Stores agent profiles with specialized system prompts

2. **Chat Context Service** (`chat_context_service.py`)
   - Orchestrates context gathering from multiple sources
   - Routes queries to appropriate agents
   - Maintains conversation memory per agent
   - Aggregates data from AOP, proposals, attachments, workflows

3. **LLM Integration** (`llm_integration.py`)
   - Supports multiple LLM providers (OpenAI, Anthropic)
   - Handles structured output generation
   - Manages token limits and response formatting
   - Includes mock provider for testing

4. **Enhanced Chat Router** (`enhanced_chat_router.py`)
   - RESTful API endpoints for chat interactions
   - File upload for context enrichment
   - Conversation history management
   - Agent suggestion and selection

## IQ Agents

### 1. AOP_IQ (Annual Operating Plan Intelligence)

**Specialization**: Budget management, fiscal planning, and AOP data analysis

**Capabilities**:
- Budget allocation analysis
- Excel/CSV upload assistance
- Budget forecasting and trends
- Multi-year planning support

**Context Requirements**:
- AOP project data
- Fiscal year information
- Department budgets
- Historical utilization

**Example Queries**:
- "How much budget do I have left for Q2?"
- "Upload and process our 2025 AOP spreadsheet"
- "Show budget utilization trends for IT department"

### 2. PROPOSALS_IQ (Proposal Intelligence)

**Specialization**: CapEx proposal creation, optimization, and submission

**Capabilities**:
- Proposal creation guidance
- Document extraction and autofill
- ROI and justification optimization
- Multi-currency calculations

**Context Requirements**:
- AOP project linkage
- Budget constraints
- Document attachments
- Vendor information

**Example Queries**:
- "Help me create a proposal for server upgrades"
- "Extract vendor details from these quotes"
- "What's missing from my proposal?"

### 3. PROJECTS_IQ (Project Intelligence)

**Specialization**: Project tracking, performance monitoring, and resource optimization

**Capabilities**:
- Timeline and milestone tracking
- Budget vs actual analysis
- Performance metrics reporting
- Resource allocation optimization

**Context Requirements**:
- Project status data
- Timeline information
- KPIs and targets
- Resource constraints

**Example Queries**:
- "Show project status dashboard"
- "Which projects are behind schedule?"
- "Analyze resource utilization across projects"

### 4. RBAC_IQ (Role-Based Access Control Intelligence)

**Specialization**: Security, permissions, and access management

**Capabilities**:
- Access control guidance
- Permission management
- Compliance auditing
- Role optimization

**Context Requirements**:
- User roles and permissions
- Department structure
- Security policies
- Audit logs

**Example Queries**:
- "What permissions do I need to approve proposals?"
- "Audit access logs for finance team"
- "Set up approval hierarchy for our department"

### 5. APPROVALS_IQ (Approval Intelligence)

**Specialization**: Workflow management, approval routing, and decision support

**Capabilities**:
- Workflow status tracking
- Approval routing guidance
- SLA monitoring
- Bottleneck identification

**Context Requirements**:
- Workflow definitions
- Approval thresholds
- Current workflow stage
- Historical approval patterns

**Example Queries**:
- "What's the approval status of proposal PRO-2025-001?"
- "Who needs to approve my $750K request?"
- "Show pending approvals requiring my action"

## API Usage

### Basic Chat Query

```python
POST /api/v1/chat/v2/query
{
    "query": "How much budget is available for IT infrastructure?",
    "context_hints": {
        "aop_project_id": "uuid-here",
        "fiscal_year": 2025
    }
}

Response:
{
    "response": "Based on AOP-2025-001, your IT Infrastructure project has $1.3M available...",
    "agent": {
        "type": "aop_iq",
        "name": "AOP Intelligence",
        "description": "Expert in Annual Operating Plan management"
    },
    "context_used": ["aop_project", "budget_summary"],
    "suggested_actions": [
        {"action": "view_budget", "label": "View Budget Summary"},
        {"action": "check_utilization", "label": "Check Utilization"}
    ],
    "confidence": 0.92
}
```

### Upload Context Files

```python
POST /api/v1/chat/v2/context/upload
Content-Type: multipart/form-data

Files: [vendor_quote.pdf, technical_specs.docx]
Description: "Vendor quotes for server procurement"
Agent_type: "proposals_iq"

Response:
{
    "context_id": "ctx-uuid-here",
    "files_processed": 2,
    "message": "Files uploaded. Use context_id in chat queries."
}
```

### Get Agent Suggestions

```python
POST /api/v1/chat/v2/suggest-agent
{
    "query": "I need to create a new capital expenditure proposal"
}

Response:
{
    "suggested_agent": {
        "type": "proposals_iq",
        "name": "Proposals Intelligence",
        "confidence": 0.95
    },
    "reason": "Based on your query, Proposals Intelligence is best suited to help."
}
```

## Context Aggregation

The system aggregates context from multiple sources to provide rich, accurate responses:

### Context Sources

1. **AOP Data**
   - Project details and budgets
   - Yearly allocations
   - Department information
   - Budget utilization metrics

2. **Proposal Information**
   - Existing proposal details
   - Implementation instructions
   - Financial breakdowns
   - Vendor information

3. **Attachments**
   - Document metadata
   - Extracted text content
   - File types and categories

4. **Workflow Status**
   - Current approval stage
   - SLA metrics
   - Approval thresholds
   - Pending actions

5. **User Context**
   - Account information
   - Workspace details
   - User permissions
   - Historical interactions

### Context Flow

```mermaid
graph TD
    A[User Query] --> B[Agent Selection]
    B --> C[Context Requirements Analysis]
    C --> D[Gather AOP Data]
    C --> E[Gather Proposal Data]
    C --> F[Gather Attachments]
    C --> G[Gather Workflow Data]
    D --> H[Build Agent Prompt]
    E --> H
    F --> H
    G --> H
    H --> I[LLM Processing]
    I --> J[Enhanced Response]
```

## Configuration

### Environment Variables

```bash
# LLM Provider Configuration
LLM_PROVIDER=openai          # or 'anthropic', 'mock'
OPENAI_API_KEY=sk-...        # OpenAI API key
ANTHROPIC_API_KEY=sk-ant-... # Anthropic API key
LLM_MOCK_MODE=false          # Use mock provider for testing

# Model Settings
LLM_MODEL=gpt-4-turbo-preview
LLM_MAX_TOKENS=2000
LLM_DEFAULT_TEMPERATURE=0.7

# Chat Settings
CHAT_MEMORY_SIZE=10          # Messages per agent to retain
CHAT_CONTEXT_TIMEOUT=300     # Context cache timeout (seconds)
```

### Agent Configuration

Agents can be customized in `agent_registry.py`:

```python
AgentProfile(
    agent_type=IQAgentType.CUSTOM_IQ,
    advisor=AdvisorType.CAPEX,
    domain=DomainType.FINANCE,
    name="Custom Intelligence",
    description="Your custom agent description",
    capabilities=[...],
    system_prompt="Your specialized system prompt",
    temperature=0.7,  # Response creativity (0-1)
    max_tokens=2000   # Maximum response length
)
```

## Testing

### Run Test Suite

```bash
# Run the comprehensive test suite
python examples/test_enhanced_chat.py

# Test individual components
python -m pytest tests/test_agent_registry.py
python -m pytest tests/test_chat_context.py
python -m pytest tests/test_llm_integration.py
```

### Mock Testing

Set environment variable to use mock LLM:
```bash
export LLM_MOCK_MODE=true
```

## Advanced Features

### 1. Conversation Memory

Each agent maintains its own conversation history:
- Stores last N messages per agent
- Preserves context across interactions
- Can be cleared per agent or globally

### 2. Structured Output

Generate structured data from natural language:

```python
schema = {
    "budget_analysis": {
        "available": "number",
        "allocated": "number",
        "risks": ["string"]
    }
}

response = await llm_service.generate_structured_output(
    prompt="Analyze budget for Q2",
    output_schema=schema
)
```

### 3. Multi-Modal Context

Support for various input types:
- Text documents (PDF, DOCX, TXT)
- Spreadsheets (XLSX, CSV)
- Images (for OCR processing)
- Structured data (JSON, XML)

### 4. Agent Chaining

Agents can collaborate on complex queries:
1. PROPOSALS_IQ creates initial proposal
2. AOP_IQ validates budget availability
3. APPROVALS_IQ routes for approval
4. PROJECTS_IQ tracks implementation

## Performance Optimization

### Caching Strategy
- Cache AOP data (changes infrequently)
- Cache user permissions
- Cache recent agent responses
- Use Redis for distributed caching

### Token Management
- Estimate tokens before API calls
- Truncate context if exceeding limits
- Prioritize recent context
- Summarize historical conversations

### Response Time Optimization
- Parallel context gathering
- Async LLM calls
- Connection pooling for database
- Background processing for large files

## Security Considerations

### Data Protection
- Encrypt sensitive context in transit
- Sanitize user inputs
- Validate file uploads
- Audit all agent interactions

### Access Control
- Agent-level permissions
- Context filtering by user role
- Workspace isolation
- Rate limiting per user/agent

## Monitoring & Analytics

### Key Metrics
- Agent selection accuracy
- Response confidence scores
- Context retrieval time
- Token usage per agent
- User satisfaction ratings

### Logging
```python
logger.info(f"Agent: {agent_type}, Query: {query[:50]}, Context: {len(context_sources)}")
logger.info(f"Response: {confidence:.2f}, Tokens: {tokens_used}, Time: {processing_ms}ms")
```

## Troubleshooting

### Common Issues

1. **Agent Selection Issues**
   - Check query keywords in agent_registry
   - Verify context hints are provided
   - Review agent scoring logic

2. **Context Gathering Failures**
   - Verify database connections
   - Check entity relationships
   - Validate UUIDs in context_hints

3. **LLM Response Issues**
   - Verify API keys are set
   - Check token limits
   - Monitor rate limits
   - Review system prompts

4. **Memory Issues**
   - Clear conversation history periodically
   - Limit context size
   - Use pagination for large datasets

## Future Enhancements

### Planned Features
1. **Multi-lingual Support**: Agents responding in multiple languages
2. **Voice Integration**: Voice-based queries and responses  
3. **Proactive Insights**: Agents providing unsolicited recommendations
4. **Learning Capability**: Agents improving from user feedback
5. **External Integrations**: Connect with ERP, CRM systems
6. **Advanced Analytics**: Predictive insights and trend analysis

### Extensibility
- Plugin architecture for custom agents
- Webhook support for external events
- Custom context providers
- Bring-your-own LLM support

## Support

For issues or questions:
- Documentation: `/docs/ENHANCED_CHAT_SYSTEM.md`
- API Reference: `/docs/api/chat_v2.md`
- Examples: `/examples/test_enhanced_chat.py`
- Support: support@synteraiq.com

---

*Version: 2.0.0*  
*Last Updated: January 2025*