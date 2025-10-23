# Configuration Management

**Purpose**: Centralized config with hot reload (DB + YAML + ENV)

## Files to Add

**Loaders**:
- [ ] `loaders/database_loader.py` - Load from DB
- [ ] `loaders/yaml_loader.py` - Load from YAML
- [ ] `loaders/env_loader.py` - Load from ENV vars
- [ ] `loaders/config_merger.py` - Merge configs (DB > YAML > ENV)

**Schemas**:
- [ ] `schemas/agent_config_schema.py` - Agent config Pydantic schema
- [ ] `schemas/tool_config_schema.py` - Tool config schema
- [ ] `schemas/llm_config_schema.py` - LLM settings schema
- [ ] `schemas/rag_config_schema.py` - RAG settings schema

**Validators**:
- [ ] `validators/config_validator.py` - Validate configs
- [ ] `validators/permission_validator.py` - Validate permissions
- [ ] `validators/schema_validator.py` - JSON schema validation

**Hot Reload**:
- [ ] `hot_reload/config_watcher.py` - Watch for changes
- [ ] `hot_reload/reload_manager.py` - Hot reload logic
- [ ] `hot_reload/version_tracker.py` - Track versions

**Defaults**:
- [ ] `defaults/default_agents.py` - Default agent configs
- [ ] `defaults/default_tools.py` - Default tool configs
- [ ] `defaults/default_prompts.py` - Default prompts

## Dependencies
- ai_platform.agents (for schema)
- ai_platform.tools (for schema)

