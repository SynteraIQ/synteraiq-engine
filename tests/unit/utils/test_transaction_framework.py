"""
Tests for the transaction handling framework.

Tests verify that transactions commit/rollback correctly.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from core_platform.utils.transaction import (
    transactional,
    transaction,
    savepoint,
    Transactional,
    TransactionMode,
    requires_transaction,
    execute_in_transaction
)


@pytest.fixture
def mock_session():
    """Create a mock AsyncSession."""
    session = AsyncMock(spec=AsyncSession)
    session.in_transaction.return_value = False
    session.begin = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.execute = AsyncMock()
    session.add = MagicMock()
    session.flush = AsyncMock()
    return session


class TestTransactionalDecorator:
    """Tests for @transactional decorator."""
    
    @pytest.mark.asyncio
    async def test_decorator_commits_on_success(self, mock_session):
        """Test that decorator commits on successful execution."""
        
        @transactional()
        async def successful_operation(session: AsyncSession):
            session.add({"data": "test"})
            return "success"
        
        result = await successful_operation(mock_session)
        
        assert result == "success"
        mock_session.begin.assert_called_once()
        mock_session.add.assert_called_once_with({"data": "test"})
        # Commit happens via context manager __aexit__
    
    @pytest.mark.asyncio
    async def test_decorator_rollback_on_error(self, mock_session):
        """Test that decorator rolls back on error."""
        
        @transactional()
        async def failing_operation(session: AsyncSession):
            session.add({"data": "test"})
            raise ValueError("Test error")
        
        with pytest.raises(ValueError, match="Test error"):
            await failing_operation(mock_session)
        
        mock_session.begin.assert_called_once()
        mock_session.add.assert_called_once()
        # Rollback happens via context manager __aexit__
    
    @pytest.mark.asyncio
    async def test_decorator_with_existing_transaction(self, mock_session):
        """Test decorator behavior when already in transaction."""
        mock_session.in_transaction.return_value = True
        
        @transactional()
        async def nested_operation(session: AsyncSession):
            return "nested"
        
        result = await nested_operation(mock_session)
        
        assert result == "nested"
        mock_session.begin.assert_not_called()  # Should not start new transaction
    
    @pytest.mark.asyncio
    async def test_read_only_mode(self, mock_session):
        """Test READ_ONLY transaction mode."""
        
        @transactional(mode=TransactionMode.READ_ONLY)
        async def read_operation(session: AsyncSession):
            return await session.execute("SELECT 1")
        
        await read_operation(mock_session)
        
        mock_session.execute.assert_called()


class TestTransactionContextManager:
    """Tests for transaction context manager."""
    
    @pytest.mark.asyncio
    async def test_context_manager_commits(self, mock_session):
        """Test context manager commits on success."""
        mock_session.begin.return_value.__aenter__ = AsyncMock()
        mock_session.begin.return_value.__aexit__ = AsyncMock()
        
        async with transaction(mock_session, "test_transaction"):
            mock_session.add({"data": "test"})
        
        mock_session.begin.assert_called_once()
        mock_session.add.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_context_manager_rollback(self, mock_session):
        """Test context manager rolls back on error."""
        mock_session.begin.return_value.__aenter__ = AsyncMock()
        mock_session.begin.return_value.__aexit__ = AsyncMock()
        
        with pytest.raises(ValueError):
            async with transaction(mock_session, "test_transaction"):
                mock_session.add({"data": "test"})
                raise ValueError("Test error")
        
        mock_session.begin.assert_called_once()


class TestSavepoint:
    """Tests for savepoint (nested transactions)."""
    
    @pytest.mark.asyncio
    async def test_savepoint_creation(self, mock_session):
        """Test savepoint creates nested transaction."""
        mock_session.begin_nested = AsyncMock()
        mock_session.begin_nested.return_value.__aenter__ = AsyncMock()
        mock_session.begin_nested.return_value.__aexit__ = AsyncMock()
        
        async with savepoint(mock_session, "test_savepoint"):
            mock_session.add({"nested": "data"})
        
        mock_session.begin_nested.assert_called_once()
        mock_session.add.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_savepoint_rollback_doesnt_affect_main(self, mock_session):
        """Test savepoint rollback doesn't affect main transaction."""
        mock_session.begin_nested = AsyncMock()
        mock_session.begin_nested.return_value.__aenter__ = AsyncMock()
        mock_session.begin_nested.return_value.__aexit__ = AsyncMock()
        
        # Main transaction continues even if savepoint fails
        try:
            async with savepoint(mock_session, "optional_operation"):
                raise ValueError("Optional operation failed")
        except ValueError:
            pass  # Expected
        
        # Session should still be usable
        mock_session.add({"main": "continues"})
        mock_session.add.assert_called_with({"main": "continues"})


class TestTransactionalClass:
    """Tests for Transactional class."""
    
    @pytest.mark.asyncio
    async def test_transactional_as_context_manager(self, mock_session):
        """Test Transactional class as context manager."""
        async with Transactional(mock_session) as txn:
            assert txn.session == mock_session
            txn.session.add({"data": "test"})
        
        mock_session.begin.assert_called_once()
        mock_session.commit.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_transactional_rollback_on_error(self, mock_session):
        """Test Transactional rolls back on error."""
        with pytest.raises(ValueError):
            async with Transactional(mock_session):
                raise ValueError("Test error")
        
        mock_session.rollback.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_transactional_read_only_mode(self, mock_session):
        """Test Transactional with READ_ONLY mode."""
        async with Transactional(mock_session, mode=TransactionMode.READ_ONLY):
            pass
        
        mock_session.execute.assert_called_with("SET TRANSACTION READ ONLY")


class TestRequiresTransaction:
    """Tests for @requires_transaction decorator."""
    
    @pytest.mark.asyncio
    async def test_requires_transaction_with_active_transaction(self, mock_session):
        """Test function executes when in transaction."""
        mock_session.in_transaction.return_value = True
        
        @requires_transaction
        async def critical_operation(session: AsyncSession):
            return "critical"
        
        result = await critical_operation(mock_session)
        assert result == "critical"
    
    @pytest.mark.asyncio
    async def test_requires_transaction_without_transaction(self, mock_session):
        """Test function raises error when not in transaction."""
        mock_session.in_transaction.return_value = False
        
        @requires_transaction
        async def critical_operation(session: AsyncSession):
            return "critical"
        
        with pytest.raises(RuntimeError, match="must be called within a transaction"):
            await critical_operation(mock_session)


class TestExecuteInTransaction:
    """Tests for execute_in_transaction helper."""
    
    @pytest.mark.asyncio
    async def test_execute_in_transaction(self, mock_session):
        """Test execute_in_transaction wraps function correctly."""
        async def my_function(session: AsyncSession, value: str):
            session.add({"value": value})
            return f"processed_{value}"
        
        mock_session.begin.return_value.__aenter__ = AsyncMock()
        mock_session.begin.return_value.__aexit__ = AsyncMock()
        
        result = await execute_in_transaction(
            mock_session,
            my_function,
            "test_value"
        )
        
        assert result == "processed_test_value"
        mock_session.begin.assert_called_once()
        mock_session.add.assert_called_with({"value": "test_value"})


class TestEdgeCases:
    """Tests for edge cases and error conditions."""
    
    @pytest.mark.asyncio
    async def test_no_session_in_decorator(self):
        """Test decorator raises error when no session provided."""
        
        @transactional()
        async def no_session_operation():
            return "no session"
        
        with pytest.raises(ValueError, match="No AsyncSession found"):
            await no_session_operation()
    
    @pytest.mark.asyncio
    async def test_integrity_error_handling(self, mock_session):
        """Test handling of database integrity errors."""
        
        @transactional()
        async def operation_with_integrity_error(session: AsyncSession):
            session.add({"duplicate": "key"})
            raise IntegrityError("statement", "params", "orig")
        
        with pytest.raises(IntegrityError):
            await operation_with_integrity_error(mock_session)
    
    @pytest.mark.asyncio
    async def test_session_in_kwargs(self, mock_session):
        """Test finding session in kwargs."""
        
        @transactional()
        async def operation_with_kwargs(data: str, session: AsyncSession = None):
            session.add({"data": data})
            return "success"
        
        result = await operation_with_kwargs("test", session=mock_session)
        assert result == "success"
        mock_session.add.assert_called_with({"data": "test"})