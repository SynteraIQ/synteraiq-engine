# Approval System Integration Checklist

## ✅ Completed Components

1. **Core Approval Agent** (`flow/agents/approval.py`)
   - Strategy pattern with Auto, Manual, and Hybrid modes
   - Clean single-file implementation
   - Returns PENDING status for manual approvals

2. **Database Models** (`flow/core/entities/approval.py`)
   - ApprovalRequest table for storing approval requests
   - WorkflowExecution table for tracking paused workflows

3. **Repository Layer** (`flow/core/repositories/approval_repository.py`)
   - ApprovalRepository for database operations
   - WorkflowExecutionRepository for workflow state

4. **Polling Service** (`flow/core/services/approval_polling_service.py`)
   - Background service that polls for completed approvals
   - Configurable intervals and batch processing
   - Timeout detection and escalation

5. **Workflow Resumption** (`flow/core/workflow_resumption.py`)
   - Handles resuming paused workflows after approval
   - Reconstructs workflow state from database

6. **API Endpoints** (`api_gateway/routers/workflow/approval_router.py`)
   - REST endpoints for managing approvals
   - Decision submission endpoint
   - Webhook support for external systems

7. **Background Tasks** (`flow/core/background_tasks.py`)
   - FastAPI lifespan management
   - Starts/stops polling service with app

8. **Enhanced Executor** (`flow/core/executor_enhanced.py`)
   - Handles PENDING status properly
   - Pauses and resumes workflows

## 🔧 Integration Steps Required

### 1. Database Setup
```bash
# Create the approval tables
alembic upgrade head

# Or run the migration directly
./venv/bin/alembic revision --autogenerate -m "Add approval tables"
./venv/bin/alembic upgrade head
```

### 2. FastAPI Application Setup
```python
# In main.py or app initialization
from fastapi import FastAPI
from flow.core.approval_integration import integrate_approval_system

app = FastAPI()

# Add this during app initialization
@app.on_event("startup")
async def startup():
    await integrate_approval_system(
        app,
        database_url="postgresql+asyncpg://user:pass@localhost/db"
    )
```

### 3. Update Workflow Executor Usage
```python
# When executing workflows with approvals
from flow.core.executor_enhanced import execute_workflow_with_pause
from flow.core.approval_integration import setup_workflow_with_approval

# Setup workflow with DB-backed approvals
workflow = await setup_workflow_with_approval(workflow_def, session)

# Execute with pause support
workflow_run, context, state = await execute_workflow_with_pause(
    workflow=workflow,
    context={"amount": 10000, "currency": "USD"}
)

if state == "paused":
    print("Workflow paused, waiting for approval")
```

### 4. Environment Variables
```bash
# Add to .env file
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/synteraiq
APPROVAL_POLL_INTERVAL=5
APPROVAL_BATCH_SIZE=100
APPROVAL_TIMEOUT_CHECK=60
APPROVAL_ENABLE_METRICS=true
```

### 5. Register Integrated Approval Agent
```python
# In workflow initialization
from flow.core.approval_integration import create_integrated_approval_agent
from flow.core.registry import agent_registry

async with get_async_session() as session:
    # Create integrated agent with DB support
    integrated_agent = create_integrated_approval_agent(session)
    
    # Register it
    agent_registry.register("approval", lambda: integrated_agent, override=True)
```

## 📋 Testing Checklist

- [ ] Database tables created successfully
- [ ] Approval requests saved to database
- [ ] Polling service picks up completed approvals
- [ ] Workflows pause on PENDING status
- [ ] Workflows resume after approval
- [ ] API endpoints work correctly
- [ ] Timeout handling works
- [ ] Escalation paths work

## 🚀 Quick Start Integration

```python
# Minimal integration example
from fastapi import FastAPI
from flow.core.background_tasks import setup_background_tasks
from api_gateway.routers.workflow import approval_router

app = FastAPI()

# Setup background polling
setup_background_tasks(app)

# Add approval endpoints
app.include_router(approval_router.router, prefix="/api/v1")

# That's it! The system will:
# 1. Start polling service on app startup
# 2. Expose approval management endpoints
# 3. Handle approval decisions automatically
```

## 📊 Monitoring

Access monitoring endpoints:
- Health: `GET /api/v1/workflow/monitoring/health`
- Metrics: `GET /api/v1/workflow/monitoring/metrics`
- Dashboard: `GET /api/v1/workflow/monitoring/dashboard`

## 🔍 Troubleshooting

1. **Approvals not being picked up**
   - Check polling service is running: `/api/v1/workflow/polling/health`
   - Check database connectivity
   - Verify APPROVAL_POLL_INTERVAL is reasonable (5-30 seconds)

2. **Workflows not resuming**
   - Check approval status in database
   - Verify workflow execution state is "paused"
   - Check logs for resumption errors

3. **Database errors**
   - Ensure tables are created (run migrations)
   - Check DATABASE_URL is correct
   - Verify database permissions

## 📝 Notes

- The system is designed to be resilient - polling continues even if some approvals fail
- Approvals have configurable timeouts and escalation paths
- The polling service can run as a separate process if needed
- All components are optional - you can use just the approval agent without DB if needed