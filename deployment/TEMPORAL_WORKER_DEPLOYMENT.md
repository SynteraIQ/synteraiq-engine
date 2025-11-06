# Temporal Worker Deployment Guide

## Overview
The Temporal Worker is a critical component that executes workflow tasks. It must run continuously and restart automatically on failure.

**IMPORTANT**: Both local development and production use **Docker Compose** for consistency.

## Architecture
```
┌─────────────────────────────────────────────────────────┐
│ Temporal Server (localhost:7233 or cloud)              │
└─────────────────────┬───────────────────────────────────┘
                      │
                      │ gRPC Connection
                      │
┌─────────────────────▼───────────────────────────────────┐
│ Temporal Worker (Docker Container)                      │
│ - Polls for workflow/activity tasks                     │
│ - Executes Python code (workflows & activities)         │
│ - Reports results back to server                        │
│ - Python 3.11 from Dockerfile.worker                    │
└─────────────────────────────────────────────────────────┘
```

---

## Development Setup (Docker Compose)

### Start Worker with API Gateway
```bash
task dev
# Starts:
# - PostgreSQL, Temporal Server, Redis (Docker)
# - Temporal Worker (Docker)
# - API Gateway (local venv for hot reload)
```

### Start Worker Only
```bash
task temporal:start
# Starts only the Temporal worker in Docker
```

### View Logs
```bash
task temporal:logs
# Or directly:
docker compose logs -f temporal-worker
```

### Stop Worker
```bash
# Ctrl+C (if running task dev)
# Or manually:
docker compose stop temporal-worker
```

---

## Production Deployment (Docker Compose)

### Prerequisites
1. **Docker** and **Docker Compose** installed
2. **Temporal Server** accessible (self-hosted or Temporal Cloud)
3. **Database** (PostgreSQL) accessible
4. **Pre-built worker image** from GitHub Container Registry

### Production Setup

#### 1. Deploy Docker Compose Configuration
```bash
# Copy production docker-compose to server
sudo mkdir -p /opt/synteraiq
sudo cp -r prod/ /opt/synteraiq/
cd /opt/synteraiq/prod
```

#### 2. Configure Environment
```bash
# Create .env file
sudo nano /opt/synteraiq/prod/.env
```

Add:
```ini
DATABASE_URL=postgresql://user:pass@postgres:5432/synteraiq_engine
TEMPORAL_HOST=temporal:7233
TEMPORAL_NAMESPACE=default
TEMPORAL_TASK_QUEUE=workflow-execution-queue
API_HOST=engineapi:5001
```

#### 3. Pull Pre-built Images
```bash
# Login to GitHub Container Registry
echo $GITHUB_TOKEN | docker login ghcr.io -u USERNAME --password-stdin

# Pull latest worker image
docker compose pull temporal-worker
```

#### 4. Start Worker
```bash
# Start worker (and dependencies)
docker compose up -d temporal-worker

# Verify worker is running
docker compose ps
```

#### 5. Monitor
```bash
# Check status
docker compose ps temporal-worker

# View logs
docker compose logs -f temporal-worker

# Restart if needed
docker compose restart temporal-worker

# Check health
docker inspect synteraiq-temporal-worker --format='{{.State.Health.Status}}'
```

---

## Monitoring & Troubleshooting

### Health Checks
```bash
# Check if worker is connected to Temporal
temporal workflow list --limit 1

# Check worker identity
ps aux | grep temporal.worker
```

### Common Issues

#### 1. Worker Not Starting
```bash
# Check worker status
docker compose ps temporal-worker

# View logs
docker compose logs temporal-worker

# Rebuild if needed
docker compose build temporal-worker
docker compose up -d temporal-worker
```

#### 2. Connection Refused
```bash
# Check Temporal server
temporal workflow list

# Check network
telnet localhost 7233
```

#### 3. Database Connection Errors
```bash
# Test database connection
psql $DATABASE_URL

# Check environment variables
env | grep DATABASE_URL
```

#### 4. Worker Not Processing Tasks
```bash
# Check worker logs for errors
docker compose logs temporal-worker | grep ERROR

# Check worker is running
docker compose ps temporal-worker

# Verify task queue matches
# workflow_submission_service.py: task_queue="workflow-execution-queue"
# worker.py: task_queue="workflow-execution-queue"

# Restart worker
docker compose restart temporal-worker
```

---

## Production Checklist

- [ ] Docker and Docker Compose installed
- [ ] Pre-built worker image pulled from GHCR
- [ ] Environment variables configured (.env file or docker-compose.yml)
- [ ] Database accessible from worker container
- [ ] Temporal Server accessible from worker container
- [ ] Docker restart policy configured (`restart: unless-stopped`)
- [ ] Logging configured (Docker logs or external logging driver)
- [ ] Monitoring alerts set up (Docker health checks, container metrics)
- [ ] Resource limits set (CPU, memory in docker-compose.yml)
- [ ] Security hardening (non-root user in Dockerfile, network isolation)

---

## Scaling

### Multiple Workers
To increase throughput, run multiple worker instances:

```bash
# Using Docker Compose scale
docker compose up -d --scale temporal-worker=3

# Or edit docker-compose.yml:
services:
  temporal-worker:
    deploy:
      replicas: 3

# All workers poll same task queue - Temporal load balances automatically
```

### Task Queue Strategy
```python
# Separate queues by workload type
FAST_QUEUE = "workflow-execution-fast"    # < 5s tasks
STANDARD_QUEUE = "workflow-execution"      # 5-60s tasks
SLOW_QUEUE = "workflow-execution-slow"     # 1-10min tasks

# Run dedicated workers per queue
# worker-fast: handles FAST_QUEUE only
# worker-standard: handles STANDARD_QUEUE only
# worker-slow: handles SLOW_QUEUE only
```

---

## Key Benefits of Docker Compose Approach

### Consistency
✅ **Same setup for dev and prod** - No more "works on my machine"
✅ **No Python version management** - Dockerfile specifies exact version
✅ **No manual dependency installation** - Docker image has everything

### Simplicity
✅ **One command to start**: `task dev` or `docker compose up`
✅ **Easy troubleshooting**: `docker compose logs -f temporal-worker`
✅ **Clean isolation**: Worker runs in container, doesn't affect host

### Scalability
✅ **Easy to scale**: `docker compose up -d --scale temporal-worker=3`
✅ **Resource limits**: Configure CPU/memory in docker-compose.yml
✅ **Production-ready**: Same Docker image from GHCR in all environments
