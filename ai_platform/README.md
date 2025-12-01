# AI Platform - Unified AI Architecture

**Status**: 🚧 Under Construction

This directory contains the unified AI platform that consolidates:
- `/llm` - Enhanced LLM client
- `/agents` - Domain agents
- `/flow/tools` - Workflow tools
- `/ai_platform/core` - Core AI capabilities
- Various AI services

## Structure

```
ai_platform/
├── orchestration/    # Layer 3: Request handling, agent selection
├── context/          # Layer 4: Context & memory management
├── gateway/          # Layer 5: LLM routing & providers
├── tools/            # Layer 6: Universal tool registry
├── agents/           # Layer 8: Agent framework
├── core/             # Layer 7: Core AI (embeddings, vectors, etc.)
├── observability/    # Layer 9: Metrics, tracing, audit
└── config/           # Layer 11: Configuration management
```

## See Documentation

### Architecture Series

- `docs/architecture/ai_platform/1. CURRENT_STATE_ANALYSIS.md` - Current state analysis
- `docs/architecture/ai_platform/2. VISION_AND_GOALS.md` - Vision and goals
- `docs/architecture/ai_platform/3. ARCHITECTURE_BLUEPRINT.md` - Architecture design
- `docs/architecture/ai_platform/4_MCP_UNIFIED_AGENT_DESIGN.md` - MCP Server & Unified Agents
- `docs/architecture/ai_platform/5_AGENT_PATTERNS_BEST_PRACTICES.md` - Agent patterns & best practices

### Implementation Status

✅ **Implemented**:
- Core AI (embeddings, vector DB, chunking)
- LLM Gateway (routing, providers, streaming)
- Tools Registry (MCP-compatible)
- Context Management (RAG, memory)
- Observability (metrics, tracing, audit)
- Agent Framework (BaseAgent, specialized agents)
- Orchestration Layer

📋 **In Progress**:
- MCP Server Protocol implementation
- Enhanced chat extensions
- Multi-agent collaboration
- Advanced context strategies
