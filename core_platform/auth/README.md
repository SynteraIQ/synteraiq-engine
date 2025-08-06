# Authentication & Authorization

Security, authentication, and authorization services for the SynteraIQ Engine platform.

## Overview

The auth module provides comprehensive security features including password management, JWT tokens, session handling, and role-based access control (RBAC). It ensures secure user authentication and granular permission management across the multi-tenant platform.

## Architecture

```
auth/
├── core/
│   ├── auth_service.py      # Main authentication service
│   ├── token_service.py     # JWT token management
│   └── exceptions.py        # Auth-specific exceptions
├── services/
│   ├── permission_service.py # Permission checking
│   └── session_service.py    # Session management
└── password.py              # Password hashing utilities
```

## Components

### Password Management (`password.py`)

Secure password hashing and verification using bcrypt.

#### Features
- **Bcrypt hashing** with configurable work factor
- **Automatic salting** for each password
- **Timing attack prevention**
- **Password strength validation**

#### Usage

```python
from core_platform.auth.password import hash_password, verify_password

# Hash a password for storage
hashed = hash_password("user_password123")
# Returns: $2b$12$salt...hash

# Verify a password
is_valid = verify_password("user_password123", hashed)
# Returns: True/False

# Password validation
from core_platform.auth.password import validate_password_strength

try:
    validate_password_strength("weak")
except ValueError as e:
    print(f"Invalid password: {e}")
```

#### Password Requirements
- Minimum 8 characters
- At least one uppercase letter
- At least one lowercase letter
- At least one number
- At least one special character

### Token Service (`core/token_service.py`)

JWT token creation and validation for stateless authentication.

#### Features
- **Access tokens** with configurable expiration
- **Refresh tokens** for token renewal
- **Token payload encryption**
- **Automatic token rotation**

#### Usage

```python
from core_platform.auth.core.token_service import (
    create_access_token,
    create_refresh_token,
    verify_token,
    decode_token
)

# Create access token (30 minutes default)
access_token = create_access_token(
    data={"sub": str(user.id), "email": user.email}
)

# Create refresh token (7 days default)
refresh_token = create_refresh_token(
    data={"sub": str(user.id)}
)

# Verify and decode token
try:
    payload = decode_token(access_token)
    user_id = payload.get("sub")
except InvalidTokenError:
    # Handle invalid token
    pass
```

#### Token Structure

```json
{
  "sub": "user_uuid",
  "email": "user@example.com",
  "account_id": "account_uuid",
  "roles": ["account_admin"],
  "exp": 1234567890,
  "iat": 1234567890,
  "jti": "unique_token_id"
}
```

### Authentication Service (`core/auth_service.py`)

Main authentication orchestration service.

#### Features
- **User authentication** with email/password
- **Multi-factor authentication** (MFA) support
- **Account verification**
- **Password reset flow**
- **Session management**

#### Usage

```python
from core_platform.auth.core.auth_service import AuthService

auth_service = AuthService(session)

# Authenticate user
try:
    user, token = await auth_service.authenticate(
        email="user@example.com",
        password="password123"
    )
except AuthenticationError as e:
    # Handle auth failure
    pass

# Verify MFA code
is_valid = await auth_service.verify_mfa(
    user_id=user.id,
    code="123456"
)

# Password reset
reset_token = await auth_service.initiate_password_reset(email)
await auth_service.reset_password(reset_token, new_password)
```

### Permission Service (`services/permission_service.py`)

Role-based access control (RBAC) implementation.

#### Features
- **Role hierarchy** support
- **Permission inheritance**
- **Scope-based permissions** (Global, Account, Workspace)
- **Dynamic permission checking**
- **Permission caching**

#### Usage

```python
from core_platform.auth.services.permission_service import PermissionService

permission_service = PermissionService(session)

# Check single permission
has_permission = await permission_service.check_permission(
    user_id=user.id,
    permission="capex:approve",
    account_id=account_id,
    workspace_id=workspace_id
)

# Check multiple permissions
permissions = await permission_service.check_permissions(
    user_id=user.id,
    permissions=["capex:create", "capex:approve"],
    account_id=account_id
)

# Get user's effective permissions
all_permissions = await permission_service.get_user_permissions(
    user_id=user.id,
    account_id=account_id
)
```

#### Permission Patterns

```python
# Resource:Action format
"account:read"      # Read account data
"account:update"    # Update account settings
"user:create"       # Create new users
"capex:approve"     # Approve CapEx requests

# Wildcards
"account:*"         # All account permissions
"*"                 # Super admin (all permissions)

# Hierarchical
"workspace:engineering:*"  # All permissions in engineering workspace
```

### Session Service (`services/session_service.py`)

User session management with Redis backend.

#### Features
- **Session creation** and validation
- **Session expiration** handling
- **Concurrent session limits**
- **Session revocation**
- **Activity tracking**

#### Usage

```python
from core_platform.auth.services.session_service import SessionService

session_service = SessionService(redis_client)

# Create session
session_id = await session_service.create_session(
    user_id=user.id,
    ip_address=request.client.host,
    user_agent=request.headers.get("User-Agent")
)

# Validate session
is_valid = await session_service.validate_session(session_id)

# Get session data
session_data = await session_service.get_session(session_id)

# Revoke session
await session_service.revoke_session(session_id)

# Revoke all user sessions
await session_service.revoke_user_sessions(user_id)
```

## Security Features

### 1. Password Security
- **Bcrypt hashing** with salt rounds (12 by default)
- **Password complexity requirements**
- **Password history** to prevent reuse
- **Account lockout** after failed attempts

### 2. Token Security
- **Short-lived access tokens** (30 minutes)
- **Refresh token rotation**
- **Token blacklisting** for revocation
- **JWT signature verification**

### 3. Session Security
- **Secure session cookies** (httpOnly, secure, sameSite)
- **Session fingerprinting**
- **IP validation**
- **Automatic session expiration**

### 4. Multi-Factor Authentication
- **TOTP** (Time-based One-Time Password)
- **SMS verification** (optional)
- **Backup codes**
- **Device remembering**

### 5. Rate Limiting
- **Login attempts** throttling
- **Password reset** limits
- **API rate limiting** per user/IP

## Configuration

### Environment Variables

```bash
# JWT Configuration
SECRET_KEY="your-secret-key-min-32-chars"
ALGORITHM="HS256"
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7

# Password Policy
PASSWORD_MIN_LENGTH=8
PASSWORD_REQUIRE_UPPERCASE=true
PASSWORD_REQUIRE_LOWERCASE=true
PASSWORD_REQUIRE_NUMBERS=true
PASSWORD_REQUIRE_SPECIAL=true
BCRYPT_ROUNDS=12

# Session Configuration
SESSION_EXPIRE_MINUTES=60
MAX_CONCURRENT_SESSIONS=5
SESSION_COOKIE_SECURE=true
SESSION_COOKIE_HTTPONLY=true

# Security
MAX_LOGIN_ATTEMPTS=5
LOCKOUT_DURATION_MINUTES=30
MFA_ENABLED=true
```

### Configuration Class

```python
from pydantic import BaseSettings

class AuthConfig(BaseSettings):
    secret_key: str
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    bcrypt_rounds: int = 12
    max_login_attempts: int = 5
    lockout_duration_minutes: int = 30
    
    class Config:
        env_file = ".env"
```

## API Integration

### FastAPI Dependencies

```python
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

security = HTTPBearer()

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    session: AsyncSession = Depends(get_session)
):
    token = credentials.credentials
    
    try:
        payload = decode_token(token)
        user_id = payload.get("sub")
        
        user = await UserRepository(session).get_by_id(user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found"
            )
        
        return user
    except InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token"
        )

async def require_permission(permission: str):
    async def permission_checker(
        current_user: User = Depends(get_current_user),
        session: AsyncSession = Depends(get_session)
    ):
        has_permission = await PermissionService(session).check_permission(
            user_id=current_user.id,
            permission=permission
        )
        
        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission '{permission}' required"
            )
        
        return current_user
    
    return permission_checker
```

### Route Protection

```python
@router.post("/capex/approve")
async def approve_capex(
    capex_id: UUID,
    current_user: User = Depends(require_permission("capex:approve"))
):
    # User has required permission
    ...
```

## Testing

### Unit Tests

```python
def test_password_hashing():
    password = "TestPassword123!"
    hashed = hash_password(password)
    
    assert hashed != password
    assert verify_password(password, hashed)
    assert not verify_password("wrong", hashed)

async def test_token_creation():
    token = create_access_token({"sub": "user123"})
    payload = decode_token(token)
    
    assert payload["sub"] == "user123"
    assert "exp" in payload
```

### Integration Tests

```python
async def test_authentication_flow():
    # Create user
    user = await create_test_user(
        email="test@example.com",
        password="TestPass123!"
    )
    
    # Authenticate
    auth_service = AuthService(session)
    authenticated_user, token = await auth_service.authenticate(
        email="test@example.com",
        password="TestPass123!"
    )
    
    assert authenticated_user.id == user.id
    assert token is not None
    
    # Verify token
    payload = decode_token(token)
    assert payload["sub"] == str(user.id)
```

## Security Best Practices

1. **Never store plain passwords** - Always hash with bcrypt
2. **Use HTTPS only** - Enforce TLS for all auth endpoints
3. **Implement rate limiting** - Prevent brute force attacks
4. **Log security events** - Track login attempts, password changes
5. **Regular token rotation** - Short-lived tokens with refresh
6. **Validate all inputs** - Prevent injection attacks
7. **Use secure headers** - HSTS, CSP, X-Frame-Options
8. **Implement CORS properly** - Whitelist allowed origins
9. **Monitor failed attempts** - Alert on suspicious activity
10. **Regular security audits** - Penetration testing

## Troubleshooting

### Common Issues

#### Invalid Token Errors
```python
# Check token expiration
if datetime.utcnow() > token_expiry:
    raise TokenExpiredError()

# Verify secret key matches
if not verify_signature(token, SECRET_KEY):
    raise InvalidSignatureError()
```

#### Password Reset Not Working
```python
# Check reset token expiration (15 minutes)
if reset_token_age > timedelta(minutes=15):
    raise ExpiredResetTokenError()

# Verify reset token hasn't been used
if await is_token_used(reset_token):
    raise UsedResetTokenError()
```

#### Session Issues
```python
# Check Redis connection
if not redis_client.ping():
    raise RedisConnectionError()

# Verify session exists
if not await session_exists(session_id):
    raise SessionNotFoundError()
```

## Future Enhancements

1. **OAuth2/OIDC** - Social login integration
2. **WebAuthn** - Passwordless authentication
3. **Risk-based authentication** - Adaptive security
4. **Biometric support** - Fingerprint/Face ID
5. **Hardware token support** - YubiKey integration
6. **Audit logging** - Comprehensive security audit trail

## Related Documentation

- [Core Platform Documentation](../README.md)
- [User Entity Documentation](../entities/README.md)
- [API Gateway Documentation](../../api_gateway/README.md)