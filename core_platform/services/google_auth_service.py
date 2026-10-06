"""Google Identity Services authentication for the Family Safety web app."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Dict, Literal
from uuid import UUID

from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import id_token
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.config import settings
from core_platform.entities.core.account import Account
from core_platform.entities.core.memberships import AccountMembership
from core_platform.entities.core.user import User
from core_platform.repositories.core.oauth_identity import OAuthIdentityRepository
from core_platform.repositories.core.user import UserRepository
from core_platform.services.core.account_service import AccountService
from core_platform.services.core.family_invitation_service import FamilyInvitationError, FamilyInvitationService
from core_platform.services.token_service import TokenService
from core_platform.utils.token_utils import create_refresh_token

logger = logging.getLogger(__name__)


class GoogleAuthError(Exception):
    def __init__(self, message: str, code: str, status_code: int) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code


class GoogleAuthService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._identity_repository = OAuthIdentityRepository(session)

    async def authenticate(
        self,
        credential: str,
        intent: Literal["sign_in", "sign_up"],
        household_name: str | None = None,
        invitation_token: str | None = None,
    ) -> Dict[str, Any]:
        claims = await self._verify_credential(credential)
        subject = str(claims["sub"])
        email = str(claims["email"]).strip().lower()

        identity = await self._identity_repository.get_google_identity(subject)
        if invitation_token:
            if identity is not None and identity.user.email.lower() != email:
                raise GoogleAuthError(
                    "This Google identity is linked to a different email address.",
                    "GOOGLE_EMAIL_MISMATCH",
                    403,
                )
            try:
                user, account = await FamilyInvitationService(self._session).accept(
                    invitation_token,
                    email,
                    claims,
                    identity.user if identity is not None else None,
                )
            except FamilyInvitationError as exc:
                raise GoogleAuthError(str(exc), exc.code, exc.status_code) from exc
            if identity is None:
                await self._identity_repository.create(
                    user_id=user.id,
                    account_id=account.id,
                    provider="google",
                    provider_subject=subject,
                    email_at_link=email,
                )
            await self._session.commit()
            return await self._issue_session(user, account)

        if identity is not None:
            account = await self._find_family_account(identity.user.id)
            if account is None:
                raise GoogleAuthError(
                    "No active Family Safety household is linked to this Google account.",
                    "FAMILY_ACCOUNT_NOT_FOUND",
                    404,
                )
            return await self._issue_session(identity.user, account)

        if intent == "sign_in":
            raise GoogleAuthError(
                "No Family Safety account is linked to this Google account. Sign up to continue.",
                "GOOGLE_ACCOUNT_NOT_FOUND",
                404,
            )

        given_name = str(claims.get("given_name") or "").strip()
        family_name = str(claims.get("family_name") or "").strip()
        display_name = str(claims.get("name") or "").strip()
        first_name = given_name or display_name or email.split("@", 1)[0]
        last_name = family_name or "User"
        account_name = (household_name or "").strip()
        if len(account_name) < 2:
            raise GoogleAuthError(
                "Enter a household name with at least two characters.",
                "INVALID_HOUSEHOLD_NAME",
                422,
            )

        user = await UserRepository(self._session).get_by_email(email)
        account = await self._find_family_account(user.id) if user is not None else None
        if user is not None and user.status != "active":
            raise GoogleAuthError(
                "This user account is not active.",
                "USER_NOT_ACTIVE",
                403,
            )
        if account is None:
            account_data = await AccountService(self._session).create_account_minimal(
                email=email,
                password=None,
                account_type="individual",
                account_name=account_name,
                first_name=first_name,
                last_name=last_name,
                account_settings={"product_experience": "family-safety"},
                user_settings={"created_via": "google"},
                is_sso=True,
            )
            user = account_data["user"]
            account = account_data["account"]
        if user is None:
            raise GoogleAuthError(
                "Google sign-up could not create a user account.",
                "GOOGLE_USER_CREATION_FAILED",
                500,
            )
        if user.status != "active":
            raise GoogleAuthError(
                "This user account is not active.",
                "USER_NOT_ACTIVE",
                403,
            )
        user.email_verified = True
        user.last_login_at = datetime.now(timezone.utc)

        await self._identity_repository.create(
            user_id=user.id,
            account_id=account.id,
            provider="google",
            provider_subject=subject,
            email_at_link=email,
        )
        await self._session.commit()
        return await self._issue_session(user, account)

    async def _find_family_account(self, user_id: UUID) -> Account | None:
        statement = (
            select(Account)
            .join(AccountMembership, AccountMembership.account_id == Account.id)
            .where(
                AccountMembership.user_id == user_id,
                AccountMembership.status == "active",
                Account.type == "individual",
                Account.settings["product_experience"].as_string() == "family-safety",
            )
            .order_by(AccountMembership.created_at.asc())
        )
        result = await self._session.execute(statement)
        return result.scalars().first()

    async def _verify_credential(self, credential: str) -> Dict[str, Any]:
        if not settings.GOOGLE_OAUTH_CLIENT_ID:
            raise GoogleAuthError(
                "Google sign-in is not configured on the server.",
                "GOOGLE_AUTH_NOT_CONFIGURED",
                503,
            )
        try:
            claims = await asyncio.to_thread(
                id_token.verify_oauth2_token,
                credential,
                GoogleRequest(),
                settings.GOOGLE_OAUTH_CLIENT_ID,
            )
        except Exception as exc:
            logger.info("Google credential verification failed: %s", type(exc).__name__)
            raise GoogleAuthError(
                "Google could not verify this sign-in. Please try again.",
                "INVALID_GOOGLE_CREDENTIAL",
                401,
            ) from exc

        if claims.get("email_verified") is not True:
            raise GoogleAuthError(
                "Use a Google account with a verified email address.",
                "GOOGLE_EMAIL_UNVERIFIED",
                401,
            )
        if not claims.get("sub") or not claims.get("email"):
            raise GoogleAuthError(
                "Google did not return the required account information.",
                "GOOGLE_PROFILE_INCOMPLETE",
                401,
            )
        return claims

    async def _issue_session(self, user: User, account: Account) -> Dict[str, Any]:
        if user.status != "active":
            raise GoogleAuthError(
                "This user account is not active.",
                "USER_NOT_ACTIVE",
                403,
            )
        if account.status in {"suspended", "inactive", "cancelled"}:
            raise GoogleAuthError(
                "This Family Safety account is not active.",
                "ACCOUNT_NOT_ACTIVE",
                403,
            )

        membership_statement = select(AccountMembership).where(
            AccountMembership.user_id == user.id,
            AccountMembership.account_id == account.id,
            AccountMembership.status == "active",
        )
        membership_result = await self._session.execute(membership_statement)
        if membership_result.scalar_one_or_none() is None:
            raise GoogleAuthError(
                "This Google identity does not have access to the account.",
                "ACCOUNT_MEMBERSHIP_REQUIRED",
                403,
            )

        user.email_verified = True
        user.last_login_at = datetime.now(timezone.utc)
        await self._session.commit()

        token_service = TokenService()
        access_token = token_service.create_token(
            user_id=str(user.id),
            claims={
                "email": user.email,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "account_id": str(account.id),
                "account_slug": account.slug,
                "account_status": account.status,
                "roles": [],
                "permissions": [],
            },
        )
        refresh_token = create_refresh_token(
            user_id=str(user.id),
            email=user.email,
            username=user.email,
            roles=[],
        )
        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "user": {
                "id": str(user.id),
                "email": user.email,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "roles": [],
                "permissions": [],
            },
            "account": {
                "id": str(account.id),
                "slug": account.slug,
                "name": account.display_name,
                "status": account.status,
            },
            "workspace": None,
        }
