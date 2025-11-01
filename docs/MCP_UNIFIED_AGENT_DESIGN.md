# MCP Server & Unified Agent Architecture - Design Document

## Executive Summary

This document outlines the architecture for an enterprise-grade AI agent system built on the Model Context Protocol (MCP). The system provides a unified agent framework supporting multiple agent types (coding, task orchestration, bulk operations) with deep integration into CapEx workflows and platform services.

**Goals**:
- ✅ Standardized MCP Server implementation
- ✅ Unified agent interface for all AI capabilities
- ✅ Specialized agents for different use cases
- ✅ Seamless CapEx + Platform integration
- ✅ Production-grade reliability and observability

---

## Table of Contents

1. [Architecture Overview](#architecture-overview)
2. [MCP Server Design](#mcp-server-design)
3. [Unified Agent Framework](#unified-agent-framework)
4. [Agent Types](#agent-types)
5. [CapEx Integration](#capex-integration)
6. [Implementation Guide](#implementation-guide)
7. [Security & Governance](#security-governance)
8. [Observability](#observability)
9. [Migration Strategy](#migration-strategy)

---

## Architecture Overview

### High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         Frontend (Chat UI)                              │
│  • Chat interface  • Agent selector  • Context display                 │
└────────────────────────────────┬────────────────────────────────────────┘
                                 │
                                 │ WebSocket/HTTP
                                 │
┌────────────────────────────────▼────────────────────────────────────────┐
│                         MCP Server Gateway                              │
│  • Protocol handling  • Connection management  • Rate limiting          │
└────────────────────────────────┬────────────────────────────────────────┘
                                 │
                                 │
┌────────────────────────────────▼────────────────────────────────────────┐
│                        Unified Agent Router                             │
│  • Agent selection  • Context injection  • Response streaming           │
└─────┬──────────┬──────────┬───────────┬──────────┬──────────────────────┘
      │          │          │           │          │
      ▼          ▼          ▼           ▼          ▼
┌──────────┐ ┌──────┐ ┌────────┐ ┌─────────┐ ┌──────────┐
│ Coding   │ │ Task │ │ Bulk   │ │ Analysis│ │ Approval │
│ Agent    │ │Agent │ │ Agent  │ │ Agent   │ │ Agent    │
└────┬─────┘ └──┬───┘ └───┬────┘ └────┬────┘ └────┬─────┘
     │          │         │           │          │
     └──────────┴─────────┴───────────┴──────────┘
                         │
                         ▼
        ┌────────────────────────────────────┐
        │     Context & Tool Providers       │
        │  • CapEx context  • Platform tools │
        │  • Vector DB      • Document store │
        └────────────────────────────────────┘
```

### Core Principles

1. **Protocol First**: Build on MCP standard for interoperability
2. **Context Rich**: Deep integration with business context
3. **Tool Enabled**: Agents can execute real actions via tools
4. **Observable**: Full tracing, logging, and monitoring
5. **Secure**: Role-based access, audit trails, guardrails

---

## MCP Server Design

### What is MCP?

Model Context Protocol (MCP) is an open protocol for standardizing how AI applications provide context to LLMs. Think of it as HTTP for AI context.

**Key Concepts**:
- **Resources**: Contextual data (documents, database records)
- **Tools**: Actions the AI can take (create proposal, search documents)
- **Prompts**: Reusable prompt templates
- **Sampling**: LLM completion requests

### MCP Server Implementation

**Location**: `core_platform/services/mcp/mcp_server.py`

```python
"""
SynteraIQ MCP Server

Enterprise-grade MCP server with multi-tenancy, RBAC, and observability.
"""

from typing import Dict, Any, List, Optional, AsyncIterator
from dataclasses import dataclass
import asyncio
from datetime import datetime

from mcp.server import Server, NotificationOptions
from mcp.server.models import InitializationOptions
from mcp.types import (
    Resource,
    Tool,
    TextContent,
    ImageContent,
    EmbeddedResource,
)


@dataclass
class MCPServerConfig:
    """Configuration for MCP server"""
    name: str = "synteraiq-mcp-server"
    version: str = "1.0.0"

    # Capabilities
    enable_resources: bool = True
    enable_tools: bool = True
    enable_prompts: bool = True
    enable_sampling: bool = True

    # Limits
    max_context_tokens: int = 128000
    max_tool_calls_per_session: int = 100
    max_concurrent_connections: int = 100

    # Timeouts
    tool_execution_timeout: int = 30
    llm_timeout: int = 60

    # Features
    enable_streaming: bool = True
    enable_caching: bool = True
    enable_observability: bool = True


class SynteraIQMCPServer:
    """
    Main MCP Server for SynteraIQ

    Provides:
    - Multi-tenant context isolation
    - RBAC-aware tool execution
    - Observable agent interactions
    - Streaming support
    """

    def __init__(
        self,
        config: MCPServerConfig,
        context_manager: 'ContextManager',
        tool_registry: 'ToolRegistry',
        prompt_registry: 'PromptRegistry'
    ):
        self.config = config
        self.context_manager = context_manager
        self.tool_registry = tool_registry
        self.prompt_registry = prompt_registry

        # Initialize MCP server
        self.server = Server(self.config.name)
        self._register_handlers()

    def _register_handlers(self):
        """Register MCP protocol handlers"""

        # Resource handlers
        @self.server.list_resources()
        async def list_resources(
            user_context: Dict[str, Any]
        ) -> List[Resource]:
            """List available resources for user"""
            return await self.context_manager.list_resources(
                account_id=user_context["account_id"],
                workspace_id=user_context["workspace_id"],
                user_id=user_context["user_id"],
                permissions=user_context["permissions"]
            )

        @self.server.read_resource()
        async def read_resource(
            uri: str,
            user_context: Dict[str, Any]
        ) -> str:
            """Read specific resource content"""
            return await self.context_manager.read_resource(
                uri=uri,
                user_context=user_context
            )

        # Tool handlers
        @self.server.list_tools()
        async def list_tools(
            user_context: Dict[str, Any]
        ) -> List[Tool]:
            """List available tools for user"""
            return await self.tool_registry.list_tools(
                permissions=user_context["permissions"],
                workspace_id=user_context["workspace_id"]
            )

        @self.server.call_tool()
        async def call_tool(
            name: str,
            arguments: Dict[str, Any],
            user_context: Dict[str, Any]
        ) -> List[TextContent | ImageContent | EmbeddedResource]:
            """Execute tool with RBAC and audit"""

            # Validate permissions
            if not await self.tool_registry.can_execute(name, user_context):
                raise PermissionError(f"User cannot execute tool: {name}")

            # Execute with timeout and observability
            result = await self._execute_tool_with_observability(
                name=name,
                arguments=arguments,
                user_context=user_context
            )

            return result

        # Prompt handlers
        @self.server.list_prompts()
        async def list_prompts(
            user_context: Dict[str, Any]
        ) -> List[Any]:
            """List available prompts"""
            return await self.prompt_registry.list_prompts(
                workspace_id=user_context["workspace_id"]
            )

    async def _execute_tool_with_observability(
        self,
        name: str,
        arguments: Dict[str, Any],
        user_context: Dict[str, Any]
    ) -> List[TextContent]:
        """Execute tool with full observability"""

        start_time = datetime.utcnow()
        trace_id = self._generate_trace_id()

        try:
            # Log start
            await self._log_tool_execution_start(
                tool_name=name,
                arguments=arguments,
                user_context=user_context,
                trace_id=trace_id
            )

            # Execute with timeout
            result = await asyncio.wait_for(
                self.tool_registry.execute(
                    name=name,
                    arguments=arguments,
                    user_context=user_context,
                    trace_id=trace_id
                ),
                timeout=self.config.tool_execution_timeout
            )

            # Log success
            duration = (datetime.utcnow() - start_time).total_seconds()
            await self._log_tool_execution_success(
                tool_name=name,
                duration=duration,
                trace_id=trace_id
            )

            return result

        except asyncio.TimeoutError:
            await self._log_tool_execution_timeout(name, trace_id)
            raise
        except Exception as e:
            await self._log_tool_execution_error(name, str(e), trace_id)
            raise

    async def start(self):
        """Start MCP server"""
        # Initialize connections, load context, start listening
        pass

    async def shutdown(self):
        """Graceful shutdown"""
        # Close connections, flush logs, cleanup
        pass
```

---

## Unified Agent Framework

### Agent Base Class

**Location**: `ai_platform/agents/unified_agent.py`

```python
"""
Unified Agent Framework

Base classes and interfaces for all agents in SynteraIQ.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional, AsyncIterator
from dataclasses import dataclass, field
from enum import Enum
import uuid
from datetime import datetime


class AgentCapability(str, Enum):
    """Agent capability types"""
    CHAT = "chat"                      # Conversational interaction
    CODING = "coding"                  # Code generation/analysis
    TASK = "task"                      # Task orchestration
    BULK = "bulk"                      # Bulk operations
    ANALYSIS = "analysis"              # Data analysis
    APPROVAL = "approval"              # Approval workflows
    COMPLIANCE = "compliance"          # Compliance checking
    SEARCH = "search"                  # Intelligent search


class AgentType(str, Enum):
    """Agent type classification"""
    CONVERSATIONAL = "conversational"  # Chat-based
    AUTONOMOUS = "autonomous"          # Self-directed
    REACTIVE = "reactive"              # Event-driven
    HYBRID = "hybrid"                  # Combination


@dataclass
class AgentContext:
    """Context provided to agents"""

    # User context
    user_id: uuid.UUID
    account_id: uuid.UUID
    workspace_id: Optional[uuid.UUID]
    playbook_id: Optional[uuid.UUID]

    # Session context
    session_id: str
    conversation_id: Optional[str]

    # Permissions
    permissions: List[str]
    role: str

    # Business context
    department_id: Optional[uuid.UUID] = None
    fiscal_year: Optional[int] = None

    # Technical context
    trace_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: datetime = field(default_factory=datetime.utcnow)

    # Additional metadata
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentMessage:
    """Message in agent conversation"""
    role: str  # "user", "assistant", "system", "tool"
    content: str
    metadata: Optional[Dict[str, Any]] = None
    timestamp: datetime = field(default_factory=datetime.utcnow)


@dataclass
class AgentResponse:
    """Agent response"""
    content: str

    # Response metadata
    agent_id: str
    confidence: float  # 0.0 to 1.0

    # Context used
    context_used: List[str]
    tools_called: List[str]

    # Performance
    tokens_used: int
    latency_ms: int

    # Next actions
    suggestions: Optional[List[str]] = None
    requires_approval: bool = False


class UnifiedAgent(ABC):
    """
    Base class for all SynteraIQ agents

    Provides common functionality:
    - Context management
    - Tool execution
    - Observability
    - Error handling
    """

    def __init__(
        self,
        agent_id: str,
        capabilities: List[AgentCapability],
        agent_type: AgentType,
        config: Dict[str, Any]
    ):
        self.agent_id = agent_id
        self.capabilities = capabilities
        self.agent_type = agent_type
        self.config = config

        # Components
        self.context_manager: Optional['ContextManager'] = None
        self.tool_executor: Optional['ToolExecutor'] = None
        self.memory: Optional['AgentMemory'] = None

    @abstractmethod
    async def process(
        self,
        messages: List[AgentMessage],
        context: AgentContext
    ) -> AgentResponse:
        """
        Process messages and return response

        This is the main entry point for all agents.
        """
        pass

    @abstractmethod
    async def stream_process(
        self,
        messages: List[AgentMessage],
        context: AgentContext
    ) -> AsyncIterator[str]:
        """
        Stream response tokens as they're generated
        """
        pass

    async def get_context(
        self,
        context: AgentContext,
        query: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Retrieve relevant context for the query
        """
        if not self.context_manager:
            return []

        return await self.context_manager.retrieve_context(
            agent_id=self.agent_id,
            context=context,
            query=query,
            max_chunks=20
        )

    async def execute_tool(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        context: AgentContext
    ) -> Dict[str, Any]:
        """
        Execute a tool with proper authorization and audit
        """
        if not self.tool_executor:
            raise RuntimeError("Tool executor not initialized")

        return await self.tool_executor.execute(
            tool_name=tool_name,
            arguments=arguments,
            context=context,
            agent_id=self.agent_id
        )

    def supports_capability(self, capability: AgentCapability) -> bool:
        """Check if agent supports a capability"""
        return capability in self.capabilities
```

---

## Agent Types

### 1. Coding Agent

**Purpose**: Code generation, analysis, and refactoring assistance

**Location**: `ai_platform/agents/coding_agent.py`

```python
"""
Coding Agent

Specialized agent for code-related tasks:
- Code generation
- Bug fixing
- Refactoring suggestions
- Code review
- Test generation
"""

from typing import List, Dict, Any, AsyncIterator
from ai_platform.agents.unified_agent import (
    UnifiedAgent,
    AgentCapability,
    AgentType,
    AgentMessage,
    AgentContext,
    AgentResponse
)


class CodingAgent(UnifiedAgent):
    """
    Agent specialized for coding tasks

    Capabilities:
    - Generate code from requirements
    - Fix bugs with context
    - Suggest refactorings
    - Review code quality
    - Generate tests
    """

    def __init__(self, config: Dict[str, Any]):
        super().__init__(
            agent_id="coding-agent",
            capabilities=[
                AgentCapability.CHAT,
                AgentCapability.CODING
            ],
            agent_type=AgentType.CONVERSATIONAL,
            config=config
        )

        # Coding-specific configuration
        self.languages = config.get("languages", ["python", "typescript", "sql"])
        self.frameworks = config.get("frameworks", ["fastapi", "react", "sqlalchemy"])
        self.max_code_length = config.get("max_code_length", 5000)

    async def process(
        self,
        messages: List[AgentMessage],
        context: AgentContext
    ) -> AgentResponse:
        """
        Process coding request
        """

        # 1. Analyze intent
        intent = await self._analyze_coding_intent(messages)

        # 2. Retrieve relevant code context
        code_context = await self._get_code_context(
            intent=intent,
            context=context
        )

        # 3. Build enhanced prompt with context
        prompt = await self._build_coding_prompt(
            messages=messages,
            code_context=code_context,
            intent=intent
        )

        # 4. Generate response with LLM
        response = await self._generate_code_response(
            prompt=prompt,
            context=context
        )

        # 5. Validate and format code
        formatted_response = await self._format_code_response(response)

        return formatted_response

    async def stream_process(
        self,
        messages: List[AgentMessage],
        context: AgentContext
    ) -> AsyncIterator[str]:
        """Stream code generation"""

        # Similar to process but yields tokens as generated
        async for token in self._stream_code_generation(messages, context):
            yield token

    async def _analyze_coding_intent(
        self,
        messages: List[AgentMessage]
    ) -> Dict[str, Any]:
        """
        Determine what kind of coding task is being requested
        """
        last_message = messages[-1].content.lower()

        intent = {
            "type": "general",
            "languages": [],
            "frameworks": [],
            "action": "generate"  # generate, fix, review, refactor, test
        }

        # Simple intent detection (can be enhanced with ML)
        if "fix" in last_message or "bug" in last_message:
            intent["action"] = "fix"
        elif "refactor" in last_message:
            intent["action"] = "refactor"
        elif "review" in last_message:
            intent["action"] = "review"
        elif "test" in last_message:
            intent["action"] = "test"

        return intent

    async def _get_code_context(
        self,
        intent: Dict[str, Any],
        context: AgentContext
    ) -> List[Dict[str, Any]]:
        """
        Retrieve relevant code files and documentation
        """
        # Use vector DB to find relevant code
        # Use file system to read actual files
        # Return structured code context
        return []

    async def _build_coding_prompt(
        self,
        messages: List[AgentMessage],
        code_context: List[Dict[str, Any]],
        intent: Dict[str, Any]
    ) -> str:
        """Build optimized prompt for coding task"""

        system_prompt = """You are an expert software engineer helping with code-related tasks.

Available Context:
{code_context}

Code Style Guidelines:
- Follow PEP 8 for Python
- Use TypeScript strict mode
- Always add type hints
- Include error handling
- Add docstrings and comments

Your Task:
{task_description}
"""

        # Format context
        formatted_context = self._format_code_context(code_context)
        task_desc = messages[-1].content

        return system_prompt.format(
            code_context=formatted_context,
            task_description=task_desc
        )
```

### 2. Task Agent

**Purpose**: Multi-step task orchestration and workflow management

```python
"""
Task Agent

Orchestrates complex multi-step tasks:
- Break down goals into steps
- Execute steps with tool calls
- Handle failures and retries
- Report progress
"""

from typing import List, Dict, Any
from ai_platform.agents.unified_agent import UnifiedAgent, AgentCapability


class TaskAgent(UnifiedAgent):
    """
    Agent for task orchestration

    Capabilities:
    - Plan multi-step tasks
    - Execute steps sequentially or in parallel
    - Handle errors and retries
    - Track progress
    - Report results
    """

    def __init__(self, config: Dict[str, Any]):
        super().__init__(
            agent_id="task-agent",
            capabilities=[
                AgentCapability.CHAT,
                AgentCapability.TASK
            ],
            agent_type=AgentType.AUTONOMOUS,
            config=config
        )

        self.max_steps = config.get("max_steps", 50)
        self.max_retries = config.get("max_retries", 3)
        self.parallel_execution = config.get("parallel_execution", True)

    async def process(
        self,
        messages: List[AgentMessage],
        context: AgentContext
    ) -> AgentResponse:
        """
        Process task request

        Flow:
        1. Understand the goal
        2. Plan the steps
        3. Execute each step
        4. Synthesize results
        5. Return response
        """

        # 1. Parse goal
        goal = await self._parse_goal(messages)

        # 2. Plan steps
        plan = await self._create_execution_plan(goal, context)

        # 3. Execute plan
        results = await self._execute_plan(plan, context)

        # 4. Synthesize response
        response = await self._synthesize_results(results, goal)

        return response

    async def _create_execution_plan(
        self,
        goal: str,
        context: AgentContext
    ) -> List[Dict[str, Any]]:
        """
        Create step-by-step execution plan

        Returns list of steps with:
        - step_id
        - description
        - tool_name (if applicable)
        - dependencies (which steps must complete first)
        """

        # Use LLM to break down goal into steps
        planning_prompt = f"""
        Break down this goal into concrete, executable steps:

        Goal: {goal}

        Available tools:
        {await self._list_available_tools(context)}

        Return a JSON array of steps with:
        - description
        - tool (if applicable)
        - dependencies (array of step IDs)
        """

        # Execute planning
        steps = await self._llm_plan(planning_prompt, context)

        return steps

    async def _execute_plan(
        self,
        plan: List[Dict[str, Any]],
        context: AgentContext
    ) -> List[Dict[str, Any]]:
        """
        Execute plan with dependency resolution
        """
        results = []
        completed_steps = set()

        for step in plan:
            # Wait for dependencies
            await self._wait_for_dependencies(
                step["dependencies"],
                completed_steps
            )

            # Execute step
            result = await self._execute_step(step, context)
            results.append(result)
            completed_steps.add(step["step_id"])

        return results
```

### 3. Bulk Agent

**Purpose**: High-volume operations with batch processing

```python
"""
Bulk Agent

Handles bulk operations efficiently:
- Batch data import
- Bulk updates
- Mass approvals
- Report generation
"""

from typing import List, Dict, Any, AsyncIterator
import asyncio
from ai_platform.agents.unified_agent import UnifiedAgent, AgentCapability


class BulkAgent(UnifiedAgent):
    """
    Agent for bulk operations

    Features:
    - Batch processing
    - Progress tracking
    - Partial failure handling
    - Result aggregation
    """

    def __init__(self, config: Dict[str, Any]):
        super().__init__(
            agent_id="bulk-agent",
            capabilities=[
                AgentCapability.BULK,
                AgentCapability.TASK
            ],
            agent_type=AgentType.AUTONOMOUS,
            config=config
        )

        self.batch_size = config.get("batch_size", 100)
        self.max_concurrency = config.get("max_concurrency", 10)
        self.continue_on_error = config.get("continue_on_error", True)

    async def process_bulk_operation(
        self,
        operation: str,
        items: List[Any],
        context: AgentContext,
        progress_callback: Optional[callable] = None
    ) -> Dict[str, Any]:
        """
        Process bulk operation with progress tracking

        Args:
            operation: Operation to perform
            items: Items to process
            context: User context
            progress_callback: Called with progress updates

        Returns:
            {
                "total": 100,
                "success": 95,
                "failed": 5,
                "results": [...],
                "errors": [...]
            }
        """

        results = {
            "total": len(items),
            "success": 0,
            "failed": 0,
            "results": [],
            "errors": []
        }

        # Process in batches
        for i in range(0, len(items), self.batch_size):
            batch = items[i:i + self.batch_size]

            # Process batch with concurrency control
            batch_results = await self._process_batch(
                operation=operation,
                batch=batch,
                context=context
            )

            # Aggregate results
            for result in batch_results:
                if result["success"]:
                    results["success"] += 1
                    results["results"].append(result["data"])
                else:
                    results["failed"] += 1
                    results["errors"].append(result["error"])

            # Report progress
            if progress_callback:
                progress = (i + len(batch)) / len(items) * 100
                await progress_callback(progress, results)

        return results

    async def _process_batch(
        self,
        operation: str,
        batch: List[Any],
        context: AgentContext
    ) -> List[Dict[str, Any]]:
        """Process batch with controlled concurrency"""

        semaphore = asyncio.Semaphore(self.max_concurrency)

        async def process_item(item):
            async with semaphore:
                try:
                    result = await self._process_single_item(
                        operation, item, context
                    )
                    return {"success": True, "data": result}
                except Exception as e:
                    if not self.continue_on_error:
                        raise
                    return {"success": False, "error": str(e)}

        tasks = [process_item(item) for item in batch]
        return await asyncio.gather(*tasks)
```

### 4. Analysis Agent

**Purpose**: Data analysis, insights, and recommendations

```python
"""
Analysis Agent

Provides analytical capabilities:
- Financial analysis
- Trend identification
- Anomaly detection
- Recommendations
"""

class AnalysisAgent(UnifiedAgent):
    """
    Agent for data analysis and insights

    Capabilities:
    - Budget variance analysis
    - Spending pattern detection
    - Risk assessment
    - Predictive insights
    """

    def __init__(self, config: Dict[str, Any]):
        super().__init__(
            agent_id="analysis-agent",
            capabilities=[
                AgentCapability.ANALYSIS,
                AgentCapability.CHAT
            ],
            agent_type=AgentType.HYBRID,
            config=config
        )

    async def analyze_budget_utilization(
        self,
        department_id: uuid.UUID,
        fiscal_year: int,
        context: AgentContext
    ) -> Dict[str, Any]:
        """
        Analyze budget utilization for a department
        """

        # 1. Fetch budget data
        budget_data = await self.execute_tool(
            "get_budget_utilization",
            {
                "department_id": str(department_id),
                "fiscal_year": fiscal_year
            },
            context
        )

        # 2. Analyze patterns
        analysis = await self._analyze_patterns(budget_data)

        # 3. Generate insights
        insights = await self._generate_insights(analysis, context)

        # 4. Create recommendations
        recommendations = await self._create_recommendations(
            analysis, insights, context
        )

        return {
            "summary": analysis["summary"],
            "insights": insights,
            "recommendations": recommendations,
            "data": budget_data
        }
```

---

## CapEx Integration

### CapEx Proposal Agent

**Location**: `ai_platform/agents/capex/proposal_agent.py`

```python
"""
CapEx Proposal Agent

Specialized agent for CapEx proposal assistance:
- Draft proposals from conversations
- Fill forms intelligently
- Check compliance
- Suggest approvers
"""

class CapExProposalAgent(UnifiedAgent):
    """
    Agent for CapEx proposal workflows

    Tools:
    - create_proposal_draft
    - search_aop_projects
    - calculate_roi
    - check_budget_availability
    - suggest_approvers
    - validate_compliance
    """

    def __init__(self, config: Dict[str, Any]):
        super().__init__(
            agent_id="capex-proposal-agent",
            capabilities=[
                AgentCapability.CHAT,
                AgentCapability.TASK,
                AgentCapability.COMPLIANCE
            ],
            agent_type=AgentType.HYBRID,
            config=config
        )

        # CapEx-specific tools
        self.tools = [
            "create_proposal_draft",
            "search_aop_projects",
            "calculate_roi",
            "check_budget_availability",
            "suggest_approvers",
            "validate_compliance",
            "attach_document",
            "estimate_timeline"
        ]

    async def create_proposal_from_conversation(
        self,
        conversation: List[AgentMessage],
        context: AgentContext
    ) -> Dict[str, Any]:
        """
        Create proposal from natural language conversation

        Steps:
        1. Extract proposal details from conversation
        2. Search for matching AOP project
        3. Check budget availability
        4. Calculate ROI if applicable
        5. Suggest approvers
        6. Create draft
        7. Return draft with suggestions
        """

        # Extract structured data from conversation
        extracted = await self._extract_proposal_details(conversation)

        # Enrich with context
        enriched = await self._enrich_proposal_data(extracted, context)

        # Validate
        validation = await self._validate_proposal_data(enriched, context)

        if not validation["is_valid"]:
            return {
                "status": "needs_clarification",
                "missing_fields": validation["missing_fields"],
                "questions": validation["clarifying_questions"]
            }

        # Create draft
        draft = await self.execute_tool(
            "create_proposal_draft",
            enriched,
            context
        )

        # Suggest approvers
        approvers = await self.execute_tool(
            "suggest_approvers",
            {
                "amount": enriched["amount"],
                "department_id": enriched["department_id"]
            },
            context
        )

        return {
            "status": "draft_created",
            "proposal": draft,
            "suggested_approvers": approvers,
            "next_steps": [
                "Review draft",
                "Attach supporting documents",
                "Submit for approval"
            ]
        }
```

---

## Tool Registry

### Tool Definition

```python
"""
Tool Registry for MCP Server

Manages available tools and their execution.
"""

from typing import Dict, Any, List, Callable, Optional
from dataclasses import dataclass
from enum import Enum


class ToolCategory(str, Enum):
    CAPEX = "capex"
    WORKFLOW = "workflow"
    COMPLIANCE = "compliance"
    ANALYTICS = "analytics"
    PLATFORM = "platform"


@dataclass
class ToolDefinition:
    """MCP Tool definition"""

    name: str
    description: str
    category: ToolCategory

    # Input schema (JSON Schema)
    input_schema: Dict[str, Any]

    # Execution function
    executor: Callable

    # Required permissions
    required_permissions: List[str]

    # Rate limits
    rate_limit: Optional[int] = None  # calls per minute

    # Execution constraints
    timeout: int = 30
    retryable: bool = True
    idempotent: bool = False


class ToolRegistry:
    """
    Central registry of all tools available to agents
    """

    def __init__(self):
        self._tools: Dict[str, ToolDefinition] = {}

    def register_tool(self, tool: ToolDefinition):
        """Register a new tool"""
        self._tools[tool.name] = tool

    async def execute(
        self,
        name: str,
        arguments: Dict[str, Any],
        user_context: AgentContext,
        trace_id: str
    ) -> Any:
        """Execute tool with validation and observability"""

        tool = self._tools.get(name)
        if not tool:
            raise ValueError(f"Unknown tool: {name}")

        # Validate permissions
        if not self._has_permissions(user_context, tool):
            raise PermissionError(
                f"Missing permissions for tool {name}: "
                f"{tool.required_permissions}"
            )

        # Validate input
        self._validate_input(arguments, tool.input_schema)

        # Execute
        result = await tool.executor(
            arguments=arguments,
            context=user_context,
            trace_id=trace_id
        )

        return result


# Example CapEx tools
CAPEX_TOOLS = [
    ToolDefinition(
        name="create_proposal",
        description="Create a new CapEx proposal",
        category=ToolCategory.CAPEX,
        input_schema={
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "amount": {"type": "number"},
                "department_id": {"type": "string", "format": "uuid"},
                "category": {"type": "string", "enum": ["budgeted", "non_budgeted"]}
            },
            "required": ["name", "amount", "department_id"]
        },
        executor=create_proposal_executor,
        required_permissions=["proposal.create"]
    ),

    ToolDefinition(
        name="search_aop_projects",
        description="Search Annual Operating Plan projects",
        category=ToolCategory.CAPEX,
        input_schema={
            "type": "object",
            "properties": {
                "search": {"type": "string"},
                "fiscal_year": {"type": "integer"},
                "status": {"type": "string"}
            }
        },
        executor=search_aop_executor,
        required_permissions=["aop.read"]
    ),

    ToolDefinition(
        name="check_budget_availability",
        description="Check if budget is available for amount",
        category=ToolCategory.CAPEX,
        input_schema={
            "type": "object",
            "properties": {
                "department_id": {"type": "string", "format": "uuid"},
                "amount": {"type": "number"},
                "fiscal_year": {"type": "integer"}
            },
            "required": ["department_id", "amount", "fiscal_year"]
        },
        executor=check_budget_executor,
        required_permissions=["budget.read"]
    )
]
```

---

## Context Management

### Context Manager

```python
"""
Context Manager for MCP Server

Manages context retrieval and injection for agents.
"""

class ContextManager:
    """
    Manages context for agent interactions

    Responsibilities:
    - Retrieve relevant documents
    - Fetch database records
    - Build context windows
    - Manage context caching
    """

    def __init__(
        self,
        vector_db: 'VectorDBService',
        document_repo: 'DocumentRepository',
        capex_repo: 'CapExRepository'
    ):
        self.vector_db = vector_db
        self.document_repo = document_repo
        self.capex_repo = capex_repo

    async def retrieve_context(
        self,
        agent_id: str,
        context: AgentContext,
        query: Optional[str] = None,
        max_chunks: int = 20
    ) -> List[Dict[str, Any]]:
        """
        Retrieve relevant context for query

        Sources:
        1. Vector DB (semantic search)
        2. Recent proposals/approvals
        3. Department info
        4. Budget data
        5. Relevant documents
        """

        contexts = []

        # 1. Semantic search if query provided
        if query:
            vector_results = await self.vector_db.search(
                query=query,
                account_id=context.account_id,
                workspace_id=context.workspace_id,
                limit=max_chunks // 2
            )
            contexts.extend(vector_results)

        # 2. Recent user activity
        recent_activity = await self._get_recent_activity(context)
        contexts.extend(recent_activity)

        # 3. Department context
        if context.department_id:
            dept_context = await self._get_department_context(context)
            contexts.append(dept_context)

        # 4. Budget context
        if context.fiscal_year:
            budget_context = await self._get_budget_context(context)
            contexts.append(budget_context)

        # Deduplicate and rank
        ranked_contexts = self._rank_and_deduplicate(contexts, query)

        return ranked_contexts[:max_chunks]
```

---

## Implementation Guide

### Phase 1: Foundation (Week 1-2)

**Deliverables**:
1. MCP Server base implementation
2. Unified Agent base class
3. Tool registry framework
4. Context manager

**Files to Create**:
```
core_platform/services/mcp/
├── __init__.py
├── mcp_server.py
├── tool_registry.py
├── context_manager.py
└── types.py

ai_platform/agents/
├── __init__.py
├── unified_agent.py
├── agent_registry.py
└── types.py
```

### Phase 2: Core Agents (Week 3-4)

**Deliverables**:
1. Coding Agent
2. Task Agent
3. Basic tool set

**Files to Create**:
```
ai_platform/agents/
├── coding_agent.py
├── task_agent.py
└── tools/
    ├── __init__.py
    ├── capex_tools.py
    ├── platform_tools.py
    └── utility_tools.py
```

### Phase 3: CapEx Integration (Week 5-6)

**Deliverables**:
1. CapEx Proposal Agent
2. CapEx Approval Agent
3. Budget Analysis Agent

**Files to Create**:
```
ai_platform/agents/capex/
├── __init__.py
├── proposal_agent.py
├── approval_agent.py
└── budget_agent.py
```

### Phase 4: Advanced Features (Week 7-8)

**Deliverables**:
1. Bulk Agent
2. Analysis Agent
3. Agent orchestration
4. Advanced context retrieval

---

## API Endpoints

### Chat Endpoint (Streaming)

```
POST /api/v1/chat/stream
WebSocket /api/v1/chat/ws
```

**Request**:
```json
{
  "agent": "capex-proposal-agent",
  "messages": [
    {"role": "user", "content": "Create a proposal for new airport lighting"}
  ],
  "context": {
    "department_id": "...",
    "fiscal_year": 2025
  },
  "options": {
    "stream": true,
    "include_context": true,
    "max_tokens": 2000
  }
}
```

**Response** (Server-Sent Events):
```
data: {"type": "context", "data": {"sources": [...]}}

data: {"type": "token", "content": "I'll help"}

data: {"type": "token", "content": " you create"}

data: {"type": "tool_call", "tool": "search_aop_projects", "args": {...}}

data: {"type": "tool_result", "result": {...}}

data: {"type": "complete", "usage": {"tokens": 1234}}
```

### Agent List Endpoint

```
GET /api/v1/chat/agents
```

**Response**:
```json
{
  "success": true,
  "data": [
    {
      "id": "capex-proposal-agent",
      "name": "CapEx Proposal Assistant",
      "description": "Helps create and manage CapEx proposals",
      "capabilities": ["chat", "task", "compliance"],
      "icon": "💼",
      "available": true
    },
    {
      "id": "coding-agent",
      "name": "Coding Assistant",
      "description": "Helps with code generation and review",
      "capabilities": ["chat", "coding"],
      "icon": "💻",
      "available": true
    }
  ]
}
```

---

## Security & Governance

### 1. RBAC Integration

```python
async def validate_tool_access(
    tool_name: str,
    user_context: AgentContext
) -> bool:
    """
    Validate user can execute tool based on permissions
    """
    tool = tool_registry.get(tool_name)

    # Check required permissions
    for permission in tool.required_permissions:
        if permission not in user_context.permissions:
            return False

    return True
```

### 2. Audit Trail

```python
async def log_agent_interaction(
    agent_id: str,
    user_context: AgentContext,
    messages: List[AgentMessage],
    response: AgentResponse,
    tools_used: List[str]
):
    """
    Log all agent interactions for compliance
    """
    await audit_logger.log(
        event_type="agent_interaction",
        actor_id=user_context.user_id,
        entity_type="chat_session",
        entity_id=user_context.session_id,
        details={
            "agent_id": agent_id,
            "message_count": len(messages),
            "tools_used": tools_used,
            "tokens_used": response.tokens_used,
            "duration_ms": response.latency_ms
        }
    )
```

### 3. Content Filtering

```python
class ContentFilter:
    """Filter sensitive content in agent responses"""

    async def filter_response(
        self,
        response: str,
        context: AgentContext
    ) -> str:
        """
        Remove sensitive information from response

        Filters:
        - PII (emails, phones, SSN)
        - API keys, tokens
        - Internal system paths
        - Confidential data markers
        """

        # Apply regex filters
        filtered = self._apply_pii_filters(response)

        # Apply ML-based sensitive data detection
        filtered = await self._ml_filter(filtered, context)

        return filtered
```

---

## Observability

### Metrics to Track

```python
# Agent performance
agent_latency_ms
agent_token_usage
agent_error_rate
agent_success_rate

# Tool execution
tool_execution_count
tool_execution_duration_ms
tool_error_rate

# Context retrieval
context_retrieval_latency_ms
context_chunks_used
vector_search_latency_ms

# Business metrics
proposals_created_via_ai
approval_suggestions_accepted
time_saved_per_interaction
```

### Logging Structure

```json
{
  "timestamp": "2025-11-01T15:30:00Z",
  "trace_id": "abc-123",
  "agent_id": "capex-proposal-agent",
  "user_id": "user-456",
  "session_id": "session-789",
  "event": "agent_interaction",
  "duration_ms": 1234,
  "tokens_used": 5678,
  "tools_called": ["search_aop_projects", "create_proposal_draft"],
  "context_sources": ["vector_db", "recent_proposals"],
  "outcome": "success"
}
```

---

## Migration from Current System

### Current State Analysis

**Existing**:
- `ai_platform/agents/` - Various specialized agents
- `core_platform/services/connect_iq/mcp/` - Some MCP components
- Agent-specific implementations

**Gaps**:
- No unified agent interface
- Inconsistent context handling
- Limited tool framework
- No MCP standard compliance

### Migration Steps

**Step 1**: Create parallel implementation
- Build new MCP server alongside existing
- Implement unified agent base
- No disruption to current functionality

**Step 2**: Migrate one agent (pilot)
- Choose CapEx proposal agent
- Reimplement using unified framework
- Test thoroughly
- Gather feedback

**Step 3**: Roll out
- Migrate remaining agents
- Deprecate old implementations
- Update frontend to use new endpoints

**Step 4**: Enhance
- Add bulk agent
- Add analysis agent
- Optimize performance

---

## Best Practices

### 1. Prompt Engineering

```python
# Good: Structured with clear context
SYSTEM_PROMPT = """
You are {agent_name}, specialized in {domain}.

Current Context:
- User: {user_name} ({role})
- Department: {department}
- Fiscal Year: {fiscal_year}

Available Actions:
{available_tools}

Guidelines:
{guidelines}

User Request:
{user_message}
"""

# Bad: Vague, no context
SYSTEM_PROMPT = "You are a helpful assistant. Answer the question."
```

### 2. Context Window Management

```python
def build_context_window(
    messages: List[AgentMessage],
    context: AgentContext,
    max_tokens: int = 100000
) -> str:
    """
    Build optimized context window

    Priority:
    1. Recent conversation (last 10 messages)
    2. Relevant documents (semantic search)
    3. Business context (department, budget)
    4. Historical context (if room)
    """

    window_parts = []
    tokens_used = 0

    # Recent conversation (always include)
    recent = messages[-10:]
    window_parts.append(format_messages(recent))
    tokens_used += estimate_tokens(recent)

    # Relevant context (fill remaining space)
    remaining_tokens = max_tokens - tokens_used
    relevant = await retrieve_relevant_context(
        query=messages[-1].content,
        max_tokens=remaining_tokens
    )
    window_parts.append(relevant)

    return "\n\n".join(window_parts)
```

### 3. Error Handling

```python
async def safe_agent_execution(
    agent: UnifiedAgent,
    messages: List[AgentMessage],
    context: AgentContext
) -> AgentResponse:
    """Execute agent with comprehensive error handling"""

    try:
        response = await agent.process(messages, context)
        return response

    except asyncio.TimeoutError:
        return AgentResponse(
            content="I'm taking longer than expected. Let me try a simpler approach.",
            agent_id=agent.agent_id,
            confidence=0.0,
            error="timeout"
        )

    except PermissionError as e:
        return AgentResponse(
            content=f"I don't have permission to do that: {str(e)}",
            agent_id=agent.agent_id,
            confidence=0.0,
            error="permission_denied"
        )

    except Exception as e:
        logger.error(f"Agent execution failed: {e}", exc_info=True)
        return AgentResponse(
            content="I encountered an error. Please try rephrasing your request.",
            agent_id=agent.agent_id,
            confidence=0.0,
            error="execution_error"
        )
```

---

## Conclusion

This unified agent architecture provides a scalable, maintainable foundation for AI capabilities across SynteraIQ. By following MCP standards and implementing a clean agent framework, we enable rapid development of new agents while ensuring consistency, security, and observability.

**Ready for**: Architecture review, team discussion, implementation planning

**Next Steps**:
1. Review and approve architecture
2. Choose Phase 1 agents (recommend: CapEx Proposal + Coding)
3. Set timeline for implementation
4. Assign team members

