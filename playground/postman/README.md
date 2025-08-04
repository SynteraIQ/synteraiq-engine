# Synteraiq Engine API - Postman Collections

This directory contains comprehensive Postman collections for testing and interacting with the Synteraiq Engine API.

## Collections Overview

### 1. Synteraiq_Engine_Complete_API.postman_collection.json
**Complete API Collection** - Main collection covering core functionality
- **Root & Health**: Basic API health checks
- **Authentication**: JWT token management and user authentication
- **Accounts**: Complete account management including signup requests, admins, invitations, and billing

### 2. Synteraiq_CapEx_API.postman_collection.json
**CapEx-Specific Collection** - All CapEx-related endpoints
- **CapEx AOP Projects**: Annual Operating Plan project management
- **CapEx Intake**: Initial CapEx request processing
- **CapEx Proposals**: Full proposal lifecycle management
- **CapEx Workflow**: Approval workflow management
- **Temporal CapEx**: Temporal-based workflow orchestration

### 3. Synteraiq_Assistants_Agents_API.postman_collection.json
**AI Assistants & Agents Collection** - AI-powered features
- **Assistants**: Assistant creation, management, and configuration
- **CapEx Agents**: AI agent processing for CapEx requests
- **Advanced CapEx Features**: Advanced analytics, comparison, forecasting

### 4. Synteraiq_Utilities_API.postman_collection.json
**Utilities & Supporting Features** - Supporting functionality
- **Approvals**: Approval workflow management
- **Chat**: Conversational AI interface
- **Smart Upload**: File upload with intelligent processing
- **Schema Management**: Dynamic schema management
- **OAuth**: OAuth 2.0 authentication flows
- **Public**: Public endpoints

### 5. Synteraiq_AOP_API.postman_collection.json
**Legacy AOP Collection** - Original AOP-specific endpoints
- Annual Operating Plan management
- Project tracking and reporting

### 6. Synteraiq_Engine_API.postman_collection.json
**Legacy Engine Collection** - Original basic API endpoints
- Core API functionality
- Basic health checks

## Environment Variables

All collections use the following environment variables:

- `{{base_url}}`: API base URL (default: `http://localhost:8000`)
- `{{auth_token}}`: JWT authentication token

## Setup Instructions

### 1. Import Collections
1. Open Postman
2. Click "Import" button
3. Select the desired collection files
4. Import all collections for complete API coverage

### 2. Set Up Environment
1. Create a new environment in Postman
2. Add the following variables:
   - `base_url`: `http://localhost:8000` (or your API URL)
   - `auth_token`: Leave empty initially

### 3. Get Authentication Token
1. Use the "POST /auth/test-token" request from the Complete API collection
2. Copy the returned token
3. Set the `auth_token` environment variable with the token value

## API Endpoints by Category

### Authentication
- `POST /auth/test-token` - Generate test JWT token
- `GET /auth/me` - Get current user info
- `POST /auth/setup-tier` - Setup account tier
- `POST /auth/logout` - Logout user

### Account Management
- `POST /accounts/` - Create account
- `GET /accounts/` - List accounts with pagination
- `GET /accounts/{account_id}` - Get account by ID
- `PUT /accounts/{account_id}` - Update account
- `DELETE /accounts/{account_id}` - Delete account
- `POST /accounts/signup-requests` - Create signup request
- `GET /accounts/signup-requests` - List signup requests
- `POST /accounts/{account_id}/admins` - Create account admin
- `GET /accounts/{account_id}/admins` - List account admins
- `POST /accounts/{account_id}/invitations` - Create invitation
- `GET /accounts/{account_id}/invitations` - List invitations

### CapEx Management
- `POST /capex/aop/` - Create AOP project
- `GET /capex/aop/` - List AOP projects
- `POST /capex/intake/` - Create CapEx intake
- `GET /capex/intake/` - List CapEx intakes
- `POST /capex/proposals/` - Create CapEx proposal
- `GET /capex/proposals/` - List CapEx proposals
- `POST /capex/workflow/` - Create CapEx workflow
- `GET /capex/workflow/` - List CapEx workflows

### AI Assistants & Agents
- `POST /assistants/` - Create assistant
- `GET /assistants/` - List assistants
- `POST /capex-agent/process` - Process with AI agent
- `POST /capex-agent/validate` - Validate with AI agent
- `POST /advanced-capex/analyze` - Comprehensive analysis
- `POST /advanced-capex/compare` - Compare proposals
- `POST /advanced-capex/forecast` - Generate forecasts

### Approvals & Workflows
- `POST /approvals/` - Create approval workflow
- `GET /approvals/` - List approvals
- `POST /approvals/{id}/approve` - Approve request
- `POST /approvals/{id}/reject` - Reject request
- `GET /approvals/pending` - Get pending approvals

### Chat & Communication
- `POST /chat/` - Send chat message
- `GET /chat/conversations` - List conversations
- `GET /chat/conversations/{id}` - Get conversation
- `POST /chat/conversations/{id}/export` - Export conversation

### File Upload & Processing
- `POST /smart-upload/` - Upload file with processing
- `GET /smart-upload/` - List uploads
- `GET /smart-upload/{id}` - Get upload details

### Schema Management
- `GET /schema-management/schemas` - List schemas
- `POST /schema-management/schemas` - Create schema
- `PUT /schema-management/schemas/{id}` - Update schema
- `DELETE /schema-management/schemas/{id}` - Delete schema

### OAuth Authentication
- `GET /oauth/authorize` - OAuth authorization
- `POST /oauth/token` - Get OAuth token
- `POST /oauth/refresh` - Refresh OAuth token
- `POST /oauth/revoke` - Revoke OAuth token

## Testing Workflows

### 1. Basic Setup Workflow
1. Import all collections
2. Set up environment variables
3. Use "POST /auth/test-token" to get authentication token
4. Test "GET /health" to verify API connectivity

### 2. Account Management Workflow
1. Create account signup request
2. Approve signup request
3. Provision account
4. Create account admin
5. Send invitation to user

### 3. CapEx Proposal Workflow
1. Create AOP project
2. Create CapEx intake request
3. Create CapEx proposal
4. Start approval workflow
5. Approve/reject proposal

### 4. AI Assistant Workflow
1. Create assistant
2. Process CapEx request with AI agent
3. Validate proposal with AI agent
4. Get AI recommendations

### 5. File Upload Workflow
1. Upload file with smart processing
2. Check processing status
3. Retrieve processed data

## Common Request Patterns

### Pagination
Most list endpoints support pagination:
```
?page=1&page_size=20&sort_by=created_at&sort_order=desc
```

### Filtering
Many endpoints support filtering:
```
?status=active&department=Technology&project_type=infrastructure
```

### Search
Search functionality is available on many endpoints:
```
?search=server&status=pending
```

## Error Handling

The API returns standard HTTP status codes:
- `200` - Success
- `201` - Created
- `400` - Bad Request
- `401` - Unauthorized
- `403` - Forbidden
- `404` - Not Found
- `422` - Validation Error
- `500` - Internal Server Error

## Authentication

The API uses JWT tokens for authentication:
1. Include `Authorization: Bearer {{auth_token}}` header
2. Tokens expire after 24 hours by default
3. Use refresh token endpoint to get new tokens

## Rate Limiting

The API implements rate limiting:
- 100 requests per minute per user
- 1000 requests per hour per account
- Rate limit headers included in responses

## Development vs Production

- **Development**: Use `http://localhost:8000` as base URL
- **Production**: Use your production API URL
- **Environment Variables**: Update `base_url` accordingly

## Troubleshooting

### Common Issues
1. **401 Unauthorized**: Check if auth token is valid and not expired
2. **404 Not Found**: Verify endpoint URL and resource ID
3. **422 Validation Error**: Check request body format and required fields
4. **429 Too Many Requests**: Wait before making more requests

### Debug Tips
1. Check response headers for rate limit information
2. Use the health endpoint to verify API status
3. Test with minimal data first, then add complexity
4. Use the test token endpoint for development

## Collection Maintenance

- Collections are updated with each API version
- New endpoints are added to appropriate collections
- Deprecated endpoints are marked and eventually removed
- Environment variables are standardized across collections

## Support

For API support and questions:
- Check the API documentation
- Review the main README.md file
- Contact the development team
- Check the API logs for detailed error information 