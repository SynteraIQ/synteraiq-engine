Task: Create the initial skeleton for the SynteraIQ MCP Gateway in Python.

Deliverables:
- config.py: Pydantic Settings class reading:
  - MCP_GATEWAY_API_KEY
  - DATABASE_URL (string)
- main.py:
  - FastAPI app
  - Healthcheck endpoint GET /health
  - Placeholder route /mcp/sse that we will later connect to the MCP server
  - Simple API-key check on incoming requests (X-MCP-API-Key) for /mcp/sse
- models.py:
  - SQLAlchemy model for "Assistant" as described in the project context.
  - Basic Base class and engine setup using DATABASE_URL (assume PostgreSQL).
- requirements.txt:
  - fastapi
  - uvicorn
  - sqlalchemy
  - psycopg2-binary or async equivalent
  - pydantic
  - requests
  - any lightweight JSONPath lib you prefer (mention it explicitly)

Please:
- Show each file in full.
- Use synchronous requests (requests library) for now.
- Make reasonable assumptions where needed and document them briefly in comments.
