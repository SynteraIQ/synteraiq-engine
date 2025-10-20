"""
Integration tests for EventStoreRepository.

Tests actual database operations with PostgreSQL:
- Event persistence and retrieval
- JSONB query operations
- Timestamp ordering
- Filtering and pagination
- Transaction handling
"""

import pytest
from datetime import datetime, timezone, timedelta
from uuid import uuid4
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.audit.event_store_repository import EventStoreRepository
from core_platform.entities.audit.audit_event import AuditEvent


@pytest.mark.integration
class TestEventStoreRepositoryIntegration:
    """Integration tests for EventStoreRepository with real database."""

    @pytest.fixture
    def repository(self, async_session: AsyncSession):
        """Create EventStoreRepository with real database session."""
        return EventStoreRepository(async_session)

    @pytest.fixture
    def test_account_id(self):
        """Generate test account ID."""
        return uuid4()

    @pytest.fixture
    def test_actor_id(self):
        """Generate test actor ID."""
        return uuid4()

    # ==================== CREATE & PERSISTENCE TESTS ====================

    @pytest.mark.asyncio
    async def test_create_and_persist_event(self, repository, test_account_id, test_actor_id):
        """Test creating an event and verifying it's persisted to database."""
        # Arrange
        entity_id = uuid4()
        event_data = {
            "event_type": "workspace.created",
            "entity_type": "workspace",
            "entity_id": entity_id,
            "account_id": test_account_id,
            "actor_id": test_actor_id,
            "payload": {
                "name": "Engineering",
                "slug": "engineering",
                "type": "DEPARTMENT"
            },
            "stream_id": f"audit:{test_account_id}:workspace",
            "event_metadata": {
                "request_id": str(uuid4()),
                "ip_address": "192.168.1.1",
                "user_agent": "test-client"
            }
        }

        # Act
        created_event = await repository.create_event(**event_data)

        # Assert - Event was created with ID
        assert created_event.id is not None
        assert created_event.event_type == "workspace.created"
        assert created_event.entity_type == "workspace"
        assert created_event.entity_id == entity_id
        assert created_event.payload["name"] == "Engineering"
        assert created_event.timestamp is not None

        # Verify persistence - retrieve the same event
        retrieved_event = await repository.get_event_by_id(created_event.id)
        assert retrieved_event is not None
        assert retrieved_event.id == created_event.id
        assert retrieved_event.payload == created_event.payload

    @pytest.mark.asyncio
    async def test_create_event_with_jsonb_payload(self, repository, test_account_id):
        """Test JSONB payload storage with complex nested structure."""
        # Arrange - Complex nested JSONB structure
        complex_payload = {
            "changes": {
                "name": {"old": "Old Name", "new": "New Name"},
                "settings": {
                    "features": ["feature1", "feature2"],
                    "limits": {"max_users": 100, "storage_gb": 50}
                }
            },
            "metadata": {
                "version": "1.2.3",
                "tags": ["production", "critical"]
            }
        }

        # Act
        event = await repository.create_event(
            event_type="workspace.updated",
            entity_type="workspace",
            entity_id=uuid4(),
            account_id=test_account_id,
            payload=complex_payload,
            stream_id="test-stream"
        )

        # Assert - JSONB stored and retrieved correctly
        retrieved = await repository.get_event_by_id(event.id)
        assert retrieved.payload["changes"]["name"]["new"] == "New Name"
        assert retrieved.payload["changes"]["settings"]["limits"]["max_users"] == 100
        assert "feature1" in retrieved.payload["changes"]["settings"]["features"]
        assert "production" in retrieved.payload["metadata"]["tags"]

    @pytest.mark.asyncio
    async def test_create_event_generates_utc_timestamp(self, repository, test_account_id):
        """Test that timestamp is generated in UTC timezone."""
        # Act
        before = datetime.now(timezone.utc)
        event = await repository.create_event(
            event_type="test.event",
            entity_type="test",
            entity_id=uuid4(),
            account_id=test_account_id,
            payload={"test": "data"},
            stream_id="test-stream"
        )
        after = datetime.now(timezone.utc)

        # Assert - Timestamp is in UTC and within expected range
        assert event.timestamp.tzinfo == timezone.utc
        assert before <= event.timestamp <= after

    # ==================== GET BY ID TESTS ====================

    @pytest.mark.asyncio
    async def test_get_event_by_id_not_found(self, repository):
        """Test retrieving non-existent event returns None."""
        # Act
        event = await repository.get_event_by_id(uuid4())

        # Assert
        assert event is None

    # ==================== ENTITY EVENTS TESTS ====================

    @pytest.mark.asyncio
    async def test_get_entity_events_multiple_events(self, repository, test_account_id):
        """Test retrieving all events for an entity in correct order."""
        # Arrange - Create 5 events for the same entity
        entity_id = uuid4()
        event_types = ["created", "updated", "activated", "deactivated", "deleted"]

        created_events = []
        for event_type in event_types:
            event = await repository.create_event(
                event_type=f"workspace.{event_type}",
                entity_type="workspace",
                entity_id=entity_id,
                account_id=test_account_id,
                payload={"action": event_type, "timestamp": datetime.now(timezone.utc).isoformat()},
                stream_id="test-stream"
            )
            created_events.append(event)

        # Act - Retrieve all events for entity
        retrieved_events = await repository.get_entity_events("workspace", entity_id)

        # Assert - All 5 events retrieved in DESC order (newest first)
        assert len(retrieved_events) == 5
        assert retrieved_events[0].event_type == "workspace.deleted"  # Newest
        assert retrieved_events[4].event_type == "workspace.created"  # Oldest

        # Verify timestamps are in descending order
        for i in range(len(retrieved_events) - 1):
            assert retrieved_events[i].timestamp >= retrieved_events[i + 1].timestamp

    @pytest.mark.asyncio
    async def test_get_entity_events_with_limit_and_offset(self, repository, test_account_id):
        """Test pagination with limit and offset."""
        # Arrange - Create 10 events
        entity_id = uuid4()
        for i in range(10):
            await repository.create_event(
                event_type=f"test.event_{i}",
                entity_type="test",
                entity_id=entity_id,
                account_id=test_account_id,
                payload={"sequence": i},
                stream_id="test-stream"
            )

        # Act - Get page 2 with 3 items per page
        page_2 = await repository.get_entity_events(
            "test", entity_id, limit=3, offset=3
        )

        # Assert - Page 2 has 3 items (items 4-6)
        assert len(page_2) == 3
        # Events are in DESC order, so offset 3 skips the 3 newest
        assert page_2[0].payload["sequence"] == 6
        assert page_2[1].payload["sequence"] == 5
        assert page_2[2].payload["sequence"] == 4

    @pytest.mark.asyncio
    async def test_get_entity_events_empty_when_none_exist(self, repository):
        """Test retrieving events for entity with no events."""
        # Act
        events = await repository.get_entity_events("workspace", uuid4())

        # Assert
        assert events == []

    @pytest.mark.asyncio
    async def test_get_entity_events_filters_by_entity_type(self, repository, test_account_id):
        """Test that entity_type filter works correctly."""
        # Arrange - Same entity_id for different entity types
        entity_id = uuid4()

        # Create workspace event
        await repository.create_event(
            event_type="workspace.created",
            entity_type="workspace",
            entity_id=entity_id,
            account_id=test_account_id,
            payload={"type": "workspace"},
            stream_id="test-stream"
        )

        # Create user event with SAME entity_id (different type)
        await repository.create_event(
            event_type="user.created",
            entity_type="user",
            entity_id=entity_id,
            account_id=test_account_id,
            payload={"type": "user"},
            stream_id="test-stream"
        )

        # Act - Get workspace events only
        workspace_events = await repository.get_entity_events("workspace", entity_id)
        user_events = await repository.get_entity_events("user", entity_id)

        # Assert - Each query returns only its type
        assert len(workspace_events) == 1
        assert workspace_events[0].entity_type == "workspace"

        assert len(user_events) == 1
        assert user_events[0].entity_type == "user"

    # ==================== ACCOUNT EVENTS TESTS ====================

    @pytest.mark.asyncio
    async def test_get_events_by_account_basic(self, repository, test_account_id):
        """Test retrieving all events for an account."""
        # Arrange - Create events for different entities in same account
        workspace_id = uuid4()
        user_id = uuid4()

        await repository.create_event(
            event_type="workspace.created",
            entity_type="workspace",
            entity_id=workspace_id,
            account_id=test_account_id,
            payload={"name": "workspace"},
            stream_id="test-stream"
        )

        await repository.create_event(
            event_type="user.created",
            entity_type="user",
            entity_id=user_id,
            account_id=test_account_id,
            payload={"email": "test@example.com"},
            stream_id="test-stream"
        )

        # Act
        events = await repository.get_events_by_account(test_account_id)

        # Assert - Both events returned
        assert len(events) == 2
        event_types = {e.event_type for e in events}
        assert "workspace.created" in event_types
        assert "user.created" in event_types

    @pytest.mark.asyncio
    async def test_get_events_by_account_with_time_range(self, repository, test_account_id):
        """Test filtering events by time range."""
        # Arrange - Create events at different times
        entity_id = uuid4()

        # Event 1 - Old (simulated)
        old_event = await repository.create_event(
            event_type="test.old",
            entity_type="test",
            entity_id=entity_id,
            account_id=test_account_id,
            payload={"when": "old"},
            stream_id="test-stream"
        )

        # Mark time boundary
        boundary_time = datetime.now(timezone.utc)

        # Event 2 - New
        await repository.create_event(
            event_type="test.new",
            entity_type="test",
            entity_id=entity_id,
            account_id=test_account_id,
            payload={"when": "new"},
            stream_id="test-stream"
        )

        # Act - Get events after boundary (should exclude old event)
        recent_events = await repository.get_events_by_account(
            test_account_id,
            start_time=boundary_time
        )

        # Assert - Only new event returned
        assert len(recent_events) == 1
        assert recent_events[0].event_type == "test.new"

        # Act - Get events before boundary (should exclude new event)
        old_events = await repository.get_events_by_account(
            test_account_id,
            end_time=boundary_time
        )

        # Assert - Only old event returned
        assert len(old_events) == 1
        assert old_events[0].event_type == "test.old"

    @pytest.mark.asyncio
    async def test_get_events_by_account_with_event_type_filter(self, repository, test_account_id):
        """Test filtering by specific event types."""
        # Arrange - Create multiple event types
        entity_id = uuid4()

        await repository.create_event(
            event_type="workspace.created",
            entity_type="workspace",
            entity_id=entity_id,
            account_id=test_account_id,
            payload={},
            stream_id="test-stream"
        )

        await repository.create_event(
            event_type="workspace.updated",
            entity_type="workspace",
            entity_id=entity_id,
            account_id=test_account_id,
            payload={},
            stream_id="test-stream"
        )

        await repository.create_event(
            event_type="workspace.deleted",
            entity_type="workspace",
            entity_id=entity_id,
            account_id=test_account_id,
            payload={},
            stream_id="test-stream"
        )

        # Act - Filter for created and deleted only
        filtered_events = await repository.get_events_by_account(
            test_account_id,
            event_types=["workspace.created", "workspace.deleted"]
        )

        # Assert - Only created and deleted returned (not updated)
        assert len(filtered_events) == 2
        event_types = {e.event_type for e in filtered_events}
        assert "workspace.created" in event_types
        assert "workspace.deleted" in event_types
        assert "workspace.updated" not in event_types

    @pytest.mark.asyncio
    async def test_get_events_by_account_with_limit(self, repository, test_account_id):
        """Test limit parameter for account events."""
        # Arrange - Create 15 events
        entity_id = uuid4()
        for i in range(15):
            await repository.create_event(
                event_type=f"test.event_{i}",
                entity_type="test",
                entity_id=entity_id,
                account_id=test_account_id,
                payload={"sequence": i},
                stream_id="test-stream"
            )

        # Act - Limit to 10
        events = await repository.get_events_by_account(
            test_account_id,
            limit=10
        )

        # Assert - Only 10 returned (newest first)
        assert len(events) == 10
        # Newest events first
        assert events[0].payload["sequence"] == 14
        assert events[9].payload["sequence"] == 5

    @pytest.mark.asyncio
    async def test_get_events_by_account_isolates_accounts(self, repository):
        """Test that events are properly isolated by account."""
        # Arrange - Create events for two different accounts
        account1 = uuid4()
        account2 = uuid4()
        entity_id = uuid4()

        await repository.create_event(
            event_type="test.account1",
            entity_type="test",
            entity_id=entity_id,
            account_id=account1,
            payload={"account": "1"},
            stream_id="test-stream"
        )

        await repository.create_event(
            event_type="test.account2",
            entity_type="test",
            entity_id=entity_id,
            account_id=account2,
            payload={"account": "2"},
            stream_id="test-stream"
        )

        # Act - Get events for each account
        account1_events = await repository.get_events_by_account(account1)
        account2_events = await repository.get_events_by_account(account2)

        # Assert - Each account sees only its events
        assert len(account1_events) == 1
        assert account1_events[0].account_id == account1

        assert len(account2_events) == 1
        assert account2_events[0].account_id == account2

    # ==================== COUNT TESTS ====================

    @pytest.mark.asyncio
    async def test_count_entity_events(self, repository, test_account_id):
        """Test counting events for an entity."""
        # Arrange - Create 7 events
        entity_id = uuid4()
        for i in range(7):
            await repository.create_event(
                event_type=f"test.event_{i}",
                entity_type="test",
                entity_id=entity_id,
                account_id=test_account_id,
                payload={},
                stream_id="test-stream"
            )

        # Act
        count = await repository.count_entity_events("test", entity_id)

        # Assert
        assert count == 7

    @pytest.mark.asyncio
    async def test_count_entity_events_zero_when_none_exist(self, repository):
        """Test count returns 0 for entity with no events."""
        # Act
        count = await repository.count_entity_events("test", uuid4())

        # Assert
        assert count == 0

    @pytest.mark.asyncio
    async def test_count_entity_events_filters_by_type(self, repository, test_account_id):
        """Test count respects entity_type filter."""
        # Arrange - Same entity_id, different types
        entity_id = uuid4()

        # Create 3 workspace events
        for i in range(3):
            await repository.create_event(
                event_type=f"workspace.event_{i}",
                entity_type="workspace",
                entity_id=entity_id,
                account_id=test_account_id,
                payload={},
                stream_id="test-stream"
            )

        # Create 5 user events with same entity_id
        for i in range(5):
            await repository.create_event(
                event_type=f"user.event_{i}",
                entity_type="user",
                entity_id=entity_id,
                account_id=test_account_id,
                payload={},
                stream_id="test-stream"
            )

        # Act
        workspace_count = await repository.count_entity_events("workspace", entity_id)
        user_count = await repository.count_entity_events("user", entity_id)

        # Assert
        assert workspace_count == 3
        assert user_count == 5

    # ==================== TRANSACTION TESTS ====================

    @pytest.mark.asyncio
    async def test_event_persists_after_flush(self, repository, test_account_id):
        """Test that event is queryable after flush."""
        # Arrange
        entity_id = uuid4()

        # Act - Create event (flush happens in create_event)
        created_event = await repository.create_event(
            event_type="test.event",
            entity_type="test",
            entity_id=entity_id,
            account_id=test_account_id,
            payload={"test": "data"},
            stream_id="test-stream"
        )

        # Immediately query for it
        retrieved_event = await repository.get_event_by_id(created_event.id)

        # Assert - Event is queryable in same transaction
        assert retrieved_event is not None
        assert retrieved_event.id == created_event.id

    # ==================== PERFORMANCE TESTS ====================

    @pytest.mark.asyncio
    async def test_bulk_insert_performance(self, repository, test_account_id):
        """Test creating multiple events efficiently."""
        import time

        # Arrange
        entity_id = uuid4()
        event_count = 50

        # Act - Insert 50 events
        start_time = time.time()
        for i in range(event_count):
            await repository.create_event(
                event_type=f"test.event_{i}",
                entity_type="test",
                entity_id=entity_id,
                account_id=test_account_id,
                payload={"sequence": i},
                stream_id="test-stream"
            )
        duration = time.time() - start_time

        # Assert - All events created
        count = await repository.count_entity_events("test", entity_id)
        assert count == event_count

        # Performance assertion - Should complete in reasonable time (< 5s)
        assert duration < 5.0, f"Bulk insert took {duration}s, expected < 5s"

    # ==================== EDGE CASES ====================

    @pytest.mark.asyncio
    async def test_create_event_with_null_actor(self, repository, test_account_id):
        """Test creating event without actor_id (system event)."""
        # Act
        event = await repository.create_event(
            event_type="system.cleanup",
            entity_type="system",
            entity_id=uuid4(),
            account_id=test_account_id,
            payload={"reason": "scheduled_cleanup"},
            stream_id="test-stream",
            actor_id=None  # System event
        )

        # Assert
        assert event.actor_id is None
        retrieved = await repository.get_event_by_id(event.id)
        assert retrieved.actor_id is None

    @pytest.mark.asyncio
    async def test_create_event_with_null_metadata(self, repository, test_account_id):
        """Test creating event without metadata."""
        # Act
        event = await repository.create_event(
            event_type="test.event",
            entity_type="test",
            entity_id=uuid4(),
            account_id=test_account_id,
            payload={"test": "data"},
            stream_id="test-stream",
            event_metadata=None
        )

        # Assert
        assert event.event_metadata is None
        retrieved = await repository.get_event_by_id(event.id)
        assert retrieved.event_metadata is None

    @pytest.mark.asyncio
    async def test_create_event_with_empty_payload(self, repository, test_account_id):
        """Test creating event with empty JSONB payload."""
        # Act
        event = await repository.create_event(
            event_type="test.event",
            entity_type="test",
            entity_id=uuid4(),
            account_id=test_account_id,
            payload={},  # Empty but valid
            stream_id="test-stream"
        )

        # Assert
        assert event.payload == {}
        retrieved = await repository.get_event_by_id(event.id)
        assert retrieved.payload == {}
