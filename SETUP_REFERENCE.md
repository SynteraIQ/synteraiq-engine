# 🎯 Setup & Reset Command Reference

## Quick Decision Guide

### "I'm new here" → First Time Setup
```bash
task setup:fresh    # Safest - removes any existing stuff first
# OR
task setup:safe     # Interactive - asks what to do with existing containers
```

### "Something's broken" → Reset Everything
```bash
task reset          # Complete reset with confirmation
# OR
docker-compose down -v && task setup  # Nuclear option
```

### "I need clean data" → Database Only Reset
```bash
task reset:quick    # Keeps containers, resets DB only
# OR
task db:reset       # Just drops and recreates database
```

### "Just checking if it works" → Verify
```bash
task test:verify    # Ensures test@example.com works
```

## 📊 Command Comparison Table

| Command | Removes Containers | Removes Data | Asks Confirmation | Use Case |
|---------|-------------------|--------------|-------------------|----------|
| `task setup` | ❌ | ❌ | ❌ | First time (assumes clean) |
| `task setup:fresh` | ✅ | ✅ | ✅ | Clean first-time setup |
| `task setup:safe` | Optional | Optional | ✅ | Smart setup with choices |
| `task reset` | ✅ | ✅ | ✅ | Complete reset |
| `task reset:quick` | ❌ | ✅ | ❌ | Database reset only |
| `task db:reset` | ❌ | ✅ | ❌ | Just database |
| `task test:fresh` | ✅ | ✅ | ✅ | Reset + run tests |
| `docker-compose down -v` | ✅ | ✅ | ❌ | Manual nuclear |

## 🚨 Common Scenarios

### Scenario 1: "Frontend dev says backend isn't working"
```bash
# Quick fix attempt
task test:verify

# If that fails, reset
task reset

# If still broken, fresh start
docker-compose down -v
task setup:fresh
```

### Scenario 2: "I pulled latest code"
```bash
# Safe approach
task setup:safe    # Will detect existing containers

# OR just verify
task dev
task test:verify
```

### Scenario 3: "Tests are failing with weird data"
```bash
# Clean test environment
task test:fresh    # Runs tests on fresh backend
```

### Scenario 4: "Port 8000 already in use"
```bash
# Find and kill
lsof -ti:8000 | xargs kill -9

# OR reset everything
task reset
```

## 🔑 What Each Command Guarantees

### `task setup`
- ⚠️ Assumes clean environment
- ✅ Creates Python venv
- ✅ Starts Docker containers
- ✅ Initializes database
- ✅ Creates test@example.com

### `task setup:fresh` 
- ✅ REMOVES existing containers/volumes first
- ✅ Complete clean start
- ✅ Asks for confirmation
- ✅ Guarantees test@example.com works

### `task setup:safe`
- ✅ Detects existing containers
- ✅ Gives you options (keep/remove/cancel)
- ✅ Smart choice for uncertain state
- ✅ Guarantees test@example.com works

### `task reset`
- ✅ Complete reset (containers + data)
- ✅ Asks for confirmation
- ✅ Runs verification after
- ✅ Guarantees clean state with test@example.com

### `task reset:quick`
- ✅ Keeps containers running
- ✅ Only resets database
- ✅ Faster than full reset
- ✅ Good for development iteration

## 🎓 Best Practices

### For New Developers:
```bash
# Always use fresh for first time
task setup:fresh
```

### For Daily Development:
```bash
# Morning routine
task dev
task test:verify

# If issues
task reset:quick
```

### For Testing:
```bash
# Always test with fresh data
task test:fresh

# Quick smoke test
task test:smoke
```

### For CI/CD:
```bash
# Always fresh in CI
docker-compose down -v
task setup
task test:integration
```

## ⚡ Quick Commands

```bash
# Start everything
task dev

# Stop everything  
task down

# Check logs
task logs

# Database shell
task db:shell

# Health check
curl http://localhost:8000/health

# Get test token
curl http://localhost:8000/api/v1/auth/test-token
```

## 🆘 Emergency Commands

```bash
# Nuclear reset - removes EVERYTHING
docker-compose down -v
docker system prune -a --volumes
docker rm -f $(docker ps -aq)
task setup:fresh

# Kill all Python processes
pkill -f python
pkill -f uvicorn

# Reset PostgreSQL only
docker-compose down postgres
docker-compose up -d postgres
task db:init
```

## 📝 Remember

1. **`task setup`** = First time only (doesn't remove existing)
2. **`task setup:fresh`** = Safe first time (removes existing)
3. **`task reset`** = Fix broken state
4. **`task test:verify`** = Just check if working
5. **test@example.com** = Should ALWAYS work after any setup/reset

---
*When in doubt, use `task reset` - it's safe and always works!*