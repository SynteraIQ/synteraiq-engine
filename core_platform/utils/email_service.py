"""Email service for sending transactional emails (stub for now)"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)

class EmailService:
    """Service for sending emails (stub implementation)"""

    def __init__(self):
        pass

    async def send_welcome_email(
        self,
        email: str,
        first_name: str,
        account_name: str,
        temporary_password: Optional[str] = None
    ) -> bool:
        """Send welcome email (stub)"""
        logger.info(f"Would send welcome email to {email} for account {account_name}")
        if temporary_password:
            logger.info(f"Temporary password: {temporary_password}")
        return True

    async def send_password_reset_email(
        self,
        email: str,
        reset_token: str
    ) -> bool:
        """Send password reset email (stub)"""
        logger.info(f"Would send password reset email to {email}")
        return True

    async def send_invitation_email(
        self,
        email: str,
        inviter_name: str,
        account_name: str,
        invitation_token: str
    ) -> bool:
        """Send invitation email (stub)"""
        logger.info(f"Would send invitation from {inviter_name} to {email} for account {account_name}")
        return True