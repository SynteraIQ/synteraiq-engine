# 🚀 SynteraIQ Engine - Developer Onboarding Guide

## Quick Start (5 minutes)

```bash
# 1. Clone the repository
git clone <repository-url>
cd synteraiq-engine

# 2. Run complete setup
task setup

# 3. Verify everything works
task test:verify

# That's it! Backend is running with test@example.com ready
```

## 📋 Testing Scenarios

### Scenario 1: Fresh Start (Clean Database)
**Use when:** Starting fresh development or testing from scratch

```bash
# Complete fresh start with all data removed
task test:fresh

# Or manually:
docker-compose down -v        # Remove all containers and volumes
task setup                     # Setup everything fresh
task test:integration          # Run all tests
```

### Scenario 2: Existing State
**Use when:** Working with existing data

```bash
# Just verify backend is working
task test:verify

# Run integration tests
task test:integration
```

### Scenario 3: Quick Smoke Test
**Use when:** Quick verification after changes

```bash
task test:smoke
```

## 🔑 Test Account (ALWAYS Available)

After ANY setup, this account MUST work:
- **Email:** `test@example.com`
- **Password:** `Test@123`
- **Account:** Example Corporation
- **Permissions:** Full access

**Why this matters:** Frontend developers rely on this account for testing.

## 🧪 Testing CapEx Features

### Manual Testing
```bash
# 1. Start backend
task dev

# 2. Test CapEx endpoints
python test_capex_endpoints.py

# 3. Use Postman
# Import: postman_collections/capex_proposal_complete.json
# Import: postman_collections/capex_environment.json
```

### Automated Testing
```bash
# Run all CapEx tests
task test:capex

# Run with Newman (requires: npm install -g newman)
task test:integration
```

## 📊 Test Commands Reference

| Command | Description | When to Use |
|---------|-------------|-------------|
| `task setup` | Complete first-time setup | New developer onboarding |
| `task test:verify` | Verify backend + test account | Daily development |
| `task test:fresh` | Fresh backend with tests | Testing migrations/schema changes |
| `task test:integration` | Run all integration tests | Before committing |
| `task test:smoke` | Quick essential tests | After small changes |
| `task test:capex` | Test CapEx endpoints | CapEx feature development |

## 🐳 Docker Commands

### Fresh Start (Nuclear Option)
```bash
# Remove EVERYTHING and start fresh
docker-compose down -v
docker system prune -a --volumes
task setup
```

### Daily Development
```bash
# Start services
task dev

# Stop services
task down

# View logs
task logs
```

### Debugging
```bash
# Check if services are running
docker-compose ps

# Database shell
task db:shell

# API health check
curl http://localhost:8000/health

# Test authentication
curl http://localhost:8000/api/v1/auth/test-token
```

## 🔍 Troubleshooting

### Issue: "test@example.com doesn't work"
```bash
# Solution 1: Recreate test user
task db:test-user

# Solution 2: Reinitialize database
task db:init

# Solution 3: Fresh start
task test:fresh
```

### Issue: "Port already in use"
```bash
# Find and kill process on port 8000
lsof -ti:8000 | xargs kill -9

# Or use different port
API_PORT=8001 task dev
```

### Issue: "Database connection failed"
```bash
# Check PostgreSQL is running
docker-compose ps postgres

# Restart PostgreSQL
docker-compose restart postgres

# Check logs
docker-compose logs postgres
```

### Issue: "Newman not found"
```bash
# Install Newman
npm install -g newman

# Or use brew
brew install newman

# Or run tests without Newman
python test_capex_endpoints.py
```

## 🚢 CI/CD Integration

### GitHub Actions
```yaml
name: Integration Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    
    steps:
    - uses: actions/checkout@v2
    
    - name: Setup Backend
      run: |
        docker-compose up -d postgres
        sleep 10
        ./scripts/test_backend_setup.sh --skip-tests
    
    - name: Run Tests
      run: |
        npm install -g newman
        ./scripts/run_integration_tests.sh --smoke
```

### GitLab CI
```yaml
test:
  stage: test
  services:
    - postgres:15
  script:
    - task setup
    - task test:integration
```

## 📝 Development Workflow

### 1. Daily Start
```bash
# Morning routine
git pull
task dev
task test:verify
```

### 2. Before Committing
```bash
# Pre-commit checks
task test:integration
task test:capex  # If working on CapEx
```

### 3. Testing New Features
```bash
# Test with fresh data
task test:fresh

# Test with existing data
task test:integration
```

## 🎯 Key Files for Testing

| File | Purpose |
|------|---------|
| `scripts/test_backend_setup.sh` | Main backend setup and verification |
| `scripts/run_integration_tests.sh` | Newman test runner |
| `test_capex_endpoints.py` | Python CapEx endpoint tests |
| `postman_collections/*.json` | Postman test collections |
| `Taskfile.yml` | All task definitions |

## 📊 Expected Test Results

After running `task test:verify`, you should see:
```
✅ Server is running
✅ Got test token
✅ All tests passed!
```

After running `task test:integration`, you should see:
```
✅ Authentication tests passed
✅ Proposal creation tests passed
✅ Attachment tests passed
✅ Multi-currency tests passed
```

## 🤝 For Frontend Developers

### Your Backend is Ready When:
1. `http://localhost:8000/health` returns 200
2. `test@example.com` / `Test@123` works
3. `/api/v1/auth/test-token` returns a token
4. Swagger docs work at `http://localhost:8000/docs`

### Quick Backend Start:
```bash
# Option 1: Using task
task dev

# Option 2: Using our test script
./scripts/test_backend_setup.sh

# Option 3: Docker only
docker-compose up
```

### API Testing:
```bash
# Get token
curl http://localhost:8000/api/v1/auth/test-token

# Create proposal
curl -X POST http://localhost:8000/api/v1/capex/proposals \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name":"Test","budget_requested":50000,"category":"UNBUDGETED"}'
```

## 📞 Support

- **Slack:** #backend-support
- **Documentation:** `/docs` folder
- **API Docs:** http://localhost:8000/docs
- **Test Issues:** Run `task test:fresh` first

---
*Last Updated: Current Date*
*Maintained by: Backend Team*