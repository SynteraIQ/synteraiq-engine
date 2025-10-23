# @audit_event Decorator Usage Guide

**The easiest way to add comprehensive audit logging to your services**

## Overview

The `@audit_event` decorator automatically emits audit events when service methods succeed. No manual logging code needed - just decorate your methods and the system handles everything.

## Basic Usage

```python
from core_platform.services.audit import audit_event
from uuid import UUID

class WorkspaceService(BaseService):

    @audit_event(
        event_type="workspace.created",
        entity_type="workspace",
        extract_entity_id=lambda result: UUID(result.data["id"]),
        extract_payload=lambda args, kwargs, result: result.data
    )
    async def create_workspace(
        self,
        account_id: UUID,
        name: str,
        slug: str
    ) -> ServiceResult:
        # Your business logic
        workspace = await self._create_workspace(...)
        return ServiceResult.success_result(data=workspace.to_dict())
```

**That's it!** When `create_workspace` succeeds, an audit event is automatically emitted.

## How It Works

1. **Method executes** - Your business logic runs normally
2. **Decorator intercepts** - On success, decorator captures the result
3. **Background task spawned** - Event emission runs asynchronously (fire-and-forget)
4. **Method returns** - No blocking, business continues immediately
5. **Event emitted** - Background task stores in PostgreSQL + publishes to Redis

```
User Request → Service Method → [Decorator] → Background Task
                       ↓                              ↓
                  Return Result              Emit Audit Event
                                                     ↓
                                          PostgreSQL + Redis
```

## Decorator Parameters

### Required Parameters

#### `event_type: str`
The type of event being emitted.

**Format:** `{entity}.{action}` (lowercase, past tense)

```python
event_type="workspace.created"      # ✅ Good
event_type="workspace.updated"      # ✅ Good
event_type="user.role_assigned"     # ✅ Good

event_type="workspace_created"      # ❌ Bad (use dots)
event_type="workspace.create"       # ❌ Bad (use past tense)
event_type="Workspace.Created"      # ❌ Bad (use lowercase)
```

#### `entity_type: str`
The type of entity affected (singular, lowercase).

```python
entity_type="workspace"   # ✅ Good
entity_type="user"        # ✅ Good
entity_type="proposal"    # ✅ Good

entity_type="workspaces"  # ❌ Bad (use singular)
entity_type="Workspace"   # ❌ Bad (use lowercase)
```

### Optional Parameters (with defaults)

#### `extract_entity_id: Callable[[ServiceResult], UUID]`
Function to extract the entity ID from the result.

**Default:** `lambda result: result.data.get("id")`

```python
# Default works for most create/update operations
@audit_event(
    event_type="workspace.created",
    entity_type="workspace"
    # extract_entity_id uses default
)

# Custom extraction
@audit_event(
    event_type="workspace.deleted",
    entity_type="workspace",
    extract_entity_id=lambda result: UUID(result.data["workspace_id"])
)

# From method kwargs
@audit_event(
    event_type="user.activated",
    entity_type="user",
    extract_entity_id=lambda result: UUID(result.data.get("user_id", result.data.get("id")))
)
```

#### `extract_payload: Callable[[args, kwargs, ServiceResult], Dict]`
Function to extract event payload from method context.

**Default:** `lambda args, kwargs, result: result.data`

```python
# Default: Use entire result.data
@audit_event(
    event_type="workspace.created",
    entity_type="workspace"
    # extract_payload uses default
)

# Custom: Extract specific fields
@audit_event(
    event_type="workspace.updated",
    entity_type="workspace",
    extract_payload=lambda args, kwargs, result: {
        "workspace_id": result.data["id"],
        "changes": kwargs.get("changes"),
        "updated_fields": list(kwargs.get("update_data", {}).keys())
    }
)

# Include method parameters
@audit_event(
    event_type="proposal.submitted",
    entity_type="proposal",
    extract_payload=lambda args, kwargs, result: {
        **result.data,
        "submitted_by": str(kwargs.get("user_id")),
        "submission_notes": kwargs.get("notes")
    }
)
```

#### `extract_account_id: Callable[[args, kwargs], UUID]`
Function to extract account ID from method parameters.

**Default:** Tries `kwargs.get("account_id")`, then `args[1]` (second positional arg)

```python
# Default works for most methods
async def create_workspace(self, account_id: UUID, ...):
    # account_id automatically extracted

# Custom extraction
@audit_event(
    event_type="user.created",
    entity_type="user",
    extract_account_id=lambda args, kwargs, result: kwargs["user_data"]["account_id"]
)

# From self
@audit_event(
    event_type="report.generated",
    entity_type="report",
    extract_account_id=lambda args, kwargs, result: args[0].current_account_id  # self.current_account_id

    # Or extract from result if account_id is in the returned data:
    extract_account_id=lambda args, kwargs, result: result.data.get("account_id")
)
```

#### `extract_actor_id: Callable[[args, kwargs], Optional[UUID]]`
Function to extract the actor (user) who performed the action.

**Default:** `None` (system events)

```python
# User action
@audit_event(
    event_type="workspace.deleted",
    entity_type="workspace",
    extract_actor_id=lambda args, kwargs: kwargs.get("deleted_by")
)

# From request context
@audit_event(
    event_type="proposal.approved",
    entity_type="proposal",
    extract_actor_id=lambda args, kwargs: kwargs.get("approved_by") or args[0].current_user_id
)

# System action (no actor)
@audit_event(
    event_type="backup.completed",
    entity_type="backup"
    # extract_actor_id defaults to None
)
```

#### `enabled: bool`
Whether to emit events. Useful for testing or feature flags.

**Default:** `True`

```python
# Disable in tests
@audit_event(
    event_type="workspace.created",
    entity_type="workspace",
    enabled=not settings.TESTING
)

# Feature flag
@audit_event(
    event_type="experiment.tracked",
    entity_type="experiment",
    enabled=settings.AUDIT_EXPERIMENTS
)
```

## Common Patterns

### Pattern 1: Simple Create

```python
@audit_event(
    event_type="workspace.created",
    entity_type="workspace"
)
async def create_workspace(self, account_id: UUID, name: str) -> ServiceResult:
    workspace = await self._repo.create(account_id=account_id, name=name)
    return ServiceResult.success_result(data=workspace.to_dict())
```

**What happens:**
- `entity_id`: Extracted from `result.data["id"]` (default)
- `account_id`: Extracted from kwargs (default)
- `payload`: Entire `result.data` (default)
- `actor_id`: None (system action)

### Pattern 2: Update with Changes Tracking

```python
@audit_event(
    event_type="workspace.updated",
    entity_type="workspace",
    extract_payload=lambda args, kwargs, result: {
        "workspace_id": result.data["id"],
        "updated_fields": list(kwargs.get("update_data", {}).keys()),
        "before": kwargs.get("before_state"),
        "after": result.data
    }
)
async def update_workspace(
    self,
    workspace_id: UUID,
    account_id: UUID,
    update_data: Dict,
    before_state: Dict = None
) -> ServiceResult:
    workspace = await self._repo.update(workspace_id, **update_data)
    return ServiceResult.success_result(data=workspace.to_dict())
```

### Pattern 3: Delete Operations

```python
@audit_event(
    event_type="workspace.deleted",
    entity_type="workspace",
    extract_entity_id=lambda result: UUID(result.data["workspace_id"]),
    extract_payload=lambda args, kwargs, result: {
        "workspace_id": str(kwargs["workspace_id"]),
        "deleted": True,
        "reason": kwargs.get("reason")
    },
    extract_actor_id=lambda args, kwargs: kwargs.get("deleted_by")
)
async def delete_workspace(
    self,
    workspace_id: UUID,
    account_id: UUID,
    deleted_by: Optional[UUID] = None,
    reason: Optional[str] = None
) -> ServiceResult:
    await self._repo.delete(workspace_id)
    return ServiceResult.success_result(
        data={"workspace_id": str(workspace_id), "deleted": True}
    )
```

### Pattern 4: State Transitions

```python
@audit_event(
    event_type="proposal.approved",
    entity_type="proposal",
    extract_payload=lambda args, kwargs, result: {
        "proposal_id": result.data["id"],
        "status_change": {
            "from": "pending",
            "to": "approved"
        },
        "approved_by": str(kwargs["approver_id"]),
        "approval_notes": kwargs.get("notes"),
        "approved_at": datetime.now(timezone.utc).isoformat()
    },
    extract_actor_id=lambda args, kwargs: kwargs["approver_id"]
)
async def approve_proposal(
    self,
    proposal_id: UUID,
    account_id: UUID,
    approver_id: UUID,
    notes: Optional[str] = None
) -> ServiceResult:
    proposal = await self._approve(proposal_id, approver_id, notes)
    return ServiceResult.success_result(data=proposal.to_dict())
```

### Pattern 5: Batch Operations

```python
@audit_event(
    event_type="users.bulk_imported",
    entity_type="user_batch",
    extract_entity_id=lambda result: UUID(result.data["batch_id"]),
    extract_payload=lambda args, kwargs, result: {
        "batch_id": result.data["batch_id"],
        "users_count": result.data["imported_count"],
        "failed_count": result.data["failed_count"],
        "user_ids": result.data["user_ids"]
    },
    extract_actor_id=lambda args, kwargs: kwargs.get("imported_by")
)
async def bulk_import_users(
    self,
    account_id: UUID,
    users_data: List[Dict],
    imported_by: UUID
) -> ServiceResult:
    results = await self._bulk_import(users_data)
    return ServiceResult.success_result(data={
        "batch_id": str(uuid4()),
        "imported_count": len(results["success"]),
        "failed_count": len(results["failed"]),
        "user_ids": [u["id"] for u in results["success"]]
    })
```

## Error Handling

### Events Only Emit on Success

The decorator only emits events when:
1. Method completes without exceptions
2. Returns `ServiceResult` with `success=True`

```python
@audit_event(event_type="workspace.created", entity_type="workspace")
async def create_workspace(...) -> ServiceResult:
    # If this fails...
    workspace = await self._repo.create(...)  # Raises exception

    # ...NO audit event is emitted
    return ServiceResult.success_result(...)

# Or if you return error:
@audit_event(event_type="workspace.created", entity_type="workspace")
async def create_workspace(...) -> ServiceResult:
    if name_exists:
        # NO audit event emitted
        return ServiceResult.error_result(message="Name exists")

    # Only this path emits event
    workspace = await self._repo.create(...)
    return ServiceResult.success_result(...)
```

### Audit Failures Never Break Business Logic

If event emission fails (database down, serialization error, etc.):
1. Exception is caught by decorator
2. Error is logged
3. Business method returns successfully

**Your business logic is NEVER affected by audit failures.**

```python
# Even if audit system crashes, your method succeeds
result = await service.create_workspace(...)
assert result.success  # ✅ Always true if business logic succeeds
```

## Testing

### Unit Tests (Mock Audit)

```python
import pytest
from unittest.mock import AsyncMock, patch

@pytest.mark.asyncio
async def test_create_workspace():
    # Mock the audit event emission
    with patch('core_platform.services.audit.decorators._emit_audit_event') as mock_emit:
        service = WorkspaceService(session)

        result = await service.create_workspace(
            account_id=uuid4(),
            name="Test",
            slug="test"
        )

        assert result.success
        # Verify audit would be called (in background task)
        # Note: _emit_audit_event runs in asyncio.create_task
```

### Integration Tests (Real Audit)

```python
@pytest.mark.asyncio
async def test_create_workspace_emits_event(async_session):
    service = WorkspaceService(async_session)
    event_repo = EventStoreRepository(async_session)

    account_id = uuid4()
    result = await service.create_workspace(
        account_id=account_id,
        name="Test",
        slug="test"
    )

    # Wait for background task
    await asyncio.sleep(0.5)

    # Verify event was emitted
    workspace_id = result.data["id"]
    events = await event_repo.get_entity_events("workspace", workspace_id)

    assert len(events) == 1
    assert events[0].event_type == "workspace.created"
    assert events[0].account_id == account_id
```

### Disable During Tests

```python
# In test settings
AUDIT_ENABLED = False

# In decorator
@audit_event(
    event_type="workspace.created",
    entity_type="workspace",
    enabled=settings.AUDIT_ENABLED  # Disabled in tests
)
```

## Best Practices

### ✅ DO

- **Use descriptive event types:** `proposal.submitted` not `proposal.changed`
- **Include context in payload:** Who, what, when, why
- **Use past tense:** `created`, `updated`, `deleted`
- **Extract minimal necessary data:** Don't dump entire objects
- **Set actor_id for user actions:** Helps with accountability
- **Follow naming conventions:** `entity.action` format

### ❌ DON'T

- **Don't await in extractors:** They run in background task
- **Don't raise exceptions in extractors:** They're swallowed
- **Don't include sensitive data:** Passwords, tokens, etc.
- **Don't use for read operations:** Only for write operations
- **Don't duplicate events:** One decorator per logical action
- **Don't block on audit:** It's fire-and-forget for a reason

## Troubleshooting

### Events Not Appearing

**Check:**
1. Method returns `ServiceResult.success_result(...)`
2. `result.data` contains required fields (`id`, entity fields)
3. Background task has time to complete (`await asyncio.sleep(0.5)` in tests)
4. PostgreSQL is accessible
5. Check logs for decorator errors

### Wrong Data in Events

**Check:**
1. Extractor functions return correct types (UUID, Dict)
2. `result.data` structure matches extractor expectations
3. Method parameters match extractor assumptions

### Performance Issues

**Check:**
1. Payload size (keep under 100KB)
2. Number of decorated methods in hot paths
3. Database connection pool size
4. Redis connection health

## Migration from Old System

If you have old `@audit_action` decorators:

```python
# Old system (DEPRECATED)
from core_platform.utils.audit_decorator import audit_action

@audit_action("CREATE_WORKSPACE", capture_args=["name", "slug"])
async def create_workspace(...):
    ...

# New system
from core_platform.services.audit import audit_event

@audit_event(
    event_type="workspace.created",
    entity_type="workspace"
)
async def create_workspace(...):
    ...
```

**Both can coexist** during migration. Remove old decorator after verifying new system works.

## Examples from Codebase

See `core_platform/services/core/workspace_service.py` for complete examples:
- `create_workspace()` - Lines 111-117
- `update_workspace()` - Lines 190-195
- `delete_workspace()` - Lines 244-253

## Support

Questions? Issues?
- Check logs: Search for "audit" or "decorator"
- Slack: #platform-team
- Docs: See [README.md](./README.md) for architecture overview
