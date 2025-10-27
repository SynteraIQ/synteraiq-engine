"""
Playbook Validator

Centralized validation for playbook context across all endpoints.
Ensures playbooks exist, are active, and belong to the correct account.
"""

from uuid import UUID
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import HTTPException, status

from core_platform.repositories.playbook_repository import PlaybookRepository
from core_platform.entities.playbook.playbook import Playbook
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class PlaybookValidator:
    """
    Centralized playbook validation for all endpoints.

    Usage:
        validator = PlaybookValidator(session)
        playbook = await validator.validate_playbook(
            playbook_id=playbook_id,
            account_id=current_user.account_id,
            require_active=True
        )
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.playbook_repo = PlaybookRepository(session)

    async def validate_playbook(
        self,
        playbook_id: UUID,
        account_id: UUID,
        require_active: bool = True,
        allowed_statuses: Optional[list[str]] = None
    ) -> Playbook:
        """
        Validate playbook exists, belongs to account, and meets status requirements.

        Args:
            playbook_id: Playbook UUID to validate
            account_id: Account UUID that must own the playbook
            require_active: If True, playbook must have status='active' (default: True)
            allowed_statuses: Optional list of allowed statuses (overrides require_active)

        Returns:
            Playbook entity if valid

        Raises:
            HTTPException: 404 if not found, 403 if wrong account, 400 if invalid status
        """
        # 1. Check playbook exists
        playbook = await self.playbook_repo.get_by_id(playbook_id, account_id)

        if not playbook:
            logger.warning(
                f"Playbook not found",
                extra={
                    "playbook_id": str(playbook_id),
                    "account_id": str(account_id)
                }
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "error": "Playbook not found",
                    "playbook_id": str(playbook_id),
                    "message": "The requested playbook does not exist"
                }
            )

        # 2. Check playbook belongs to account
        if playbook.account_id != account_id:
            logger.warning(
                f"Playbook access denied - wrong account",
                extra={
                    "playbook_id": str(playbook_id),
                    "playbook_account_id": str(playbook.account_id),
                    "requested_account_id": str(account_id)
                }
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "error": "Access denied",
                    "playbook_id": str(playbook_id),
                    "message": "This playbook does not belong to your account"
                }
            )

        # 3. Check playbook status
        if allowed_statuses:
            # Use custom allowed statuses
            if playbook.status not in allowed_statuses:
                logger.warning(
                    f"Playbook has invalid status",
                    extra={
                        "playbook_id": str(playbook_id),
                        "current_status": playbook.status,
                        "allowed_statuses": allowed_statuses
                    }
                )
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "error": "Invalid playbook status",
                        "playbook_id": str(playbook_id),
                        "current_status": playbook.status,
                        "allowed_statuses": allowed_statuses,
                        "message": f"Playbook status must be one of: {', '.join(allowed_statuses)}"
                    }
                )
        elif require_active:
            # Default: require 'active' status
            if playbook.status != 'active':
                logger.warning(
                    f"Playbook is not active",
                    extra={
                        "playbook_id": str(playbook_id),
                        "current_status": playbook.status
                    }
                )
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "error": "Playbook not active",
                        "playbook_id": str(playbook_id),
                        "current_status": playbook.status,
                        "message": f"Playbook is {playbook.status}. Only active playbooks can be used."
                    }
                )

        # 4. Log successful validation
        logger.info(
            f"✅ Playbook validated",
            extra={
                "playbook_id": str(playbook_id),
                "playbook_name": playbook.name,
                "playbook_code": playbook.code,
                "playbook_version": playbook.version,
                "account_id": str(account_id)
            }
        )

        return playbook

    async def validate_playbook_by_code(
        self,
        playbook_code: str,
        account_id: UUID,
        require_active: bool = True
    ) -> Playbook:
        """
        Validate playbook by code instead of UUID.

        Useful for:
        - Frontend lookups (e.g., 'capex-iq')
        - API endpoints that accept code instead of UUID

        Args:
            playbook_code: Playbook code (e.g., 'capex-iq')
            account_id: Account UUID
            require_active: If True, playbook must be active

        Returns:
            Playbook entity if valid

        Raises:
            HTTPException: If not found or invalid
        """
        # Find by code and account
        playbook = await self.playbook_repo.get_by_code(
            code=playbook_code,
            account_id=account_id
        )

        if not playbook:
            logger.warning(
                f"Playbook not found by code",
                extra={
                    "playbook_code": playbook_code,
                    "account_id": str(account_id)
                }
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "error": "Playbook not found",
                    "playbook_code": playbook_code,
                    "message": f"No playbook with code '{playbook_code}' found for your account"
                }
            )

        # Validate status if required
        if require_active and playbook.status != 'active':
            logger.warning(
                f"Playbook found but not active",
                extra={
                    "playbook_code": playbook_code,
                    "current_status": playbook.status
                }
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error": "Playbook not active",
                    "playbook_code": playbook_code,
                    "current_status": playbook.status,
                    "message": f"Playbook '{playbook_code}' is {playbook.status}"
                }
            )

        logger.info(
            f"✅ Playbook validated by code",
            extra={
                "playbook_code": playbook_code,
                "playbook_id": str(playbook.id),
                "playbook_name": playbook.name
            }
        )

        return playbook


# Convenience function for quick validation
async def validate_playbook(
    playbook_id: UUID,
    account_id: UUID,
    session: AsyncSession,
    require_active: bool = True
) -> Playbook:
    """
    Quick validation function for use in endpoints.

    Usage:
        playbook = await validate_playbook(
            playbook_id=playbook_id,
            account_id=current_user.account_id,
            session=session
        )
    """
    validator = PlaybookValidator(session)
    return await validator.validate_playbook(
        playbook_id=playbook_id,
        account_id=account_id,
        require_active=require_active
    )

