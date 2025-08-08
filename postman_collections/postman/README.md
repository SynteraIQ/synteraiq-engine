# SynteraIQ API Gateway - Postman Collection

This directory contains Postman collections and environments for testing the SynteraIQ API Gateway.

## 📁 Files

- **`SynteraIQ_API_Gateway.postman_collection.json`** - Main API collection with all endpoints
- **`SynteraIQ_Development.postman_environment.json`** - Development environment variables
- **`SynteraIQ_Production.postman_environment.json`** - Production environment variables

## 🚀 Quick Start

### 1. Import into Postman

1. Open Postman
2. Click "Import" button
3. Select all three JSON files
4. Click "Import"

### 2. Select Environment

1. Click the environment dropdown (top-right)
2. Select "SynteraIQ Development" for local testing
3. Select "SynteraIQ Production" for production API

### 3. Start Testing

1. Ensure your API Gateway is running:
   ```bash
   task dev
   ```

2. Start with the "Health Check" folder to verify connectivity

3. Use "Authentication - Core" > "Login" to get an access token
   - Default credentials: `test@example.com` / `Test@123`
   - Token is automatically saved to environment

4. Test other endpoints (they will use the saved token automatically)

## 📋 Collection Structure

### 🏥 Health Check
- `GET /health` - Check API status
- `GET /` - Get API information

### 🔐 Authentication - Core
- `POST /auth/login` - Standard login with email/password
- `POST /auth/quick-login` - Quick login for development
- `GET /auth/test-token` - Get test token (dev only)
- `GET /auth/me` - Get current user info
- `POST /auth/logout` - Logout

### 🔄 Authentication - Token Management
- `POST /auth/refresh` - Refresh access token
- `POST /auth/verify` - Verify token validity

### 🌐 Authentication - OAuth
- `GET /auth/oauth/{provider}` - Initiate OAuth flow
- `GET /auth/oauth/callback/{provider}` - OAuth callback

### 👤 Authentication - User Profile
- `PUT /auth/profile` - Update profile
- `POST /auth/change-password` - Change password
- `POST /auth/reset-password` - Request password reset
- `POST /auth/reset-password/confirm` - Confirm reset

### 📱 Authentication - Sessions
- `GET /auth/sessions` - Get active sessions
- `DELETE /auth/sessions/{id}` - Revoke session

### 🔒 Authentication - 2FA
- `POST /auth/2fa/enable` - Enable 2FA
- `POST /auth/2fa/verify` - Verify 2FA code
- `POST /auth/2fa/disable` - Disable 2FA

### 🏢 Accounts
- `GET /core/accounts` - List accounts
- `POST /core/accounts` - Create account
- `GET /core/accounts/{id}` - Get account
- `PUT /core/accounts/{id}` - Update account
- `DELETE /core/accounts/{id}` - Delete account

## 🔧 Environment Variables

### Required Variables
- `base_url` - API base URL (e.g., `http://localhost:8000`)
- `api_version` - API version path (e.g., `api/v1`)
- `frontend_url` - Frontend URL for OAuth redirects

### Auto-populated Variables
These are automatically set by successful requests:
- `access_token` - JWT access token
- `refresh_token` - JWT refresh token
- `user_id` - Current user's ID
- `user_email` - Current user's email
- `account_id` - Current account ID
- `session_id` - Current session ID

### Test Credentials (Development)
- Email: `test@example.com`
- Password: `Test@123`

## 🧪 Testing Workflow

### Basic Authentication Flow
1. **Login**: Run "Login" request to get access token
2. **Get User**: Run "Get Current User" to verify token works
3. **Update Profile**: Try updating profile information
4. **Logout**: End the session

### OAuth Flow
1. **Initiate**: Run "Initiate Google OAuth" (opens in browser)
2. **Callback**: Handle callback with code and state
3. **Token**: Receive JWT token from OAuth

### Password Reset Flow
1. **Request Reset**: Send reset request with email
2. **Check Email**: Get reset token (in dev, returned in response)
3. **Confirm Reset**: Use token to set new password

### 2FA Setup Flow
1. **Enable 2FA**: Get QR code and backup codes
2. **Scan QR**: Use authenticator app
3. **Verify Code**: Test with TOTP code
4. **Disable**: Disable with password confirmation

## 🛠️ Advanced Features

### Pre-request Scripts
- Automatically manages authentication tokens
- Sets timestamps for requests
- Handles dynamic variables

### Test Scripts
- Validates response times (<2000ms)
- Saves tokens to environment
- Logs errors for debugging

### Global Variables
The collection uses these global handlers:
- Pre-request: Logs all requests
- Tests: Validates response times and logs errors

## 📝 Notes

1. **Token Expiration**: Access tokens expire after 30 minutes
2. **Refresh Tokens**: Valid for 7 days
3. **2FA Codes**: TOTP codes rotate every 30 seconds
4. **Rate Limiting**: Production has rate limits (not in dev)
5. **CORS**: Development allows localhost origins

## 🐛 Troubleshooting

### Common Issues

1. **401 Unauthorized**
   - Token expired - run Login again
   - Wrong environment selected

2. **Connection Refused**
   - API Gateway not running
   - Wrong port in base_url

3. **CORS Errors**
   - Frontend URL not whitelisted
   - Check CORS configuration

4. **Invalid Token**
   - Token corrupted in environment
   - Clear and re-login

### Debug Tips

1. Open Postman Console (View > Show Postman Console)
2. Check environment variables (eye icon in top-right)
3. View request/response details in console
4. Use "Code" button to see raw request

## 📚 Additional Resources

- [API Documentation](http://localhost:8000/docs)
- [OpenAPI Spec](http://localhost:8000/openapi.json)
- [ReDoc](http://localhost:8000/redoc)

## 🔄 Updating Collection

When API changes are made:

1. Export updated collection from Postman
2. Replace the JSON file in this directory
3. Commit changes to version control
4. Notify team of updates

## 📞 Support

For issues or questions:
- Check API logs: `docker-compose logs api-gateway`
- View FastAPI docs: http://localhost:8000/docs
- Contact: dev-team@synteraiq.com