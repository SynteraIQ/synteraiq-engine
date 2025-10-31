# Connect IQ - Unified Integration Platform

**Connect IQ** is SynteraIQ's centralized integration hub for connecting to external services and ecosystems.

## Overview

Connect IQ provides:
- **Centralized Authentication** - OAuth 2.0, API keys, SAML
- **Unified Data Exchange** - Standardized interfaces across providers
- **Security & Compliance** - Encrypted tokens, scope validation, audit logging
- **Scalable Architecture** - Easy to add new integrations

## Supported Integrations

### ✅ Microsoft 365 (Fully Implemented)
- **Outlook** - Email operations (send, read, search)
- **OneDrive** - File storage (upload, download, share)
- **Teams** - Collaboration (channels, chats, messages)

### 🚧 Future Integrations (Stubs Ready)
- **SAP ERP** - Enterprise resource planning
- **AODB** - Airport operations database
- **Bank APIs** - Financial transactions
- **WhatsApp Business** - Customer communication
- **SMS Gateway** - Text messaging

## Architecture

```
connect_iq/
├── core/                      # Core services
│   ├── base_connector.py      # Abstract connector interface
│   ├── token_manager.py       # Token storage (Redis + PostgreSQL)
│   ├── integration_manager.py # Integration lifecycle management
│   ├── scope_validator.py     # Permission validation
│   └── audit_logger.py        # Audit logging
│
├── mcp/                       # Microsoft Cloud Platform wrapper
│   ├── oauth_handler.py       # OAuth 2.0 flows
│   ├── graph_client.py        # Microsoft Graph API client
│   ├── mcp_wrapper.py         # Unified M365 gateway
│   ├── scopes.py              # Scope management
│   └── services/
│       ├── outlook_service.py  # Email operations
│       ├── onedrive_service.py # File operations
│       └── teams_service.py    # Teams operations
│
└── connectors/                # External service connectors
    ├── base_api_connector.py  # REST API base
    ├── sap_connector.py       # SAP ERP (stub)
    ├── aodb_connector.py      # AODB (stub)
    └── bank_api_connector.py  # Bank APIs (stub)
```

## Quick Start

### 1. Configuration

Add to your `.env`:

```bash
# Enable Connect IQ
CONNECT_IQ_ENABLED=true

# Microsoft 365 (can reuse Azure SSO credentials)
MICROSOFT_CLIENT_ID=your-azure-client-id
MICROSOFT_CLIENT_SECRET=your-azure-client-secret
MICROSOFT_TENANT_ID=your-azure-tenant-id
MICROSOFT_REDIRECT_URI=http://localhost:8000/api/v1/connect/microsoft/callback

# Generate encryption key
INTEGRATION_TOKEN_ENCRYPTION_KEY=your-fernet-key

# Optional: Azure email
AZURE_EMAIL_ENABLED=false
```

Generate Fernet key:
```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### 2. Azure App Registration

Add to your Azure AD app:

**Redirect URI**:
```
http://localhost:8000/api/v1/connect/microsoft/callback
```

**Microsoft Graph API Permissions** (Delegated):
- `Mail.Read`, `Mail.Send`
- `Files.ReadWrite`
- `Team.ReadBasic.All`, `ChannelMessage.Send`, `ChannelMessage.Read.All`
- `Chat.ReadWrite`
- `User.Read`
- `offline_access`

**Application Permissions** (for system emails):
- `Mail.Send`

Grant admin consent after adding permissions.

### 3. Run Migration

```bash
# Run database migration
alembic upgrade head

# Or if using task
task db:migrate
```

## Usage Examples

### Connect Microsoft 365

```python
# Frontend initiates OAuth flow
POST /api/v1/connect/microsoft_365/connect
{
    "scopes": ["Mail.Read", "Mail.Send", "Files.ReadWrite", "offline_access"]
}

# Response
{
    "authorization_url": "https://login.microsoftonline.com/...",
    "state": "base64-encoded-state"
}

# User completes OAuth in browser, redirected to:
GET /api/v1/connect/microsoft/callback?code=...&state=...

# Backend completes integration
# Returns integration details
```

### Send Email via Outlook

```python
from core_platform.services.connect_iq import MCPWrapper

# Initialize MCP wrapper
mcp = MCPWrapper(session, redis_client)

# Send email
await mcp.outlook.send_message(
    user_integration_id=integration_id,
    to=["recipient@example.com"],
    subject="Hello from SynteraIQ",
    body="<p>This email sent via Microsoft Graph API</p>",
    body_type="HTML"
)
```

### List OneDrive Files

```python
# List files in root folder
files = await mcp.onedrive.list_files(
    user_integration_id=integration_id,
    path="root",
    top=50
)

for file in files["value"]:
    print(f"{file['name']} - {file['size']} bytes")
```

### Send Teams Message

```python
# Send message to Teams channel
await mcp.teams.send_channel_message(
    user_integration_id=integration_id,
    team_id="team-abc-123",
    channel_id="channel-xyz-456",
    message="Hello from SynteraIQ automation!",
    content_type="text"
)
```

## Token Management

### Storage Strategy

- **Access Tokens**: Redis (55-minute TTL, fast lookup)
- **Refresh Tokens**: PostgreSQL (encrypted with Fernet, persistent)

### Automatic Refresh

```python
# Token manager handles refresh automatically
access_token = await token_manager.get_access_token(integration_id)

# If access token expired:
# 1. Retrieves refresh token from PostgreSQL
# 2. Calls Microsoft token endpoint
# 3. Stores new access token in Redis
# 4. Returns new access token
```

### Token Revocation

```python
# Disconnect integration
await integration_manager.disconnect_integration(
    integration_id=integration_id,
    revoke_tokens=True  # Removes from Redis & PostgreSQL
)
```

## Security

### Scope Validation

All operations validate scopes before execution:

```python
# Scope validator automatically checks
await scope_validator.validate_operation(
    user_integration_id=integration_id,
    operation="outlook.send_message"  # Requires Mail.Send
)

# Raises ScopeValidationError if user doesn't have Mail.Send
```

### Audit Logging

Every Graph API call is logged:

```python
# Automatic audit log entry
{
    "user_integration_id": "...",
    "operation": "outlook.send_message",
    "http_method": "POST",
    "endpoint": "/me/sendMail",
    "status_code": 202,
    "response_time_ms": 450,
    "request_metadata": {
        "scopes_required": ["Mail.Send"],
        "to_count": 1
    }
}
```

### Token Encryption

Refresh tokens encrypted with Fernet:

```python
from cryptography.fernet import Fernet

# Encryption key from environment
fernet = Fernet(settings.INTEGRATION_TOKEN_ENCRYPTION_KEY)

# Tokens encrypted before storage
encrypted = fernet.encrypt(refresh_token.encode())

# Decrypted when retrieved
decrypted = fernet.decrypt(encrypted).decode()
```

## API Endpoints

### Integration Management

```
GET    /api/v1/connect/providers              - List providers
GET    /api/v1/connect/my-integrations        - User's integrations
GET    /api/v1/connect/integrations/{id}      - Integration details
POST   /api/v1/connect/{provider}/connect     - Initiate OAuth
DELETE /api/v1/connect/integrations/{id}      - Disconnect
GET    /api/v1/connect/integrations/{id}/health - Health check
```

### Microsoft 365 - Outlook

```
GET    /api/v1/connect/microsoft/callback           - OAuth callback
GET    /api/v1/connect/microsoft/outlook/messages   - List emails
POST   /api/v1/connect/microsoft/outlook/send       - Send email
GET    /api/v1/connect/microsoft/outlook/messages/{id} - Get email
DELETE /api/v1/connect/microsoft/outlook/messages/{id} - Delete email
POST   /api/v1/connect/microsoft/outlook/messages/{id}/mark-read - Mark read/unread
GET    /api/v1/connect/microsoft/outlook/folders    - List folders
```

### Microsoft 365 - OneDrive

```
GET    /api/v1/connect/microsoft/onedrive/files                - List files
POST   /api/v1/connect/microsoft/onedrive/folders              - Create folder
DELETE /api/v1/connect/microsoft/onedrive/items/{id}           - Delete item
GET    /api/v1/connect/microsoft/onedrive/items/{id}/download  - Download URL
```

### Microsoft 365 - Teams

```
GET    /api/v1/connect/microsoft/teams                                      - List teams
GET    /api/v1/connect/microsoft/teams/{team_id}/channels                   - List channels
GET    /api/v1/connect/microsoft/teams/{team_id}/channels/{channel_id}/messages - List messages
POST   /api/v1/connect/microsoft/teams/{team_id}/channels/{channel_id}/messages - Send message
GET    /api/v1/connect/microsoft/teams/chats                                - List chats
```

## Azure Email Integration

### Overview

Connect IQ enables sending system emails via Microsoft Graph API instead of SendGrid.

### How It Works

```python
# EmailService automatically routes based on config
email_service = EmailService(session)

# If AZURE_EMAIL_ENABLED=true:
#   → Uses system service account's Outlook integration
#   → Sends via Microsoft Graph API
# Else:
#   → Uses SendGrid
```

### Setup

1. **Create Service Account** in Azure AD
   ```
   Email: system@synteraiq.internal
   ```

2. **Grant Application Permission**
   - `Mail.Send` (application permission, not delegated)

3. **Connect Service Account**
   ```bash
   # Use application flow to connect
   # This creates UserIntegration for system account
   ```

4. **Enable Azure Email**
   ```bash
   AZURE_EMAIL_ENABLED=true
   AZURE_EMAIL_FROM_ADDRESS=no-reply@synteraiq.com
   ```

### Benefits

- ✅ No SendGrid costs
- ✅ Better deliverability (using your domain)
- ✅ Unified Microsoft 365 integration
- ✅ Automatic audit logging
- ✅ Fallback to SendGrid if needed

## Adding New Connectors

### 1. Create Connector Class

```python
from core_platform.services.connect_iq.core.base_connector import BaseConnector, AuthType

class MyServiceConnector(BaseConnector):
    @property
    def connector_name(self) -> str:
        return "my_service"
    
    @property
    def auth_type(self) -> AuthType:
        return AuthType.API_KEY
    
    @property
    def required_config_keys(self) -> list:
        return ["base_url", "api_key"]
    
    async def authenticate(self, credentials: dict = None) -> bool:
        # Implement authentication
        pass
    
    async def test_connection(self) -> dict:
        # Test connectivity
        pass
    
    async def execute_operation(self, operation: str, params: dict) -> dict:
        # Execute operations
        pass
```

### 2. Register Provider

```sql
INSERT INTO integration_providers (name, display_name, provider_type, status, capabilities)
VALUES ('my_service', 'My Service', 'api_key', 'active', '["capability1", "capability2"]');
```

### 3. Create API Endpoints

```python
@router.post("/my-service/operation")
async def my_service_operation(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    # Get integration
    integration = await integration_manager.get_user_integration(
        current_user.id,
        "my_service"
    )
    
    # Execute operation
    connector = MyServiceConnector(integration.provider_metadata)
    result = await connector.execute_operation("operation_name", params)
    
    return result
```

## Monitoring

### Health Checks

```python
# Check integration health
health = await integration_manager.health_check(integration_id)

{
    "healthy": true,
    "status": "connected",
    "has_access_token": true,
    "has_refresh_token": true,
    "last_sync": "2024-01-15T10:30:00Z",
    "issues": []
}
```

### Audit Logs

```sql
-- Query integration audit logs
SELECT 
    operation,
    http_method,
    endpoint,
    status_code,
    response_time_ms,
    created_at
FROM integration_audit_logs
WHERE user_integration_id = 'uuid'
ORDER BY created_at DESC
LIMIT 100;
```

## Error Handling

### Common Errors

**Scope Validation Error**:
```python
from core_platform.services.connect_iq.core.scope_validator import ScopeValidationError

try:
    await mcp.outlook.send_message(...)
except ScopeValidationError as e:
    # User doesn't have Mail.Send permission
    print(f"Missing scopes: {e.missing_scopes}")
```

**Token Refresh Error**:
```python
from core_platform.services.connect_iq.mcp.oauth_handler import OAuthTokenError

try:
    await oauth_handler.refresh_access_token(refresh_token)
except OAuthTokenError as e:
    # Refresh token expired or revoked
    # User needs to reconnect
```

**Graph API Error**:
```python
from core_platform.services.connect_iq.mcp.graph_client import GraphAPIUnauthorizedError

try:
    await graph_client.get("/me/messages", access_token)
except GraphAPIUnauthorizedError:
    # Token expired - MCP wrapper auto-refreshes
```

## Performance

### Token Caching

- Access tokens cached in Redis (55 minutes)
- Average lookup time: < 1ms
- Automatic refresh on expiry

### Connection Pooling

- HTTP client uses connection pooling
- Configurable timeout (default: 30s)
- Retry logic with exponential backoff

### Rate Limiting

API endpoints have rate limits:
- Read operations: 60/minute
- Write operations: 30/minute
- OAuth flows: 10/minute

## Testing

### Unit Tests

```bash
# Run Connect IQ unit tests
pytest tests/unit/connect_iq/ -v

# With coverage
pytest tests/unit/connect_iq/ --cov=core_platform.services.connect_iq
```

### Integration Tests

```bash
# Run Connect IQ integration tests
pytest tests/integration/connect_iq/ -v
```

### Manual Testing

```bash
# 1. Start services
task dev

# 2. Access API docs
open http://localhost:8000/docs

# 3. Test OAuth flow
# Navigate to: Connect IQ > POST /connect/microsoft_365/connect

# 4. Test Outlook
# Navigate to: Connect IQ - Microsoft 365 > POST /connect/microsoft/outlook/send
```

## Troubleshooting

### OAuth Callback Fails

**Issue**: Redirect URI mismatch

**Solution**:
1. Check `MICROSOFT_REDIRECT_URI` in `.env`
2. Verify matches Azure app registration
3. Ensure URL is accessible from browser

### Email Sending Fails (Azure)

**Issue**: System integration not configured

**Solution**:
1. Create system service account
2. Grant `Mail.Send` application permission
3. Connect service account via Connect IQ
4. Verify `AZURE_EMAIL_ENABLED=true`

### Token Refresh Fails

**Issue**: Refresh token expired or revoked

**Solution**:
1. User needs to reconnect integration
2. Frontend should detect and prompt re-connection
3. Check Azure AD token lifetime policies

### Scope Validation Error

**Issue**: User missing required scopes

**Solution**:
1. Disconnect and reconnect with additional scopes
2. Update scope request in connect flow
3. Check Azure app has permissions configured

## Related Documentation

- [Environment Variables](../../../docs/connect_iq/ENVIRONMENT_VARIABLES.md)
- [OAuth Setup Guide](../../../docs/connect_iq/OAUTH_SETUP.md)
- [Email Migration Guide](../../../docs/connect_iq/EMAIL_MIGRATION.md)
- [Architecture Deep Dive](../../../docs/connect_iq/ARCHITECTURE.md)

## Contributing

### Adding New Service to Microsoft 365

1. Create service file in `mcp/services/`
2. Inherit from base service pattern
3. Add to MCP Wrapper as property
4. Update scopes.py with operation mappings
5. Add API endpoints
6. Write tests
7. Update documentation

### Adding New Provider

1. Create connector in `connectors/`
2. Inherit from `BaseConnector` or `BaseAPIConnector`
3. Implement required methods
4. Register in `integration_providers` table
5. Create API router
6. Add configuration
7. Write tests
8. Update documentation

## License

Part of SynteraIQ Engine - Internal Use Only

