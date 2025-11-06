# Production Architecture

## Overview
**Both local development and production** use **Docker Compose** for consistency. Pre-built images are pulled from GitHub Container Registry (GHCR) in production.

---

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────┐
│ nginx:alpine (Port 80)                                      │
│ - Reverse proxy                                              │
│ - Routes traffic to temporal-web and engineapi              │
└────────────┬────────────────────────────────────────────────┘
             │
             ├─────────────────────────────────────────┐
             │                                         │
┌────────────▼─────────────┐           ┌──────────────▼──────────┐
│ temporal-web:1.15.0      │           │ temporal-server:1.22.4  │
│ - Web UI (Port 8233)     │           │ - Workflow engine       │
│                          │           │ - Port 7233             │
└──────────────────────────┘           └──────────┬──────────────┘
                                                  │
                    ┌─────────────────────────────┼─────────────┐
                    │                             │             │
     ┌──────────────▼────────────┐  ┌────────────▼──────────┐  │
     │ engineapi                 │  │ temporal-worker       │  │
     │ ghcr.io/synteraiq/engine │  │ ghcr.io/synteraiq/    │  │
     │ :main-9aa6606            │  │ worker:1.0.0          │  │
     │ - FastAPI (Port 5001)    │  │ - Python 3.11         │  │
     │ - Python 3.11            │  │ - Polls for tasks     │  │
     └──────────┬───────────────┘  └────────────┬──────────┘  │
                │                               │             │
    ┌───────────▼────────────────────┬──────────▼─────────────▼──┐
    │ postgres:15                    │ redis:7-alpine            │
    │ - Main database                │ - Cache                   │
    │ - Port 5432                    │ - Port 6379               │
    └────────────────────────────────┴───────────────────────────┘
```

---

## Production Services

### 1. **Temporal Worker**
```yaml
temporal-worker:
  image: ghcr.io/synteraiq/worker:1.0.0  # ← Pre-built Docker image
  container_name: synteraiq-temporal-worker
  environment:
    - API_HOST=engineapi:5001
    - TEMPORAL_HOST=temporal:7233
  depends_on:
    - temporal
  networks:
    - synteraiq
  restart: unless-stopped
```

**Python Version:** Defined in `Dockerfile.worker` → `FROM python:3.11-slim`

**Built From:**
```dockerfile
# Dockerfile.worker
FROM python:3.11-slim as builder    # Line 3
...
FROM python:3.11-slim as production  # Line 28
```

**Image Location:** `ghcr.io/synteraiq/worker:1.0.0`

---

## Where Python Version is Set for Production

### ✅ **Only 1 Place for Docker Production:**

**`Dockerfile.worker`** (Lines 3 & 28):
```dockerfile
FROM python:3.11-slim as builder
...
FROM python:3.11-slim as production
```

### **To Change Python Version in Production:**

1. Edit `Dockerfile.worker`:
   ```dockerfile
   FROM python:3.12-slim as builder    # Change both
   FROM python:3.12-slim as production # lines
   ```

2. Rebuild Docker image:
   ```bash
   docker build -f Dockerfile.worker -t ghcr.io/synteraiq/worker:1.1.0 .
   ```

3. Push to registry:
   ```bash
   docker push ghcr.io/synteraiq/worker:1.1.0
   ```

4. Update `prod/docker-compose.yml`:
   ```yaml
   temporal-worker:
     image: ghcr.io/synteraiq/worker:1.1.0  # Update version
   ```

5. Deploy:
   ```bash
   cd prod
   docker-compose pull temporal-worker
   docker-compose up -d temporal-worker
   ```

---

## Local Development vs Production

### **Local Development (Docker Compose)**
```bash
# Uses Docker Compose (builds image locally)
task dev                    # Starts worker + API gateway
task temporal:start         # Starts worker only
docker compose logs -f temporal-worker  # View logs

# Python version set by:
# - Dockerfile.worker: FROM python:3.11-slim
# - Built locally from source code
```

### **Production (Docker Compose)**
```bash
# Uses Docker Compose (pulls pre-built image)
docker compose pull temporal-worker  # Pull from GHCR
docker compose up -d temporal-worker # Start worker

# Python version set by:
# - Dockerfile.worker: FROM python:3.11-slim
# - Pre-built image from GitHub Actions CI/CD
```

**Key Difference**: Development builds locally, production pulls from GHCR. Otherwise identical.

---

## Deployment Process

### CI/CD Pipeline (GitHub Actions)

1. **Code Push to `main` branch**
2. **GitHub Actions builds Docker images:**
   ```yaml
   # .github/workflows/build.yml
   - name: Build worker image
     run: |
       docker build -f Dockerfile.worker \
         -t ghcr.io/synteraiq/worker:${{ github.sha }} \
         -t ghcr.io/synteraiq/worker:latest .
   ```

3. **Push images to GHCR:**
   ```bash
   docker push ghcr.io/synteraiq/worker:${{ github.sha }}
   docker push ghcr.io/synteraiq/worker:latest
   ```

4. **Production pulls and restarts:**
   ```bash
   cd /opt/synteraiq/prod
   docker-compose pull temporal-worker
   docker-compose up -d temporal-worker
   ```

---

## Environment Variables

### Worker Environment (Production)
```yaml
environment:
  - API_HOST=engineapi:5001           # FastAPI server
  - TEMPORAL_HOST=temporal:7233       # Temporal server
  - DATABASE_URL=postgresql://...     # Database connection
  - REDIS_URL=rediss://...            # Redis cache
  - OPENAI_API_KEY=sk-...             # AI features
  - PINECONE_API_KEY=...              # Vector DB
  - AWS_ACCESS_KEY_ID=...             # S3 storage
  - AWS_SECRET_ACCESS_KEY=...         # S3 storage
```

**Set in:** `prod/docker-compose.yml` or `.env` file

---

## Health Checks

### Worker Health Check
```dockerfile
HEALTHCHECK --interval=30s --timeout=10s --start-period=30s --retries=3 \
    CMD pgrep -f "python -m flow.temporal.worker" || exit 1
```

**Checks:** Worker process is running

### Monitoring
```bash
# Check worker health
docker ps --filter name=temporal-worker

# View worker logs
docker logs -f synteraiq-temporal-worker

# Check worker is processing tasks
docker exec synteraiq-temporal-worker ps aux | grep worker
```

---

## Scaling

### Horizontal Scaling (Multiple Workers)

Edit `prod/docker-compose.yml`:
```yaml
temporal-worker:
  image: ghcr.io/synteraiq/worker:1.0.0
  deploy:
    replicas: 3  # Run 3 worker instances
  environment:
    - API_HOST=engineapi:5001
    - TEMPORAL_HOST=temporal:7233
```

Or using Docker Compose v2:
```bash
docker-compose up -d --scale temporal-worker=3
```

**Temporal automatically load-balances** tasks across all workers polling the same task queue.

---

## Resource Limits

Add to `prod/docker-compose.yml`:
```yaml
temporal-worker:
  image: ghcr.io/synteraiq/worker:1.0.0
  deploy:
    resources:
      limits:
        cpus: '2.0'
        memory: 2G
      reservations:
        cpus: '0.5'
        memory: 512M
```

---

## Security

### Non-Root User
```dockerfile
# Dockerfile.worker (Lines 52-53)
RUN groupadd --gid 1001 appgroup && \
    useradd --uid 1001 --gid 1001 --no-create-home --shell /bin/bash appuser

# Line 87
USER appuser  # Worker runs as non-root
```

### Read-Only Filesystem (Optional)
```yaml
temporal-worker:
  image: ghcr.io/synteraiq/worker:1.0.0
  read_only: true
  tmpfs:
    - /tmp
    - /app/logs
```

---

## Troubleshooting

### Worker Not Starting
```bash
# Check logs
docker logs synteraiq-temporal-worker

# Common issues:
# 1. Can't connect to Temporal server
#    → Check TEMPORAL_HOST=temporal:7233
# 2. Can't connect to database
#    → Check DATABASE_URL
# 3. Missing dependencies
#    → Rebuild image with: docker build -f Dockerfile.worker .
```

### Python Version Mismatch
```bash
# Check Python version in container
docker exec synteraiq-temporal-worker python --version
# Should show: Python 3.11.x

# If wrong, rebuild image:
# 1. Edit Dockerfile.worker (change python:3.11-slim)
# 2. docker build -f Dockerfile.worker -t ghcr.io/synteraiq/worker:new .
# 3. Update docker-compose.yml image tag
# 4. docker-compose up -d temporal-worker
```

### Worker Not Processing Tasks
```bash
# Check worker is connected
docker exec synteraiq-temporal-worker ps aux

# Should show:
# python -m flow.temporal.worker

# Check Temporal connection
docker exec synteraiq-temporal-worker nc -zv temporal 7233
# Should show: temporal (7233) open
```

---

## Summary: Unified Docker Compose Approach

| Environment | Python Version Set By | Startup Method | Image Source |
|-------------|----------------------|----------------|--------------|
| **Local Dev** | `Dockerfile.worker` | Docker Compose (build locally) | Built from source |
| **Production** | `Dockerfile.worker` | Docker Compose (pull from GHCR) | Pre-built CI/CD |
| **CI/CD** | `Dockerfile.worker` | GitHub Actions | Builds & pushes to GHCR |

**Key Points:**
- ✅ **Single source of truth**: `Dockerfile.worker` for Python version
- ✅ **Consistent environment**: Same Docker setup in dev and prod
- ✅ **No bash scripts**: Everything uses Docker Compose
- ✅ **Easy commands**: `task dev` for development, `docker compose up` for production

**To Change Python Version:**
1. Edit `Dockerfile.worker`: Change `FROM python:3.11-slim` to desired version
2. Local dev: Rebuild with `docker compose build temporal-worker`
3. Production: CI/CD rebuilds automatically on merge to main

```dockerfile
# Dockerfile.worker (Lines 3, 28) - ONLY place to set Python version
FROM python:3.11-slim as builder
...
FROM python:3.11-slim as production
```
