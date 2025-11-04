# Workflow Recovery Guide

**Status:** ✅ Implemented
**Date:** 2025-11-04
**Priority:** Critical

---

## Overview

The Workflow Recovery System automatically detects and recovers proposals stuck in intermediate states due to workflow failures or timeouts.

**Key Features:**
- ✅ Automatic recovery via scheduled job
- ✅ Manual admin unlock endpoint
- ✅ Lock timeout mechanism (5 minutes)
- ✅ Clean architecture (no direct DB access)
- ✅ Audit trail for all recoveries

---

## How It Works

### Submission Flow with Lock Timeout

```
1. User submits proposal
   ├─> Status: draft → 'submitted'
   ├─> is_locked: True
   ├─> lock_timeout: now + 5 minutes
   └─> workflow_state.awaiting_executor: True

2. Temporal workflow starts
   ├─> If fails: Transaction rolled back
   └─> If succeeds: Workflow queued

3. Temporal executor picks up workflow
   ├─> First activity executes
   └─> Updates proposal:
       ├─> Status: 'submitted' → 'pending_approval'
       ├─> lock_timeout: NULL (cleared - workflow healthy)
       └─> workflow_state.awaiting_executor: False

[If workflow never starts or fails before first activity]
4. Recovery job runs (every 1-5 minutes)
   ├─> Finds proposals with lock_timeout < now
   ├─> Checks workflow status
   └─> If failed/timeout:
       ├─> Status: 'submitted' → 'draft'
       ├─> is_locked: False
       ├─> workflow_state.recovery: 'auto_unlocked'
       └─> User can resubmit
```

---

## Components

### 1. WorkflowRecoveryService

**Location:** `core_platform/services/finance/capex/workflow/workflow_recovery_service.py`

**Methods:**
- `recover_stuck_workflows()` - Automatic recovery (scheduled job)
- `force_unlock_proposal()` - Manual admin unlock

**Clean Architecture:**
- Uses `CapExProposalRepository` (no direct DB access)
- Uses `WorkflowRunRepository`
- Follows service patterns
- Proper error handling

### 2. Repository Method

**Location:** `core_platform/repositories/finance/capex/proposal/capex_proposal.py`

**Method:** `find_stuck_proposals(max_results=100)`

**Query:**
```sql
SELECT * FROM capex_proposals
WHERE status = 'submitted'
  AND is_locked = TRUE
  AND lock_timeout < NOW()
  AND deleted_at IS NULL
LIMIT 100;
```

### 3. Manual Unlock API

**Endpoint:** `POST /api/v1/playbooks/capex/proposals/{id}/unlock`

**Permission:** `capex.proposal.admin` (admin only)

**Request Body:**
```json
{
  "reason": "Workflow failed due to Temporal downtime"
}
```

**Response:**
```json
{
  "success": true,
  "data": {
    "proposal_id": "uuid",
    "proposal_no": "CAPEX-202511041234",
    "old_status": "submitted",
    "new_status": "draft",
    "was_locked": true
  },
  "message": "Proposal CAPEX-202511041234 unlocked successfully"
}
```

---

## Setup Scheduled Recovery Job

You have multiple options for running the recovery job:

### Option A: Celery Beat (Recommended)

**File:** `core_platform/tasks/workflow_recovery.py` (create)

```python
"""
Celery task for workflow recovery.
"""
from celery import shared_task
from core_platform.db.async_session import get_async_session
from core_platform.services.finance.capex.workflow import WorkflowRecoveryService
import asyncio
import logging

logger = logging.getLogger(__name__)

@shared_task(name="recover_stuck_workflows")
def recover_stuck_workflows_task():
    """
    Celery task to recover stuck workflows.

    Runs every 5 minutes via Celery Beat.
    """
    logger.info("Starting workflow recovery task...")

    async def run_recovery():
        async for session in get_async_session():
            service = WorkflowRecoveryService(session)
            result = await service.recover_stuck_workflows(max_recoveries=100)

            logger.info(
                f"Recovery complete: "
                f"stuck={result.data.get('stuck_count', 0)}, "
                f"recovered={result.data.get('recovered_count', 0)}, "
                f"extended={result.data.get('extended_count', 0)}"
            )

            return result

    # Run async function
    loop = asyncio.get_event_loop()
    result = loop.run_until_complete(run_recovery())

    return {
        "success": result.success,
        "stuck_count": result.data.get('stuck_count', 0),
        "recovered_count": result.data.get('recovered_count', 0)
    }
```

**Celery Beat Schedule:** `celeryconfig.py`

```python
from celery.schedules import crontab

beat_schedule = {
    'recover-stuck-workflows': {
        'task': 'recover_stuck_workflows',
        'schedule': crontab(minute='*/5'),  # Every 5 minutes
        'options': {
            'expires': 240,  # Task expires after 4 minutes
        }
    },
}
```

**Start Celery:**
```bash
# Worker
celery -A core_platform worker --loglevel=info

# Beat scheduler
celery -A core_platform beat --loglevel=info
```

---

### Option B: Temporal Cron Workflow

**File:** `flow/temporal/workflows/recovery_workflow.py` (create)

```python
"""
Temporal workflow for scheduled recovery.
"""
from datetime import timedelta
from temporalio import workflow
from temporalio.common import RetryPolicy

@workflow.defn
class WorkflowRecoveryWorkflow:
    """
    Scheduled workflow to recover stuck proposals.
    """

    @workflow.run
    async def run(self) -> dict:
        """Run recovery check."""

        result = await workflow.execute_activity(
            "recover_stuck_workflows_activity",
            start_to_close_timeout=timedelta(minutes=2)
        )

        workflow.logger.info(
            f"Recovery complete: recovered={result.get('recovered_count', 0)}"
        )

        return result
```

**Activity:** `flow/temporal/activities/workflow_recovery.py` (create)

```python
"""
Temporal activity for workflow recovery.
"""
from temporalio import activity
from core_platform.db.async_session import get_async_session
from core_platform.services.finance.capex.workflow import WorkflowRecoveryService
import logging

logger = logging.getLogger(__name__)

@activity.defn(name="recover_stuck_workflows_activity")
async def recover_stuck_workflows_activity() -> dict:
    """
    Activity to recover stuck workflows.
    """
    async for session in get_async_session():
        service = WorkflowRecoveryService(session)
        result = await service.recover_stuck_workflows(max_recoveries=100)

        return {
            "success": result.success,
            "stuck_count": result.data.get('stuck_count', 0),
            "recovered_count": result.data.get('recovered_count', 0),
            "extended_count": result.data.get('extended_count', 0)
        }
```

**Start Workflow with Cron:**
```python
# In your Temporal client setup
await client.start_workflow(
    WorkflowRecoveryWorkflow.run,
    id="workflow-recovery-cron",
    task_queue="admin-queue",
    cron_schedule="*/5 * * * *"  # Every 5 minutes
)
```

---

### Option C: Simple Cron Job (Quickest)

**File:** `scripts/recover_workflows.py` (create)

```python
#!/usr/bin/env python3
"""
Simple script to recover stuck workflows.
Run via cron: */5 * * * * /path/to/scripts/recover_workflows.py
"""
import asyncio
import sys
import logging
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from core_platform.db.async_session import get_async_session
from core_platform.services.finance.capex.workflow import WorkflowRecoveryService

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def main():
    """Run recovery."""
    logger.info("Starting workflow recovery...")

    async for session in get_async_session():
        service = WorkflowRecoveryService(session)
        result = await service.recover_stuck_workflows(max_recoveries=100)

        logger.info(
            f"Recovery complete: "
            f"stuck={result.data.get('stuck_count', 0)}, "
            f"recovered={result.data.get('recovered_count', 0)}"
        )

        return result

if __name__ == "__main__":
    asyncio.run(main())
```

**Crontab:**
```bash
# Run every 5 minutes
*/5 * * * * cd /path/to/synteraiq-engine && /path/to/venv/bin/python scripts/recover_workflows.py >> /var/log/workflow-recovery.log 2>&1
```

---

## Monitoring

### Metrics to Track

1. **Stuck Proposal Count** (`stuck_count`)
   - Alert if > 10 for sustained period

2. **Recovery Count** (`recovered_count`)
   - Normal: 0-5 per run
   - High: > 10 (investigate Temporal health)

3. **Extended Timeout Count** (`extended_count`)
   - Normal: 0-2 per run
   - High: > 5 (Temporal slow, investigate)

### Logs to Monitor

```bash
# Check recovery logs
grep "workflow recovery" /var/log/app.log

# Check auto-unlocked proposals
grep "Auto-unlocked stuck proposal" /var/log/app.log

# Check manual unlocks
grep "Manually unlocked proposal" /var/log/app.log
```

### Prometheus Metrics (Optional)

```python
from prometheus_client import Counter, Gauge

workflow_recoveries = Counter(
    'workflow_recoveries_total',
    'Total workflow recoveries',
    ['recovery_type']  # auto, manual
)

stuck_workflows_gauge = Gauge(
    'stuck_workflows_current',
    'Current number of stuck workflows'
)
```

---

## Operational Procedures

### Daily Health Check

```bash
# 1. Check for stuck proposals
psql -U postgres -d synteraiq -c "
SELECT COUNT(*) as stuck_count
FROM capex_proposals
WHERE status = 'submitted'
  AND is_locked = TRUE
  AND lock_timeout < NOW();
"

# 2. Review recovery logs
tail -n 100 /var/log/workflow-recovery.log

# 3. Check Temporal health
temporal workflow list --status Running
```

### Manual Unlock Procedure

1. **Identify stuck proposal:**
   ```sql
   SELECT id, proposal_no, status, locked_at, lock_timeout,
          workflow_run_id, workflow_state
   FROM capex_proposals
   WHERE status = 'submitted'
     AND is_locked = TRUE
     AND lock_timeout < NOW();
   ```

2. **Check workflow run status:**
   ```sql
   SELECT id, status, started_at, completed_at
   FROM workflow_runs
   WHERE id = '<workflow_run_id>';
   ```

3. **Check Temporal workflow status:**
   ```bash
   temporal workflow describe --workflow-id <temporal_workflow_id>
   ```

4. **Unlock via API:**
   ```bash
   curl -X POST http://api.synteraiq.com/api/v1/playbooks/capex/proposals/{id}/unlock \
     -H "Authorization: Bearer <admin_token>" \
     -H "Content-Type: application/json" \
     -d '{"reason": "Workflow failed due to Temporal downtime on 2025-11-04"}'
   ```

---

## Troubleshooting

### Issue: Recovery job not running

**Diagnosis:**
```bash
# Check Celery
celery -A core_platform inspect active

# Check cron
crontab -l
grep CRON /var/log/syslog
```

**Fix:**
- Restart Celery Beat
- Check cron permissions
- Verify Python path in cron

---

### Issue: Proposals stuck even after recovery

**Diagnosis:**
```sql
-- Check proposal workflow state
SELECT workflow_state
FROM capex_proposals
WHERE id = '<proposal_id>';

-- Check workflow run
SELECT * FROM workflow_runs
WHERE id = '<workflow_run_id>';
```

**Fix:**
- Manual unlock via API
- Check Temporal workflow status
- Investigate workflow definition errors

---

### Issue: Too many stuck proposals

**Diagnosis:**
- Temporal server down
- Temporal queue backed up
- Workflow definition errors
- Resource constraints

**Fix:**
1. Check Temporal server health
2. Scale Temporal workers
3. Review workflow definitions
4. Check database connections

---

## Security Considerations

1. **Admin Permission Required**
   - Manual unlock requires `capex.proposal.admin`
   - Audit all manual unlocks

2. **Audit Trail**
   - All recoveries logged to `proposal.workflow_state`
   - Includes timestamp, reason, actor

3. **Rate Limiting**
   - Recovery job limited to 100 proposals per run
   - Prevents runaway queries

4. **Idempotency**
   - Safe to run recovery multiple times
   - Checks current state before action

---

## Future Enhancements

1. **Notification on Recovery**
   - Email/Slack alert when proposals auto-unlocked
   - Notify proposal owner

2. **Dashboard**
   - Admin UI to view stuck proposals
   - One-click unlock from UI

3. **Workflow Health Metrics**
   - Track workflow failure rate
   - Identify problematic workflow definitions

4. **Automatic Retry**
   - Optionally auto-resubmit recovered proposals
   - Configurable retry limit

---

## References

- **CAPEX_WORKFLOW_TEMPORAL_ISSUES.md** - Issue 2.1 (Proposal Status Race)
- **WORKFLOW_REFACTORING_PLAN.md** - Architecture
- **Temporal Best Practices:** https://docs.temporal.io/
- **Celery Best Practices:** https://docs.celeryproject.org/

---

**Implemented:** 2025-11-04
**Next Review:** 2025-12-04

