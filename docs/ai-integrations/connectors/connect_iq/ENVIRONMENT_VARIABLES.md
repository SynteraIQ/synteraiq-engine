# Connect IQ - Environment Variables

This document describes the new environment variables required for Connect IQ integration platform.

## Quick Setup

Add these variables to your `.env` file:

```bash
# Connect IQ Integration Platform
CONNECT_IQ_ENABLED=true

# Microsoft 365 Integration (can reuse Azure SSO credentials)
MICROSOFT_CLIENT_ID=${AZURE_CLIENT_ID}
MICROSOFT_CLIENT_SECRET=${AZURE_CLIENT_SECRET}
MICROSOFT_TENANT_ID=${AZURE_TENANT_ID}
MICROSOFT_REDIRECT_URI=http://localhost:8000/api/v1/connect/microsoft/callback

# Token Encryption (generate new Fernet key)
INTEGRATION_TOKEN_ENCRYPTION_KEY=<generate-with-command-below>

# Azure Email Integration (optional)
AZURE_EMAIL_ENABLED=false
AZURE_EMAIL_FROM_ADDRESS=no-reply@synteraiq.com
```

## Generating Fernet Encryption Key

Run this command to generate a secure Fernet key:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Example output: `vLpQ2Y7K9X5fN3mR8tB1wE6dC4aZ0sH7jG2uP9iO5kL=`

## Environment Variables Reference

### Core Settings

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `CONNECT_IQ_ENABLED` | No | `true` | Enable/disable Connect IQ platform |

### Microsoft 365 Configuration

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `MICROSOFT_CLIENT_ID` | Yes* | `${AZURE_CLIENT_ID}` | Azure AD application (client) ID |
| `MICROSOFT_CLIENT_SECRET` | Yes* | `${AZURE_CLIENT_SECRET}` | Azure AD client secret |
| `MICROSOFT_TENANT_ID` | Yes* | `${AZURE_TENANT_ID}` | Azure AD tenant ID |
| `MICROSOFT_REDIRECT_URI` | No | `http://localhost:8000/api/v1/connect/microsoft/callback` | OAuth callback URL |

*Can reuse existing `AZURE_*` credentials from Azure SSO setup.

### Token Security

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `INTEGRATION_TOKEN_ENCRYPTION_KEY` | Yes | - | Fernet encryption key for refresh tokens |
| `INTEGRATION_ACCESS_TOKEN_TTL` | No | `3300` | Access token cache TTL in seconds (55 minutes) |

### Azure Email Integration

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `AZURE_EMAIL_ENABLED` | No | `false` | Use Microsoft Graph API for email instead of SendGrid |
| `AZURE_EMAIL_FROM_ADDRESS` | No | `no-reply@synteraiq.com` | From address for system emails |

## Azure App Registration Setup

### 1. Redirect URI

Add this redirect URI to your Azure AD app registration:

```
http://localhost:8000/api/v1/connect/microsoft/callback
```

For production:
```
https://your-domain.com/api/v1/connect/microsoft/callback
```

### 2. API Permissions

Add these Microsoft Graph API permissions:

**Delegated Permissions** (for user-initiated actions):
- `Mail.Read` - Read user's emails
- `Mail.Send` - Send email as user
- `Files.ReadWrite` - Access user's OneDrive files
- `Chat.ReadWrite` - Access user's Teams chats
- `Calendars.ReadWrite` - Access user's calendar
- `User.Read` - Read user profile
- `offline_access` - Maintain access to data

**Application Permissions** (for background jobs):
- `Mail.Send` - Send email as application (for system emails)

### 3. Grant Admin Consent

After adding permissions, click "Grant admin consent" for your organization.

## Configuration Validation

To verify your configuration:

```python
from core_platform.config import settings

# Check if Connect IQ is enabled
print(f"Connect IQ Enabled: {settings.CONNECT_IQ_ENABLED}")

# Check Microsoft credentials
print(f"Microsoft Client ID: {settings.MICROSOFT_CLIENT_ID[:8]}...")
print(f"Microsoft Tenant ID: {settings.MICROSOFT_TENANT_ID[:8]}...")

# Check encryption key
print(f"Encryption Key Set: {bool(settings.INTEGRATION_TOKEN_ENCRYPTION_KEY)}")
```

## Environment-Specific Configuration

### Development (localhost)

```bash
MICROSOFT_REDIRECT_URI=http://localhost:8000/api/v1/connect/microsoft/callback
AZURE_EMAIL_ENABLED=false  # Use SendGrid for dev
```

### Staging

```bash
MICROSOFT_REDIRECT_URI=https://staging.synteraiq.com/api/v1/connect/microsoft/callback
AZURE_EMAIL_ENABLED=true  # Test Azure email
```

### Production

```bash
MICROSOFT_REDIRECT_URI=https://app.synteraiq.com/api/v1/connect/microsoft/callback
AZURE_EMAIL_ENABLED=true  # Use Azure email
```

## Security Best Practices

1. **Never commit** `.env` files to git
2. **Generate unique** `INTEGRATION_TOKEN_ENCRYPTION_KEY` for each environment
3. **Rotate secrets** regularly (every 90 days recommended)
4. **Use Azure Key Vault** in production for secret management
5. **Restrict redirect URIs** to your actual domains
6. **Monitor** integration usage via audit logs

## Troubleshooting

### "INTEGRATION_TOKEN_ENCRYPTION_KEY not set" Error

Generate and set the encryption key:
```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### OAuth Callback Fails

1. Verify `MICROSOFT_REDIRECT_URI` matches Azure app registration
2. Check that URL is accessible from user's browser
3. Ensure HTTPS in production

### Email Sending Fails

1. Check `AZURE_EMAIL_ENABLED` is set to `true`
2. Verify `Mail.Send` application permission granted
3. Ensure service account is connected via Connect IQ

## Migration from SendGrid to Azure Email

To migrate email sending from SendGrid to Azure Graph API:

1. Set `AZURE_EMAIL_ENABLED=true`
2. Create service account in Azure AD
3. Grant `Mail.Send` application permission
4. Connect service account via Connect IQ API
5. Test email sending
6. Monitor for issues
7. Keep `SENDGRID_API_KEY` as fallback (optional)

## Related Documentation

- [Connect IQ Architecture](./ARCHITECTURE.md)
- [OAuth Setup Guide](./OAUTH_SETUP.md)
- [Email Migration Guide](./EMAIL_MIGRATION.md)

