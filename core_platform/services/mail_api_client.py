"""
Mail API HTTP client for GMR GHIAL sendMail.

POST multipart/form-data (matches GHIAL MailApi):
  to (repeatable), cc, bcc, subject, message, attachments (optional).

Default URL: https://ghialpaxloads.ghialapps.in/MailApi/mail/sendMail
(override via MAIL_API_URL / MAIL_API_URL_DEFAULT; disable via MAIL_API_DISABLE=1).
"""

from __future__ import annotations
from typing import Any, Dict, List, Optional, Tuple

from core_platform.config import settings
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


async def send_mail(
    to: List[str],
    subject: str,
    message: str,
    cc: Optional[List[str]] = None,
    bcc: Optional[List[str]] = None,
    attachments: Optional[List[Tuple[str, bytes]]] = None,
) -> Dict[str, Any]:
    """
    Send email via the Mail API (multipart form POST).

    Args:
        to: List of recipient email addresses.
        subject: Email subject.
        message: Email body (plain text or HTML; API accepts a single message field).
        cc: Optional list of CC addresses.
        bcc: Optional list of BCC addresses.
        attachments: Optional list of (filename, content_bytes) for file attachments.

    Returns:
        Dict with "success" (bool), and on success "message_id" or on failure "error" (str).
    """
    url = getattr(settings, "MAIL_API_URL", None) or ""
    if not url or not url.strip():
        logger.warning("MAIL_API_URL not set - mail API client disabled")
        return {"success": False, "error": "MAIL_API_URL not configured"}

    if not to:
        return {"success": False, "error": "At least one 'to' recipient is required"}
    if not subject:
        return {"success": False, "error": "Subject is required"}
    if not message:
        return {"success": False, "error": "Message is required"}

    timeout = getattr(settings, "MAIL_API_TIMEOUT", 30)
    try:
        import httpx
    except ImportError:
        logger.error("httpx not installed - cannot use Mail API client")
        return {"success": False, "error": "httpx not available"}

    # Multipart form identical to curl --form / scripts/send_ghial_mail_test.py:
    # each field as (name, (None, value)) so httpx sends multipart parts, not urlencoded.
    parts: List[Tuple[str, Tuple[Optional[str], Any]]] = []
    for addr in to:
        parts.append(("to", (None, addr.strip())))
    if cc:
        for addr in cc:
            parts.append(("cc", (None, addr.strip())))
    if bcc:
        for addr in bcc:
            parts.append(("bcc", (None, addr.strip())))
    parts.append(("subject", (None, subject)))
    parts.append(("message", (None, message)))
    if attachments:
        for filename, content in attachments:
            parts.append(
                ("attachments", (filename, content, "application/octet-stream"))
            )

    async with httpx.AsyncClient(timeout=timeout, http2=False) as client:
        response = await client.post(url, files=parts)

    if response.status_code in (200, 201, 202):
        logger.info(
            "Mail API sent successfully to %s",
            to[:3] if len(to) > 3 else to,
            extra={"recipient_count": len(to), "subject": subject},
        )
        message_id = response.headers.get("X-Message-Id") or response.headers.get("Message-Id")
        return {
            "success": True,
            "message_id": message_id or f"mail-api-{hash(subject + str(to))}",
            "status_code": response.status_code,
        }
    else:
        error_text = response.text[:500] if response.text else "No response body"
        logger.warning(
            "Mail API returned %s: %s",
            response.status_code,
            error_text,
            extra={"url": url, "to_count": len(to)},
        )
        return {
            "success": False,
            "error": f"Mail API returned {response.status_code}: {error_text}",
            "status_code": response.status_code,
        }
