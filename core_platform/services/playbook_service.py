"""
Playbook Service

Business logic for playbook management
"""

import logging
from typing import Optional, List, Dict, Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.playbook import Playbook
from core_platform.repositories.playbook_repository import PlaybookRepository
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.services.audit import audit_event
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class PlaybookService:
    """Service for playbook business logic"""

    def __init__(self, session: AsyncSession):
        self.session = session
        self._repo = PlaybookRepository(session)
        self.logger = logger

    async def list_playbooks(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        department_id: Optional[UUID] = None,
        domain: Optional[str] = None,
        status: Optional[str] = None,
        is_custom: Optional[bool] = None
    ) -> ServiceResult[List[Playbook]]:
        """
        List playbooks for an account

        Args:
            account_id: Account ID
            workspace_id: Optional workspace filter
            department_id: Optional department filter
            domain: Optional domain filter
            status: Optional status filter
            is_custom: Optional custom filter

        Returns:
            ServiceResult with list of playbooks
        """
        try:
            playbooks = await self._repo.list_by_account(
                account_id=account_id,
                workspace_id=workspace_id,
                department_id=department_id,
                domain=domain,
                status=status,
                is_custom=is_custom
            )

            return ServiceResult.success_result(
                message=f"Retrieved {len(playbooks)} playbooks",
                data=playbooks
            )
        except Exception as e:
            self.logger.error(f"Error listing playbooks: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to list playbooks: {str(e)}",
                errors=["LIST_ERROR"]
            )

    async def get_playbook(
        self,
        playbook_id: UUID,
        account_id: UUID
    ) -> ServiceResult[Optional[Playbook]]:
        """
        Get a single playbook by ID

        Args:
            playbook_id: Playbook ID
            account_id: Account ID

        Returns:
            ServiceResult with playbook or None
        """
        try:
            playbook = await self._repo.get_by_id(playbook_id, account_id)

            if not playbook:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.NOT_FOUND,
                    message="Playbook not found",
                    data=None
                )

            return ServiceResult.success_result(
                message="Playbook retrieved successfully",
                data=playbook
            )
        except Exception as e:
            self.logger.error(f"Error getting playbook {playbook_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to get playbook: {str(e)}",
                errors=["GET_ERROR"]
            )

    async def get_playbook_by_code(
        self,
        code: str,
        account_id: UUID
    ) -> ServiceResult[Optional[Playbook]]:
        """
        Get playbook by code

        Args:
            code: Playbook code
            account_id: Account ID

        Returns:
            ServiceResult with playbook or None
        """
        try:
            playbook = await self._repo.get_by_code(code, account_id)

            if not playbook:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.NOT_FOUND,
                    message=f"Playbook with code '{code}' not found",
                    data=None
                )

            return ServiceResult.success_result(
                message="Playbook retrieved successfully",
                data=playbook
            )
        except Exception as e:
            self.logger.error(f"Error getting playbook by code '{code}': {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to get playbook: {str(e)}",
                errors=["GET_ERROR"]
            )

    @audit_event(
        event_type="playbook.created",
        entity_type="playbook",
        extract_entity_id=lambda result: result.data.id,
        extract_payload=lambda args, kwargs, result: {
            "code": result.data.code,
            "name": result.data.name,
            "version": result.data.version,
            "domain": result.data.domain,
            "is_custom": result.data.is_custom,
            "status": result.data.status
        },
        extract_actor_id=lambda args, kwargs: kwargs.get("user_id")
    )
    async def create_playbook(
        self,
        account_id: UUID,
        code: str,
        name: str,
        version: str,
        domain: Optional[str],
        description: Optional[str],
        manifest: Dict[str, Any],
        workspace_id: Optional[UUID] = None,
        department_id: Optional[UUID] = None,
        is_custom: bool = True,
        status: str = "draft",
        user_id: Optional[UUID] = None
    ) -> ServiceResult[Playbook]:
        """
        Create a new playbook

        Args:
            account_id: Account ID
            code: Unique playbook code
            name: Playbook name
            version: Version string
            domain: Domain (finance, operations, etc.)
            description: Description
            manifest: Playbook configuration
            workspace_id: Optional workspace
            department_id: Optional department
            is_custom: Custom flag
            status: Status
            user_id: Creating user

        Returns:
            ServiceResult with created playbook
        """
        try:
            self.logger.info(f"Creating playbook '{code}' for account {account_id}")

            # Check if code already exists
            existing = await self._repo.get_by_code(code, account_id)
            if existing:
                self.logger.warning(f"Duplicate playbook code '{code}' for account {account_id}")
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.ALREADY_EXISTS,
                    message=f"Playbook with code '{code}' already exists",
                    data=None,
                    errors=["DUPLICATE_CODE"]
                )

            # Create playbook
            playbook = Playbook(
                account_id=account_id,
                workspace_id=workspace_id,
                department_id=department_id,
                code=code,
                name=name,
                version=version,
                domain=domain,
                description=description,
                is_custom=is_custom,
                status=status,
                manifest=manifest,
                created_by=user_id,
                updated_by=user_id
            )

            self.session.add(playbook)
            await self.session.flush()

            # Store entity reference for audit decorator
            self._last_entity = playbook

            self.logger.info(f"Created playbook '{code}' (ID: {playbook.id}) for account {account_id}")
            return ServiceResult.success_result(
                message="Playbook created successfully",
                data=playbook
            )

        except Exception as e:
            self.logger.error(f"Error creating playbook '{code}': {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to create playbook: {str(e)}",
                errors=["CREATE_ERROR"]
            )

    @audit_event(
        event_type="playbook.updated",
        entity_type="playbook",
        extract_entity_id=lambda result: result.data.id,
        extract_payload=lambda args, kwargs, result: {
            "code": result.data.code,
            "name": result.data.name,
            "version": result.data.version,
            "domain": result.data.domain,
            "status": result.data.status
        },
        extract_actor_id=lambda args, kwargs: kwargs.get("user_id")
    )
    async def update_playbook(
        self,
        playbook_id: UUID,
        account_id: UUID,
        user_id: UUID,
        name: Optional[str] = None,
        version: Optional[str] = None,
        domain: Optional[str] = None,
        description: Optional[str] = None,
        manifest: Optional[Dict[str, Any]] = None,
        status: Optional[str] = None
    ) -> ServiceResult[Playbook]:
        """
        Update a playbook

        Args:
            playbook_id: Playbook ID
            account_id: Account ID
            user_id: Updating user
            name: New name (optional)
            version: New version (optional)
            domain: New domain (optional)
            description: New description (optional)
            manifest: New manifest (optional)
            status: New status (optional)

        Returns:
            ServiceResult with updated playbook
        """
        try:
            playbook = await self._repo.get_by_id(playbook_id, account_id)
            if not playbook:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.NOT_FOUND,
                    message="Playbook not found",
                    data=None
                )

            # Update fields
            if name is not None:
                playbook.name = name
            if version is not None:
                playbook.version = version
            if domain is not None:
                playbook.domain = domain
            if description is not None:
                playbook.description = description
            if manifest is not None:
                playbook.manifest = manifest
            if status is not None:
                playbook.status = status

            playbook.updated_by = user_id
            await self.session.flush()

            # Store entity reference for audit decorator
            self._last_entity = playbook

            return ServiceResult.success_result(
                message="Playbook updated successfully",
                data=playbook
            )

        except Exception as e:
            self.logger.error(f"Error updating playbook {playbook_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to update playbook: {str(e)}",
                errors=["UPDATE_ERROR"]
            )

    @audit_event(
        event_type="playbook.deleted",
        entity_type="playbook",
        extract_entity_id=lambda result: result.metadata.get("playbook_id"),
        extract_payload=lambda args, kwargs, result: {
            "reason": kwargs.get("reason"),
            "playbook_id": str(kwargs.get("playbook_id"))
        },
        extract_actor_id=lambda args, kwargs: kwargs.get("user_id")
    )
    async def delete_playbook(
        self,
        playbook_id: UUID,
        account_id: UUID,
        user_id: UUID,
        reason: Optional[str] = None
    ) -> ServiceResult[bool]:
        """
        Soft delete a playbook

        Args:
            playbook_id: Playbook ID
            account_id: Account ID
            user_id: Deleting user
            reason: Optional deletion reason

        Returns:
            ServiceResult with success boolean
        """
        try:
            deleted = await self._repo.soft_delete_playbook(
                playbook_id=playbook_id,
                account_id=account_id,
                user_id=user_id,
                reason=reason
            )

            if not deleted:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.NOT_FOUND,
                    message="Playbook not found",
                    data=None
                )

            return ServiceResult.success_result(
                message="Playbook deleted successfully",
                data=True,
                metadata={"playbook_id": playbook_id}
            )

        except Exception as e:
            self.logger.error(f"Error deleting playbook {playbook_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to delete playbook: {str(e)}",
                errors=["DELETE_ERROR"]
            )

    @audit_event(
        event_type="playbook.seeded",
        entity_type="playbook",
        extract_entity_id=lambda result: None,  # Bulk operation, no single entity
        extract_payload=lambda args, kwargs, result: result.data.get("summary"),
        extract_actor_id=lambda args, kwargs: kwargs.get("user_id")
    )
    async def seed_native_playbooks(
        self,
        account_id: UUID,
        user_id: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Seed native playbooks for an account (idempotent)

        Args:
            account_id: Account ID
            user_id: Seeding user

        Returns:
            ServiceResult with seeding summary
        """
        try:
            self.logger.info(f"Seeding native playbooks for account {account_id}")
            native_playbooks = self._get_native_playbook_definitions()

            created = []
            updated = []
            skipped = []

            for pb_data in native_playbooks:
                code = pb_data["code"]

                # Check if exists
                existing = await self._repo.get_by_code(code, account_id)

                if existing:
                    # Update if version changed
                    if existing.version != pb_data["version"]:
                        existing.name = pb_data["name"]
                        existing.version = pb_data["version"]
                        existing.domain = pb_data["domain"]
                        existing.description = pb_data["description"]
                        existing.manifest = pb_data["manifest"]
                        existing.updated_by = user_id

                        updated.append({"code": code, "version": pb_data["version"]})
                        self.logger.info(f"Updated native playbook '{code}' to version {pb_data['version']}")
                    else:
                        skipped.append({"code": code, "version": existing.version})
                        self.logger.debug(f"Skipped playbook '{code}' (already up-to-date)")
                else:
                    # Create new
                    playbook = Playbook(
                        account_id=account_id,
                        workspace_id=None,
                        department_id=None,
                        code=code,
                        name=pb_data["name"],
                        version=pb_data["version"],
                        domain=pb_data["domain"],
                        description=pb_data["description"],
                        is_custom=False,
                        status="active",
                        manifest=pb_data["manifest"],
                        created_by=user_id,
                        updated_by=user_id
                    )
                    self.session.add(playbook)
                    created.append({"code": code, "version": pb_data["version"]})
                    self.logger.info(f"Created native playbook '{code}' version {pb_data['version']}")

            await self.session.flush()

            self.logger.info(
                f"Seeding completed for account {account_id}: "
                f"{len(created)} created, {len(updated)} updated, {len(skipped)} skipped"
            )

            return ServiceResult.success_result(
                message="Native playbooks seeded successfully",
                data={
                    "created": created,
                    "updated": updated,
                    "skipped": skipped,
                    "summary": {
                        "created_count": len(created),
                        "updated_count": len(updated),
                        "skipped_count": len(skipped),
                        "total": len(native_playbooks)
                    }
                }
            )

        except Exception as e:
            self.logger.error(f"Error seeding native playbooks for account {account_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to seed playbooks: {str(e)}",
                errors=["SEED_ERROR"]
            )

    def _get_native_playbook_definitions(self) -> List[Dict[str, Any]]:
        """Get native playbook definitions"""
        return [
            {
                "code": "capex",
                "name": "CapExIQ",
                "domain": "finance",
                "version": "1.0.0",
                "description": "AI CapEx Assistant - Capital expenditure proposal management with intelligent approvals",
                "manifest": self._get_capex_manifest()
            }
        ]

    def _get_capex_manifest(self) -> Dict[str, Any]:
        """Get CapEx playbook manifest"""
        return {
            "forms": [
                {
                    "entity": "capex_proposal",
                    "fields": [
                        {"name": "title", "type": "text", "required": True},
                        {"name": "amount", "type": "decimal", "required": True},
                        {"name": "department_id", "type": "reference", "entity": "department"},
                        {"name": "justification", "type": "richtext", "required": True}
                    ]
                }
            ],
            "workflows": [
                {
                    "id": "approval_workflow",
                    "name": "3-Tier Approval Workflow",
                    "trigger": "proposal.submitted",
                    "steps": [
                        {
                            "id": "manager_approval",
                            "name": "Manager Approval",
                            "type": "HumanTask",
                            "assignee": {"type": "role", "value": "manager"},
                            "actions": ["approve", "reject", "request_info"],
                            "sla_days": 3
                        }
                    ]
                }
            ],
            "agents": [
                {
                    "id": "capex_assistant",
                    "name": "CapEx Assistant",
                    "model": "gpt-4",
                    "purpose": "Help users create and manage CapEx proposals"
                }
            ]
        }
