Task: Extend the MCP server to generate per-assistant tools dynamically.

Goal:
- Instead of only having "invoke_assistant", we want per-assistant tools such as:
  - assistant_servicenow_va_chat
  - assistant_internal_hr_bot_chat

Requirements:
- On MCP server startup:
  - Query all active Assistants from the DB.
  - For each assistant of type="assistant", dynamically register a tool:
    - Name: f"assistant_{assistant.slug}_chat"
    - Input schema:
      - tenant_id: string (required)
      - conversation_id: string (optional)
      - message: string (required)
      - metadata: object (optional)
  - Each of these tools internally calls the same logic as invoke_assistant, but with assistant_slug fixed.
- Keep invoke_assistant as a generic fallback for future flexibility.
- Ensure changes are isolated cleanly in mcp_server.py and any helper modules.

Please:
- Show updated mcp_server.py in full.
- If necessary, introduce a small assistant_service.py to encapsulate DB lookup and HTTP call logic.
