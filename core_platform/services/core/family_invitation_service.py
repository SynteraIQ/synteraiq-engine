from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.config import settings
from core_platform.entities.core.account import Account
from core_platform.entities.core.family_invitation import FamilyInvitation
from core_platform.entities.core.memberships import AccountMembership
from core_platform.entities.core.user import User
from core_platform.repositories.core.account_membership import AccountMembershipRepository
from core_platform.repositories.core.user import UserRepository
from core_platform.services.email_service import EmailService


class FamilyInvitationError(Exception):
    def __init__(self, message: str, status_code: int, code: str = "INVITATION_ERROR") -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code


class FamilyInvitationService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        account_id: UUID,
        user_id: UUID,
        email: str,
        member_name: str,
        relationship: str,
    ) -> dict[str, Any]:
        await self._authorized_account(account_id, user_id)
        token = secrets.token_urlsafe(32)
        invitation = FamilyInvitation(
            account_id=account_id,
            email=email.lower(),
            member_name=member_name,
            relationship=relationship,
            token_hash=self._hash_token(token),
            status="pending",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=settings.FAMILY_INVITATION_EXPIRY_HOURS),
            invited_by=user_id,
        )
        self._session.add(invitation)
        await self._session.flush()
        invite_url = f"{settings.FAMILY_SAFETY_BASE_URL.rstrip('/')}/auth/invitation/{token}"
        try:
            email_result = await EmailService(self._session).send_email(
                to_email=email,
                subject="You’re invited to join a Family Safety household",
                html_content=f"<p>{member_name} has been invited to join a Family Safety household.</p><p><a href=\"{invite_url}\">Accept invitation</a></p>",
                text_content=f"{member_name} has been invited to join a Family Safety household. Accept: {invite_url}",
                template_type="family_invitation",
            )
        except Exception:
            email_result = {"success": False}
        return {
            "id": str(invitation.id),
            "email": invitation.email,
            "member_name": invitation.member_name,
            "relationship": invitation.relationship,
            "status": invitation.status,
            "expires_at": invitation.expires_at.isoformat(),
            "invite_url": invite_url,
            "email_sent": bool(email_result.get("success")),
        }

    async def list(self, account_id: UUID, user_id: UUID) -> list[dict[str, Any]]:
        await self._authorized_account(account_id, user_id)
        result = await self._session.execute(
            select(FamilyInvitation)
            .where(FamilyInvitation.account_id == account_id)
            .order_by(FamilyInvitation.created_at.desc())
        )
        return [self._invitation_dict(row) for row in result.scalars().all()]

    async def revoke(self, account_id: UUID, user_id: UUID, invitation_id: UUID) -> None:
        await self._authorized_account(account_id, user_id)
        result = await self._session.execute(
            select(FamilyInvitation).where(
                FamilyInvitation.id == invitation_id,
                FamilyInvitation.account_id == account_id,
            )
        )
        invitation = result.scalar_one_or_none()
        if invitation is None:
            raise FamilyInvitationError("Invitation not found.", 404, "INVITATION_NOT_FOUND")
        if invitation.status == "pending":
            invitation.status = "revoked"

    async def accept(
        self,
        token: str,
        email: str,
        claims: dict[str, Any],
        user: User | None = None,
    ) -> tuple[User, Account]:
        result = await self._session.execute(
            select(FamilyInvitation).where(FamilyInvitation.token_hash == self._hash_token(token))
        )
        invitation = result.scalar_one_or_none()
        if invitation is None or invitation.status != "pending":
            raise FamilyInvitationError("This invitation is invalid or has already been used.", 404, "INVITATION_INVALID")
        now = datetime.now(timezone.utc)
        expires_at = invitation.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at <= now:
            invitation.status = "expired"
            raise FamilyInvitationError("This invitation has expired. Ask the household owner to send a new one.", 410, "INVITATION_EXPIRED")
        if invitation.email.lower() != email.lower():
            raise FamilyInvitationError("Sign in with the email address this invitation was sent to.", 403, "INVITATION_EMAIL_MISMATCH")

        account_result = await self._session.execute(select(Account).where(Account.id == invitation.account_id))
        account = account_result.scalar_one_or_none()
        if account is None or account.type != "individual" or (account.settings or {}).get("product_experience") != "family-safety":
            raise FamilyInvitationError("The invited household is no longer available.", 404, "HOUSEHOLD_NOT_FOUND")

        if user is None:
            user = await UserRepository(self._session).get_by_email(email)
        if user is not None and user.status != "active":
            raise FamilyInvitationError("This user account is not active.", 403, "USER_NOT_ACTIVE")
        if user is None:
            given_name = str(claims.get("given_name") or "").strip()
            profile_name = str(claims.get("name") or "").strip()
            user = await UserRepository(self._session).create(
                email=email.lower(),
                password_hash=None,
                first_name=given_name or profile_name or invitation.member_name,
                last_name=str(claims.get("family_name") or "Family member"),
                display_name=invitation.member_name,
                status="active",
                email_verified=True,
                settings={"created_via": "family_invitation_google"},
            )
        await AccountMembershipRepository(self._session).upsert(
            account.id,
            user.id,
            status="active",
            display_name_override=invitation.member_name,
            role_hint="member",
            meta={"family_relationship": invitation.relationship},
        )
        account_settings = dict(account.settings or {})
        setup = dict(account_settings.get("family_safety_setup") or {})
        family_members = list(setup.get("family_members") or [])
        if not any(str(member.get("id")) == str(user.id) for member in family_members if isinstance(member, dict)):
            family_members.append({
                "id": str(user.id),
                "name": invitation.member_name,
                "relationship": invitation.relationship,
                "email": email.lower(),
            })
        setup["family_members"] = family_members
        account_settings["family_safety_setup"] = setup
        account.settings = account_settings
        invitation.status = "accepted"
        invitation.accepted_at = now
        invitation.accepted_user_id = user.id
        return user, account

    async def _authorized_account(self, account_id: UUID, user_id: UUID) -> Account:
        result = await self._session.execute(select(Account).where(Account.id == account_id))
        account = result.scalar_one_or_none()
        if account is None:
            raise FamilyInvitationError("Family Safety household not found.", 404)
        if account.type != "individual" or (account.settings or {}).get("product_experience") != "family-safety":
            raise FamilyInvitationError("This account is not a Family Safety household.", 403)
        membership_result = await self._session.execute(
            select(AccountMembership.id).where(
                AccountMembership.account_id == account_id,
                AccountMembership.user_id == user_id,
                AccountMembership.status == "active",
            )
        )
        if membership_result.scalar_one_or_none() is None:
            raise FamilyInvitationError("You do not have access to this household.", 403)
        return account

    @staticmethod
    def _hash_token(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    @staticmethod
    def _invitation_dict(invitation: FamilyInvitation) -> dict[str, Any]:
        return {
            "id": str(invitation.id),
            "email": invitation.email,
            "member_name": invitation.member_name,
            "relationship": invitation.relationship,
            "status": invitation.status,
            "expires_at": invitation.expires_at.isoformat(),
        }
