"""
Unit tests: platform role assign after soft-remove (restore path).

Removal sets user_roles.deleted_at; re-assign must restore or unique constraint fails.
"""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from core_platform.repositories.core.user_role import UserRoleRepository
from core_platform.services.core.user_role_service import UserRoleService


@pytest.mark.asyncio
@pytest.mark.unit
async def test_repository_assign_role_uses_include_deleted_and_restores():
    """Soft-deleted assignment triggers restore, not create."""
    session = AsyncMock()
    actor_id = uuid4()
    uid, rid, aid = uuid4(), uuid4(), uuid4()
    repo = UserRoleRepository(session, current_user_id=actor_id)

    existing = MagicMock()
    existing.id = uuid4()
    existing.user_id = uid
    existing.role_id = rid
    existing.account_id = aid
    existing.deleted_at = datetime.utcnow()

    restored = MagicMock()
    restored.id = existing.id
    restored.deleted_at = None

    with patch.object(
        UserRoleRepository, "get_user_role", new_callable=AsyncMock
    ) as mock_get:
        with patch.object(UserRoleRepository, "restore", new_callable=AsyncMock) as mock_restore:
            with patch.object(UserRoleRepository, "flush", new_callable=AsyncMock):
                mock_get.return_value = existing
                mock_restore.return_value = restored

                out = await repo.assign_role(
                    user_id=uid,
                    role_id=rid,
                    account_id=aid,
                )

                mock_get.assert_called_once()
                call_kw = mock_get.call_args.kwargs
                assert call_kw["include_deleted"] is True
                assert call_kw["user_id"] == uid
                assert call_kw["role_id"] == rid
                assert call_kw["account_id"] == aid

                mock_restore.assert_called_once_with(existing.id)
                assert restored.assigned_by == actor_id
                assert restored.updated_by == actor_id
                assert out is restored


@pytest.mark.asyncio
@pytest.mark.unit
async def test_repository_assign_role_idempotent_when_active():
    """Active assignment is returned without restore or create."""
    session = AsyncMock()
    uid, rid, aid = uuid4(), uuid4(), uuid4()
    repo = UserRoleRepository(session)

    existing = MagicMock()
    existing.id = uuid4()
    existing.deleted_at = None

    with patch.object(
        UserRoleRepository, "get_user_role", new_callable=AsyncMock
    ) as mock_get:
        with patch.object(UserRoleRepository, "create", new_callable=AsyncMock) as mock_create:
            mock_get.return_value = existing

            out = await repo.assign_role(
                user_id=uid,
                role_id=rid,
                account_id=aid,
            )

            mock_create.assert_not_called()
            assert out is existing


@pytest.mark.asyncio
@pytest.mark.unit
async def test_service_assign_role_delegates_to_repository():
    """UserRoleService.assign_role uses repository (restore path covered)."""
    session = AsyncMock()
    uid, rid, aid = uuid4(), uuid4(), uuid4()
    actor_id = uuid4()

    user = MagicMock()
    user.email = "u@test.com"
    role = MagicMock()
    role.name = "Test Role"

    ur = MagicMock()
    ur.id = uuid4()
    ur.user_id = uid
    ur.role_id = rid
    ur.account_id = aid

    with patch(
        "core_platform.services.core.user_role_service.UserRepository"
    ) as mock_ur:
        with patch(
            "core_platform.services.core.user_role_service.RoleRepository"
        ) as mock_rr:
            mock_ur.return_value.get_by_id = AsyncMock(return_value=user)
            mock_rr.return_value.get_by_id = AsyncMock(return_value=role)

            with patch.object(
                UserRoleRepository, "assign_role", new_callable=AsyncMock
            ) as mock_assign:
                mock_assign.return_value = ur

                svc = UserRoleService(session)
                result = await svc.assign_role(
                    user_id=uid,
                    role_id=rid,
                    account_id=aid,
                    assigned_by=actor_id,
                )

                assert result.success is True
                assert result.data is ur
                mock_assign.assert_called_once_with(
                    user_id=uid,
                    role_id=rid,
                    account_id=aid,
                )
