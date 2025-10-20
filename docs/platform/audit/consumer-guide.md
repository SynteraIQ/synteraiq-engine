# Redis Streams Consumer Guide

**How to consume real-time audit events from Redis Streams**

## Overview

The SynteraIQ audit system publishes all events to Redis Streams in addition to storing them in PostgreSQL. This enables real-time event consumption for:

- Live activity feeds
- Real-time notifications
- Analytics pipelines
- External system integrations
- Audit dashboards
- Compliance monitoring

## Quick Start

```python
import redis.asyncio as redis
import asyncio

async def consume_workspace_events(account_id: str):
    """Simple consumer for workspace events."""
    # Connect to Redis
    client = redis.Redis(
        host='localhost',
        port=6379,
        decode_responses=True
    )

    # Stream name pattern: audit:{account_id}:{entity_type}
    stream_name = f"audit:{account_id}:workspace"

    # Read events from beginning
    last_id = '0'

    while True:
        # Read new messages
        events = await client.xread({stream_name: last_id}, count=10, block=5000)

        if events:
            for stream, messages in events:
                for message_id, data in messages:
                    # Process event
                    print(f"Event: {data['event_type']} - {data['entity_id']}")

                    # Update last_id for next read
                    last_id = message_id

        await asyncio.sleep(1)

    await client.close()

# Run consumer
asyncio.run(consume_workspace_events("your-account-id"))
```

## Stream Naming Convention

All audit events are published to streams following this pattern:

**Format:** `audit:{account_id}:{entity_type}`

**Examples:**
- `audit:abc-123-def-456:workspace`
- `audit:abc-123-def-456:user`
- `audit:abc-123-def-456:proposal`

**Benefits:**
- Account isolation (each account has separate streams)
- Entity-type grouping (all workspace events in one stream)
- Easy pattern matching (`audit:{account_id}:*`)
- Efficient memory usage

## Event Message Structure

Each event in the stream contains these fields:

```python
{
    'event_id': 'uuid-string',           # Unique event ID
    'event_type': 'workspace.created',   # Event type
    'entity_type': 'workspace',          # Entity type
    'entity_id': 'uuid-string',          # Entity ID
    'account_id': 'uuid-string',         # Account ID
    'actor_id': 'uuid-string',           # Actor ID (or 'None')
    'timestamp': '2025-01-20T12:34:56Z', # ISO timestamp
    'payload': '{"name":"Engineering"}', # JSON string
    'metadata': '{"ip":"1.2.3.4"}',      # JSON string (or 'None')
    'stream_id': 'audit:abc:workspace'   # Stream name
}
```

**Note:** All values are strings. You need to parse JSON fields and UUIDs.

## Consumer Patterns

### Pattern 1: Simple Polling Consumer

Read events in a loop with blocking reads.

```python
import redis.asyncio as redis
import asyncio
import json
from uuid import UUID

async def simple_consumer(account_id: str, entity_type: str):
    """Simple polling consumer for a single stream."""
    client = redis.Redis(host='localhost', port=6379, decode_responses=True)
    stream_name = f"audit:{account_id}:{entity_type}"

    print(f"📡 Listening to {stream_name}...")

    last_id = '0'  # Start from beginning (or use '$' for only new messages)

    try:
        while True:
            # Block for 5 seconds waiting for new messages
            events = await client.xread(
                {stream_name: last_id},
                count=100,
                block=5000  # 5 seconds
            )

            if events:
                for stream, messages in events:
                    for message_id, data in messages:
                        # Parse event
                        event = parse_event(data)

                        # Process event
                        await process_event(event)

                        # Update last_id
                        last_id = message_id
            else:
                # No new events, continue waiting
                pass

    except KeyboardInterrupt:
        print("Consumer stopped")
    finally:
        await client.close()

def parse_event(data: dict) -> dict:
    """Parse Redis event data."""
    return {
        'event_id': UUID(data['event_id']),
        'event_type': data['event_type'],
        'entity_type': data['entity_type'],
        'entity_id': UUID(data['entity_id']),
        'account_id': UUID(data['account_id']),
        'actor_id': UUID(data['actor_id']) if data['actor_id'] != 'None' else None,
        'timestamp': data['timestamp'],
        'payload': json.loads(data['payload']),
        'metadata': json.loads(data['metadata']) if data['metadata'] != 'None' else None
    }

async def process_event(event: dict):
    """Process a single event."""
    print(f"✅ {event['event_type']}: {event['entity_id']}")
    print(f"   Payload: {event['payload']}")
```

### Pattern 2: Multi-Stream Consumer

Listen to multiple entity types from one account.

```python
async def multi_stream_consumer(account_id: str, entity_types: list[str]):
    """Consumer for multiple entity types."""
    client = redis.Redis(host='localhost', port=6379, decode_responses=True)

    # Build stream map
    streams = {
        f"audit:{account_id}:{entity_type}": '0'
        for entity_type in entity_types
    }

    print(f"📡 Listening to {len(streams)} streams...")

    try:
        while True:
            events = await client.xread(streams, count=100, block=5000)

            if events:
                for stream_name, messages in events:
                    for message_id, data in messages:
                        event = parse_event(data)
                        await process_event(event)

                        # Update last_id for this stream
                        streams[stream_name] = message_id

    except KeyboardInterrupt:
        print("Consumer stopped")
    finally:
        await client.close()

# Usage
asyncio.run(multi_stream_consumer(
    account_id="abc-123",
    entity_types=["workspace", "user", "proposal"]
))
```

### Pattern 3: Consumer Groups

Use Redis consumer groups for distributed consumption (multiple workers).

```python
async def consumer_group_worker(
    account_id: str,
    entity_type: str,
    group_name: str,
    consumer_name: str
):
    """Worker in a consumer group."""
    client = redis.Redis(host='localhost', port=6379, decode_responses=True)
    stream_name = f"audit:{account_id}:{entity_type}"

    # Create consumer group (idempotent)
    try:
        await client.xgroup_create(
            stream_name,
            group_name,
            id='0',
            mkstream=True
        )
        print(f"✅ Created consumer group: {group_name}")
    except redis.ResponseError as e:
        if "BUSYGROUP" not in str(e):
            raise

    print(f"📡 Worker {consumer_name} listening to {stream_name}...")

    try:
        while True:
            # Read messages for this consumer in the group
            events = await client.xreadgroup(
                group_name,
                consumer_name,
                {stream_name: '>'},
                count=10,
                block=5000
            )

            if events:
                for stream, messages in events:
                    for message_id, data in messages:
                        try:
                            event = parse_event(data)
                            await process_event(event)

                            # Acknowledge message
                            await client.xack(stream_name, group_name, message_id)

                        except Exception as e:
                            print(f"❌ Error processing {message_id}: {e}")
                            # Message will be retried

    except KeyboardInterrupt:
        print(f"Worker {consumer_name} stopped")
    finally:
        await client.close()

# Usage - Run multiple workers
async def run_workers():
    """Run multiple workers in parallel."""
    workers = [
        consumer_group_worker("abc-123", "workspace", "workspace-processors", "worker-1"),
        consumer_group_worker("abc-123", "workspace", "workspace-processors", "worker-2"),
        consumer_group_worker("abc-123", "workspace", "workspace-processors", "worker-3")
    ]

    await asyncio.gather(*workers)

asyncio.run(run_workers())
```

### Pattern 4: Event Router

Route events to different handlers based on event type.

```python
class EventRouter:
    """Routes events to appropriate handlers."""

    def __init__(self):
        self.handlers = {}

    def register(self, event_type: str, handler):
        """Register a handler for an event type."""
        self.handlers[event_type] = handler

    async def route(self, event: dict):
        """Route event to registered handler."""
        event_type = event['event_type']

        handler = self.handlers.get(event_type)
        if handler:
            await handler(event)
        else:
            print(f"⚠️  No handler for {event_type}")

# Define handlers
async def handle_workspace_created(event: dict):
    """Handle workspace.created events."""
    print(f"🆕 New workspace: {event['payload']['name']}")
    # Send welcome email, create default settings, etc.

async def handle_workspace_deleted(event: dict):
    """Handle workspace.deleted events."""
    print(f"🗑️  Workspace deleted: {event['payload']['workspace_id']}")
    # Cleanup resources, notify users, etc.

async def handle_user_role_assigned(event: dict):
    """Handle user.role_assigned events."""
    print(f"👤 Role assigned: {event['payload']['role_name']}")
    # Send notification, update cache, etc.

# Create router and register handlers
router = EventRouter()
router.register("workspace.created", handle_workspace_created)
router.register("workspace.deleted", handle_workspace_deleted)
router.register("user.role_assigned", handle_user_role_assigned)

async def routed_consumer(account_id: str):
    """Consumer that routes events to handlers."""
    client = redis.Redis(host='localhost', port=6379, decode_responses=True)

    # Listen to all entity types
    streams = {
        f"audit:{account_id}:workspace": '0',
        f"audit:{account_id}:user": '0',
        f"audit:{account_id}:proposal": '0'
    }

    try:
        while True:
            events = await client.xread(streams, count=100, block=5000)

            if events:
                for stream_name, messages in events:
                    for message_id, data in messages:
                        event = parse_event(data)
                        await router.route(event)
                        streams[stream_name] = message_id

    except KeyboardInterrupt:
        print("Consumer stopped")
    finally:
        await client.close()
```

### Pattern 5: Activity Feed Builder

Build real-time activity feeds for users.

```python
class ActivityFeedBuilder:
    """Builds real-time activity feeds from audit events."""

    def __init__(self):
        self.feeds = {}  # user_id -> list of activities

    async def add_activity(self, event: dict):
        """Convert event to activity and add to relevant feeds."""
        activity = self._event_to_activity(event)

        # Add to actor's feed
        if event['actor_id']:
            self._add_to_feed(str(event['actor_id']), activity)

        # Add to workspace members' feeds (if workspace event)
        if event['entity_type'] == 'workspace':
            members = await self._get_workspace_members(event['entity_id'])
            for member_id in members:
                self._add_to_feed(str(member_id), activity)

    def _event_to_activity(self, event: dict) -> dict:
        """Convert audit event to activity."""
        action = event['event_type'].split('.')[-1]  # "created", "updated"

        return {
            'id': str(event['event_id']),
            'timestamp': event['timestamp'],
            'action': action,
            'entity_type': event['entity_type'],
            'entity_id': str(event['entity_id']),
            'entity_name': event['payload'].get('name', 'Unknown'),
            'actor_id': str(event['actor_id']) if event['actor_id'] else None
        }

    def _add_to_feed(self, user_id: str, activity: dict):
        """Add activity to user's feed."""
        if user_id not in self.feeds:
            self.feeds[user_id] = []

        self.feeds[user_id].insert(0, activity)  # Newest first

        # Keep only last 100 activities
        self.feeds[user_id] = self.feeds[user_id][:100]

    def get_feed(self, user_id: str, limit: int = 20) -> list:
        """Get user's activity feed."""
        return self.feeds.get(user_id, [])[:limit]

    async def _get_workspace_members(self, workspace_id: UUID) -> list:
        """Get workspace members (stub - implement based on your system)."""
        # Query your database for workspace members
        return []

# Usage
feed_builder = ActivityFeedBuilder()

async def activity_feed_consumer(account_id: str):
    """Consumer that builds activity feeds."""
    client = redis.Redis(host='localhost', port=6379, decode_responses=True)

    streams = {f"audit:{account_id}:workspace": '0'}

    try:
        while True:
            events = await client.xread(streams, count=100, block=5000)

            if events:
                for stream_name, messages in events:
                    for message_id, data in messages:
                        event = parse_event(data)
                        await feed_builder.add_activity(event)
                        streams[stream_name] = message_id

    except KeyboardInterrupt:
        print("Consumer stopped")
    finally:
        await client.close()
```

## Common Use Cases

### Use Case 1: Real-time Notifications

Send notifications when important events occur.

```python
async def notification_consumer(account_id: str):
    """Send notifications for audit events."""
    client = redis.Redis(host='localhost', port=6379, decode_responses=True)

    # Listen to critical event types
    streams = {
        f"audit:{account_id}:user": '0',
        f"audit:{account_id}:workspace": '0',
        f"audit:{account_id}:proposal": '0'
    }

    critical_events = {
        'workspace.deleted',
        'user.role_assigned',
        'user.role_removed',
        'proposal.approved',
        'proposal.rejected'
    }

    try:
        while True:
            events = await client.xread(streams, count=100, block=5000)

            if events:
                for stream_name, messages in events:
                    for message_id, data in messages:
                        event = parse_event(data)

                        # Only process critical events
                        if event['event_type'] in critical_events:
                            await send_notification(event)

                        streams[stream_name] = message_id

    except KeyboardInterrupt:
        print("Consumer stopped")
    finally:
        await client.close()

async def send_notification(event: dict):
    """Send notification for event."""
    print(f"🔔 Notification: {event['event_type']}")
    # Implement your notification logic (email, Slack, push, etc.)
```

### Use Case 2: Analytics Pipeline

Stream events to analytics system.

```python
class AnalyticsPipeline:
    """Stream audit events to analytics."""

    def __init__(self, analytics_client):
        self.analytics = analytics_client

    async def process_event(self, event: dict):
        """Send event to analytics."""
        # Transform to analytics format
        analytics_event = {
            'event': event['event_type'],
            'user_id': str(event['actor_id']) if event['actor_id'] else 'system',
            'timestamp': event['timestamp'],
            'properties': {
                'entity_type': event['entity_type'],
                'entity_id': str(event['entity_id']),
                **event['payload']
            }
        }

        # Send to analytics (Segment, Mixpanel, etc.)
        await self.analytics.track(analytics_event)
        print(f"📊 Sent to analytics: {event['event_type']}")

async def analytics_consumer(account_id: str):
    """Consumer that streams to analytics."""
    client = redis.Redis(host='localhost', port=6379, decode_responses=True)
    pipeline = AnalyticsPipeline(analytics_client=None)  # Your analytics client

    streams = {f"audit:{account_id}:workspace": '0'}

    try:
        while True:
            events = await client.xread(streams, count=100, block=5000)

            if events:
                for stream_name, messages in events:
                    for message_id, data in messages:
                        event = parse_event(data)
                        await pipeline.process_event(event)
                        streams[stream_name] = message_id

    except KeyboardInterrupt:
        print("Consumer stopped")
    finally:
        await client.close()
```

### Use Case 3: Compliance Monitoring

Monitor for compliance violations in real-time.

```python
class ComplianceMonitor:
    """Real-time compliance monitoring."""

    def __init__(self):
        self.violations = []

    async def check_event(self, event: dict):
        """Check event for compliance violations."""
        # Example: Flag deletions without proper authorization
        if event['event_type'].endswith('.deleted'):
            if not event['actor_id']:
                self.flag_violation(
                    event,
                    "Deletion without actor",
                    "All deletions must have an identified actor"
                )

        # Example: Flag rapid changes
        # (In real system, check against time-based rules)

        # Example: Flag privileged operations
        if 'role_assigned' in event['event_type']:
            role_name = event['payload'].get('role_name', '')
            if role_name in ['Account Admin', 'System Admin']:
                self.flag_violation(
                    event,
                    "Privileged role assignment",
                    f"Admin role '{role_name}' assigned"
                )

    def flag_violation(self, event: dict, title: str, description: str):
        """Flag a compliance violation."""
        violation = {
            'timestamp': event['timestamp'],
            'title': title,
            'description': description,
            'event_type': event['event_type'],
            'entity_id': str(event['entity_id']),
            'actor_id': str(event['actor_id']) if event['actor_id'] else None
        }

        self.violations.append(violation)
        print(f"⚠️  VIOLATION: {title}")
        print(f"   {description}")

async def compliance_consumer(account_id: str):
    """Monitor for compliance violations."""
    client = redis.Redis(host='localhost', port=6379, decode_responses=True)
    monitor = ComplianceMonitor()

    streams = {
        f"audit:{account_id}:workspace": '0',
        f"audit:{account_id}:user": '0'
    }

    try:
        while True:
            events = await client.xread(streams, count=100, block=5000)

            if events:
                for stream_name, messages in events:
                    for message_id, data in messages:
                        event = parse_event(data)
                        await monitor.check_event(event)
                        streams[stream_name] = message_id

    except KeyboardInterrupt:
        print(f"Monitoring stopped. Found {len(monitor.violations)} violations.")
    finally:
        await client.close()
```

## Error Handling

### Graceful Degradation

```python
async def robust_consumer(account_id: str, entity_type: str):
    """Consumer with comprehensive error handling."""
    max_retries = 3
    retry_delay = 1.0

    for attempt in range(max_retries):
        try:
            client = redis.Redis(
                host='localhost',
                port=6379,
                decode_responses=True,
                socket_timeout=5.0,
                socket_connect_timeout=5.0
            )

            # Test connection
            await client.ping()
            print(f"✅ Connected to Redis")

            stream_name = f"audit:{account_id}:{entity_type}"
            last_id = '0'

            while True:
                try:
                    events = await client.xread(
                        {stream_name: last_id},
                        count=100,
                        block=5000
                    )

                    if events:
                        for stream, messages in events:
                            for message_id, data in messages:
                                try:
                                    event = parse_event(data)
                                    await process_event(event)
                                    last_id = message_id

                                except Exception as e:
                                    print(f"❌ Error processing event {message_id}: {e}")
                                    # Continue with next event
                                    last_id = message_id

                except redis.ConnectionError as e:
                    print(f"⚠️  Connection lost: {e}")
                    break  # Retry outer loop

                except Exception as e:
                    print(f"❌ Unexpected error: {e}")
                    await asyncio.sleep(1)

        except redis.ConnectionError as e:
            print(f"❌ Failed to connect (attempt {attempt + 1}/{max_retries}): {e}")
            if attempt < max_retries - 1:
                wait = retry_delay * (2 ** attempt)
                print(f"⏳ Retrying in {wait}s...")
                await asyncio.sleep(wait)
            else:
                print("❌ Max retries exceeded. Giving up.")
                raise

        finally:
            if 'client' in locals():
                await client.close()
```

### Dead Letter Queue

```python
async def consumer_with_dlq(account_id: str, entity_type: str):
    """Consumer with dead letter queue for failed events."""
    client = redis.Redis(host='localhost', port=6379, decode_responses=True)

    stream_name = f"audit:{account_id}:{entity_type}"
    dlq_stream = f"audit-dlq:{account_id}:{entity_type}"

    last_id = '0'

    try:
        while True:
            events = await client.xread({stream_name: last_id}, count=100, block=5000)

            if events:
                for stream, messages in events:
                    for message_id, data in messages:
                        try:
                            event = parse_event(data)
                            await process_event(event)
                            last_id = message_id

                        except Exception as e:
                            print(f"❌ Failed to process {message_id}: {e}")

                            # Add to dead letter queue
                            await client.xadd(
                                dlq_stream,
                                {
                                    **data,
                                    'error': str(e),
                                    'original_message_id': message_id
                                }
                            )

                            # Still update last_id to continue
                            last_id = message_id

    except KeyboardInterrupt:
        print("Consumer stopped")
    finally:
        await client.close()
```

## Performance Tips

### 1. Batch Processing

Process multiple events in parallel:

```python
async def batch_consumer(account_id: str, entity_type: str):
    """Process events in batches."""
    client = redis.Redis(host='localhost', port=6379, decode_responses=True)
    stream_name = f"audit:{account_id}:{entity_type}"

    last_id = '0'

    try:
        while True:
            events = await client.xread({stream_name: last_id}, count=100, block=5000)

            if events:
                for stream, messages in events:
                    # Process all messages in parallel
                    tasks = [
                        process_event(parse_event(data))
                        for message_id, data in messages
                    ]

                    await asyncio.gather(*tasks)

                    # Update last_id to last message
                    last_id = messages[-1][0]

    except KeyboardInterrupt:
        print("Consumer stopped")
    finally:
        await client.close()
```

### 2. Connection Pooling

Reuse Redis connections:

```python
from redis.asyncio import ConnectionPool

class ConsumerPool:
    """Manage Redis connection pool for consumers."""

    def __init__(self, host='localhost', port=6379, max_connections=10):
        self.pool = ConnectionPool(
            host=host,
            port=port,
            max_connections=max_connections,
            decode_responses=True
        )

    async def get_client(self):
        """Get Redis client from pool."""
        return redis.Redis(connection_pool=self.pool)

    async def close(self):
        """Close connection pool."""
        await self.pool.disconnect()

# Usage
pool = ConsumerPool()
client = await pool.get_client()
# ... use client ...
await pool.close()
```

### 3. Limit Stream Size

Streams automatically trim to maxlen=10,000 (configured in EventPublisher), but you can trim manually:

```bash
# Trim stream to last 5000 entries
XTRIM audit:abc-123:workspace MAXLEN ~ 5000
```

## Monitoring Consumers

### Health Checks

```python
class ConsumerHealth:
    """Track consumer health metrics."""

    def __init__(self):
        self.events_processed = 0
        self.errors = 0
        self.last_event_time = None
        self.started_at = datetime.now(timezone.utc)

    def record_event(self):
        """Record successful event processing."""
        self.events_processed += 1
        self.last_event_time = datetime.now(timezone.utc)

    def record_error(self):
        """Record error."""
        self.errors += 1

    def get_status(self) -> dict:
        """Get health status."""
        now = datetime.now(timezone.utc)
        uptime = (now - self.started_at).total_seconds()

        lag = None
        if self.last_event_time:
            lag = (now - self.last_event_time).total_seconds()

        return {
            'status': 'healthy' if lag is None or lag < 60 else 'lagging',
            'uptime_seconds': uptime,
            'events_processed': self.events_processed,
            'errors': self.errors,
            'last_event_seconds_ago': lag,
            'rate': self.events_processed / uptime if uptime > 0 else 0
        }

# Expose health endpoint
from aiohttp import web

async def health_handler(request):
    """Health check endpoint."""
    status = health_tracker.get_status()
    return web.json_response(status)

app = web.Application()
app.router.add_get('/health', health_handler)
```

## Testing Consumers

### Mock Redis for Unit Tests

```python
import pytest
from unittest.mock import AsyncMock, MagicMock

@pytest.mark.asyncio
async def test_consumer_processes_events():
    """Test consumer processes events correctly."""
    # Mock Redis client
    mock_client = AsyncMock()
    mock_client.xread.return_value = [
        ('audit:test:workspace', [
            ('1234-0', {
                'event_id': 'uuid-1',
                'event_type': 'workspace.created',
                'entity_type': 'workspace',
                'entity_id': 'uuid-2',
                'account_id': 'uuid-3',
                'actor_id': 'None',
                'timestamp': '2025-01-20T12:00:00Z',
                'payload': '{"name":"Test"}',
                'metadata': 'None',
                'stream_id': 'audit:test:workspace'
            })
        ])
    ]

    # Track processed events
    processed = []

    async def mock_process(event):
        processed.append(event)

    # Run consumer logic (simplified)
    events = await mock_client.xread({'audit:test:workspace': '0'}, count=10)
    for stream, messages in events:
        for message_id, data in messages:
            event = parse_event(data)
            await mock_process(event)

    # Assert
    assert len(processed) == 1
    assert processed[0]['event_type'] == 'workspace.created'
```

## Related Documentation

- [README](./README.md) - System architecture
- [Decorator Guide](./decorator-guide.md) - How to emit events
- [Querying Guide](./querying-guide.md) - Query PostgreSQL events

## Support

Questions? Issues?
- Slack: #platform-team
- Docs: Full API reference in repository code
