# Temporal Workflow Setup Guide

## What Was Fixed

### 1. **Removed MockTemporalClient** ✅
- **File:** `flow/temporal/client.py`
- **Issue:** Mock client was hiding failures and silently not executing workflows
- **Fix:** Removed mock client completely - system now fails loudly when Temporal isn't running
- **Why:** Silent failures are dangerous. If workflows are critical, Temporal must be running.

### 2. **Temporal Dynamic Config** ✅
- **File:** `dynamicconfig/development-sql.yaml`
- **Issue:** Temporal server was crashing due to missing config file
- **Fix:** Created development config with sensible defaults

### 3. **Worker Task Command** ✅
- **File:** `Taskfile.yml`
- **Addition:** Added `task worker` command to start Temporal worker
- **Usage:** Run in separate terminal from API server

### 4. **Worker Activity Registration** ✅
- **File:** `flow/temporal/worker.py`
- **Issue:** Referenced non-existent activities
- **Fix:** Only register activities that exist, commented TODO for missing ones

### 5. **Removed Silent Error Handling** ✅
- **Files:**
  - `core_platform/services/workflow/execution/execution_service.py`
  - `flow/workflow_execution_engine.py`
- **Issue:** Catching Temporal connection errors and continuing silently
- **Fix:** Removed try/catch - now raises RuntimeError immediately if Temporal unavailable
- **Result:** **Clear, loud failures** instead of silent workflow non-execution

---

## Current Status

### ✅ Working:
- ✅ Temporal server running and **healthy**
- ✅ Temporal Web UI running on http://localhost:8233
- ✅ Worker code ready to run
- ✅ System **fails fast** when Temporal isn't available (no more silent failures)

### 🔜 Next Step:
- Start Temporal worker with `task worker`

---

## How to Start Full Temporal Environment

### **Terminal 1: Start Temporal Server**

```bash
# Ensure Temporal is running
docker ps | grep temporal-server

# If not healthy, wait 30-60 seconds for startup
# You can monitor logs:
docker logs -f temporal-server
```

### **Terminal 2: Start API Server**

```bash
cd /Users/sudha/GMR/CapEX/synteraiq-engine
task dev
```

### **Terminal 3: Start Temporal Worker**

```bash
cd /Users/sudha/GMR/CapEX/synteraiq-engine
task worker
```

Expected output:
```
🔄 Starting Temporal Worker...
   This executes workflows submitted to Temporal

📡 Task Queue: workflow-queue
🏢 Temporal Server: localhost:7233

INFO - Connected to Temporal at localhost:7233 (namespace: default)
INFO - Starting Temporal worker on task queue: workflow-queue
INFO - Worker started successfully
```

---

## Verifying Temporal is Running

### Check Container Status
```bash
docker ps | grep temporal
```

Should show:
- `temporal-server` - Status: `Up X seconds (healthy)`
- `synteraiq_temporal_web` - Status: `Up X hours`

### Check Temporal Health
```bash
# From inside container
docker exec temporal-server tctl cluster health

# Should return: SERVING
```

### Access Temporal Web UI
Open browser: http://localhost:8233

You should see the Temporal Web UI showing:
- Namespaces (default namespace visible)
- No workflows running yet (until you submit some)

---

## Understanding the Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                   Your Application Flow                      │
└─────────────────────────────────────────────────────────────┘

1. User Action (e.g., Submit CapEx Proposal for Approval)
   │
   ↓
2. API Router (api_gateway/routers/finance/capex/approval.py)
   │
   ↓
3. Service Layer (core_platform/services/workflow/execution/submission_service.py)
   │
   ├─> Creates WorkflowRun in database
   ├─> Creates StepRun entities
   └─> Submits workflow to Temporal
   │
   ↓
4. Temporal Client (flow/temporal/client.py)
   │
   └─> Sends workflow to Temporal Server
   │
   ↓
5. Temporal Server (Docker: temporal-server)
   │
   └─> Queues workflow on task queue
   │
   ↓
6. Temporal Worker (flow/temporal/worker.py) ← YOU NEED TO START THIS
   │
   ├─> Polls Temporal Server for work
   ├─> Executes ConductorWorkflow code
   ├─> Calls activities (run_step_activity, etc.)
   └─> Updates database via persistence activities
   │
   ↓
7. Workflow Waits for Human Actions
   │
   ├─> User approves via API: POST /api/workflow/steps/{step_id}/approve
   ├─> API sends signal to Temporal: client.signal("approval_decision")
   └─> Workflow continues based on decision
```

---

## Why You Need All Three Terminals

| Terminal | Process | Purpose |
|----------|---------|---------|
| **Docker** | Temporal Server | Orchestration engine (stores workflow state) |
| **Terminal 1** | API Server | Handles HTTP requests, submits workflows |
| **Terminal 2** | Temporal Worker | **EXECUTES** workflow code and activities |

**Without the worker running:**
- ✅ Workflows can be submitted
- ✅ Database records created
- ❌ **Workflows never actually run**
- ❌ No step execution
- ❌ No approvals processed

---

## Troubleshooting

### Worker Can't Connect to Temporal

**Error:** `Failed to connect to Temporal: Connection refused`

**Solution:**
```bash
# Check if Temporal server is healthy
docker ps | grep temporal-server

# Should show (healthy), not (unhealthy) or (health: starting)

# If unhealthy, check logs:
docker logs temporal-server --tail 50

# Restart if needed:
docker restart temporal-server
sleep 30  # Wait for startup
```

### Workflows Not Executing

**Symptoms:**
- Proposals submitted successfully
- Database shows workflow_run and step_runs created
- But nothing happens (no approvals, no progression)

**Cause:** Worker not running

**Solution:**
```bash
# In a new terminal:
task worker

# Should see:
# INFO - Worker started successfully
# INFO - Polling for tasks...
```

### Port Already in Use

**Error:** `Bind for 0.0.0.0:7233 failed: port is already allocated`

**Solution:**
```bash
# Check what's using port 7233
lsof -i :7233

# Stop old Temporal if running
docker stop temporal-server
docker rm temporal-server

# Restart
docker compose up -d temporal
```

---

## Testing Workflow Execution

### 1. Start All Services
```bash
# Terminal 1: API Server
task dev

# Terminal 2: Worker
task worker
```

### 2. Submit a Test Workflow

Via API docs: http://localhost:8000/docs

Or via curl:
```bash
curl -X POST "http://localhost:8000/api/finance/capex/proposals/{proposal_id}/submit" \
  -H "Authorization: Bearer YOUR_TOKEN"
```

### 3. Monitor Workflow

**In Worker Terminal:**
You'll see logs like:
```
INFO - [StepWorkflow] Executing step approval_gm
INFO - [Execution] Starting step 'GM Approval'
```

**In Temporal Web UI:**
- Go to http://localhost:8233
- Click "Workflows"
- See your workflow running
- Click to see execution history

**In Database:**
```sql
SELECT * FROM workflow_runs WHERE id = 'workflow-run-id';
SELECT * FROM step_runs WHERE workflow_run_id = 'workflow-run-id';
```

---

## Next Steps

1. **Start Temporal** (if not running):
   ```bash
   docker compose up -d temporal
   ```

2. **Wait for healthy status** (~30-60 seconds):
   ```bash
   watch -n 2 "docker ps | grep temporal"
   # Wait until you see (healthy)
   ```

3. **Start Worker**:
   ```bash
   task worker
   ```

4. **Start API Server** (in different terminal):
   ```bash
   task dev
   ```

5. **Submit a workflow and watch it execute!**

---

## For Production

In production, you'd run the worker as a service:

**Docker Compose:**
```yaml
temporal-worker:
  build:
    context: .
    dockerfile: Dockerfile.worker
  command: python -m flow.temporal.worker
  environment:
    - TEMPORAL_HOST=temporal:7233
    - DATABASE_URL=postgresql://...
  depends_on:
    - temporal
  restart: always
  deploy:
    replicas: 3  # Multiple workers for high availability
```

**Kubernetes:**
```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: temporal-worker
spec:
  replicas: 3
  template:
    spec:
      containers:
      - name: worker
        command: ["python", "-m", "flow.temporal.worker"]
```

---

## Summary

**Fixed:**
- ✅ Mock client error
- ✅ Temporal config issue
- ✅ Worker registration
- ✅ Task commands

**To Use Workflows:**
- ✅ Temporal server must be healthy
- ✅ Worker must be running
- ✅ API server running

**Important Change:**
The system now **requires Temporal to be running**. There is no mock/fallback mode.

**Why?**
- Silent failures are worse than loud failures
- If workflows don't execute, you should know immediately
- Mock mode gave false confidence that workflows were working

**What happens if Temporal isn't running:**
```python
RuntimeError: Cannot connect to Temporal server at localhost:7233.
Workflows require Temporal to be running.
Start Temporal with: docker compose up -d temporal
```

**This is a good thing!** Fail fast, fix immediately.
