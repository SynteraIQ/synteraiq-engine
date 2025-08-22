"""
Unit tests for the ORM utility framework.

Tests BaseRepository, QueryBuilder, and related utilities.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timedelta
from uuid import UUID, uuid4
from typing import Optional, List

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from core_platform.repositories.base_repository import BaseRepository
from core_platform.repositories.cached_repository import CachedRepository
from core_platform.repositories.repository_factory import RepositoryFactory
from core_platform.utils.query_builder import QueryBuilder, AggregateBuilder


# Mock entity for testing
class MockEntity:
    """Mock entity class for testing."""
    def __init__(self, **kwargs):
        self.id = kwargs.get('id', uuid4())
        self.name = kwargs.get('name', 'Test')
        self.status = kwargs.get('status', 'ACTIVE')
        self.created_at = kwargs.get('created_at', datetime.utcnow())
        self.updated_at = kwargs.get('updated_at', datetime.utcnow())
        self.deleted_at = kwargs.get('deleted_at', None)
        self.account_id = kwargs.get('account_id', uuid4())
        
        for key, value in kwargs.items():
            if not hasattr(self, key):
                setattr(self, key, value)


@pytest.fixture
def mock_session():
    """Create a mock AsyncSession."""
    session = AsyncMock(spec=AsyncSession)
    session.add = MagicMock()
    session.add_all = MagicMock()
    session.delete = AsyncMock()
    session.flush = AsyncMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    return session


@pytest.fixture
def base_repo(mock_session):
    """Create a BaseRepository instance."""
    return BaseRepository(MockEntity, mock_session)


class TestBaseRepositoryCreate:
    """Tests for create operations."""
    
    @pytest.mark.asyncio
    async def test_create_single_entity(self, base_repo, mock_session):
        """Test creating a single entity."""
        # Arrange
        test_data = {"name": "Test Entity", "status": "ACTIVE"}
        
        # Act
        result = await base_repo.create(**test_data)
        
        # Assert
        assert isinstance(result, MockEntity)
        assert result.name == "Test Entity"
        assert result.status == "ACTIVE"
        mock_session.add.assert_called_once()
        mock_session.flush.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_create_many_entities(self, base_repo, mock_session):
        """Test creating multiple entities."""
        # Arrange
        items = [
            {"name": "Entity 1", "status": "ACTIVE"},
            {"name": "Entity 2", "status": "PENDING"},
            {"name": "Entity 3", "status": "ACTIVE"}
        ]
        
        # Act
        results = await base_repo.create_many(items)
        
        # Assert
        assert len(results) == 3
        assert all(isinstance(r, MockEntity) for r in results)
        assert results[0].name == "Entity 1"
        assert results[1].status == "PENDING"
        mock_session.add_all.assert_called_once()
        mock_session.flush.assert_called_once()


class TestBaseRepositoryRead:
    """Tests for read operations."""
    
    @pytest.mark.asyncio
    async def test_get_by_id(self, base_repo, mock_session):
        """Test getting entity by ID."""
        # Arrange
        entity_id = uuid4()
        mock_entity = MockEntity(id=entity_id, name="Found")
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_entity
        mock_session.execute.return_value = mock_result
        
        # Act
        result = await base_repo.get_by_id(entity_id)
        
        # Assert
        assert result == mock_entity
        assert result.name == "Found"
        mock_session.execute.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_get_by_id_with_soft_delete(self, base_repo, mock_session):
        """Test get_by_id excludes soft-deleted by default."""
        # Arrange
        entity_id = uuid4()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result
        
        # Act
        result = await base_repo.get_by_id(entity_id, include_deleted=False)
        
        # Assert
        assert result is None
        # Verify the query was built correctly (would filter deleted_at)
        mock_session.execute.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_get_all_with_pagination(self, base_repo, mock_session):
        """Test getting all entities with pagination."""
        # Arrange
        entities = [MockEntity(name=f"Entity {i}") for i in range(5)]
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = entities
        mock_session.execute.return_value = mock_result
        
        # Act
        result = await base_repo.get_all(limit=10, offset=5)
        
        # Assert
        assert len(result) == 5
        assert result[0].name == "Entity 0"
        mock_session.execute.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_find_one(self, base_repo, mock_session):
        """Test finding single entity by filters."""
        # Arrange
        mock_entity = MockEntity(name="Unique", status="ACTIVE")
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = mock_entity
        mock_session.execute.return_value = mock_result
        
        # Act
        result = await base_repo.find_one(name="Unique", status="ACTIVE")
        
        # Assert
        assert result == mock_entity
        assert result.name == "Unique"
        mock_session.execute.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_find_many_with_sorting(self, base_repo, mock_session):
        """Test finding multiple entities with sorting."""
        # Arrange
        entities = [MockEntity(name=f"Entity {i}") for i in range(3)]
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = entities
        mock_session.execute.return_value = mock_result
        
        # Act
        result = await base_repo.find_many(
            filters={"status": "ACTIVE"},
            order_by=["-created_at"],  # Use list with '-' prefix for DESC
            limit=10
        )
        
        # Assert
        assert len(result) == 3
        mock_session.execute.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_count(self, base_repo, mock_session):
        """Test counting entities."""
        # Arrange
        mock_result = MagicMock()
        mock_result.scalar.return_value = 42
        mock_session.execute.return_value = mock_result
        
        # Act
        result = await base_repo.count(status="ACTIVE")
        
        # Assert
        assert result == 42
        mock_session.execute.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_exists(self, base_repo, mock_session):
        """Test checking entity existence."""
        # Arrange
        mock_result = MagicMock()
        mock_result.scalar.return_value = 1
        mock_session.execute.return_value = mock_result
        
        # Act
        result = await base_repo.exists(name="Test")
        
        # Assert
        assert result is True
        mock_session.execute.assert_called_once()


class TestBaseRepositoryUpdate:
    """Tests for update operations."""
    
    @pytest.mark.asyncio
    async def test_update_entity(self, base_repo, mock_session):
        """Test updating an entity."""
        # Arrange
        entity = MockEntity(name="Old", status="PENDING")
        
        # Act
        result = await base_repo.update(entity, name="New", status="ACTIVE")
        
        # Assert
        assert result.name == "New"
        assert result.status == "ACTIVE"
        mock_session.flush.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_update_by_id(self, base_repo, mock_session):
        """Test updating entity by ID."""
        # Arrange
        entity_id = uuid4()
        entity = MockEntity(id=entity_id, name="Old")
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = entity
        mock_session.execute.return_value = mock_result
        
        # Act
        result = await base_repo.update_by_id(entity_id, name="Updated")
        
        # Assert
        assert result.name == "Updated"
        mock_session.flush.assert_called()
    
    @pytest.mark.asyncio
    async def test_update_many(self, base_repo, mock_session):
        """Test updating multiple entities."""
        # Arrange
        entities = [MockEntity(status="PENDING") for _ in range(3)]
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = entities
        mock_session.execute.return_value = mock_result
        
        # Act
        count = await base_repo.update_many(
            filters={"status": "PENDING"},
            updates={"status": "ACTIVE"}
        )
        
        # Assert
        assert count == 3
        assert all(e.status == "ACTIVE" for e in entities)
        mock_session.flush.assert_called()


class TestBaseRepositoryDelete:
    """Tests for delete operations."""
    
    @pytest.mark.asyncio
    async def test_soft_delete(self, base_repo, mock_session):
        """Test soft deleting an entity."""
        # Arrange
        entity = MockEntity(deleted_at=None)
        
        # Act
        result = await base_repo.delete(entity, soft=True)
        
        # Assert
        assert result is True
        assert entity.deleted_at is not None
        mock_session.flush.assert_called_once()
        mock_session.delete.assert_not_called()
    
    @pytest.mark.asyncio
    async def test_hard_delete(self, base_repo, mock_session):
        """Test hard deleting an entity."""
        # Arrange
        entity = MockEntity()
        
        # Act
        result = await base_repo.delete(entity, soft=False)
        
        # Assert
        assert result is True
        mock_session.delete.assert_called_once_with(entity)
        mock_session.flush.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_delete_by_id(self, base_repo, mock_session):
        """Test deleting entity by ID."""
        # Arrange
        entity_id = uuid4()
        entity = MockEntity(id=entity_id)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = entity
        mock_session.execute.return_value = mock_result
        
        # Act
        result = await base_repo.delete_by_id(entity_id)
        
        # Assert
        assert result is True
        assert entity.deleted_at is not None
        mock_session.flush.assert_called()
    
    @pytest.mark.asyncio
    async def test_restore(self, base_repo, mock_session):
        """Test restoring a soft-deleted entity."""
        # Arrange
        entity_id = uuid4()
        entity = MockEntity(id=entity_id, deleted_at=datetime.utcnow())
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = entity
        mock_session.execute.return_value = mock_result
        
        # Act
        result = await base_repo.restore(entity_id)
        
        # Assert
        assert result == entity
        assert result.deleted_at is None
        mock_session.flush.assert_called_once()


class TestPagination:
    """Tests for pagination functionality."""
    
    @pytest.mark.asyncio
    async def test_find_with_pagination(self, base_repo, mock_session):
        """Test pagination returns correct results."""
        # Arrange
        # Mock find_many to return items
        entities = [MockEntity(name=f"Entity {i}") for i in range(5)]
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = entities
        
        # Mock count to return total
        count_result = MagicMock()
        count_result.scalar_one.return_value = 25
        
        mock_session.execute.side_effect = [mock_result, count_result]
        
        # Act
        items, total, pages = await base_repo.find_with_pagination(
            page=2,
            page_size=5,
            filters={"status": "ACTIVE"}
        )
        
        # Assert
        assert len(items) == 5
        assert total == 25
        assert pages == 5  # 25 items / 5 per page
        assert mock_session.execute.call_count == 2


class TestCachedRepository:
    """Tests for cached repository."""
    
    @pytest.mark.asyncio
    async def test_cache_hit(self, mock_session):
        """Test cache returns cached value."""
        # Arrange
        repo = CachedRepository(MockEntity, mock_session, cache_ttl=300)
        entity_id = uuid4()
        entity = MockEntity(id=entity_id, name="Cached")
        
        # First call - populate cache
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = entity
        mock_session.execute.return_value = mock_result
        
        # Act
        first = await repo.get_by_id(entity_id)
        second = await repo.get_by_id(entity_id)  # Should hit cache
        
        # Assert
        assert first == entity
        assert second == entity
        mock_session.execute.assert_called_once()  # Only called once
    
    @pytest.mark.asyncio
    async def test_cache_clear(self, mock_session):
        """Test clearing cache."""
        # Arrange
        repo = CachedRepository(MockEntity, mock_session)
        entity_id = uuid4()
        entity = MockEntity(id=entity_id)
        repo.cache[f"MockEntity:{entity_id}"] = entity
        
        # Act
        repo.clear_cache(entity_id)
        
        # Assert
        assert f"MockEntity:{entity_id}" not in repo.cache
    
    @pytest.mark.asyncio
    async def test_bypass_cache(self, mock_session):
        """Test bypassing cache."""
        # Arrange
        repo = CachedRepository(MockEntity, mock_session)
        entity_id = uuid4()
        cached_entity = MockEntity(id=entity_id, name="Cached")
        fresh_entity = MockEntity(id=entity_id, name="Fresh")
        
        # Setup cache
        repo.cache[f"MockEntity:{entity_id}"] = cached_entity
        
        # Setup mock for fresh fetch
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = fresh_entity
        mock_session.execute.return_value = mock_result
        
        # Act
        result = await repo.get_by_id(entity_id, use_cache=False)
        
        # Assert
        assert result == fresh_entity
        assert result.name == "Fresh"
        mock_session.execute.assert_called_once()


class TestRepositoryFactory:
    """Tests for repository factory."""
    
    def test_get_repository_singleton(self, mock_session):
        """Test factory returns same instance for same model."""
        # Arrange
        factory = RepositoryFactory(mock_session)
        
        # Act
        repo1 = factory.get_repository(MockEntity)
        repo2 = factory.get_repository(MockEntity)
        
        # Assert
        assert repo1 is repo2
    
    def test_get_cached_repository(self, mock_session):
        """Test factory creates cached repository."""
        # Arrange
        factory = RepositoryFactory(mock_session)
        
        # Act
        cached = factory.get_repository(MockEntity, cached=True)
        regular = factory.get_repository(MockEntity, cached=False)
        
        # Assert
        assert isinstance(cached, CachedRepository)
        assert isinstance(regular, BaseRepository)
        assert cached is not regular


class TestQueryBuilder:
    """Tests for QueryBuilder."""
    
    def test_filter_basic(self):
        """Test basic filtering."""
        # Arrange
        builder = QueryBuilder(MockEntity)
        
        # Act
        builder.filter(name="Test", status="ACTIVE")
        
        # Assert
        assert len(builder.conditions) == 2
    
    def test_filter_like(self):
        """Test LIKE filtering."""
        # Arrange
        builder = QueryBuilder(MockEntity)
        
        # Act
        builder.filter_like("name", "%test%")
        
        # Assert
        assert len(builder.conditions) == 1
    
    def test_filter_contains(self):
        """Test contains filtering."""
        # Arrange
        builder = QueryBuilder(MockEntity)
        
        # Act
        builder.filter_contains("name", "test")
        
        # Assert
        assert len(builder.conditions) == 1
    
    def test_filter_between(self):
        """Test between filtering."""
        # Arrange
        builder = QueryBuilder(MockEntity)
        start = datetime.utcnow() - timedelta(days=7)
        end = datetime.utcnow()
        
        # Act
        builder.filter_between("created_at", start, end)
        
        # Assert
        assert len(builder.conditions) == 1
    
    def test_pagination(self):
        """Test pagination in query builder."""
        # Arrange
        builder = QueryBuilder(MockEntity)
        
        # Act
        builder.paginate(page=3, size=20)
        
        # Assert
        assert builder._limit == 20
        assert builder._offset == 40  # (3-1) * 20
    
    def test_order_by(self):
        """Test ordering."""
        # Arrange
        builder = QueryBuilder(MockEntity)
        
        # Act
        builder.order_by("created_at", "desc")
        
        # Assert
        assert len(builder.order_by_clauses) == 1
    
    def test_build_query(self):
        """Test building final query."""
        # Arrange
        builder = QueryBuilder(MockEntity)
        
        # Act
        builder.filter(status="ACTIVE")
        builder.order_by("created_at")
        builder.limit(10)
        query = builder.build()
        
        # Assert
        assert query is not None
        # Query would have filters, order, and limit applied


class TestAggregateBuilder:
    """Tests for AggregateBuilder."""
    
    @pytest.mark.asyncio
    async def test_count_aggregate(self, mock_session):
        """Test COUNT aggregate."""
        # Arrange
        builder = AggregateBuilder(MockEntity, mock_session)
        mock_result = MagicMock()
        mock_result.__iter__ = lambda self: iter([{"count": 10}])
        mock_session.execute.return_value = mock_result
        
        # Act
        builder.count("id", "total")
        result = await builder.execute()
        
        # Assert
        assert result[0]["count"] == 10
        mock_session.execute.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_multiple_aggregates(self, mock_session):
        """Test multiple aggregates."""
        # Arrange
        builder = AggregateBuilder(MockEntity, mock_session)
        mock_result = MagicMock()
        mock_result.__iter__ = lambda self: iter([{
            "count": 10,
            "sum": 1000,
            "avg": 100
        }])
        mock_session.execute.return_value = mock_result
        
        # Act
        builder.count("id", "count")
        builder.sum("amount", "sum")
        builder.avg("amount", "avg")
        result = await builder.execute()
        
        # Assert
        assert result[0]["count"] == 10
        assert result[0]["sum"] == 1000
        assert result[0]["avg"] == 100
    
    @pytest.mark.asyncio
    async def test_group_by(self, mock_session):
        """Test GROUP BY in aggregates."""
        # Arrange
        builder = AggregateBuilder(MockEntity, mock_session)
        mock_result = MagicMock()
        mock_result.__iter__ = lambda self: iter([
            {"status": "ACTIVE", "count": 5},
            {"status": "PENDING", "count": 3}
        ])
        mock_session.execute.return_value = mock_result
        
        # Act
        builder.count("id", "count")
        builder.group_by("status")
        result = await builder.execute()
        
        # Assert
        assert len(result) == 2
        assert result[0]["status"] == "ACTIVE"
        assert result[0]["count"] == 5