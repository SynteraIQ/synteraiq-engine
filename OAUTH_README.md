# OAuth Authentication Implementation

This document describes the OAuth authentication system implemented in Synteraiq Engine, supporting Google and Microsoft OAuth providers.

## 🔐 Overview

The OAuth system provides secure authentication using popular identity providers:
- **Google OAuth 2.0** - For Gmail and Google Workspace users
- **Microsoft OAuth 2.0** - For Microsoft 365 and Azure AD users

## 🏗️ Architecture

### Backend Components

1. **OAuth Configuration** (`config/oauth.py`)
   - Provider-specific settings
   - Environment-based configuration
   - Validation utilities

2. **OAuth Service** (`services/oauth_service.py`)
   - State generation and validation
   - Authorization URL generation
   - Token exchange
   - User info retrieval

3. **OAuth Routes** (`routers/oauth.py`)
   - OAuth initiation endpoints
   - Callback handling
   - Token refresh

4. **JWT Utilities** (`utils/jwt.py`)
   - Token creation and validation
   - Secure token handling

### Frontend Components

1. **Login Page** (`app/auth/signin/page.tsx`)
   - Email-first authentication flow
   - OAuth provider selection
   - OTP fallback option

2. **OAuth Callback** (`app/auth/callback/page.tsx`)
   - Token processing
   - User session setup
   - Error handling

## 🚀 Setup Instructions

### 1. Environment Configuration

Add the following variables to your `.env` file:

```bash
# OAuth Configuration
GOOGLE_CLIENT_ID=your-google-client-id
GOOGLE_CLIENT_SECRET=your-google-client-secret
MICROSOFT_CLIENT_ID=your-microsoft-client-id
MICROSOFT_CLIENT_SECRET=your-microsoft-client-secret
MICROSOFT_TENANT_ID=common

# OAuth Callback URLs
OAUTH_CALLBACK_URL=http://localhost:3001/auth/callback

# JWT and Session
JWT_SECRET_KEY=your-secret-key-change-in-production
SESSION_SECRET_KEY=your-session-secret-key-change-in-production
```

### 2. Google OAuth Setup

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project or select existing one
3. Enable Google+ API
4. Go to "Credentials" → "Create Credentials" → "OAuth 2.0 Client IDs"
5. Configure OAuth consent screen
6. Set authorized redirect URIs:
   - `http://localhost:3001/auth/callback/google` (development)
   - `https://your-domain.com/auth/callback/google` (production)
7. Copy Client ID and Client Secret to your `.env` file

### 3. Microsoft OAuth Setup

1. Go to [Azure Portal](https://portal.azure.com/)
2. Navigate to "Azure Active Directory" → "App registrations"
3. Click "New registration"
4. Configure app details
5. Go to "Authentication" → "Add a platform" → "Web"
6. Set redirect URIs:
   - `http://localhost:3001/auth/callback/microsoft` (development)
   - `https://your-domain.com/auth/callback/microsoft` (production)
7. Go to "Certificates & secrets" → "New client secret"
8. Copy Application (client) ID and Client Secret to your `.env` file

### 4. Install Dependencies

```bash
pip install httpx PyJWT
```

## 🔄 Authentication Flow

### 1. Email-First Flow

```
User enters email → Backend validates email → Frontend shows auth options
```

### 2. OAuth Flow

```
User clicks OAuth provider → Redirect to provider → User authenticates → 
Provider redirects back → Backend exchanges code for token → 
Backend gets user info → Backend creates JWT → Redirect to frontend with token
```

### 3. Token Processing

```
Frontend receives token → Decodes token → Stores in localStorage → 
Redirects to dashboard
```

## 📡 API Endpoints

### OAuth Initiation

```http
GET /oauth/google?email=user@example.com
GET /oauth/microsoft?email=user@example.com
```

### OAuth Callbacks

```http
GET /oauth/callback/google?code=...&state=...
GET /oauth/callback/microsoft?code=...&state=...
```

### Token Refresh

```http
POST /oauth/refresh
Content-Type: application/json

{
  "provider": "google",
  "refresh_token": "..."
}
```

## 🔧 Usage Examples

### Frontend OAuth Initiation

```typescript
const handleGoogleLogin = () => {
  const email = "user@example.com";
  window.location.href = `http://localhost:5001/oauth/google?email=${encodeURIComponent(email)}`;
};
```

### Backend Token Validation

```python
from utils.jwt import decode_jwt_token

def validate_user_token(token: str):
    payload = decode_jwt_token(token)
    if payload:
        user_id = payload.get("user_id")
        account_id = payload.get("account_id")
        return user_id, account_id
    return None, None
```

## 🛡️ Security Features

1. **State Validation** - Prevents CSRF attacks
2. **Secure Token Storage** - JWT with expiration
3. **HTTPS Enforcement** - In production
4. **Session Management** - Secure session handling
5. **Error Handling** - Comprehensive error responses

## 🧪 Testing

### Test OAuth Flow

1. Start backend: `python -m uvicorn main:app --reload --port 5001`
2. Start frontend: `npm run dev`
3. Navigate to `http://localhost:3001/auth/signin`
4. Enter email and select OAuth provider
5. Complete OAuth flow
6. Verify token storage and redirect

### Test Token Validation

```bash
curl -X POST http://localhost:5001/auth/validate \
  -H "Authorization: Bearer YOUR_JWT_TOKEN"
```

## 🔍 Troubleshooting

### Common Issues

1. **"Invalid OAuth state"**
   - Check session configuration
   - Verify state generation and storage

2. **"Missing OAuth configuration"**
   - Ensure all environment variables are set
   - Check provider-specific settings

3. **"Email not provided by provider"**
   - Verify OAuth scopes include email
   - Check provider configuration

4. **"User not found"**
   - User must exist in database before OAuth
   - Consider auto-user creation or admin approval

### Debug Mode

Enable debug logging:

```python
import logging
logging.getLogger("oauth").setLevel(logging.DEBUG)
```

## 📚 Additional Resources

- [Google OAuth 2.0 Documentation](https://developers.google.com/identity/protocols/oauth2)
- [Microsoft OAuth 2.0 Documentation](https://docs.microsoft.com/en-us/azure/active-directory/develop/v2-oauth2-auth-code-flow)
- [JWT.io](https://jwt.io/) - JWT token debugger
- [OAuth 2.0 Playground](https://oauth2.thephpleague.com/) - OAuth testing tool

## 🔄 Migration from Existing Auth

If migrating from existing authentication:

1. **Preserve existing users** - Keep current user accounts
2. **Add OAuth fields** - Add `oauth_provider` and `oauth_id` to user model
3. **Gradual rollout** - Enable OAuth alongside existing auth
4. **User migration** - Allow users to link OAuth accounts

## 🚀 Production Deployment

### Security Checklist

- [ ] Use HTTPS in production
- [ ] Set strong JWT and session secrets
- [ ] Configure proper CORS origins
- [ ] Enable rate limiting
- [ ] Set up monitoring and logging
- [ ] Use secure cookie settings
- [ ] Implement token refresh logic

### Environment Variables

```bash
# Production OAuth URLs
OAUTH_CALLBACK_URL=https://your-domain.com/auth/callback

# Strong secrets (64+ characters)
JWT_SECRET_KEY=your-very-long-and-secure-jwt-secret-key
SESSION_SECRET_KEY=your-very-long-and-secure-session-secret-key
``` 