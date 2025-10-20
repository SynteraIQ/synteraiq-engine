"""
Unit tests for EventPublisher.

Tests publishing audit events to Redis Streams with mocks.
"""

import pytest
from unittest.mock import Mock, AsyncMock, patch
from uuid import uuid4
from datetime import datetime, timezone

from core_platform.services.audit.event_publisher import EventPublisher
from core_platform.entities.audit.audit_event import AuditEvent


class TestEventPublisher:
    """Test suite for EventPublisher."""

    @pytest.fixture
    def mock_redis_client(self):
        """Create mock Redis client."""
        client = AsyncMock()
        client.initialize = AsyncMock(return_value=True)
        client.redis = AsyncMock()
        client.redis.xadd = AsyncMock(return_value=b"1234567890-0")
        client.close = AsyncMock()
        return client

    @pytest.fixture
    def publisher(self, mock_redis_client):
        """Create EventPublisher with mock Redis client."""
        return EventPublisher(redis_client=mock_redis_client)

    @pytest.fixture
    def sample_event(self):
        """Create sample AuditEvent for testing."""
        account_id = uuid4()
        entity_id = uuid4()
        actor_id = uuid4()

        return AuditEvent(
            id=uuid4(),
            event_type="workspace.created",
            entity_type="workspace",
            entity_id=entity_id,
            account_id=account_id,
            actor_id=actor_id,
            payload={"name": "Engineering", "slug": "engineering"},
            event_metadata={"request_id": str(uuid4())},
            timestamp=datetime.now(timezone.utc),
            stream_id=f"audit:{account_id}:workspace"
        )

    # ==================== INITIALIZATION TESTS ====================

    @pytest.mark.asyncio
    async def test_initialize_success(self, publisher, mock_redis_client):
        """Test successful initialization."""
        # Act
        result = await publisher.initialize()

        # Assert
        assert result is True
        assert publisher._initialized is True
        mock_redis_client.initialize.assert_called_once()

    @pytest.mark.asyncio
    async def test_initialize_redis_failure(self, mock_redis_client):
        """Test initialization when Redis fails."""
        # Arrange
        mock_redis_client.initialize = AsyncMock(return_value=False)
        publisher = EventPublisher(redis_client=mock_redis_client)

        # Act
        result = await publisher.initialize()

        # Assert
        assert result is False
        assert publisher._initialized is False

    @pytest.mark.asyncio
    async def test_initialize_already_initialized(self, publisher):
        """Test initialization when already initialized."""
        # Arrange
        await publisher.initialize()
        first_init = publisher._initialized

        # Act
        result = await publisher.initialize()

        # Assert
        assert result is True
        assert first_init is True
        assert publisher._initialized is True

    # ==================== STREAM NAME TESTS ====================

    def test_build_stream_name(self, publisher):
        """Test stream name generation."""
        # Arrange
        account_id = uuid4()
        entity_type = "workspace"

        # Act
        stream_name = publisher._build_stream_name(account_id, entity_type)

        # Assert
        assert stream_name == f"audit:{account_id}:workspace"

    def test_build_stream_name_different_types(self, publisher):
        """Test stream names for different entity types."""
        account_id = uuid4()

        # Act & Assert
        assert publisher._build_stream_name(account_id, "workspace") == f"audit:{account_id}:workspace"
        assert publisher._build_stream_name(account_id, "user") == f"audit:{account_id}:user"
        assert publisher._build_stream_name(account_id, "proposal") == f"audit:{account_id}:proposal"

    # ==================== SERIALIZATION TESTS ====================

    def test_serialize_event(self, publisher, sample_event):
        """Test event serialization for Redis Streams."""
        # Act
        serialized = publisher._serialize_event(sample_event)

        # Assert
        assert isinstance(serialized, dict)
        assert serialized["event_id"] == str(sample_event.id)
        assert serialized["event_type"] == "workspace.created"
        assert serialized["entity_type"] == "workspace"
        assert serialized["entity_id"] == str(sample_event.entity_id)
        assert serialized["account_id"] == str(sample_event.account_id)
        assert serialized["actor_id"] == str(sample_event.actor_id)
        assert "name" in serialized["payload"]
        assert serialized["timestamp"] == sample_event.timestamp.isoformat()

    def test_serialize_event_null_actor(self, publisher):
        """Test serialization with null actor_id."""
        # Arrange
        event = AuditEvent(
            id=uuid4(),
            event_type="system.cleanup",
            entity_type="system",
            entity_id=uuid4(),
            account_id=uuid4(),
            actor_id=None,  # System event
            payload={},
            timestamp=datetime.now(timezone.utc),
            stream_id="test"
        )

        # Act
        serialized = publisher._serialize_event(event)

        # Assert
        assert serialized["actor_id"] == ""  # Empty string for null

    def test_serialize_event_null_metadata(self, publisher):
        """Test serialization with null metadata."""
        # Arrange
        event = AuditEvent(
            id=uuid4(),
            event_type="test.event",
            entity_type="test",
            entity_id=uuid4(),
            account_id=uuid4(),
            payload={},
            event_metadata=None,
            timestamp=datetime.now(timezone.utc),
            stream_id="test"
        )

        # Act
        serialized = publisher._serialize_event(event)

        # Assert
        assert serialized["metadata"] == ""

    # ==================== PUBLISH ASYNC TESTS ====================

    @pytest.mark.asyncio
    async def test_publish_event_async(self, publisher, mock_redis_client, sample_event):
        """Test fire-and-forget async publishing."""
        # Arrange
        await publisher.initialize()

        # Act
        result = await publisher.publish_event(sample_event)

        # Assert - Returns True immediately (fire-and-forget)
        assert result is True

        # Give background task time to execute
        import asyncio
        await asyncio.sleep(0.1)

        # Verify Redis xadd was called
        mock_redis_client.redis.xadd.assert_called_once()

    @pytest.mark.asyncio
    async def test_publish_event_not_initialized(self, sample_event):
        """Test publishing when not initialized."""
        # Arrange
        publisher = EventPublisher()
        # Don't initialize

        # Act
        result = await publisher.publish_event(sample_event)

        # Assert - Still returns True (fire-and-forget)
        assert result is True

    @pytest.mark.asyncio
    async def test_publish_event_stream_name_correct(
        self, publisher, mock_redis_client, sample_event
    ):
        """Test that correct stream name is used."""
        # Arrange
        await publisher.initialize()

        # Act
        await publisher.publish_event(sample_event)

        # Wait for background task
        import asyncio
        await asyncio.sleep(0.1)

        # Assert
        call_args = mock_redis_client.redis.xadd.call_args
        stream_name = call_args[0][0]
        expected_stream_name = f"audit:{sample_event.account_id}:workspace"
        assert stream_name == expected_stream_name

    # ==================== PUBLISH SYNC TESTS ====================

    @pytest.mark.asyncio
    async def test_publish_event_sync_success(
        self, publisher, mock_redis_client, sample_event
    ):
        """Test synchronous publishing (blocking)."""
        # Arrange
        await publisher.initialize()

        # Act
        result = await publisher.publish_event_sync(sample_event)

        # Assert
        assert result is True
        mock_redis_client.redis.xadd.assert_called_once()

    @pytest.mark.asyncio
    async def test_publish_event_sync_not_initialized(self, sample_event):
        """Test sync publishing when not initialized."""
        # Arrange
        publisher = EventPublisher()

        # Act
        result = await publisher.publish_event_sync(sample_event)

        # Assert
        assert result is False

    @pytest.mark.asyncio
    async def test_publish_event_sync_redis_error(
        self, publisher, mock_redis_client, sample_event
    ):
        """Test sync publishing with Redis error."""
        # Arrange
        await publisher.initialize()
        mock_redis_client.redis.xadd.side_effect = Exception("Redis connection failed")

        # Act
        result = await publisher.publish_event_sync(sample_event, max_retries=1)

        # Assert
        assert result is False
        assert publisher._stats["failed"] == 1

    # ==================== RETRY LOGIC TESTS ====================

    @pytest.mark.asyncio
    async def test_publish_with_retry_success_first_attempt(
        self, publisher, mock_redis_client, sample_event
    ):
        """Test successful publish on first attempt."""
        # Arrange
        await publisher.initialize()

        # Act
        await publisher._publish_with_retry(sample_event, max_retries=3, retry_delay=0.01)

        # Assert
        mock_redis_client.redis.xadd.assert_called_once()
        assert publisher._stats["published"] == 1
        assert publisher._stats["retries"] == 0

    @pytest.mark.asyncio
    async def test_publish_with_retry_success_after_failures(
        self, publisher, mock_redis_client, sample_event
    ):
        """Test successful publish after retries."""
        # Arrange
        await publisher.initialize()

        # Fail twice, then succeed
        mock_redis_client.redis.xadd.side_effect = [
            Exception("Connection error"),
            Exception("Timeout"),
            b"1234567890-0"  # Success on third try
        ]

        # Act
        await publisher._publish_with_retry(sample_event, max_retries=3, retry_delay=0.01)

        # Assert
        assert mock_redis_client.redis.xadd.call_count == 3
        assert publisher._stats["published"] == 1
        assert publisher._stats["retries"] == 2

    @pytest.mark.asyncio
    async def test_publish_with_retry_all_attempts_fail(
        self, publisher, mock_redis_client, sample_event
    ):
        """Test when all retry attempts fail."""
        # Arrange
        await publisher.initialize()
        mock_redis_client.redis.xadd.side_effect = Exception("Persistent error")

        # Act
        await publisher._publish_with_retry(sample_event, max_retries=3, retry_delay=0.01)

        # Assert
        assert mock_redis_client.redis.xadd.call_count == 3
        assert publisher._stats["failed"] == 1
        assert publisher._stats["retries"] == 3
        assert publisher._stats["published"] == 0

    # ==================== STREAM INFO TESTS ====================

    @pytest.mark.asyncio
    async def test_get_stream_info_success(self, publisher, mock_redis_client):
        """Test getting stream information."""
        # Arrange
        await publisher.initialize()
        account_id = uuid4()
        mock_redis_client.redis.xinfo_stream = AsyncMock(return_value={
            b"length": 42,
            b"first-entry": b"entry1",
            b"last-entry": b"entry2",
            b"groups": 2
        })

        # Act
        info = await publisher.get_stream_info(account_id, "workspace")

        # Assert
        assert info is not None
        assert info["stream_name"] == f"audit:{account_id}:workspace"
        assert info["length"] == 42
        assert info["groups"] == 2

    @pytest.mark.asyncio
    async def test_get_stream_info_not_initialized(self):
        """Test getting stream info when not initialized."""
        # Arrange
        publisher = EventPublisher()

        # Act
        info = await publisher.get_stream_info(uuid4(), "workspace")

        # Assert
        assert info is None

    @pytest.mark.asyncio
    async def test_get_stream_info_redis_error(self, publisher, mock_redis_client):
        """Test getting stream info when Redis fails."""
        # Arrange
        await publisher.initialize()
        mock_redis_client.redis.xinfo_stream = AsyncMock(
            side_effect=Exception("Stream not found")
        )

        # Act
        info = await publisher.get_stream_info(uuid4(), "workspace")

        # Assert
        assert info is None

    # ==================== STATISTICS TESTS ====================

    @pytest.mark.asyncio
    async def test_get_stats(self, publisher, mock_redis_client, sample_event):
        """Test getting publishing statistics."""
        # Arrange
        await publisher.initialize()

        # Publish some events
        await publisher.publish_event_sync(sample_event)

        # Act
        stats = publisher.get_stats()

        # Assert
        assert isinstance(stats, dict)
        assert "published" in stats
        assert "failed" in stats
        assert "retries" in stats
        assert stats["published"] == 1

    def test_reset_stats(self, publisher):
        """Test resetting statistics."""
        # Arrange
        publisher._stats["published"] = 10
        publisher._stats["failed"] = 2
        publisher._stats["retries"] = 5

        # Act
        publisher.reset_stats()

        # Assert
        assert publisher._stats["published"] == 0
        assert publisher._stats["failed"] == 0
        assert publisher._stats["retries"] == 0

    # ==================== CLEANUP TESTS ====================

    @pytest.mark.asyncio
    async def test_close(self, publisher, mock_redis_client):
        """Test closing the publisher."""
        # Arrange
        await publisher.initialize()

        # Act
        await publisher.close()

        # Assert
        mock_redis_client.close.assert_called_once()
        assert publisher._initialized is False

    # ==================== INTEGRATION WITH MULTIPLE EVENTS ====================

    @pytest.mark.asyncio
    async def test_publish_multiple_events_sequentially(
        self, publisher, mock_redis_client
    ):
        """Test publishing multiple events in sequence."""
        # Arrange
        await publisher.initialize()
        events = [
            AuditEvent(
                id=uuid4(),
                event_type=f"test.event_{i}",
                entity_type="test",
                entity_id=uuid4(),
                account_id=uuid4(),
                payload={"sequence": i},
                timestamp=datetime.now(timezone.utc),
                stream_id="test-stream"
            )
            for i in range(5)
        ]

        # Act
        for event in events:
            result = await publisher.publish_event_sync(event)
            assert result is True

        # Assert
        assert mock_redis_client.redis.xadd.call_count == 5
        assert publisher._stats["published"] == 5
