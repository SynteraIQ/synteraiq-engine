"""
Playbook Mapper - Maps playbook entities to response contracts

Following the established pattern:
- Direct entity to contract mapping
- No intermediate dict conversions
- Returns Pydantic response models
"""

from typing import List

from core_platform.entities.playbook import Playbook
from api_gateway.contracts.v1.core.playbook import (
    PlaybookResponse,
    PlaybookListItem
)


class PlaybookMapper:
    """Maps playbook entities to response contracts"""

    @staticmethod
    def to_response(playbook: Playbook) -> PlaybookResponse:
        """
        Convert Playbook entity to PlaybookResponse contract (detailed view).

        Args:
            playbook: Playbook entity

        Returns:
            PlaybookResponse instance with all fields
        """
        return PlaybookResponse(
            id=playbook.id,
            code=playbook.code,
            slug=playbook.slug,
            name=playbook.name,
            version=playbook.version,
            domain=playbook.domain,
            description=playbook.description,
            is_custom=playbook.is_custom,
            status=playbook.status,
            workspace_id=playbook.workspace_id,
            department_id=playbook.department_id,
            manifest=playbook.manifest,
            current_fiscal_year=playbook.current_fiscal_year,
            current_fiscal_year_display=playbook.current_fiscal_year_display,
            fiscal_years=playbook.fiscal_years,
            created_at=playbook.created_at,
            updated_at=playbook.updated_at,
            created_by=playbook.created_by,
            updated_by=playbook.updated_by
        )

    @staticmethod
    def to_list_item(playbook: Playbook) -> PlaybookListItem:
        """
        Convert Playbook entity to PlaybookListItem contract (list view).

        Args:
            playbook: Playbook entity

        Returns:
            PlaybookListItem instance with minimal fields
        """
        return PlaybookListItem(
            id=playbook.id,
            code=playbook.code,
            slug=playbook.slug,
            name=playbook.name,
            version=playbook.version,
            domain=playbook.domain,
            description=playbook.description,
            is_custom=playbook.is_custom,
            status=playbook.status,
            workspace_id=playbook.workspace_id,
            department_id=playbook.department_id,
            manifest=playbook.manifest,  # NEW: Include manifest in list response
            current_fiscal_year=playbook.current_fiscal_year,
            current_fiscal_year_display=playbook.current_fiscal_year_display,
            fiscal_years=playbook.fiscal_years,
            created_at=playbook.created_at,
            updated_at=playbook.updated_at
        )

    @staticmethod
    def to_list_response(playbooks: List[Playbook]) -> List[PlaybookListItem]:
        """
        Convert list of Playbook entities to list of PlaybookListItem contracts.

        Args:
            playbooks: List of Playbook entities

        Returns:
            List of PlaybookListItem instances
        """
        return [PlaybookMapper.to_list_item(pb) for pb in playbooks]
