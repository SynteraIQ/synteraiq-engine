Project: SynteraIQ MCP Gateway

Business context:
- SynteraIQ is a "native assistant and custom assistant" platform.
- It supports:
  - Connectors → integrations to external systems/data APIs (Jira, ServiceNow, etc.).
  - Assistants → integrations to external chatbots/agents via HTTP chat endpoints.
- We want a single "Ask AI" entry point that can delegate to:
  - SynteraIQ’s own tools, and
  - Customer-owned chatbots/systems via this MCP Gateway.

Gateway role:
- Act as an MCP Server that exposes tools for both Connectors and Assistants.
- Internally, the gateway is just a client over HTTP/REST to external APIs.
- External chatbots do NOT need to know MCP; they just expose REST endpoints (POST /chat etc.).

Transport & auth:
- The gateway exposes MCP over HTTP SSE (e.g. /mcp/sse endpoint).
- Only trusted clients (SynteraIQ backend or similar) call the gateway.
- Access to the gateway is protected using HTTP header:
  - X-MCP-API-Key: <secret from env MCP_GATEWAY_API_KEY>.

Data/config model (simplified):
- Assistants (and optionally Connectors) are defined in a DB table, or in code during early development, with fields like:
  - id (UUID)
  - tenant_id
  - name
  - slug (e.g. "servicenow_va")
  - type: "assistant" or "connector"
  - endpoint_url
  - http_method
  - auth_type: "api_key" | "bearer" | "none"
  - auth_key
  - auth_header_name
  - payload_template (JSON with templated values)
  - response_path (JSONPath or simple path string)
  - timeout_seconds
  - is_active

Required behaviors:
- Define MCP tools that:
  - Take arguments including tenant_id and any payload fields (message, conversation_id, metadata, etc.).
  - Resolve the correct Assistant/Connector configuration from DB based on tenant_id and slug (or tool name).
  - Build HTTP request, inject auth, apply payload template.
  - Execute HTTP call and parse response_path to extract the relevant part.
  - Return the extracted content as MCP tool result (usually "text" content).
- Provide a sensible naming convention for tools, e.g.:
  - assistant_<slug>_chat
  - connector_<slug>_<action>
- For the first version, a single generic tool like invoke_assistant(tenant_id, assistant_slug, message, conversation_id, metadata) is acceptable, as long as we can evolve it later.

Non-goals for first version:
- No complex OAuth flows yet.
- No multi-region or high-availability specifics.
- No advanced secret management (simple env or DB-based encryption is OK).
- No fancy routing or metrics; basic logging is enough.

The code should be easy for a single founder to understand, change, and deploy.
