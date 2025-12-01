Task: Refactor the existing SynteraIQ MCP Gateway code for clarity and maintainability.

Goals:
- Introduce clear layering:
  - config.py: settings
  - models.py: DB models / session factory
  - assistant_service.py: loading assistant configs and performing the "call external assistant" logic
  - mcp_server.py: only MCP-specific definitions and tool registration
  - http_client.py: generic HTTP helper
  - main.py: FastAPI app and wiring to MCP server
- Improve type hints and docstrings.
- Ensure all public functions at least have type hints and minimal docstrings.
- Extract any duplicated logic (e.g. auth header building, JSONPath extraction) into helper functions.

Constraints:
- Avoid over-engineering; this is still for a single founder to maintain.
- Focus on readability and small, cohesive modules.

Please show:
- Updated file tree (text description)
- Updated code for any file that changes.
