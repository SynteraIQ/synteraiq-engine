# AI Agent Patterns & Best Practices

## Advanced Agent Design Patterns

### 1. Chain-of-Thought Pattern

**Use Case**: Complex reasoning tasks (budget analysis, compliance checking)

```python
class ChainOfThoughtAgent(UnifiedAgent):
    """
    Agent that shows reasoning steps

    Benefits:
    - More accurate results
    - Explainable decisions
    - Easier to debug
    """

    async def process_with_reasoning(
        self,
        query: str,
        context: AgentContext
    ) -> Dict[str, Any]:
        """
        Process with explicit reasoning steps
        """

        prompt = f"""
        Think step-by-step to solve this problem.

        Problem: {query}

        Please show your reasoning:
        1. First, let's understand what we need to find...
        2. Then, let's gather the relevant information...
        3. Next, let's analyze the data...
        4. Finally, let's reach a conclusion...

        After showing your reasoning, provide the final answer.
        """

        response = await self.llm.complete(prompt, context)

        # Parse reasoning steps and final answer
        reasoning, answer = self._parse_cot_response(response)

        return {
            "answer": answer,
            "reasoning": reasoning,
            "confidence": self._calculate_confidence(reasoning)
        }
```

### 2. ReAct Pattern (Reasoning + Acting)

**Use Case**: Task agents that need to use tools iteratively

```python
class ReActAgent(UnifiedAgent):
    """
    Agent that alternates between reasoning and acting

    Flow:
    Thought → Action → Observation → Thought → Action → ...
    """

    async def react_loop(
        self,
        goal: str,
        context: AgentContext,
        max_iterations: int = 10
    ) -> Dict[str, Any]:
        """
        Execute ReAct loop until goal is achieved
        """

        conversation = []
        observations = []

        for iteration in range(max_iterations):
            # Thought: Reason about next step
            thought = await self._generate_thought(
                goal=goal,
                observations=observations,
                context=context
            )
            conversation.append({"type": "thought", "content": thought})

            # Check if done
            if self._is_goal_achieved(thought, goal):
                break

            # Action: Decide what to do
            action = await self._decide_action(thought, context)
            conversation.append({"type": "action", "content": action})

            # Execute action
            observation = await self._execute_action(action, context)
            observations.append(observation)
            conversation.append({"type": "observation", "content": observation})

        # Final answer
        answer = await self._synthesize_answer(
            goal=goal,
            conversation=conversation,
            context=context
        )

        return {
            "answer": answer,
            "steps": conversation,
            "iterations": iteration + 1
        }
```

### 3. Self-Refinement Pattern

**Use Case**: Generating high-quality outputs (proposals, reports)

```python
class SelfRefiningAgent(UnifiedAgent):
    """
    Agent that iteratively improves its output

    Process:
    1. Generate initial output
    2. Critique it
    3. Refine based on critique
    4. Repeat until quality threshold met
    """

    async def generate_with_refinement(
        self,
        task: str,
        quality_criteria: List[str],
        context: AgentContext,
        max_refinements: int = 3
    ) -> Dict[str, Any]:
        """
        Generate output with self-refinement
        """

        output = await self._generate_initial(task, context)
        refinements = []

        for i in range(max_refinements):
            # Critique current output
            critique = await self._critique_output(
                output=output,
                criteria=quality_criteria,
                context=context
            )

            refinements.append(critique)

            # Check if quality threshold met
            if critique["score"] >= 0.9:
                break

            # Refine based on critique
            output = await self._refine_output(
                output=output,
                critique=critique,
                context=context
            )

        return {
            "final_output": output,
            "refinements": refinements,
            "quality_score": critique["score"]
        }
```

### 4. Multi-Agent Collaboration Pattern

**Use Case**: Complex tasks requiring different expertise

```python
class AgentOrchestrator:
    """
    Orchestrates multiple specialized agents

    Example:
    - Research agent gathers information
    - Analysis agent processes data
    - Writing agent creates proposal
    - Review agent checks quality
    """

    def __init__(
        self,
        agents: Dict[str, UnifiedAgent]
    ):
        self.agents = agents

    async def collaborate(
        self,
        task: str,
        context: AgentContext
    ) -> Dict[str, Any]:
        """
        Coordinate multiple agents to complete task
        """

        # 1. Plan: Decide which agents to use
        plan = await self._create_collaboration_plan(task, context)

        # 2. Execute: Run agents in sequence or parallel
        results = {}

        for step in plan["steps"]:
            agent_id = step["agent"]
            agent = self.agents[agent_id]

            # Prepare messages with previous results
            messages = self._build_messages_with_context(
                step=step,
                previous_results=results
            )

            # Execute agent
            result = await agent.process(messages, context)
            results[agent_id] = result

        # 3. Synthesize: Combine results
        final_output = await self._synthesize_results(
            results=results,
            task=task,
            context=context
        )

        return final_output
```

---

## CapEx-Specific Agent Workflows

### Workflow 1: Proposal Creation

```python
"""
User: "I need to buy new lighting for Terminal 2"

Agent Flow:
1. Extract requirements
   → Amount, department, purpose, timeline

2. Search AOP projects
   → Tool: search_aop_projects("Terminal 2 lighting")

3. Check budget availability
   → Tool: check_budget_availability(dept_id, amount, FY2025)

4. Calculate ROI (if applicable)
   → Tool: calculate_roi(amount, benefits)

5. Suggest category
   → budgeted (if AOP match) or non_budgeted

6. Create draft
   → Tool: create_proposal_draft({...})

7. Suggest approvers
   → Tool: suggest_approvers(amount, dept_id)

8. Return draft + guidance
   → "I've created a draft proposal. Next steps: ..."
"""

async def handle_proposal_creation_request(
    user_message: str,
    context: AgentContext
) -> Dict[str, Any]:
    """Complete workflow for proposal creation"""

    # Step 1: Extract requirements
    requirements = await extract_requirements(user_message, context)

    if not requirements.get("amount"):
        return {
            "type": "clarification_needed",
            "question": "What's the estimated budget for this project?"
        }

    # Step 2: Search AOP
    aop_results = await execute_tool(
        "search_aop_projects",
        {
            "search": requirements.get("description", ""),
            "fiscal_year": context.fiscal_year
        },
        context
    )

    # Step 3: Check budget
    budget_check = await execute_tool(
        "check_budget_availability",
        {
            "department_id": str(context.department_id),
            "amount": requirements["amount"],
            "fiscal_year": context.fiscal_year
        },
        context
    )

    # Step 4-7: Continue workflow...

    return {
        "type": "proposal_draft_created",
        "proposal": draft,
        "recommendations": recommendations
    }
```

### Workflow 2: Bulk Approval Processing

```python
"""
User: "Approve all draft proposals under ₹10 lakhs from Engineering dept"

Agent Flow:
1. Parse criteria
   → status=draft, amount≤10L, dept=Engineering

2. Search proposals
   → Tool: search_proposals(filters)

3. Validate each proposal
   → Tool: validate_proposal_compliance(proposal_id)

4. Check approval authority
   → Tool: check_approval_authority(user, proposals)

5. Show preview
   → "Found 15 proposals matching criteria. Preview: ..."

6. Request confirmation
   → "Do you want to approve all 15?"

7. Execute bulk approval (if confirmed)
   → Tool: bulk_approve_proposals([...ids])

8. Report results
   → "Approved 14/15 proposals. 1 failed due to ..."
"""
```

---

## Performance Optimization

### 1. Context Caching

```python
from functools import lru_cache
from cachetools import TTLCache

class ContextCache:
    """Cache frequently accessed context"""

    def __init__(self):
        # Department cache (TTL: 5 minutes)
        self.dept_cache = TTLCache(maxsize=1000, ttl=300)

        # AOP project cache (TTL: 10 minutes)
        self.aop_cache = TTLCache(maxsize=5000, ttl=600)

        # Vector search cache (TTL: 1 hour)
        self.vector_cache = TTLCache(maxsize=10000, ttl=3600)

    async def get_department_context(
        self,
        dept_id: uuid.UUID
    ) -> Dict[str, Any]:
        """Get cached department context"""

        cache_key = str(dept_id)

        if cache_key in self.dept_cache:
            return self.dept_cache[cache_key]

        # Fetch from DB
        context = await fetch_department_context(dept_id)
        self.dept_cache[cache_key] = context

        return context
```

### 2. Parallel Tool Execution

```python
async def execute_tools_parallel(
    tools: List[Dict[str, Any]],
    context: AgentContext
) -> List[Dict[str, Any]]:
    """Execute independent tools in parallel"""

    # Group by dependencies
    independent = [t for t in tools if not t.get("depends_on")]
    dependent = [t for t in tools if t.get("depends_on")]

    # Execute independent tools in parallel
    results = await asyncio.gather(*[
        execute_tool(t["name"], t["args"], context)
        for t in independent
    ])

    # Execute dependent tools sequentially
    for tool in dependent:
        result = await execute_tool(
            tool["name"],
            tool["args"],
            context
        )
        results.append(result)

    return results
```

### 3. Streaming for Long Responses

```python
async def stream_long_response(
    agent: UnifiedAgent,
    messages: List[AgentMessage],
    context: AgentContext
) -> AsyncIterator[str]:
    """
    Stream response tokens for better UX

    Benefits:
    - User sees progress immediately
    - Perceived latency reduced
    - Can cancel long operations
    """

    async for token in agent.stream_process(messages, context):
        yield token
```

---

## Testing Strategy

### Unit Tests

```python
# Test agent behavior
async def test_proposal_agent_extracts_requirements():
    agent = CapExProposalAgent(config={})

    message = "I need ₹5 lakhs for new laptops"

    requirements = await agent._extract_requirements(message)

    assert requirements["amount"] == 500000  # 5 lakhs in rupees
    assert "laptop" in requirements["description"].lower()


# Test tool execution
async def test_tool_execution_with_rbac():
    tool_registry = ToolRegistry()

    # User without permission
    context = AgentContext(
        user_id=uuid4(),
        permissions=["proposal.read"]
    )

    with pytest.raises(PermissionError):
        await tool_registry.execute(
            "create_proposal",
            {"name": "Test"},
            context
        )
```

### Integration Tests

```python
# Test full workflow
async def test_proposal_creation_workflow():
    agent = CapExProposalAgent(config={})
    context = create_test_context()

    messages = [
        AgentMessage(
            role="user",
            content="Create proposal for airport lighting - ₹10 lakhs"
        )
    ]

    response = await agent.process(messages, context)

    assert "proposal" in response.data
    assert response.data["proposal"]["amount"] == 1000000
```

---

## Deployment Architecture

### Option 1: Embedded in API Gateway

```
api_gateway/
├── routers/
│   └── chat/
│       ├── agents.py      # Agent endpoints
│       └── streaming.py   # WebSocket handler
└── services/
    └── mcp_gateway.py     # MCP integration
```

**Pros**: Simple deployment, low latency
**Cons**: Scales with API gateway

### Option 2: Dedicated Agent Service

```
agent_service/
├── main.py               # FastAPI app
├── mcp_server.py        # MCP server
├── agent_router.py      # Agent routing
└── agents/
    ├── coding/
    ├── task/
    └── capex/
```

**Pros**: Independent scaling, isolation
**Cons**: Additional service to manage

### Option 3: Hybrid (Recommended)

```
API Gateway: Lightweight routing
  ↓
Agent Service: Heavy processing
  ↓
MCP Server: Protocol handling
```

**Pros**: Best of both worlds
**Cons**: Slightly more complex

---

## Monitoring & Alerts

### Key Metrics

```yaml
# Latency
agent.latency.p50: 500ms
agent.latency.p95: 2000ms
agent.latency.p99: 5000ms

# Success Rate
agent.success_rate: >95%
tool.success_rate: >99%

# Token Usage
agent.tokens_per_request: <5000
agent.cost_per_request: <$0.05

# Throughput
agent.requests_per_second: >10
agent.concurrent_sessions: >100
```

### Alerts

```yaml
# Critical
- agent.error_rate >5% for 5min
- agent.latency.p95 >10s for 5min
- tool.permission_denied_rate >10%

# Warning
- agent.token_usage >80% of limit
- context.retrieval_latency >2s
- agent.cost_per_day >$100
```

---

## Future Enhancements

### 1. Multi-Modal Agents

```python
# Support images, PDFs, spreadsheets
async def process_multimodal(
    text: str,
    images: List[bytes],
    documents: List[str],
    context: AgentContext
) -> AgentResponse:
    """Process text + images + documents"""
    pass
```

### 2. Agent Learning

```python
# Learn from user feedback
async def record_feedback(
    interaction_id: str,
    feedback: str,  # "helpful", "not_helpful"
    context: AgentContext
):
    """Record feedback for agent improvement"""
    pass
```

### 3. Agent Personalities

```python
# Different agent personalities for different contexts
PERSONALITIES = {
    "professional": "formal, concise, business-focused",
    "helpful": "friendly, detailed, educational",
    "expert": "technical, precise, domain-specific"
}
```

---

## Conclusion

These patterns and practices enable building robust, scalable AI agent systems. Start with simple patterns (Chain-of-Thought) and progressively adopt advanced patterns (ReAct, Multi-Agent) as needed.

**Remember**:
- Start simple
- Add complexity as needed
- Always observe and measure
- Iterate based on user feedback

