"""
Notification activities for Temporal workflows.
"""
from typing import Dict, Any, List
import logging
import asyncio

from temporalio import activity

logger = logging.getLogger(__name__)


@activity.defn
async def send_email_notification(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Send email notification.
    
    Args:
        params: Dictionary containing:
            - recipients: List of email addresses
            - subject: Email subject
            - body: Email body (HTML or text)
            - template: Optional template name
            - template_data: Optional template variables
            
    Returns:
        Notification result
    """
    recipients = params.get("recipients", [])
    subject = params.get("subject", "Workflow Notification")
    body = params.get("body", "")
    template = params.get("template")
    template_data = params.get("template_data", {})
    
    logger.info(f"Sending email to {len(recipients)} recipients: {subject}")
    
    # In production, this would:
    # 1. Connect to email service (SendGrid, AWS SES, etc.)
    # 2. Render template if provided
    # 3. Send emails
    # 4. Track delivery status
    
    # Simulate sending delay
    await asyncio.sleep(0.1)
    
    return {
        "status": "sent",
        "recipients": recipients,
        "subject": subject,
        "message_id": "mock-email-id"
    }


@activity.defn
async def send_slack_notification(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Send Slack notification.
    
    Args:
        params: Dictionary containing:
            - channel: Slack channel or user ID
            - message: Message text
            - blocks: Optional Slack blocks for rich formatting
            - attachments: Optional attachments
            
    Returns:
        Notification result
    """
    channel = params.get("channel")
    message = params.get("message", "")
    blocks = params.get("blocks", [])
    attachments = params.get("attachments", [])
    
    logger.info(f"Sending Slack message to {channel}")
    
    # In production, this would:
    # 1. Use Slack SDK
    # 2. Post message to channel
    # 3. Handle threading if reply
    
    # Simulate sending
    await asyncio.sleep(0.05)
    
    return {
        "status": "sent",
        "channel": channel,
        "ts": "mock-timestamp"
    }


@activity.defn
async def send_webhook_notification(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Send webhook notification.
    
    Args:
        params: Dictionary containing:
            - url: Webhook URL
            - method: HTTP method (POST, PUT, etc.)
            - headers: Optional headers
            - payload: Request payload
            - retry_count: Number of retries on failure
            
    Returns:
        Webhook response
    """
    url = params.get("url")
    method = params.get("method", "POST")
    headers = params.get("headers", {})
    payload = params.get("payload", {})
    retry_count = params.get("retry_count", 3)
    
    logger.info(f"Sending webhook to {url}")
    
    # In production, this would:
    # 1. Use httpx or aiohttp
    # 2. Send HTTP request
    # 3. Handle retries with exponential backoff
    # 4. Log response
    
    # Simulate webhook call
    await asyncio.sleep(0.1)
    
    return {
        "status": "success",
        "status_code": 200,
        "url": url,
        "response": {"ok": True}
    }