Task: Add MCP server support and a generic "invoke_assistant" tool.

Requirements:
- Add mcp-server-python to requirements.
- Create mcp_server.py that:
  - Instantiates an MCP Server named "synteraiq_mcp_gateway".
  - Registers a tool called "invoke_assistant" with this JSON schema:
    - tenant_id: string (required)
    - assistant_slug: string (required)
    - conversation_id: string (optional)
    - message: string (required)
    - metadata: object (optional)
  - Implements the tool so that it:
    - Looks up the Assistant config from the DB using tenant_id + assistant_slug.
    - Builds and executes an HTTP request according to the Assistant config.
    - Uses a simple Jinja2-style or string-formatting templating mechanism for payload_template.
    - Applies response_path on the JSON body to extract the answer text.
    - Returns an MCP result with a single text content block containing the answer.
- Wire main.py’s /mcp/sse route to the MCP server, using HTTP SSE transport.

Constraints:
- You can assume a helper function in http_client.py for making the external HTTP call.
- If any dependency or pattern is unclear, make a simple, pragmatic choice and comment it.
- Include minimal logging for:
  - Tool invocation
  - HTTP calls
  - Errors

Please show:
- Updated requirements.txt
- Full mcp_server.py
- Updated main.py (focusing on /mcp/sse integration)
- New http_client.py
