# Tools & Integration Layer

**Purpose**: Universal tool registry - ONE system for agents AND workflows

## 🔴 CRITICAL - Unifies 2 Systems
- ✅ `flow/tools/` → Base classes and registry
- ✅ `llm/langchain/tools/` → Migrate to builtin/

## Files to Add

**Registry**:
- [ ] `registry/tool_registry.py` - Universal registry (dual interface)
- [ ] `registry/tool_metadata.py` - Tool discovery metadata
- [ ] `registry/permission_filter.py` - Filter by permissions
- [ ] `registry/schema_inspector.py` - Schema introspection

**Base**:
- [ ] `base/base_tool.py` - From flow/tools/base.py (enhanced)
- [ ] `base/universal_tool.py` - Dual interface (workflow + langchain)
- [ ] `base/tool_adapter.py` - LangChain adapter
- [ ] `base/tool_executor.py` - Execute with validation
- [ ] `base/tool_protocols.py` - Tool interfaces

**Builtin**:
- [ ] `builtin/http_tools.py` - From flow/tools/builtin/
- [ ] `builtin/transform_tools.py` - From flow/tools/builtin/
- [ ] `builtin/budget_tools.py` - From llm/langchain/tools/
- [ ] `builtin/proposal_tools.py` - From llm/langchain/tools/
- [ ] `builtin/notification_tools.py` - NEW
- [ ] `builtin/workflow_tools.py` - NEW

**Sub-Agents** (Agents as Tools):
- [ ] `sub_agents/agent_tool_adapter.py` - Wrap agent as tool
- [ ] `sub_agents/proposal_agent_tool.py`
- [ ] `sub_agents/analytics_agent_tool.py`
- [ ] `sub_agents/compliance_agent_tool.py`

**MCP** (Future):
- [ ] `mcp/mcp_client.py`
- [ ] `mcp/mcp_tool_adapter.py`
- [ ] `mcp/mcp_registry.py`

**Factories**:
- [ ] `factories/tool_factory.py` - Tool instantiation
- [ ] `factories/service_injector.py` - DI for services

## Dependencies
- ai_platform.core
- ai_platform.observability
- core_platform.services (for service injection)

