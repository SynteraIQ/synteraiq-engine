# Python Version Management

## Overview
This project requires **Python 3.11+** for all components. Python version is managed via Docker for consistency across environments.

---

## Where Python Version is Specified

### 1. **`.python-version`** (Version Tracking for Local Dev)
```
3.11.13
```
- Used by `pyenv` to auto-select Python version for venv
- Single source of truth for local development
- **Update this when changing Python requirements**

### 2. **`Dockerfile.worker`** (Temporal Worker - Primary)
```dockerfile
FROM python:3.11-slim as builder
FROM python:3.11-slim as production
```
Lines 3, 28

**This is the PRIMARY source for worker Python version** (used in both dev and prod)

**To Change:**
```dockerfile
FROM python:3.12-slim as builder  # Update both lines
FROM python:3.12-slim as production
```

Then rebuild:
```bash
# Local dev
docker compose build temporal-worker

# Production: CI/CD rebuilds automatically on merge to main
```

### 3. **`Dockerfile`** (API Server)
```dockerfile
FROM python:3.11-slim as builder
FROM python:3.11-slim as production
```
Lines 1, 24

**To Change:**
```dockerfile
FROM python:3.12-slim as builder  # Update both lines
FROM python:3.12-slim as production
```

### 4. **`.github/workflows/test.yml`** (CI/CD)
```yaml
env:
  PYTHON_VERSION: '3.11'
```
Line 15

**To Change:**
```yaml
env:
  PYTHON_VERSION: '3.12'  # Update this line
```

### 5. **Virtual Environment** (Local Development - API Gateway Only)
```bash
# Created using specific Python version
python3.11 -m venv venv
```

**Note:** venv is ONLY used for API Gateway in local dev (hot reload). Worker uses Docker.

**Current Version (check):**
```bash
./venv/bin/python --version
# Output: Python 3.11.13
```

**To Recreate with Different Version:**
```bash
rm -rf venv
python3.12 -m venv venv  # Use desired version
./venv/bin/pip install -r requirements.txt
```

---

## How Python Version is Enforced

### Local Development
```bash
# Worker uses Docker (Python 3.11 from Dockerfile.worker)
task dev

# API Gateway uses venv (Python 3.11 from .python-version)
./venv/bin/python run_api_gateway.py
```

### Docker (Both Dev and Prod)
```dockerfile
# Base image specifies exact version
FROM python:3.11-slim

# Multi-stage build ensures consistency
# Builder and production use same Python
```

### CI/CD
```yaml
# GitHub Actions uses matrix strategy
strategy:
  matrix:
    python-version: ['3.11']
```

---

## Upgrading Python Version

### Step-by-Step Process

#### 1. Update Version Files
```bash
# Update .python-version
echo "3.12.1" > .python-version

# Update Dockerfile.worker
sed -i 's/python:3.11/python:3.12/g' Dockerfile.worker

# Update Dockerfile (API server)
sed -i 's/python:3.11/python:3.12/g' Dockerfile

# Update .github/workflows/test.yml
sed -i 's/PYTHON_VERSION: .3.11./PYTHON_VERSION: '"'"'3.12'"'"'/g' .github/workflows/test.yml
```

#### 2. Test Locally
```bash
# Recreate venv with new Python (for API Gateway)
rm -rf venv
python3.12 -m venv venv
./venv/bin/pip install -r requirements.txt

# Rebuild worker Docker image
docker compose build temporal-worker

# Start everything
task dev

# Verify worker Python version
docker compose exec temporal-worker python --version
# Should show: Python 3.12.x
```

#### 3. Update CI/CD
```bash
# Commit changes
git add .python-version Dockerfile* .github/
git commit -m "feat: Upgrade to Python 3.12"
git push

# Verify CI passes
# Check GitHub Actions
```

#### 4. Update Production
```bash
# SSH to production server
ssh production-server
cd /opt/synteraiq/prod

# Pull latest code
git pull

# Pull new worker image from GHCR (built by CI/CD)
docker compose pull temporal-worker

# Restart worker
docker compose up -d temporal-worker

# Verify
docker compose logs temporal-worker | head -20
# Should show Python 3.12.x in startup logs
```

---

## Troubleshooting

### Worker Using Wrong Python Version

**Symptom:**
```bash
docker compose exec temporal-worker python --version
# Shows wrong version (e.g., Python 3.9.x instead of 3.11.x)
```

**Cause:**
- Docker image not rebuilt after Dockerfile.worker changes
- Old cached image being used

**Fix:**
```bash
# 1. Stop worker
docker compose stop temporal-worker

# 2. Rebuild image (no cache)
docker compose build --no-cache temporal-worker

# 3. Start worker
docker compose up -d temporal-worker

# 4. Verify
docker compose exec temporal-worker python --version
# Should show: Python 3.11.x
```

### Import Errors (ModuleNotFoundError)

**Symptom:**
```
ModuleNotFoundError: No module named 'jsonschema'
```

**Cause (Worker - Docker):**
- Docker image not rebuilt after requirements.txt changes
- Missing dependency in requirements.txt

**Fix (Worker):**
```bash
# Rebuild worker image
docker compose build temporal-worker
docker compose up -d temporal-worker
```

**Cause (API Gateway - Local venv):**
- Dependencies not installed in venv

**Fix (API Gateway):**
```bash
# Install dependencies in venv
./venv/bin/pip install -r requirements.txt

# Test import
./venv/bin/python -c "import jsonschema"
# Should succeed with no output
```

### Docker Image Build Fails

**Symptom:**
```
ERROR: failed to solve: python:3.11-slim: not found
```

**Cause:**
- Python version doesn't exist as Docker image
- Network issues pulling image

**Fix:**
```bash
# Check available Python versions
docker search python | grep slim

# Use valid version
FROM python:3.11-slim  # Works
FROM python:3.15-slim  # Doesn't exist yet
```

---

## Version Compatibility Matrix

| Component | Minimum | Recommended | Tested |
|-----------|---------|-------------|--------|
| API Server | 3.11 | 3.11.13 | 3.11.13 |
| Temporal Worker | 3.11 | 3.11.13 | 3.11.13 |
| CLI Tools | 3.11 | 3.11.13 | 3.11.13 |
| Docker Image | 3.11 | 3.11.13 | 3.11-slim |

### Dependency Compatibility
```
Python 3.11+:
  ✅ FastAPI 0.104+
  ✅ Pydantic 2.x
  ✅ SQLAlchemy 2.x
  ✅ Temporalio SDK 1.x
  ✅ Alembic 1.x
```

---

## Best Practices

1. **Single Version Across Environments**
   - Use same Python version in dev, staging, prod
   - Prevents "works on my machine" issues

2. **Pin Exact Version in Production**
   ```dockerfile
   FROM python:3.11.13-slim  # Exact version
   # NOT: python:3.11-slim    # Floating tag
   ```

3. **Use Version Managers**
   ```bash
   # pyenv - automatically uses .python-version
   pyenv install 3.11.13
   pyenv local 3.11.13
   ```

4. **Document Version Changes**
   ```
   CHANGELOG.md:
   ## [2.0.0] - 2024-12-01
   ### Changed
   - Upgraded Python from 3.11 to 3.12
   - Updated all dependencies for Python 3.12 compatibility
   ```

5. **Test Before Upgrading**
   - Run full test suite with new version
   - Test in staging environment first
   - Have rollback plan ready

---

## Quick Reference

### Check Current Python Version
```bash
# Worker Python (Docker)
docker compose exec temporal-worker python --version

# API Gateway Python (venv)
./venv/bin/python --version

# System Python
python3 --version
```

### Required Files to Update When Changing Python
- [ ] `.python-version` (for local venv)
- [ ] `Dockerfile` (both FROM lines - API server)
- [ ] `Dockerfile.worker` (both FROM lines - Worker)
- [ ] `.github/workflows/test.yml` (PYTHON_VERSION)
- [ ] Recreate venv: `rm -rf venv && python3.X -m venv venv`
- [ ] Rebuild Docker images: `docker compose build`
- [ ] Run tests
- [ ] Update documentation
