"""
Deletion Guardrails Service

Provides comprehensive safety checks and validation for critical deletion operations
like account and workspace deletion to prevent accidental data loss.
"""

from typing import Dict, Any, List, Optional, Tuple
from uuid import UUID
from datetime import datetime, timedelta, timezone
from enum import Enum

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_

from core_platform.utils.logging import get_logger
from core_platform.exceptions.business import ValidationException

logger = get_logger(__name__)


class DeletionType(str, Enum):
    """Types of deletion operations"""
    ACCOUNT = "account"
    WORKSPACE = "workspace"
    USER = "user"
    PROJECT = "project"


class DeletionGuardrailsService:
    """
    Provides safety checks and validation for deletion operations.

    Features:
    - Pre-deletion validation checks
    - Impact analysis
    - Cascade dependency checking
    - Confirmation token generation
    - Audit trail creation
    """

    def __init__(self, session: AsyncSession):
        self.session = session

    async def validate_workspace_deletion(
        self,
        workspace_id: UUID,
        account_id: UUID,
        requesting_user_id: UUID,
        force: bool = False
    ) -> Tuple[bool, Dict[str, Any]]:
        """
        Validate if a workspace can be safely deleted.

        Args:
            workspace_id: Workspace to delete
            account_id: Account ID for tenant isolation
            requesting_user_id: User requesting deletion
            force: Skip some safety checks if True

        Returns:
            Tuple of (can_delete, impact_analysis)
        """
        logger.info(f"Validating workspace deletion: {workspace_id}")

        impact_analysis = {
            "workspace_id": str(workspace_id),
            "can_delete": False,
            "warnings": [],
            "blockers": [],
            "impact": {},
            "requires_confirmation": True
        }

        try:
            # 1. Check if workspace exists and belongs to account
            from core_platform.repositories.core.workspace import WorkspaceRepository
            workspace_repo = WorkspaceRepository(self.session)
            workspace = await workspace_repo.get_by_id(workspace_id)

            if not workspace:
                impact_analysis["blockers"].append("Workspace not found")
                return False, impact_analysis

            if workspace.account_id != account_id:
                impact_analysis["blockers"].append("Workspace does not belong to this account")
                return False, impact_analysis

            # 2. Check if it's the default workspace
            if workspace.is_default and not force:
                impact_analysis["blockers"].append("Cannot delete default workspace. Set another workspace as default first.")
                return False, impact_analysis

            # 3. Check if it's the last workspace
            workspace_count = await workspace_repo.count_by_account(account_id)
            if workspace_count <= 1 and not force:
                impact_analysis["blockers"].append("Cannot delete the last workspace in the account")
                return False, impact_analysis

            # 4. Check active members
            from core_platform.repositories.core.workspace_membership import WorkspaceMembershipRepository
            membership_repo = WorkspaceMembershipRepository(self.session)
            member_count = await membership_repo.count_users(workspace_id)

            if member_count > 0:
                impact_analysis["impact"]["members"] = member_count
                impact_analysis["warnings"].append(f"This will remove {member_count} workspace members")

            # 5. Check active projects/proposals (if CapEx module is enabled)
            if workspace.settings and "capex" in workspace.settings.get("iq_modules", []):
                from core_platform.repositories.finance.capex.proposal import ProposalRepository
                proposal_repo = ProposalRepository(self.session)

                # Count active proposals
                active_proposals_stmt = select(func.count()).select_from(
                    proposal_repo.model_class
                ).where(
                    and_(
                        proposal_repo.model_class.workspace_id == workspace_id,
                        proposal_repo.model_class.status.in_(['draft', 'submitted', 'in_review', 'approved'])
                    )
                )
                result = await self.session.execute(active_proposals_stmt)
                active_proposals = result.scalar() or 0

                if active_proposals > 0:
                    impact_analysis["impact"]["active_proposals"] = active_proposals
                    if not force:
                        impact_analysis["blockers"].append(
                            f"Cannot delete workspace with {active_proposals} active proposals. "
                            "Archive or complete them first."
                        )
                        return False, impact_analysis
                    else:
                        impact_analysis["warnings"].append(
                            f"This will affect {active_proposals} active proposals"
                        )

            # 6. Check active workflows (TODO: Implement when workflow repository is ready)
            # from core_platform.repositories.core.workflow import WorkflowRepository
            # workflow_repo = WorkflowRepository(self.session)
            # active_workflows = await workflow_repo.count_active_by_workspace(workspace_id)
            #
            # if active_workflows > 0:
            #     impact_analysis["impact"]["active_workflows"] = active_workflows
            #     impact_analysis["warnings"].append(
            #         f"This will terminate {active_workflows} active workflows"
            #     )

            # 7. Check documents (if Knowledge module is enabled)
            if workspace.settings and "knowledge" in workspace.settings.get("iq_modules", []):
                # This would check document counts if we had a document repository
                impact_analysis["warnings"].append(
                    "All documents in this workspace will be permanently deleted"
                )

            # 8. Permission checking is handled at the router level with PermissionChecker
            # This service focuses on business logic validation only

            # 9. Set final analysis
            can_delete = len(impact_analysis["blockers"]) == 0
            impact_analysis["can_delete"] = can_delete

            if can_delete:
                impact_analysis["confirmation_required"] = True
                impact_analysis["confirmation_message"] = (
                    f"Are you sure you want to delete workspace '{workspace.name}'? "
                    f"This action cannot be undone."
                )

                if impact_analysis["warnings"]:
                    impact_analysis["confirmation_message"] += "\n\nWarnings:\n" + \
                        "\n".join(f"- {w}" for w in impact_analysis["warnings"])

            logger.info(f"Workspace deletion validation complete: can_delete={can_delete}")
            return can_delete, impact_analysis

        except Exception as e:
            logger.error(f"Error validating workspace deletion: {e}", exc_info=True)
            impact_analysis["blockers"].append("An error occurred while validating workspace deletion. Please try again.")
            return False, impact_analysis

    async def validate_account_deletion(
        self,
        account_id: UUID,
        requesting_user_id: UUID,
        force: bool = False
    ) -> Tuple[bool, Dict[str, Any]]:
        """
        Validate if an account can be safely deleted.

        THIS IS A CRITICAL OPERATION - Account deletion will cascade delete:
        - All workspaces
        - All users
        - All data

        Args:
            account_id: Account to delete
            requesting_user_id: User requesting deletion
            force: Skip some safety checks if True

        Returns:
            Tuple of (can_delete, impact_analysis)
        """
        logger.warning(f"CRITICAL: Validating account deletion: {account_id}")

        impact_analysis = {
            "account_id": str(account_id),
            "can_delete": False,
            "warnings": [],
            "blockers": [],
            "impact": {},
            "requires_confirmation": True,
            "requires_double_confirmation": True  # Extra safety for account deletion
        }

        try:
            # 1. Check if account exists
            from core_platform.repositories.core.account import AccountRepository
            account_repo = AccountRepository(self.session)
            account = await account_repo.get_by_id(account_id)

            if not account:
                impact_analysis["blockers"].append("Account not found")
                return False, impact_analysis

            # 2. Permission checking is handled at the router level
            # This service focuses on business logic validation only

            # 3. Count all resources that will be deleted
            from core_platform.repositories.core.workspace import WorkspaceRepository
            from core_platform.repositories.core.user import UserRepository

            workspace_repo = WorkspaceRepository(self.session)
            user_repo = UserRepository(self.session)

            # Count workspaces
            workspace_count = await workspace_repo.count_by_account(account_id)
            impact_analysis["impact"]["workspaces"] = workspace_count

            # Count users
            user_count = await user_repo.count_by_account(account_id)
            impact_analysis["impact"]["users"] = user_count

            # Count active subscriptions/billing
            impact_analysis["warnings"].append(
                "All active subscriptions and billing will be terminated"
            )

            # 5. Check for active CapEx proposals across all workspaces
            workspaces = await workspace_repo.get_by_account(account_id)
            total_active_proposals = 0

            for workspace in workspaces:
                if workspace.settings and "capex" in workspace.settings.get("iq_modules", []):
                    from core_platform.repositories.finance.capex.proposal import ProposalRepository
                    proposal_repo = ProposalRepository(self.session)

                    active_proposals_stmt = select(func.count()).select_from(
                        proposal_repo.model_class
                    ).where(
                        and_(
                            proposal_repo.model_class.workspace_id == workspace.id,
                            proposal_repo.model_class.status.in_(['draft', 'submitted', 'in_review', 'approved'])
                        )
                    )
                    result = await self.session.execute(active_proposals_stmt)
                    total_active_proposals += result.scalar() or 0

            if total_active_proposals > 0:
                impact_analysis["impact"]["active_proposals"] = total_active_proposals
                impact_analysis["warnings"].append(
                    f"This will permanently delete {total_active_proposals} active proposals"
                )

            # 6. Check account age - warn if account is old
            account_age_days = (datetime.now(timezone.utc) - account.created_at).days
            if account_age_days > 90:
                impact_analysis["warnings"].append(
                    f"This account has been active for {account_age_days} days. "
                    "All historical data will be permanently lost."
                )

            # 7. Add final warnings
            impact_analysis["warnings"].extend([
                "⚠️ THIS ACTION IS IRREVERSIBLE",
                "All data will be PERMANENTLY deleted",
                "All users will lose access immediately",
                "All integrations will be disconnected",
                "All audit logs will be deleted"
            ])

            # 8. Set final analysis
            can_delete = len(impact_analysis["blockers"]) == 0
            impact_analysis["can_delete"] = can_delete

            if can_delete:
                impact_analysis["confirmation_required"] = True
                impact_analysis["requires_double_confirmation"] = True
                impact_analysis["confirmation_message"] = (
                    f"⚠️ CRITICAL: Are you absolutely sure you want to delete account '{account.name}'?\n\n"
                    f"This will PERMANENTLY delete:\n"
                    f"- {workspace_count} workspace(s)\n"
                    f"- {user_count} user(s)\n"
                    f"- All associated data\n\n"
                    f"THIS ACTION CANNOT BE UNDONE."
                )
                impact_analysis["confirmation_phrase"] = f"DELETE {account.name.upper()}"

            logger.warning(f"Account deletion validation complete: can_delete={can_delete}")
            return can_delete, impact_analysis

        except Exception as e:
            logger.error(f"Error validating account deletion: {e}", exc_info=True)
            impact_analysis["blockers"].append("An error occurred while validating account deletion. Please try again.")
            return False, impact_analysis

    async def create_deletion_audit_log(
        self,
        deletion_type: DeletionType,
        entity_id: UUID,
        requesting_user_id: UUID,
        impact_analysis: Dict[str, Any],
        confirmed: bool = False
    ) -> None:
        """
        Create an audit log for deletion attempt.

        Args:
            deletion_type: Type of deletion
            entity_id: ID of entity to delete
            requesting_user_id: User requesting deletion
            impact_analysis: Impact analysis from validation
            confirmed: Whether deletion was confirmed and executed
        """
        try:
            from core_platform.entities.core.audit_log import AuditLog

            audit_log = AuditLog(
                entity_type=deletion_type.value,
                entity_id=entity_id,
                action="DELETE_ATTEMPT" if not confirmed else "DELETE_CONFIRMED",
                user_id=requesting_user_id,
                details={
                    "impact_analysis": impact_analysis,
                    "confirmed": confirmed,
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
            )

            self.session.add(audit_log)
            await self.session.flush()

            logger.info(
                f"Audit log created for {deletion_type.value} deletion: "
                f"entity_id={entity_id}, confirmed={confirmed}"
            )

        except Exception as e:
            logger.error(f"Error creating deletion audit log: {e}", exc_info=True)
            # Don't fail the operation if audit logging fails

    async def generate_deletion_token(
        self,
        deletion_type: DeletionType,
        entity_id: UUID,
        requesting_user_id: UUID,
        expires_in_minutes: int = 15
    ) -> str:
        """
        Generate a time-limited token for deletion confirmation.

        Args:
            deletion_type: Type of deletion
            entity_id: ID of entity to delete
            requesting_user_id: User requesting deletion
            expires_in_minutes: Token expiry time

        Returns:
            Deletion confirmation token
        """
        import secrets
        import json
        from datetime import datetime, timezone, timedelta

        token_data = {
            "token": secrets.token_urlsafe(32),
            "type": deletion_type.value,
            "entity_id": str(entity_id),
            "user_id": str(requesting_user_id),
            "expires_at": (
                datetime.now(timezone.utc) + timedelta(minutes=expires_in_minutes)
            ).isoformat()
        }

        # Store token in cache or database for validation
        # For now, we'll return the token directly
        # In production, store this in Redis or similar

        return token_data["token"]