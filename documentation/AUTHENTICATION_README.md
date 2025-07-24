# Synteraiq Authentication System

## Overview

The Synteraiq authentication system provides a multi-tenant authentication flow that resolves tenant information (account/organization) when a user submits their email address. This system supports JWT tokens and includes tenant context resolution.

## Architecture

### Backend Flow

1. **User submits email** → `POST /auth/login`
2. **Backend looks up user** by email address
3. **Resolves tenant information** (account_id, organization_id)
4. **Generates JWT token** with tenant claims
5. **Returns response** with user, account, and redirect information

### Frontend Flow

1. **User enters email** on login page
2. **Frontend calls backend** authentication endpoint
3. **Stores token and user data** in localStorage
4. **Redirects user** based on role/context

## API Endpoints

### POST /auth/login

**Request:**
```json
{
  "email": "user@example.com"
}
```

**Response:**
```json
{
  "success": true,
  "message": "Login successful",
  "token": "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...",
  "user": {
    "id": "uuid",
    "email": "user@example.com",
    "first_name": "John",
    "last_name": "Doe",
    "is_verified": true
  },
  "account": {
    "id": "uuid",
    "name": "Acme Corp",
    "slug": "acme-corp",
    "status": "active"
  },
  "redirect_url": "/dashboard"
}
```

### POST /auth/verify-token

**Headers:**
```
Authorization: Bearer <jwt_token>
```

**Response:**
```json
{
  "valid": true,
  "user": {
    "id": "uuid",
    "email": "user@example.com",
    "first_name": "John",
    "last_name": "Doe"
  },
  "account": {
    "id": "uuid",
    "name": "Acme Corp",
    "slug": "acme-corp"
  }
}
```

## JWT Token Structure

The JWT token contains the following claims:

```json
{
  "user_id": "uuid",
  "email": "user@example.com",
  "account_id": "uuid",
  "organization_id": "uuid",
  "assistant_id": "uuid",
  "exp": 1234567890,
  "iat": 1234567890
}
```

## Tenant Resolution Logic

### User Lookup
- Searches for user by email address
- Validates user is active
- Checks account status is active

### Role-Based Redirects
- **capex_admin** → `/capex/dashboard`
- **admin** → `/admin/dashboard`
- **default** → `/dashboard`

### Context Resolution
The system determines user context based on:
- User roles within the account
- Organization membership
- Assistant associations

## Setup Instructions

### 1. Install Dependencies

```bash
cd synteraiq-engine
pip install -r requirements.txt
```

### 2. Environment Variables

Create a `.env` file with:

```env
JWT_SECRET_KEY=your-secret-key-here
SESSION_SECRET_KEY=your-session-secret-key
DATABASE_URL=postgresql://username:password@localhost:5432/synteraiq
```

### 3. Start Backend Server

```bash
cd apps/api
python -m uvicorn main:app --reload --host 0.0.0.0 --port 5001
```

### 4. Test Authentication

```bash
python test_auth.py
```

## Frontend Integration

### Login Page

The frontend login page (`/auth/signin`) now:

1. **Accepts email input**
2. **Calls backend endpoint** `POST /auth/login`
3. **Stores authentication data** in localStorage:
   - `auth_token` - JWT token
   - `user` - User information
   - `account` - Account information
4. **Redirects user** based on response

### Token Usage

Include the JWT token in API requests:

```javascript
const token = localStorage.getItem('auth_token');
const response = await fetch('/api/endpoint', {
  headers: {
    'Authorization': `Bearer ${token}`,
    'Content-Type': 'application/json'
  }
});
```

## Security Features

### JWT Security
- **24-hour expiration** by default
- **HS256 algorithm** for signing
- **Tenant-scoped claims** for isolation

### Access Control
- **User status validation** (active/inactive)
- **Account status validation** (active/suspended)
- **Role-based access** control
- **Tenant isolation** through account_id claims

### Error Handling
- **User not found** → 404
- **Inactive user** → 403
- **Inactive account** → 403
- **Invalid token** → 401
- **Expired token** → 401

## Database Schema

### Users Table
- `id` - Primary key
- `email` - Unique email address
- `account_id` - Foreign key to accounts
- `organization_id` - Foreign key to organizations
- `is_active` - User status
- `last_login_at` - Last login timestamp

### Accounts Table
- `id` - Primary key
- `name` - Account name
- `slug` - URL-friendly identifier
- `status` - Account status (active/suspended)

### UserRoles Table
- `user_id` - Foreign key to users
- `account_id` - Foreign key to accounts
- `role` - User role (admin, capex_admin, etc.)

## Testing

### Manual Testing

1. **Start backend server**
2. **Navigate to** `http://localhost:3000/auth/signin`
3. **Enter email** of existing user
4. **Verify redirect** and token storage

### Automated Testing

```bash
python test_auth.py
```

## Troubleshooting

### Common Issues

1. **"User not found"**
   - Ensure user exists in database
   - Check email spelling

2. **"Account not active"**
   - Verify account status in database
   - Check account activation

3. **"Connection failed"**
   - Ensure backend server is running
   - Check port 5001 is available

4. **"Invalid token"**
   - Check JWT_SECRET_KEY is set
   - Verify token format

### Debug Mode

Enable debug logging in `main.py`:

```python
logging.basicConfig(level=logging.DEBUG)
```

## Next Steps

### Planned Features

1. **OAuth Integration** (Google, Microsoft)
2. **OTP Authentication**
3. **Password-based authentication**
4. **Multi-factor authentication**
5. **Session management**
6. **Token refresh mechanism**

### Integration Points

1. **Frontend routing** based on user roles
2. **API middleware** for token validation
3. **Tenant context** in all API calls
4. **User management** interface
5. **Account administration** panel 