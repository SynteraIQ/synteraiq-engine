"""
Unit tests for EventStoreRepository.

Tests all CRUD operations, querying, and error handling.
"""

import pytest
from datetime import datetime, timezone, timedelta
from uuid import uuid4
from unittest.mock import Mock, AsyncMock, patch

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.audit.event_store_repository import EventStoreRepository
from core_platform.entities.audit.audit_event import AuditEvent


class TestEventStoreRepository:
    """Test suite for EventStoreRepository."""

    @pytest.fixture
    def mock_session(self):
        """Create mock AsyncSession."""
        session = AsyncMock(spec=AsyncSession)
        session.execute = AsyncMock()
        session.flush = AsyncMock()
        session.add = Mock()
        return session

    @pytest.fixture
    def repository(self, mock_session):
        """Create EventStoreRepository instance."""
        return EventStoreRepository(mock_session)

    @pytest.fixture
    def sample_event_data(self):
        """Sample event data for tests."""
        return {
            "event_type": "workspace.created",
            "entity_type": "workspace",
            "entity_id": uuid4(),
            "account_id": uuid4(),
            "actor_id": uuid4(),
            "payload": {"name": "Engineering", "slug": "engineering"},
            "stream_id": "audit:test:workspace",
            "event_metadata": {"request_id": str(uuid4())}
        }

    # ==================== CREATE TESTS ====================

    @pytest.mark.asyncio
    async def test_create_event_success(self, repository, mock_session, sample_event_data):
        """Test successful event creation."""
        # Act
        event = await repository.create_event(**sample_event_data)

        # Assert
        assert event is not None
        assert event.event_type == sample_event_data["event_type"]
        assert event.entity_type == sample_event_data["entity_type"]
        assert event.payload == sample_event_data["payload"]
        mock_session.add.assert_called_once()
        mock_session.flush.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_event_with_minimal_data(self, repository, mock_session):
        """Test event creation with minimal required fields."""
        # Arrange
        minimal_data = {
            "event_type": "user.created",
            "entity_type": "user",
            "entity_id": uuid4(),
            "account_id": uuid4(),
            "payload": {"email": "test@example.com"},
            "stream_id": "audit:test:user",
            "actor_id": None,
            "event_metadata": None
        }

        # Act
        event = await repository.create_event(**minimal_data)

        # Assert
        assert event.actor_id is None
        assert event.event_metadata is None
        assert event.payload == minimal_data["payload"]

    @pytest.mark.asyncio
    async def test_create_event_generates_timestamp(self, repository, sample_event_data):
        """Test that timestamp is automatically generated."""
        # Act
        event = await repository.create_event(**sample_event_data)

        # Assert
        assert event.timestamp is not None
        assert isinstance(event.timestamp, datetime)
        assert event.timestamp.tzinfo == timezone.utc

    @pytest.mark.asyncio
    async def test_create_event_database_error(self, repository, mock_session, sample_event_data):
        """Test handling of database errors during creation."""
        # Arrange
        mock_session.flush.side_effect = Exception("Database connection failed")

        # Act & Assert
        with pytest.raises(Exception) as exc_info:
            await repository.create_event(**sample_event_data)

        assert "Database connection failed" in str(exc_info.value)

    # ==================== GET BY ID TESTS ====================

    @pytest.mark.asyncio
    async def test_get_event_by_id_found(self, repository, mock_session):
        """Test retrieving an event by ID when it exists."""
        # Arrange
        event_id = uuid4()
        expected_event = AuditEvent(
            id=event_id,
            event_type="workspace.updated",
            entity_type="workspace",
            entity_id=uuid4(),
            account_id=uuid4(),
            payload={"name": "Updated"},
            stream_id="test",
            timestamp=datetime.now(timezone.utc)
        )

        mock_result = Mock()
        mock_result.scalar_one_or_none.return_value = expected_event
        mock_session.execute.return_value = mock_result

        # Act
        event = await repository.get_event_by_id(event_id)

        # Assert
        assert event == expected_event
        mock_session.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_event_by_id_not_found(self, repository, mock_session):
        """Test retrieving an event by ID when it doesn't exist."""
        # Arrange
        event_id = uuid4()
        mock_result = Mock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        # Act
        event = await repository.get_event_by_id(event_id)

        # Assert
        assert event is None

    @pytest.mark.asyncio
    async def test_get_event_by_id_database_error(self, repository, mock_session):
        """Test handling of database errors when fetching by ID."""
        # Arrange
        event_id = uuid4()
        mock_session.execute.side_effect = Exception("Connection timeout")

        # Act & Assert
        with pytest.raises(Exception) as exc_info:
            await repository.get_event_by_id(event_id)

        assert "Connection timeout" in str(exc_info.value)

    # ==================== ENTITY EVENTS TESTS ====================

    @pytest.mark.asyncio
    async def test_get_entity_events_success(self, repository, mock_session):
        """Test retrieving all events for an entity."""
        # Arrange
        entity_id = uuid4()
        events = [
            AuditEvent(
                id=uuid4(),
                event_type=f"workspace.{action}",
                entity_type="workspace",
                entity_id=entity_id,
                account_id=uuid4(),
                payload={},
                stream_id="test",
                timestamp=datetime.now(timezone.utc)
            )
            for action in ["created", "updated", "deleted"]
        ]

        mock_result = Mock()
        mock_result.scalars.return_value.all.return_value = events
        mock_session.execute.return_value = mock_result

        # Act
        result = await repository.get_entity_events("workspace", entity_id)

        # Assert
        assert len(result) == 3
        assert result == events

    @pytest.mark.asyncio
    async def test_get_entity_events_with_limit(self, repository, mock_session):
        """Test retrieving events with limit."""
        # Arrange
        entity_id = uuid4()
        mock_result = Mock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute.return_value = mock_result

        # Act
        await repository.get_entity_events("workspace", entity_id, limit=10, offset=5)

        # Assert - verify the query was called (limit/offset applied in SQL)
        mock_session.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_entity_events_empty_result(self, repository, mock_session):
        """Test retrieving events when none exist."""
        # Arrange
        entity_id = uuid4()
        mock_result = Mock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute.return_value = mock_result

        # Act
        result = await repository.get_entity_events("workspace", entity_id)

        # Assert
        assert result == []

    # ==================== ACCOUNT EVENTS TESTS ====================

    @pytest.mark.asyncio
    async def test_get_events_by_account_basic(self, repository, mock_session):
        """Test retrieving events for an account."""
        # Arrange
        account_id = uuid4()
        mock_result = Mock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute.return_value = mock_result

        # Act
        result = await repository.get_events_by_account(account_id)

        # Assert
        assert result == []
        mock_session.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_events_by_account_with_time_filter(self, repository, mock_session):
        """Test retrieving events with time range filter."""
        # Arrange
        account_id = uuid4()
        start_time = datetime.now(timezone.utc) - timedelta(days=7)
        end_time = datetime.now(timezone.utc)

        mock_result = Mock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute.return_value = mock_result

        # Act
        result = await repository.get_events_by_account(
            account_id,
            start_time=start_time,
            end_time=end_time
        )

        # Assert
        assert result == []
        mock_session.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_events_by_account_with_event_types(self, repository, mock_session):
        """Test retrieving events filtered by event types."""
        # Arrange
        account_id = uuid4()
        event_types = ["workspace.created", "workspace.updated"]

        mock_result = Mock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute.return_value = mock_result

        # Act
        result = await repository.get_events_by_account(
            account_id,
            event_types=event_types
        )

        # Assert
        assert result == []
        mock_session.execute.assert_called_once()

    # ==================== COUNT TESTS ====================

    @pytest.mark.asyncio
    async def test_count_entity_events(self, repository, mock_session):
        """Test counting events for an entity."""
        # Arrange
        entity_id = uuid4()
        expected_count = 5

        mock_result = Mock()
        mock_result.scalar_one.return_value = expected_count
        mock_session.execute.return_value = mock_result

        # Act
        count = await repository.count_entity_events("workspace", entity_id)

        # Assert
        assert count == expected_count
        mock_session.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_count_entity_events_zero(self, repository, mock_session):
        """Test counting when no events exist."""
        # Arrange
        entity_id = uuid4()
        mock_result = Mock()
        mock_result.scalar_one.return_value = 0
        mock_session.execute.return_value = mock_result

        # Act
        count = await repository.count_entity_events("workspace", entity_id)

        # Assert
        assert count == 0

    # ==================== LOGGING TESTS ====================

    @patch('core_platform.repositories.audit.event_store_repository.logger')
    @pytest.mark.asyncio
    async def test_logging_on_success(self, mock_logger, repository, sample_event_data):
        """Test that successful operations are logged."""
        # Act
        await repository.create_event(**sample_event_data)

        # Assert - verify logging was called
        assert mock_logger.info.called

    @patch('core_platform.repositories.audit.event_store_repository.logger')
    @pytest.mark.asyncio
    async def test_logging_on_error(self, mock_logger, repository, mock_session, sample_event_data):
        """Test that errors are logged."""
        # Arrange
        mock_session.flush.side_effect = Exception("Test error")

        # Act & Assert
        with pytest.raises(Exception):
            await repository.create_event(**sample_event_data)

        # Verify error was logged
        assert mock_logger.error.called
