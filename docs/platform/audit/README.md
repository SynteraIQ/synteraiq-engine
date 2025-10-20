# SynteraIQ Audit System

**Event-Sourcing Architecture for Complete Audit Trail**

## Overview

The SynteraIQ audit system uses **event sourcing** to capture every change in the system. Every action (create, update, delete) generates an immutable event that is:

1. **Stored in PostgreSQL** (source of truth, queryable, durable)
2. **Published to Redis Streams** (real-time distribution to consumers)

This dual-storage approach provides both durability and real-time capabilities.

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Service Layer                            │
│  (WorkspaceService, UserService, ProposalService, etc.)     │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       │ @audit_event decorator
                       ↓
            ┌──────────────────────┐
            │  EventStoreService   │
            └──────────┬───────────┘
                       │
           ┌───────────┴────────────┐
           ↓                        ↓
  ┌────────────────┐       ┌───────────────┐
  │   PostgreSQL   │       │ Redis Streams │
  │  audit_events  │       │  per account  │
  │                │       │  per entity   │
  │ (source of     │       │ (real-time    │
  │  truth)        │       │  distribution)│
  └────────────────┘       └───────────────┘
           │                        │
           │                        │
           ↓                        ↓
    Compliance Reports      Event Consumers
    Time-travel queries     (Notifications,
    Admin dashboards        Analytics, etc.)
```

## Key Components

### 1. AuditEvent Entity
**Location:** `core_platform/entities/audit/audit_event.py`

The universal event model that captures all system changes:

```python
class AuditEvent(Base):
    id: UUID                    # Unique event ID
    event_type: str             # e.g., "workspace.created"
    entity_type: str            # e.g., "workspace"
    entity_id: UUID             # ID of affected entity
    account_id: UUID            # Multi-tenancy
    actor_id: UUID | None       # Who performed action (None = system)
    payload: JSONB              # Full event data
    event_metadata: JSONB       # Request context (IP, request_id, etc.)
    timestamp: DateTime         # When event occurred (UTC)
    stream_id: str              # Redis stream name
```

### 2. EventStoreRepository
**Location:** `core_platform/repositories/audit/event_store_repository.py`

Data access layer for PostgreSQL `audit_events` table:

- `create_event()` - Store new event
- `get_event_by_id()` - Retrieve specific event
- `get_entity_events()` - Get all events for an entity
- `get_events_by_account()` - Query events with filters
- `count_entity_events()` - Count events for entity

### 3. EventPublisher
**Location:** `core_platform/services/audit/event_publisher.py`

Publishes events to Redis Streams for real-time consumption:

- Stream naming: `audit:{account_id}:{entity_type}`
- Fire-and-forget async publishing (non-blocking)
- Automatic retry with exponential backoff
- Maxlen: 10,000 events per stream (FIFO)
- Graceful degradation if Redis unavailable

### 4. EventStoreService
**Location:** `core_platform/services/audit/event_store_service.py`

Business logic layer that orchestrates both storage and publishing:

```python
async def store_event(
    event_type: str,
    entity_type: str,
    entity_id: UUID,
    account_id: UUID,
    payload: Dict[str, Any],
    actor_id: Optional[UUID] = None,
    metadata: Optional[Dict[str, Any]] = None
) -> ServiceResult
```

**Flow:**
1. Validate inputs
2. Store in PostgreSQL (via EventStoreRepository)
3. Publish to Redis Streams (via EventPublisher, fire-and-forget)
4. Return success (even if Redis publish fails)

### 5. @audit_event Decorator
**Location:** `core_platform/services/audit/decorators.py`

**THE EASIEST WAY** to add audit logging - just decorate your service methods:

```python
from core_platform.services.audit import audit_event

@audit_event(
    event_type="workspace.created",
    entity_type="workspace",
    extract_entity_id=lambda result: UUID(result.data["id"]),
    extract_payload=lambda args, kwargs, result: result.data
)
async def create_workspace(self, account_id: UUID, ...) -> ServiceResult:
    # Your business logic
    return ServiceResult.success_result(data=workspace_dict)
```

**How it works:**
1. Decorator intercepts method execution
2. If method succeeds (returns ServiceResult with success=True)
3. Spawns background task to emit audit event
4. Never blocks or fails business logic

See: [Decorator Usage Guide](./decorator-guide.md)

## Event Naming Convention

**Format:** `{entity}.{action}`

**Examples:**
- `workspace.created`
- `workspace.updated`
- `workspace.deleted`
- `user.created`
- `user.role_assigned`
- `proposal.submitted`
- `proposal.approved`
- `proposal.rejected`

**Guidelines:**
- Use lowercase
- Use dot notation
- Use past tense for actions
- Be specific (e.g., `proposal.submitted` not `proposal.changed`)

## Stream Naming Convention

**Format:** `audit:{account_id}:{entity_type}`

**Examples:**
- `audit:abc-123:workspace`
- `audit:abc-123:user`
- `audit:def-456:proposal`

**Benefits:**
- Account isolation (each account has separate streams)
- Entity-type grouping (all workspace events in one stream)
- Easy consumer filtering
- Efficient Redis memory usage

## Event Payload Structure

Events are flexible - payload can contain any JSON-serializable data. Common patterns:

### Create Events
```json
{
  "id": "workspace-uuid",
  "name": "Engineering",
  "slug": "engineering",
  "type": "DEPARTMENT",
  "is_default": false,
  "created_by": "user-uuid"
}
```

### Update Events
```json
{
  "id": "workspace-uuid",
  "name": "Engineering Team",
  "changes": {
    "name": {"old": "Engineering", "new": "Engineering Team"},
    "description": {"old": null, "new": "Core engineering team"}
  }
}
```

### Delete Events
```json
{
  "workspace_id": "workspace-uuid",
  "deleted": true,
  "reason": "Workspace consolidated"
}
```

## Error Handling & Reliability

### Critical Design Principle

> **Audit failures NEVER break business operations**

The system is designed with multiple layers of protection:

1. **Decorator Level:** All exceptions caught and logged
2. **Service Level:** Runs in background task (fire-and-forget)
3. **Publisher Level:** Redis failures logged but swallowed
4. **Repository Level:** Database errors logged and re-raised only within audit context

### Failure Scenarios

| Scenario | Behavior | Impact |
|----------|----------|--------|
| PostgreSQL unavailable | Event not stored, error logged | ❌ Event lost (critical) |
| Redis unavailable | Event stored in PG, Redis publish skipped | ⚠️ No real-time distribution |
| Serialization error | Error logged, event skipped | ⚠️ Event lost, business continues |
| Decorator exception | Exception caught, logged, swallowed | ✅ Business unaffected |
| Invalid data | Validation fails, event not created | ⚠️ Event not emitted |

### Monitoring

Monitor these metrics:
- `audit.events_created` - Total events stored
- `audit.events_published` - Events published to Redis
- `audit.publish_failures` - Redis publish failures
- `audit.decorator_errors` - Decorator exceptions

## Database Schema

**Table:** `audit_events`

```sql
CREATE TABLE audit_events (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    event_type VARCHAR(100) NOT NULL,
    entity_type VARCHAR(50) NOT NULL,
    entity_id UUID NOT NULL,
    account_id UUID NOT NULL,
    actor_id UUID,
    payload JSONB NOT NULL,
    metadata JSONB,
    timestamp TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    stream_id VARCHAR(100) NOT NULL
);

-- Indexes for common queries
CREATE INDEX idx_audit_events_entity ON audit_events(entity_type, entity_id);
CREATE INDEX idx_audit_events_account ON audit_events(account_id, timestamp DESC);
CREATE INDEX idx_audit_events_type ON audit_events(event_type);
CREATE INDEX idx_audit_events_timestamp ON audit_events(timestamp DESC);
```

## Querying Audit Events

See: [Querying Guide](./querying-guide.md)

**Quick examples:**

```python
# Get all events for a workspace
events = await event_repo.get_entity_events("workspace", workspace_id)

# Get recent account activity
events = await event_repo.get_events_by_account(
    account_id,
    start_time=datetime.now() - timedelta(days=7),
    limit=100
)

# Count workspace changes
count = await event_repo.count_entity_events("workspace", workspace_id)
```

## Consuming Real-time Events

See: [Redis Streams Consumer Guide](./consumer-guide.md)

**Quick example:**

```python
import redis.asyncio as redis

# Connect to Redis
client = redis.Redis(host='localhost', port=6379)

# Read from stream
stream_name = f"audit:{account_id}:workspace"
events = await client.xread({stream_name: '0'}, count=10)

for stream, messages in events:
    for message_id, data in messages:
        event_type = data[b'event_type'].decode()
        entity_id = data[b'entity_id'].decode()
        print(f"Event: {event_type} for {entity_id}")
```

## Migration from Old Audit System

The platform currently runs DUAL auditing:
- **Old system:** `@audit_action` decorator → old audit tables (DEPRECATED)
- **New system:** `@audit_event` decorator → event-sourcing (CURRENT)

**Status:** Both systems run in parallel during transition.

**Next steps:**
1. ✅ New event-sourcing system deployed
2. ⏳ Apply `@audit_event` to all critical services
3. ⏳ Verify new system captures all events
4. ⏳ Remove old `@audit_action` decorators
5. ⏳ Drop old audit tables

## Performance Considerations

### PostgreSQL
- **Writes:** ~1000 events/sec (tested)
- **Storage:** ~1KB per event average
- **Indexes:** Optimized for entity and time-range queries
- **Partitioning:** Consider partitioning by month for high-volume accounts

### Redis Streams
- **Writes:** Fire-and-forget, non-blocking
- **Memory:** 10,000 events × 1KB = ~10MB per stream
- **Consumers:** Multiple consumer groups supported
- **Retention:** FIFO with maxlen=10,000 per stream

### Decorator Overhead
- **Negligible:** Background task spawned, no await
- **Memory:** One async task per decorated call
- **CPU:** Minimal (data extraction + task spawn)

## Testing

The audit system has comprehensive test coverage:

- **Unit tests:** 41 tests (decorators, publisher, repository)
- **Integration tests:** 34 tests (real PostgreSQL + Redis)
- **Total:** 75 tests, all passing ✅

Run tests:
```bash
# Unit tests (fast, no dependencies)
pytest tests/unit/repositories/audit/ -v
pytest tests/unit/services/audit/ -v

# Integration tests (requires PostgreSQL + Redis)
pytest tests/integration/audit/ -v
```

## Related Documentation

- [Decorator Usage Guide](./decorator-guide.md) - How to use `@audit_event`
- [Querying Guide](./querying-guide.md) - How to query audit events
- [Consumer Guide](./consumer-guide.md) - How to consume Redis Streams
- [Migration Guide](./migration-guide.md) - Migrating from old audit system

## Support

Questions? Issues?
- Slack: #platform-team
- GitHub Issues: Tag with `audit-system`
- Email: platform@synteraiq.com
