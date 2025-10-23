# Agent Framework

**Purpose**: Unified agent framework with tool access and configuration support

## Consolidates
- ✅ `agents/` → Entire directory moves here (enhanced)
- 🆕 Tool execution capability added
- 🆕 Configuration-driven behavior

## Files to Add

**Framework**:
- [ ] `framework/base_agent.py` - From agents/core/base_agent.py (+ tool access)
- [ ] `framework/agent_registry.py` - From agents/core/registry.py
- [ ] `framework/agent_loader.py` - Load from DB or YAML
- [ ] `framework/agent_executor.py` - Execute with context
- [ ] `framework/agent_protocols.py` - Agent interfaces

**Specialized Agents**:
- [ ] `specialized/chat/chat_agent.py` - LangChain-based chat
- [ ] `specialized/chat/chat_prompts.py` - Chat prompts
- [ ] `specialized/rag/knowledge_agent.py` - From AskIQ
- [ ] `specialized/rag/retrieval_agent.py` - RAG logic
- [ ] `specialized/rag/rag_prompts.py` - RAG prompts
- [ ] `specialized/proposal/proposal_agent.py` - From agents/proposal/
- [ ] `specialized/approval/approval_agent.py` - From agents/approval/
- [ ] `specialized/analytics/analytics_agent.py` - From agents/analytics/
- [ ] `specialized/compliance/compliance_agent.py` - From agents/compliance/
- [ ] `specialized/common/*` - From agents/common/

**Adapters**:
- [ ] `adapters/langchain_adapter.py` - BaseAgent → LangChain
- [ ] `adapters/workflow_adapter.py` - Agents in workflows
- [ ] `adapters/tool_adapter.py` - Agents as tools

**Config**:
- [ ] `config/agent_config_schema.py` - Pydantic schemas
- [ ] `config/config_loader.py` - Load configs
- [ ] `config/config_validator.py` - Validate configs

## Dependencies
- ai_platform.tools (for tool execution)
- ai_platform.gateway (for LLM calls)
- ai_platform.context (for context access)

