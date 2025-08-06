# API Gateway

The unified API gateway layer for the SynteraIQ Engine platform, providing centralized routing, authentication, and orchestration for all client requests.

## Overview

The API Gateway serves as the single entry point for all external API requests. It handles request routing to appropriate assistants and services, manages authentication/authorization, implements rate limiting, and provides a consistent API interface for all client applications.

## Architecture

```
api_gateway/
├── main.py                    # FastAPI application entry point
├── routers/                   # API route handlers
│   └── core/
│       ├── account_router.py # Account management endpoints
│       ├── auth_router.py    # Authentication endpoints
│       ├── user_router.py    # User management endpoints
│       └── workspace_router.py # Workspace endpoints
├── middleware/               # Request/response middleware
│   ├── auth.py              # Authentication middleware
│   ├── rate_limit.py        # Rate limiting
│   ├── cors.py              # CORS configuration
│   └── logging.py           # Request logging
├── dependencies/            # FastAPI dependencies
│   ├── auth.py             # Auth dependencies
│   └── database.py         # Database session
└── schemas/                 # Request/response schemas
    ├── account.py           # Account DTOs
    ├── auth.py              # Auth DTOs
    └── common.py            # Common response models
```

## Key Responsibilities

### 1. Request Routing

Routes incoming requests to appropriate backend services:

```python
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   Client    │────▶│ API Gateway │────▶│  Services   │
└─────────────┘     └─────────────┘     └─────────────┘
                           │
                           ├────▶ Assistants
                           ├────▶ Core Platform
                           └────▶ Agents
```

### 2. Authentication & Authorization

Validates tokens and enforces access control:

```python
@router.get("/accounts/{account_id}")
async def get_account(
    account_id: UUID,
    current_user: User = Depends(get_current_user),
    has_permission: bool = Depends(require_permission("account:read"))
):
    # User is authenticated and authorized
    ...
```

### 3. Request/Response Transformation

Transforms between external API contracts and internal service contracts:

```python
# External API schema
class AccountCreateRequest(BaseModel):
    name: str
    type: str
    
# Internal service call
account = await account_service.create(
    name=request.name,
    account_type=AccountType[request.type],
    created_by=current_user.id
)

# Response transformation
return AccountResponse.from_entity(account)
```

### 4. Rate Limiting

Implements rate limiting to prevent abuse:

```python
@router.post("/capex/proposals")
@rate_limit(requests_per_minute=10)
async def create_proposal(...):
    ...
```

## API Structure

### Base URL

```
https://api.synteraiq.com/v1
```

### API Versioning

The API uses URL versioning:
- `/v1/` - Current stable version
- `/v2/` - Next version (when available)

### RESTful Endpoints

#### Account Management

```http
GET    /v1/accounts              # List accounts
POST   /v1/accounts              # Create account
GET    /v1/accounts/{id}         # Get account
PUT    /v1/accounts/{id}         # Update account
DELETE /v1/accounts/{id}         # Delete account

GET    /v1/accounts/{id}/workspaces    # List workspaces
POST   /v1/accounts/{id}/workspaces    # Create workspace
```

#### Authentication

```http
POST   /v1/auth/login            # User login
POST   /v1/auth/logout           # User logout
POST   /v1/auth/refresh          # Refresh token
POST   /v1/auth/register         # User registration
POST   /v1/auth/forgot-password  # Password reset request
POST   /v1/auth/reset-password   # Password reset confirm
```

#### User Management

```http
GET    /v1/users                 # List users
POST   /v1/users                 # Create user
GET    /v1/users/{id}            # Get user
PUT    /v1/users/{id}            # Update user
DELETE /v1/users/{id}            # Delete user

GET    /v1/users/me              # Current user profile
PUT    /v1/users/me              # Update profile
```

#### Workspace Management

```http
GET    /v1/workspaces            # List workspaces
POST   /v1/workspaces            # Create workspace
GET    /v1/workspaces/{id}       # Get workspace
PUT    /v1/workspaces/{id}       # Update workspace
DELETE /v1/workspaces/{id}       # Delete workspace

GET    /v1/workspaces/{id}/members    # List members
POST   /v1/workspaces/{id}/members    # Add member
DELETE /v1/workspaces/{id}/members/{user_id} # Remove member
```

#### Assistant Interactions

```http
POST   /v1/assistants/chat       # Send message to assistant
GET    /v1/assistants/conversations/{id}  # Get conversation
DELETE /v1/assistants/conversations/{id}  # End conversation

GET    /v1/assistants            # List available assistants
GET    /v1/assistants/{type}/capabilities # Get assistant capabilities
```

## Implementation Examples

### Main Application (`main.py`)

```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from api_gateway.routers.core import account_router, auth_router
from api_gateway.middleware import AuthMiddleware, RateLimitMiddleware

app = FastAPI(
    title="SynteraIQ API Gateway",
    version="1.0.0",
    docs_url="/v1/docs",
    redoc_url="/v1/redoc"
)

# Middleware
app.add_middleware(AuthMiddleware)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://app.synteraiq.com"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers
app.include_router(auth_router, prefix="/v1/auth", tags=["Authentication"])
app.include_router(account_router, prefix="/v1/accounts", tags=["Accounts"])

@app.on_event("startup")
async def startup():
    # Initialize connections
    await init_database()
    await init_redis()

@app.on_event("shutdown")
async def shutdown():
    # Clean up connections
    await close_database()
    await close_redis()
```

### Account Router (`routers/core/account_router.py`)

```python
from fastapi import APIRouter, Depends, HTTPException, status
from typing import List
from uuid import UUID

from api_gateway.schemas.account import (
    AccountCreateRequest,
    AccountUpdateRequest,
    AccountResponse
)
from api_gateway.dependencies.auth import get_current_user, require_permission
from core_platform.data_layer import AccountRepository

router = APIRouter()

@router.get("/", response_model=List[AccountResponse])
async def list_accounts(
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """List accounts accessible to the current user."""
    repo = AccountRepository(session)
    
    # Apply filters based on user permissions
    if not await has_global_permission(current_user, "account:list"):
        # Limit to user's accounts
        accounts = await repo.list_by_user(current_user.id, skip, limit)
    else:
        accounts = await repo.list(skip, limit)
    
    return [AccountResponse.from_entity(a) for a in accounts]

@router.post("/", response_model=AccountResponse, status_code=status.HTTP_201_CREATED)
async def create_account(
    request: AccountCreateRequest,
    current_user: User = Depends(require_permission("account:create")),
    session: AsyncSession = Depends(get_session)
):
    """Create a new account."""
    repo = AccountRepository(session)
    
    try:
        account = await repo.create(
            name=request.name,
            slug=request.slug,
            display_name=request.display_name,
            account_type=request.type,
            **request.dict(exclude={"name", "slug", "display_name", "type"})
        )
        
        return AccountResponse.from_entity(account)
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )

@router.get("/{account_id}", response_model=AccountResponse)
async def get_account(
    account_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """Get account by ID."""
    # Check access permission
    if not await can_access_account(current_user, account_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied"
        )
    
    repo = AccountRepository(session)
    account = await repo.get_by_id(account_id)
    
    if not account:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Account not found"
        )
    
    return AccountResponse.from_entity(account)
```

### Authentication Middleware (`middleware/auth.py`)

```python
from fastapi import Request, HTTPException, status
from fastapi.security.utils import get_authorization_scheme_param
from core_platform.auth.core.token_service import decode_token

class AuthMiddleware:
    """JWT authentication middleware."""
    
    async def __call__(self, request: Request, call_next):
        # Skip auth for public endpoints
        if self._is_public_endpoint(request.url.path):
            return await call_next(request)
        
        # Extract token from header
        authorization = request.headers.get("Authorization")
        scheme, token = get_authorization_scheme_param(authorization)
        
        if not authorization or scheme.lower() != "bearer":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing or invalid authentication"
            )
        
        try:
            # Decode and validate token
            payload = decode_token(token)
            request.state.user_id = payload.get("sub")
            request.state.account_id = payload.get("account_id")
            
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
        
        return await call_next(request)
    
    def _is_public_endpoint(self, path: str) -> bool:
        public_paths = [
            "/v1/auth/login",
            "/v1/auth/register",
            "/v1/health",
            "/v1/docs",
            "/v1/redoc",
            "/v1/openapi.json"
        ]
        return any(path.startswith(p) for p in public_paths)
```

### Response Schemas (`schemas/account.py`)

```python
from pydantic import BaseModel, Field, validator
from typing import Optional, Dict, Any
from datetime import datetime
from uuid import UUID

class AccountCreateRequest(BaseModel):
    """Account creation request."""
    name: str = Field(..., min_length=1, max_length=100)
    slug: str = Field(..., regex="^[a-z0-9-]+$")
    display_name: str = Field(..., min_length=1, max_length=200)
    type: str = Field(..., regex="^(INDIVIDUAL|BUSINESS|ENTERPRISE)$")
    country: Optional[str] = "USA"
    currency: Optional[str] = "USD"
    timezone: Optional[str] = "UTC"
    
    @validator("slug")
    def validate_slug(cls, v):
        if len(v) < 3 or len(v) > 50:
            raise ValueError("Slug must be between 3 and 50 characters")
        return v

class AccountResponse(BaseModel):
    """Account response model."""
    id: UUID
    name: str
    slug: str
    display_name: str
    type: str
    status: str
    country: str
    currency: str
    timezone: str
    subscription_tier: str
    created_at: datetime
    updated_at: Optional[datetime]
    settings: Dict[str, Any]
    
    class Config:
        orm_mode = True
    
    @classmethod
    def from_entity(cls, entity):
        """Create response from entity."""
        return cls(
            id=entity.id,
            name=entity.name,
            slug=entity.slug,
            display_name=entity.display_name,
            type=entity.type.value,
            status=entity.status.value,
            country=entity.country,
            currency=entity.currency,
            timezone=entity.timezone,
            subscription_tier=entity.subscription_tier,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            settings=entity.settings or {}
        )
```

## Error Handling

### Standard Error Response

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation failed",
    "details": [
      {
        "field": "email",
        "message": "Invalid email format"
      }
    ]
  },
  "request_id": "req_123abc",
  "timestamp": "2024-01-15T10:30:00Z"
}
```

### HTTP Status Codes

- `200 OK` - Successful GET/PUT
- `201 Created` - Successful POST
- `204 No Content` - Successful DELETE
- `400 Bad Request` - Invalid request
- `401 Unauthorized` - Authentication required
- `403 Forbidden` - Permission denied
- `404 Not Found` - Resource not found
- `409 Conflict` - Resource conflict
- `422 Unprocessable Entity` - Validation error
- `429 Too Many Requests` - Rate limit exceeded
- `500 Internal Server Error` - Server error

## Security

### Authentication

All requests (except public endpoints) require a valid JWT token:

```http
Authorization: Bearer eyJhbGciOiJIUzI1NiIs...
```

### Rate Limiting

Default rate limits:
- **Anonymous**: 10 requests/minute
- **Authenticated**: 100 requests/minute
- **Premium**: 1000 requests/minute

### CORS

Configured for specific origins:
```python
allow_origins = [
    "https://app.synteraiq.com",
    "https://staging.synteraiq.com"
]
```

### Request Validation

All inputs are validated using Pydantic:
- Type checking
- Format validation
- Business rule validation
- SQL injection prevention

## Monitoring

### Metrics

- Request count by endpoint
- Response time (p50, p95, p99)
- Error rate by status code
- Active connections
- Rate limit violations

### Logging

```python
logger.info(
    "API Request",
    extra={
        "method": request.method,
        "path": request.url.path,
        "user_id": request.state.user_id,
        "duration_ms": duration,
        "status_code": response.status_code
    }
)
```

### Health Checks

```http
GET /v1/health

{
  "status": "healthy",
  "version": "1.0.0",
  "services": {
    "database": "connected",
    "redis": "connected",
    "assistants": "available"
  }
}
```

## Testing

### Unit Tests

```python
from fastapi.testclient import TestClient

def test_create_account():
    client = TestClient(app)
    
    response = client.post(
        "/v1/accounts",
        json={
            "name": "Test Corp",
            "slug": "test-corp",
            "display_name": "Test Corporation",
            "type": "BUSINESS"
        },
        headers={"Authorization": f"Bearer {test_token}"}
    )
    
    assert response.status_code == 201
    assert response.json()["slug"] == "test-corp"
```

### Integration Tests

```python
async def test_full_account_lifecycle():
    # Create account
    account = await create_account(...)
    
    # Update account
    updated = await update_account(account.id, ...)
    
    # Delete account
    await delete_account(account.id)
    
    # Verify deletion
    with pytest.raises(NotFoundError):
        await get_account(account.id)
```

## Deployment

### Docker Configuration

```dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

CMD ["uvicorn", "api_gateway.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### Environment Variables

```bash
# Database
DATABASE_URL=postgresql://user:pass@localhost/synteraiq

# Redis
REDIS_URL=redis://localhost:6379

# Security
SECRET_KEY=your-secret-key
ALGORITHM=HS256

# Rate Limiting
RATE_LIMIT_ENABLED=true
RATE_LIMIT_REQUESTS_PER_MINUTE=100

# CORS
CORS_ORIGINS=https://app.synteraiq.com,https://staging.synteraiq.com
```

## Performance Optimization

1. **Connection Pooling**: Database and Redis connection pools
2. **Async Operations**: All I/O operations are async
3. **Response Caching**: Cache frequently accessed data
4. **Query Optimization**: Eager loading, pagination
5. **Request Batching**: Support batch operations

## Future Enhancements

1. **GraphQL Support**: Alternative to REST API
2. **WebSocket Support**: Real-time updates
3. **API Gateway Service Mesh**: Microservices architecture
4. **Request Tracing**: Distributed tracing
5. **API Versioning Strategy**: Backward compatibility
6. **SDK Generation**: Auto-generate client SDKs

## Related Documentation

- [Core Platform Documentation](../core_platform/README.md)
- [Assistants Documentation](../assistants/README.md)
- [Authentication Documentation](../core_platform/auth/README.md)
- [API Documentation](https://api.synteraiq.com/v1/docs)