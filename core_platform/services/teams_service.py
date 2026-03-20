"""
Microsoft Teams Notification Service

Provides Teams notifications via incoming webhooks and adaptive cards.
"""

from __future__ import annotations
from typing import Optional, Dict, Any, List
import logging
import httpx
from datetime import datetime

from core_platform.config import settings
from core_platform.services.base_service import BaseService
from core_platform.exceptions.business import ValidationException, ExternalServiceException
from core_platform.utils.logging import get_logger
from core_platform.entities.core.notification_types import NotificationType, NotificationCategory

logger = get_logger(__name__)


class TeamsService(BaseService):
    """
    Microsoft Teams notification service.

    Sends notifications to Teams channels via incoming webhooks
    using adaptive cards for rich formatting.
    """

    def __init__(self, session=None):
        super().__init__(session=session)

        # Teams configuration
        self.webhook_url = getattr(settings, 'TEAMS_WEBHOOK_URL', None)
        self.enabled = getattr(settings, 'TEAMS_ENABLED', False) and bool(self.webhook_url)

        if self.enabled:
            logger.info("Teams notification service enabled")
        else:
            logger.warning("Teams notification service disabled (no webhook configured)")

    def get_service_name(self) -> str:
        return "TeamsService"

    async def send_notification(
        self,
        notification_type: NotificationType,
        title: str,
        message: str,
        context: Optional[Dict[str, Any]] = None,
        webhook_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Send a notification to Microsoft Teams.

        Args:
            notification_type: Type of notification
            title: Notification title
            message: Notification message
            context: Additional context data
            webhook_url: Optional custom webhook URL (overrides default)

        Returns:
            Dictionary with send result
        """
        target_url = webhook_url or self.webhook_url

        if not target_url:
            if settings.DEBUG:
                logger.info(f"[TEAMS DEV] Would send: {title} - {message}")
                return {
                    "success": True,
                    "message": "Teams notification logged (dev mode)",
                    "provider": "teams"
                }
            logger.warning("Teams webhook not configured")
            return {
                "success": False,
                "message": "Teams webhook not configured",
                "provider": "teams"
            }

        try:
            # Build adaptive card
            card = self._build_adaptive_card(
                notification_type=notification_type,
                title=title,
                message=message,
                context=context or {}
            )

            # Send to Teams
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    target_url,
                    json=card,
                    headers={"Content-Type": "application/json"},
                    timeout=30.0
                )

            if response.status_code == 200:
                logger.info(f"Teams notification sent: {title}")
                return {
                    "success": True,
                    "message": "Teams notification sent successfully",
                    "provider": "teams"
                }
            else:
                logger.error(f"Teams webhook returned {response.status_code}: {response.text}")
                return {
                    "success": False,
                    "message": f"Teams webhook error: {response.status_code}",
                    "provider": "teams"
                }

        except httpx.TimeoutException:
            logger.error("Teams webhook timeout")
            raise ExternalServiceException("Teams notification timeout")
        except Exception as e:
            logger.error(f"Failed to send Teams notification: {e}")
            raise ExternalServiceException(f"Teams notification failed: {str(e)}")

    def _build_adaptive_card(
        self,
        notification_type: NotificationType,
        title: str,
        message: str,
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Build an adaptive card for Teams notification.

        Args:
            notification_type: Type of notification
            title: Card title
            message: Card message
            context: Additional context data

        Returns:
            Adaptive card JSON structure
        """
        # Determine color based on notification type
        theme_color = self._get_theme_color(notification_type)

        # Build facts from context
        facts = []
        if context.get("proposal_id"):
            facts.append({"title": "Proposal ID", "value": str(context["proposal_id"])})
        if context.get("proposal_title"):
            facts.append({"title": "Proposal", "value": context["proposal_title"]})
        if context.get("amount_display"):
            facts.append({"title": "Amount", "value": context["amount_display"]})
        if context.get("department"):
            facts.append({"title": "Department", "value": context["department"]})
        if context.get("submitted_by"):
            facts.append({"title": "Submitted By", "value": context["submitted_by"]})
        if context.get("status"):
            facts.append({"title": "Status", "value": context["status"]})

        # Build card body
        body = [
            {
                "type": "TextBlock",
                "size": "Large",
                "weight": "Bolder",
                "text": title,
                "wrap": True
            },
            {
                "type": "TextBlock",
                "text": message,
                "wrap": True
            }
        ]

        # Add facts section if we have facts
        if facts:
            body.append({
                "type": "FactSet",
                "facts": facts
            })

        # Add action button if URL provided
        actions = []
        if context.get("action_url"):
            actions.append({
                "type": "Action.OpenUrl",
                "title": context.get("action_label", "View Details"),
                "url": context["action_url"]
            })

        # Build the adaptive card
        card = {
            "type": "message",
            "attachments": [
                {
                    "contentType": "application/vnd.microsoft.card.adaptive",
                    "contentUrl": None,
                    "content": {
                        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                        "type": "AdaptiveCard",
                        "version": "1.4",
                        "body": body,
                        "actions": actions if actions else None
                    }
                }
            ]
        }

        # Remove None actions
        if not actions:
            del card["attachments"][0]["content"]["actions"]

        return card

    def _get_theme_color(self, notification_type: NotificationType) -> str:
        """Get theme color based on notification type."""
        # Success/approval notifications - green
        success_types = {
            NotificationType.PROPOSAL_APPROVED,
            NotificationType.AOP_UPLOAD_SUCCESS,
            NotificationType.CROSS_UTIL_DECISION,
            NotificationType.IOWBS_GENERATED,
        }

        # Warning/action required notifications - yellow/orange
        warning_types = {
            NotificationType.PROPOSAL_ASSIGNED,
            NotificationType.APPROVAL_ASSIGNED,
            NotificationType.PROPOSAL_RELEASED,
            NotificationType.CROSS_UTIL_RAISED,
            NotificationType.CROSS_UTIL_ALLOCATED,
            NotificationType.QUESTION_POSTED,
            NotificationType.MEETING_REQUESTED,
        }

        # Error/rejection notifications - red
        error_types = {
            NotificationType.PROPOSAL_REJECTED,
            NotificationType.AOP_UPLOAD_FAILURE,
        }

        if notification_type in success_types:
            return "00FF00"  # Green
        elif notification_type in warning_types:
            return "FFA500"  # Orange
        elif notification_type in error_types:
            return "FF0000"  # Red
        else:
            return "0078D4"  # Microsoft blue (default)

    async def send_simple_message(
        self,
        message: str,
        webhook_url: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Send a simple text message to Teams.

        Args:
            message: Message text
            webhook_url: Optional custom webhook URL

        Returns:
            Dictionary with send result
        """
        target_url = webhook_url or self.webhook_url

        if not target_url:
            logger.warning("Teams webhook not configured")
            return {
                "success": False,
                "message": "Teams webhook not configured"
            }

        try:
            payload = {"text": message}

            async with httpx.AsyncClient() as client:
                response = await client.post(
                    target_url,
                    json=payload,
                    headers={"Content-Type": "application/json"},
                    timeout=30.0
                )

            if response.status_code == 200:
                return {"success": True, "message": "Message sent"}
            else:
                return {"success": False, "message": f"Error: {response.status_code}"}

        except Exception as e:
            logger.error(f"Failed to send Teams message: {e}")
            return {"success": False, "message": str(e)}

    def is_configured(self) -> bool:
        """Check if Teams service is properly configured."""
        return self.enabled and bool(self.webhook_url)
