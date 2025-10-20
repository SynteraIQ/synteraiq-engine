# Querying Audit Events Guide

**How to query and analyze audit events from PostgreSQL**

## Overview

All audit events are stored in the `audit_events` table in PostgreSQL. This guide shows you how to query events for:
- Compliance reports
- Admin dashboards
- Debugging issues
- User activity tracking
- Entity history reconstruction

## Quick Start

```python
from core_platform.repositories.audit import EventStoreRepository
from uuid import UUID

# In your service or script
event_repo = EventStoreRepository(session)

# Get all events for a workspace
events = await event_repo.get_entity_events("workspace", workspace_id)

# Get recent account activity
events = await event_repo.get_events_by_account(account_id, limit=100)

# Count workspace changes
count = await event_repo.count_entity_events("workspace", workspace_id)
```

## EventStoreRepository API

### Get Event by ID

```python
async def get_event_by_id(event_id: UUID) -> Optional[AuditEvent]
```

Retrieve a specific event by its ID.

**Example:**
```python
event = await event_repo.get_event_by_id(event_id)
if event:
    print(f"Event: {event.event_type}")
    print(f"Entity: {event.entity_type}:{event.entity_id}")
    print(f"Payload: {event.payload}")
```

### Get Entity Events

```python
async def get_entity_events(
    entity_type: str,
    entity_id: UUID,
    limit: Optional[int] = None,
    offset: int = 0
) -> List[AuditEvent]
```

Get all events for a specific entity, ordered by timestamp DESC (newest first).

**Example:**
```python
# Get complete workspace history
events = await event_repo.get_entity_events("workspace", workspace_id)

for event in events:
    print(f"{event.timestamp}: {event.event_type}")

# Paginated results
page_1 = await event_repo.get_entity_events("workspace", workspace_id, limit=20, offset=0)
page_2 = await event_repo.get_entity_events("workspace", workspace_id, limit=20, offset=20)
```

**Use cases:**
- Show workspace history timeline
- Audit trail for compliance
- Debug: "What happened to this entity?"
- Reconstruct entity state at any point in time

### Get Events by Account

```python
async def get_events_by_account(
    account_id: UUID,
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None,
    event_types: Optional[List[str]] = None,
    limit: int = 100,
    offset: int = 0
) -> List[AuditEvent]
```

Query events for an account with flexible filtering.

**Example:**
```python
from datetime import datetime, timezone, timedelta

# Recent activity (last 7 days)
recent = await event_repo.get_events_by_account(
    account_id,
    start_time=datetime.now(timezone.utc) - timedelta(days=7),
    limit=100
)

# Specific event types
workspace_events = await event_repo.get_events_by_account(
    account_id,
    event_types=["workspace.created", "workspace.updated", "workspace.deleted"]
)

# Date range with pagination
events = await event_repo.get_events_by_account(
    account_id,
    start_time=datetime(2025, 1, 1, tzinfo=timezone.utc),
    end_time=datetime(2025, 1, 31, tzinfo=timezone.utc),
    limit=50,
    offset=100  # Page 3 (50 per page)
)
```

**Use cases:**
- Activity feed / timeline
- Compliance reports for account
- Security audits
- Usage analytics

### Count Entity Events

```python
async def count_entity_events(
    entity_type: str,
    entity_id: UUID
) -> int
```

Count total events for an entity.

**Example:**
```python
# How many times was this workspace modified?
count = await event_repo.count_entity_events("workspace", workspace_id)
print(f"Workspace has {count} historical events")

# Check if entity has any history
has_history = await event_repo.count_entity_events("workspace", workspace_id) > 0
```

## Common Query Patterns

### Pattern 1: Entity Timeline

Show complete history of an entity with formatted output.

```python
async def get_entity_timeline(entity_type: str, entity_id: UUID):
    """Get formatted timeline for entity."""
    events = await event_repo.get_entity_events(entity_type, entity_id)

    timeline = []
    for event in events:
        timeline.append({
            "timestamp": event.timestamp.isoformat(),
            "action": event.event_type.split('.')[-1],  # "created", "updated"
            "actor": str(event.actor_id) if event.actor_id else "System",
            "changes": event.payload
        })

    return timeline

# Usage
timeline = await get_entity_timeline("workspace", workspace_id)
for entry in timeline:
    print(f"{entry['timestamp']}: {entry['action']} by {entry['actor']}")
```

### Pattern 2: User Activity Report

Get all actions performed by a specific user.

```python
async def get_user_activity(account_id: UUID, user_id: UUID, days: int = 30):
    """Get all actions by a user in last N days."""
    start_time = datetime.now(timezone.utc) - timedelta(days=days)

    # Get all events for account
    all_events = await event_repo.get_events_by_account(
        account_id,
        start_time=start_time,
        limit=1000
    )

    # Filter by actor
    user_events = [e for e in all_events if e.actor_id == user_id]

    # Group by entity type
    by_entity = {}
    for event in user_events:
        if event.entity_type not in by_entity:
            by_entity[event.entity_type] = []
        by_entity[event.entity_type].append(event)

    return by_entity

# Usage
activity = await get_user_activity(account_id, user_id, days=7)
print(f"User created {len(activity.get('workspace', []))} workspaces")
```

### Pattern 3: Recent Activity Feed

```python
async def get_activity_feed(account_id: UUID, limit: int = 20):
    """Get recent activity feed for account."""
    events = await event_repo.get_events_by_account(
        account_id,
        limit=limit
    )

    feed = []
    for event in events:
        action = event.event_type.split('.')[-1]  # created/updated/deleted
        entity_name = event.payload.get('name', event.entity_id)

        feed.append({
            "time": event.timestamp,
            "message": f"{action.capitalize()} {event.entity_type} '{entity_name}'",
            "actor": event.actor_id,
            "details": event.payload
        })

    return feed
```

### Pattern 4: Compliance Report

```python
async def generate_compliance_report(
    account_id: UUID,
    start_date: datetime,
    end_date: datetime
):
    """Generate SOX compliance report."""
    events = await event_repo.get_events_by_account(
        account_id,
        start_time=start_date,
        end_time=end_date,
        limit=10000  # High limit for reports
    )

    report = {
        "period": {"start": start_date, "end": end_date},
        "total_events": len(events),
        "by_type": {},
        "by_actor": {},
        "critical_events": []
    }

    # Group by event type
    for event in events:
        event_type = event.event_type
        if event_type not in report["by_type"]:
            report["by_type"][event_type] = 0
        report["by_type"][event_type] += 1

        # Track actors
        actor = str(event.actor_id) if event.actor_id else "System"
        if actor not in report["by_actor"]:
            report["by_actor"][actor] = 0
        report["by_actor"][actor] += 1

        # Flag critical events
        if "deleted" in event_type or "approved" in event_type:
            report["critical_events"].append({
                "event_type": event_type,
                "entity_id": str(event.entity_id),
                "actor": actor,
                "timestamp": event.timestamp
            })

    return report
```

### Pattern 5: Change Detection

```python
async def detect_suspicious_activity(account_id: UUID, hours: int = 24):
    """Detect unusual patterns in recent activity."""
    start_time = datetime.now(timezone.utc) - timedelta(hours=hours)

    events = await event_repo.get_events_by_account(
        account_id,
        start_time=start_time,
        limit=10000
    )

    # Count deletions
    deletions = [e for e in events if "deleted" in e.event_type]

    # Count rapid changes to same entity
    entity_changes = {}
    for event in events:
        key = f"{event.entity_type}:{event.entity_id}"
        if key not in entity_changes:
            entity_changes[key] = []
        entity_changes[key].append(event)

    rapid_changes = {
        k: v for k, v in entity_changes.items()
        if len(v) > 10  # More than 10 changes in 24h
    }

    return {
        "deletions_count": len(deletions),
        "deletions": deletions[:10],  # First 10
        "rapid_changes": rapid_changes
    }
```

## Direct SQL Queries

For advanced use cases, you can query the database directly:

### Get Events by Date Range

```sql
SELECT *
FROM audit_events
WHERE account_id = 'abc-123'
  AND timestamp >= '2025-01-01'
  AND timestamp < '2025-02-01'
ORDER BY timestamp DESC
LIMIT 100;
```

### Count Events by Type

```sql
SELECT event_type, COUNT(*) as count
FROM audit_events
WHERE account_id = 'abc-123'
  AND timestamp >= NOW() - INTERVAL '30 days'
GROUP BY event_type
ORDER BY count DESC;
```

### Find Who Changed Entity

```sql
SELECT
    event_type,
    actor_id,
    timestamp,
    payload->>'name' as entity_name
FROM audit_events
WHERE entity_type = 'workspace'
  AND entity_id = 'workspace-uuid'
ORDER BY timestamp DESC;
```

### Recent Deletions

```sql
SELECT
    event_type,
    entity_type,
    entity_id,
    actor_id,
    timestamp,
    payload
FROM audit_events
WHERE account_id = 'abc-123'
  AND event_type LIKE '%.deleted'
  AND timestamp >= NOW() - INTERVAL '7 days'
ORDER BY timestamp DESC;
```

### Activity Heatmap Data

```sql
SELECT
    DATE_TRUNC('hour', timestamp) as hour,
    COUNT(*) as event_count
FROM audit_events
WHERE account_id = 'abc-123'
  AND timestamp >= NOW() - INTERVAL '7 days'
GROUP BY hour
ORDER BY hour;
```

## Performance Tips

### 1. Use Indexes

The table has optimized indexes for common queries:
- `(entity_type, entity_id)` - Fast entity queries
- `(account_id, timestamp DESC)` - Fast account queries
- `(event_type)` - Fast type filtering
- `(timestamp DESC)` - Fast time-range queries

### 2. Limit Results

Always use `limit` for UI queries:
```python
# Good: Limited results
events = await event_repo.get_events_by_account(account_id, limit=100)

# Bad: Could return millions
events = await event_repo.get_events_by_account(account_id)  # No limit!
```

### 3. Use Time Ranges

Filter by time for better performance:
```python
# Good: Time-bounded
events = await event_repo.get_events_by_account(
    account_id,
    start_time=datetime.now() - timedelta(days=30),
    limit=1000
)

# Bad: All time
events = await event_repo.get_events_by_account(account_id, limit=10000)
```

### 4. Cache Counts

For dashboards, cache counts:
```python
from functools import lru_cache

@lru_cache(maxsize=100)
async def get_cached_entity_count(entity_type: str, entity_id: UUID):
    return await event_repo.count_entity_events(entity_type, entity_id)
```

### 5. Pagination for Large Results

```python
async def get_all_events_paginated(account_id: UUID, page_size: int = 100):
    """Get all events with pagination."""
    offset = 0
    all_events = []

    while True:
        page = await event_repo.get_events_by_account(
            account_id,
            limit=page_size,
            offset=offset
        )

        if not page:
            break

        all_events.extend(page)
        offset += page_size

        if len(page) < page_size:
            break  # Last page

    return all_events
```

## Common Use Cases

### Use Case 1: Admin Dashboard

```python
async def get_dashboard_stats(account_id: UUID):
    """Get stats for admin dashboard."""
    # Last 24 hours activity
    recent = await event_repo.get_events_by_account(
        account_id,
        start_time=datetime.now() - timedelta(days=1)
    )

    return {
        "total_events_24h": len(recent),
        "by_type": count_by_type(recent),
        "active_users": len(set(e.actor_id for e in recent if e.actor_id)),
        "recent_events": recent[:10]
    }
```

### Use Case 2: Workspace History Page

```python
async def get_workspace_history_page(workspace_id: UUID, page: int = 1, per_page: int = 20):
    """Get paginated workspace history."""
    offset = (page - 1) * per_page

    events = await event_repo.get_entity_events(
        "workspace",
        workspace_id,
        limit=per_page,
        offset=offset
    )

    total = await event_repo.count_entity_events("workspace", workspace_id)

    return {
        "events": events,
        "pagination": {
            "page": page,
            "per_page": per_page,
            "total": total,
            "total_pages": (total + per_page - 1) // per_page
        }
    }
```

### Use Case 3: Security Audit

```python
async def security_audit(account_id: UUID, days: int = 90):
    """Run security audit for last N days."""
    start_time = datetime.now() - timedelta(days=days)

    events = await event_repo.get_events_by_account(
        account_id,
        start_time=start_time,
        event_types=[
            "user.created",
            "user.deleted",
            "user.role_assigned",
            "user.role_removed",
            "workspace.deleted"
        ]
    )

    return {
        "period_days": days,
        "security_events": len(events),
        "user_changes": [e for e in events if e.entity_type == "user"],
        "role_changes": [e for e in events if "role" in e.event_type],
        "deletions": [e for e in events if "deleted" in e.event_type]
    }
```

## Time-Travel Queries

Reconstruct entity state at any point in time:

```python
async def get_entity_state_at_time(
    entity_type: str,
    entity_id: UUID,
    target_time: datetime
):
    """Reconstruct entity state at a specific time."""
    # Get all events up to target time
    events = await event_repo.get_entity_events(entity_type, entity_id)
    events = [e for e in events if e.timestamp <= target_time]

    if not events:
        return None

    # Replay events to build state
    state = {}
    for event in reversed(events):  # Oldest first
        if "created" in event.event_type:
            state = event.payload.copy()
        elif "updated" in event.event_type:
            state.update(event.payload)
        elif "deleted" in event.event_type:
            state["deleted"] = True
            state["deleted_at"] = event.timestamp

    return state
```

## Troubleshooting

### No Events Found

**Check:**
1. Entity ID is correct UUID
2. Entity type matches (singular, lowercase)
3. Account ID is correct
4. Events were actually emitted (check decorator is applied)
5. Time range includes expected events

### Slow Queries

**Check:**
1. Using indexes (entity queries should be <10ms)
2. Limiting results appropriately
3. Time ranges are reasonable (<90 days)
4. Not querying all accounts at once

### Memory Issues

**Check:**
1. Not loading too many events (use pagination)
2. Not holding events in memory unnecessarily
3. Using streaming for large exports

## Related Documentation

- [README](./README.md) - System architecture
- [Decorator Guide](./decorator-guide.md) - How to emit events
- [Consumer Guide](./consumer-guide.md) - Real-time event consumption

## Support

Questions? Issues?
- Slack: #platform-team
- Docs: Full API reference in repository code
