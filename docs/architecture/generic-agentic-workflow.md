# Generic Agentic Workflow Architecture

## Vision

Build a domain-agnostic, agent-based workflow orchestration system that can handle ANY type of business process through composable agents.

## Core Concepts

### 1. Workflow
An orchestration blueprint that defines how agents work together to achieve a goal.

### 2. Agent
An autonomous unit that performs specific work. Agents are:
- **Stateless**: No internal state between invocations
- **Idempotent**: Same inputs produce same outputs
- **Composable**: Can be combined in any order
- **Domain-agnostic**: Not tied to specific business logic

### 3. Step
An invocation of an agent with specific inputs, producing outputs.

## Generic Workflow Structure

```json
{
  "name": "Generic Workflow",
  "slug": "generic-workflow",
  "version": "1.0.0",
  
  "metadata": {
    "domain": "any",  // finance, hr, engineering, marketing, operations
    "purpose": "description of what this workflow achieves",
    "sla": { "hours": 24 },
    "tags": ["automated", "ai-powered"]
  },
  
  "context_schema": {
    // JSON Schema defining required context
    "type": "object",
    "required": ["entity_id", "entity_type"],
    "properties": {
      "entity_id": { "type": "string" },
      "entity_type": { "type": "string" }
    }
  },
  
  "agents": {
    // Agent configurations used in this workflow
    "validator_1": {
      "type": "validation",
      "engine": "json-schema",
      "config": { "schema": "..." }
    },
    "ai_analyzer": {
      "type": "ai",
      "engine": "gpt-4",
      "config": { "prompt_template": "..." }
    },
    "data_fetcher": {
      "type": "integration",
      "engine": "http",
      "config": { "endpoint": "..." }
    },
    "notifier": {
      "type": "notification",
      "engine": "email",
      "config": { "template": "..." }
    }
  },
  
  "step_groups": [
    {
      "id": "g_intake",
      "name": "Data Intake",
      "execution_type": "parallel",  // parallel|sequential|conditional
      "steps": [
        {
          "id": "fetch_data",
          "name": "Fetch External Data",
          "agent": "data_fetcher",  // References agents section
          "inputs": {
            "source": "{{context.data_source}}",
            "filters": "{{context.filters}}"
          },
          "outputs": {
            "data": "fetched_data"  // Named output for reference
          },
          "error_handling": {
            "retry": 3,
            "fallback": "use_cached_data"
          }
        },
        {
          "id": "validate_data",
          "name": "Validate Data Structure",
          "agent": "validator_1",
          "inputs": {
            "data": "{{steps.fetch_data.outputs.data}}"
          },
          "outputs": {
            "valid": "is_valid",
            "errors": "validation_errors"
          }
        }
      ]
    },
    {
      "id": "g_processing",
      "name": "AI Processing",
      "execution_type": "sequential",
      "condition": "{{steps.validate_data.outputs.is_valid == true}}",
      "steps": [
        {
          "id": "analyze",
          "name": "AI Analysis",
          "agent": "ai_analyzer",
          "inputs": {
            "data": "{{steps.fetch_data.outputs.data}}",
            "instructions": "{{context.analysis_type}}"
          },
          "outputs": {
            "analysis": "ai_results",
            "confidence": "confidence_score"
          }
        }
      ]
    },
    {
      "id": "g_output",
      "name": "Output Generation",
      "execution_type": "parallel",
      "steps": [
        {
          "id": "notify",
          "name": "Send Notifications",
          "agent": "notifier",
          "inputs": {
            "recipients": "{{context.stakeholders}}",
            "results": "{{steps.analyze.outputs.ai_results}}"
          }
        }
      ]
    }
  ],
  
  "flow": [
    "g_intake",
    {
      "condition": "{{steps.validate_data.outputs.is_valid}}",
      "true": "g_processing",
      "false": "g_error_handling"
    },
    "g_output"
  ],
  
  "error_handlers": {
    "global": {
      "on_error": "notify_admin",
      "on_timeout": "escalate"
    }
  }
}
```

## Agent Types & Engines

### 1. Validation Agents
```yaml
type: validation
engines:
  - json-schema: Validates against JSON schema
  - regex: Pattern matching
  - business-rules: Custom rule engine
  - ml-validator: ML-based validation
```

### 2. AI/LLM Agents
```yaml
type: ai
engines:
  - gpt-4: OpenAI GPT-4
  - claude: Anthropic Claude
  - llama: Local LLaMA
  - custom-model: Custom trained models
```

### 3. Integration Agents
```yaml
type: integration
engines:
  - http: REST API calls
  - graphql: GraphQL queries
  - database: Direct DB queries
  - message-queue: Kafka, RabbitMQ
  - websocket: Real-time connections
```

### 4. Transformation Agents
```yaml
type: transformation
engines:
  - jq: JSON transformation
  - xslt: XML transformation
  - pandas: Data manipulation
  - custom-script: Python/JS scripts
```

### 5. Decision Agents
```yaml
type: decision
engines:
  - rules-engine: Business rules
  - ml-classifier: ML classification
  - human-in-loop: Human decision
  - voting: Multi-agent consensus
```

### 6. Storage Agents
```yaml
type: storage
engines:
  - database: PostgreSQL, MongoDB
  - object-store: S3, GCS
  - cache: Redis, Memcached
  - blockchain: Immutable ledger
```

## Domain Applications

### Finance Domain
```python
# CapEx Approval (just one use case)
workflow = {
  "domain": "finance",
  "agents": {
    "budget_checker": {"type": "validation", "engine": "business-rules"},
    "risk_analyzer": {"type": "ai", "engine": "financial-model"},
    "approval_collector": {"type": "decision", "engine": "human-in-loop"},
    "sap_integrator": {"type": "integration", "engine": "sap-api"}
  }
}
```

### Engineering Domain
```python
# Code Review Workflow
workflow = {
  "domain": "engineering",
  "agents": {
    "code_analyzer": {"type": "ai", "engine": "code-llm"},
    "security_scanner": {"type": "validation", "engine": "sonarqube"},
    "test_runner": {"type": "integration", "engine": "ci-cd"},
    "deploy_agent": {"type": "integration", "engine": "kubernetes"}
  }
}
```

### HR Domain
```python
# Candidate Screening
workflow = {
  "domain": "hr",
  "agents": {
    "resume_parser": {"type": "ai", "engine": "document-ai"},
    "skill_matcher": {"type": "ai", "engine": "embedding-search"},
    "background_check": {"type": "integration", "engine": "verification-api"},
    "interview_scheduler": {"type": "integration", "engine": "calendar-api"}
  }
}
```

### Marketing Domain
```python
# Content Generation Pipeline
workflow = {
  "domain": "marketing",
  "agents": {
    "trend_analyzer": {"type": "ai", "engine": "social-media-api"},
    "content_generator": {"type": "ai", "engine": "gpt-4"},
    "brand_validator": {"type": "validation", "engine": "brand-rules"},
    "publisher": {"type": "integration", "engine": "cms-api"}
  }
}
```

## Generic Entity Structure

### WorkflowDefinition
```python
class WorkflowDefinition:
    # Identity
    id: UUID
    slug: str  # Unique identifier
    version: str
    name: str
    
    # Classification
    domain: str  # finance|hr|engineering|marketing|operations
    category: str  # Optional subcategory
    purpose: str  # What this workflow achieves
    
    # Definition
    schema_json: dict  # Complete workflow structure
    context_schema: dict  # Required inputs schema
    output_schema: dict  # Expected outputs schema
    
    # Agent Registry
    agents: dict  # Agent configurations
    
    # Metadata
    tags: list
    sla: dict
    cost_estimate: dict  # For paid APIs/resources
    
    # Status
    status: str  # draft|published|deprecated
```

### WorkflowRun
```python
class WorkflowRun:
    # Identity
    id: UUID
    definition_id: UUID  # Link to definition
    definition_snapshot: dict  # Immutable copy
    
    # Execution Context
    domain_context: dict  # Domain-specific data
    agent_context: dict  # Agent runtime configs
    
    # Target (Generic)
    target_type: str  # Any entity type
    target_id: UUID  # Any entity ID
    
    # State
    status: str  # pending|running|completed|failed
    current_step: str
    
    # Results
    outputs: dict  # Final outputs
    metrics: dict  # Performance metrics
    cost_actual: dict  # Actual costs incurred
```

### StepRun
```python
class StepRun:
    # Identity
    id: UUID
    workflow_run_id: UUID
    step_id: str
    
    # Agent Execution
    agent_type: str  # validation|ai|integration|etc
    agent_engine: str  # Specific implementation
    agent_config: dict  # Runtime configuration
    
    # I/O
    inputs: dict  # What was sent to agent
    outputs: dict  # What agent returned
    
    # Metrics
    start_time: datetime
    end_time: datetime
    tokens_used: int  # For AI agents
    api_calls: int  # For integration agents
    cost: decimal  # Cost of this step
    
    # Status
    status: str
    error: str
    retry_count: int
```

## Agent Interface

```python
from abc import ABC, abstractmethod

class Agent(ABC):
    """Base interface for all agents."""
    
    @abstractmethod
    async def execute(self, inputs: dict, config: dict) -> dict:
        """Execute the agent with given inputs and configuration."""
        pass
    
    @abstractmethod
    def validate_inputs(self, inputs: dict) -> bool:
        """Validate inputs before execution."""
        pass
    
    @abstractmethod
    def estimate_cost(self, inputs: dict) -> float:
        """Estimate cost of execution."""
        pass
    
    @abstractmethod
    def get_metrics(self) -> dict:
        """Return execution metrics."""
        pass


class AIAgent(Agent):
    """AI/LLM Agent implementation."""
    
    def __init__(self, engine: str):
        self.engine = engine  # gpt-4, claude, etc.
    
    async def execute(self, inputs: dict, config: dict) -> dict:
        prompt = config.get("prompt_template").format(**inputs)
        response = await self.llm.generate(prompt)
        return {"response": response, "tokens": self.tokens_used}


class IntegrationAgent(Agent):
    """External system integration agent."""
    
    def __init__(self, engine: str):
        self.engine = engine  # http, graphql, database
    
    async def execute(self, inputs: dict, config: dict) -> dict:
        endpoint = config.get("endpoint")
        response = await self.client.call(endpoint, inputs)
        return {"data": response}
```

## Benefits of Generic Approach

### 1. Domain Independence
- Same engine works for finance, HR, engineering, etc.
- No hardcoded business logic in core

### 2. Agent Reusability
- Agents can be reused across workflows
- Build once, use everywhere

### 3. Extensibility
- New agent types easily added
- New domains without core changes

### 4. Composability
- Mix and match agents
- Create complex workflows from simple agents

### 5. Testability
- Mock agents for testing
- Test workflows independent of agents

## Migration from Approval-Centric

### Before (Approval-Specific)
```json
{
  "steps": [{
    "type": "approval",
    "approvers": ["cfo@example.com"],
    "min_approvals": 1
  }]
}
```

### After (Generic Agent)
```json
{
  "steps": [{
    "agent": "decision_collector",
    "agent_type": "decision",
    "agent_engine": "human-in-loop",
    "inputs": {
      "decision_makers": ["cfo@example.com"],
      "decision_type": "approval",
      "min_decisions": 1
    }
  }]
}
```

## Conclusion

By making workflows agent-centric rather than approval-centric, we create a flexible system that can orchestrate any type of work across any domain. Approvals become just one type of agent among many, and the system can grow to support new use cases without fundamental changes.