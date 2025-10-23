# AI Platform - Unified AI Architecture

**Status**: 🚧 Under Construction

This directory contains the unified AI platform that consolidates:
- `/llm` - Enhanced LLM client
- `/agents` - Domain agents
- `/flow/tools` - Workflow tools  
- `/core_ai` - Core AI capabilities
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

- `docs/architecture/ai_platform/1. CURRENT_STATE_ANALYSIS.md` - Current state
- `docs/architecture/ai_platform/2. VISION_AND_GOALS.md` - Vision
- `docs/architecture/ai_platform/3. ARCHITECTURE_BLUEPRINT.md` - Architecture design

