# API Gateway Quick Start Guide

## 🚀 Quick Start

### 1. One-Time Setup
```bash
# Install dependencies and setup database
task setup

# Create test user for authentication
task db:test-user
```

### 2. Start the API Gateway
```bash
# Start the new API Gateway (port 8000)
task dev

# Or explicitly:
task gateway:dev
```

### 3. Access the API

- **API Base**: http://localhost:8000/api/v1
- **API Docs**: http://localhost:8000/docs
- **Health Check**: http://localhost:8000/health

## 🔐 Authentication

### Test Credentials
- **Email**: `test@example.com`
- **Password**: `Test@123`

### Quick Test Login
```bash
# Get a test token (browser-friendly)
curl http://localhost:8000/api/v1/auth/test-token

# Or use the task command
task gateway:login
```

### Login via API
```bash
# Standard login
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "test@example.com", "password": "Test@123"}'

# Quick login (dev only)
curl -X POST http://localhost:8000/api/v1/auth/quick-login \
  -H "Content-Type: application/json" \
  -d '{"email": "test@example.com"}'
```

### Using the Token
```bash
# Get current user info
curl http://localhost:8000/api/v1/auth/me \
  -H "Authorization: Bearer YOUR_TOKEN_HERE"
```

## 📋 Available Task Commands

### Core Tasks
```bash
task dev                 # Start API Gateway (port 8000)
task dev:legacy         # Start legacy API (port 5001)
task gateway:setup      # Setup Gateway with test user
task gateway:test       # Test auth endpoints
task gateway:login      # Get test JWT token
```

### Database Tasks
```bash
task db:test-user       # Create test user
task db:seed:dev        # Seed full dev data
task db:seed:stats      # Show database stats
task db:reset           # Reset database
```

### Service Tasks
```bash
task services:up        # Start Docker services
task services:down      # Stop Docker services
task services:status    # Check service status
task services:logs      # View service logs
```

## 🏗️ Architecture

### New Structure
```
api_gateway/           # New API Gateway
├── main.py           # FastAPI app
├── routers/
│   └── core/
│       ├── auth_router.py     # Authentication
│       └── account_router.py  # Account management
└── README.md

core_platform/         # Core business logic
├── entities/         # Domain models
├── data_layer/       # Repositories
└── auth/            # Authentication services

assistants/           # AI assistants
└── finance/
    └── capex/       # CapEx assistant
```

## 📡 API Endpoints

### Authentication (`/api/v1/auth`)
- `POST /login` - Standard login
- `POST /quick-login` - Quick test login
- `GET /test-token` - Get test token
- `POST /logout` - Logout
- `GET /me` - Current user info
- `POST /refresh` - Refresh token

### Accounts (`/api/v1/core/accounts`)
- `GET /` - List accounts
- `POST /` - Create account
- `GET /{id}` - Get account
- `PUT /{id}` - Update account
- `DELETE /{id}` - Delete account

## 🧪 Testing

### Test Authentication
```bash
# Run comprehensive auth tests
task gateway:test

# Or run directly
python test_new_auth.py
```

### Test Endpoints Manually
```bash
# 1. Start the server
task dev

# 2. In another terminal, get a token
task gateway:login

# 3. Use the token for authenticated requests
TOKEN="your-token-here"
curl http://localhost:8000/api/v1/auth/me \
  -H "Authorization: Bearer $TOKEN"
```

## 🔄 Migration from Legacy API

### Comparison
| Feature | Legacy API | New API Gateway |
|---------|-----------|-----------------|
| Port | 5001 | 8000 |
| Base URL | `/` | `/api/v1` |
| Auth Endpoint | `/auth/login` | `/api/v1/auth/login` |
| Docs | `/docs` | `/docs` |
| Architecture | Monolithic | Modular |

### Running Both
```bash
# Terminal 1: New API Gateway
task dev

# Terminal 2: Legacy API
task dev:legacy
```

## 🐛 Troubleshooting

### Database Connection Issues
```bash
# Check if PostgreSQL is running
task services:status

# Restart services
task services:down
task services:up
```

### Test User Issues
```bash
# Recreate test user
task db:test-user

# Or seed full development data
task db:seed:dev
```

### Port Already in Use
```bash
# Find process using port 8000
lsof -i :8000

# Kill the process
kill -9 <PID>
```

## 📚 Frontend Integration

### JavaScript/React Example
```javascript
// Login
async function login(email, password) {
  const response = await fetch('http://localhost:8000/api/v1/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password })
  });
  
  const data = await response.json();
  
  // Store token
  localStorage.setItem('token', data.access_token);
  
  return data;
}

// Make authenticated request
async function getCurrentUser() {
  const token = localStorage.getItem('token');
  
  const response = await fetch('http://localhost:8000/api/v1/auth/me', {
    headers: { 
      'Authorization': `Bearer ${token}`
    }
  });
  
  return response.json();
}

// Quick test login
async function quickLogin() {
  const response = await fetch('http://localhost:8000/api/v1/auth/quick-login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email: 'test@example.com' })
  });
  
  return response.json();
}
```

## 🔒 Security Notes

- Quick login (`/quick-login`) is disabled in production
- Test token endpoint (`/test-token`) is disabled in production
- Tokens expire after 30 minutes by default
- Failed login attempts lock account after 5 tries

## 📞 Support

For issues or questions:
1. Check the API documentation at http://localhost:8000/docs
2. Review logs with `task services:logs`
3. Check database with `task db:seed:stats`