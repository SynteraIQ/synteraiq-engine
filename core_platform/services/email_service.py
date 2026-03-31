"""
Transactional email via Mail API only (e.g. GHIAL sendMail).

No SMTP, SendGrid, or Azure/Graph fallback — configure MAIL_API_URL (see config.py).
"""

from __future__ import annotations
from typing import Optional, Dict, Any, List
import logging
from datetime import datetime, timezone
from uuid import UUID
import os
from pathlib import Path

from core_platform.config import settings
from core_platform.services.base_service import BaseService
from core_platform.exceptions.business import ValidationException, ExternalServiceException
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class EmailTemplate:
    """Email template definitions"""
    
    OTP_VERIFICATION = "otp_verification"
    WELCOME = "welcome"
    PASSWORD_RESET = "password_reset"
    ACCOUNT_ACTIVATION = "account_activation"


class EmailService(BaseService):
    """Transactional email via Mail API HTTP endpoint only (no SMTP/SendGrid/Azure fallback)."""

    def __init__(self, session=None):
        super().__init__(session=session)

        self.from_email = getattr(settings, 'FROM_EMAIL', 'no-reply@synteraiq.com')
        self.from_name = getattr(settings, 'FROM_NAME', 'SynteraIQ')

        self.mail_api_url = (getattr(settings, "MAIL_API_URL", None) or "").strip()
        self.mail_api_enabled = bool(self.mail_api_url)
        if self.mail_api_enabled:
            verify_ssl = getattr(settings, "MAIL_API_VERIFY_SSL", True)
            ca_bundle = getattr(settings, "MAIL_API_CA_BUNDLE", "") or ""
            if not verify_ssl:
                ssl_mode = "ssl=OFF (MAIL_API_VERIFY_SSL=false)"
            elif ca_bundle:
                ssl_mode = f"ssl=custom_ca ({ca_bundle})"
            else:
                ssl_mode = "ssl=default_certifi"
            logger.info(f"EmailService: Mail API only | {ssl_mode}")
        else:
            logger.warning(
                "EmailService: Mail API not configured (set MAIL_API_URL or unset MAIL_API_DISABLE)"
            )

        self.enabled = self.mail_api_enabled
    
    def get_service_name(self) -> str:
        return "EmailService"
    
    async def send_otp_verification_email(
        self,
        to_email: str,
        user_name: str,
        otp_code: str,
        expires_in_minutes: int = 10
    ) -> Dict[str, Any]:
        """
        Send OTP verification email with professional template.
        
        Args:
            to_email: Recipient email address
            user_name: User's display name
            otp_code: 6-digit OTP code
            expires_in_minutes: OTP expiration time
            
        Returns:
            Dictionary with send result
        """
        subject = "Verify your email address - SynteraIQ"
        
        # Professional HTML template
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>Email Verification</title>
            <style>
                body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; margin: 0; padding: 0; background-color: #f8fafc; }}
                .container {{ max-width: 600px; margin: 0 auto; background-color: white; }}
                .header {{ background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); padding: 40px 30px; text-align: center; }}
                .header h1 {{ color: white; margin: 0; font-size: 28px; font-weight: 600; }}
                .content {{ padding: 40px 30px; }}
                .otp-box {{ background-color: #f8fafc; border: 2px dashed #e2e8f0; border-radius: 12px; padding: 30px; text-align: center; margin: 30px 0; }}
                .otp-code {{ font-size: 36px; font-weight: bold; color: #1a202c; letter-spacing: 8px; margin: 10px 0; font-family: 'Courier New', monospace; }}
                .footer {{ background-color: #f8fafc; padding: 30px; text-align: center; color: #64748b; font-size: 14px; }}
                .button {{ display: inline-block; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 12px 30px; text-decoration: none; border-radius: 6px; font-weight: 600; margin: 20px 0; }}
                .warning {{ background-color: #fef3cd; border-left: 4px solid #f59e0b; padding: 15px; margin: 20px 0; border-radius: 4px; }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h1>🔐 Email Verification</h1>
                </div>
                <div class="content">
                    <h2>Hello {user_name},</h2>
                    <p>Welcome to SynteraIQ! To complete your account setup, please verify your email address using the code below:</p>
                    
                    <div class="otp-box">
                        <p style="margin: 0; color: #64748b; font-size: 14px; text-transform: uppercase; letter-spacing: 1px;">Verification Code</p>
                        <div class="otp-code">{otp_code}</div>
                        <p style="margin: 0; color: #64748b; font-size: 14px;">Enter this code in the verification form</p>
                    </div>
                    
                    <div class="warning">
                        <strong>⏰ Important:</strong> This code expires in {expires_in_minutes} minutes for your security.
                    </div>
                    
                    <p>If you didn't request this verification, please ignore this email or contact our support team.</p>
                    
                    <p>Best regards,<br>The SynteraIQ Team</p>
                </div>
                <div class="footer">
                    <p>© 2024 SynteraIQ. All rights reserved.</p>
                    <p>This is an automated message, please do not reply to this email.</p>
                </div>
            </div>
        </body>
        </html>
        """
        
        # Plain text fallback
        text_content = f"""
        Email Verification - SynteraIQ
        
        Hello {user_name},
        
        Welcome to SynteraIQ! To complete your account setup, please verify your email address using this code:
        
        Verification Code: {otp_code}
        
        This code expires in {expires_in_minutes} minutes for your security.
        
        If you didn't request this verification, please ignore this email.
        
        Best regards,
        The SynteraIQ Team
        
        © 2024 SynteraIQ. All rights reserved.
        """
        
        return await self.send_email(
            to_email=to_email,
            subject=subject,
            html_content=html_content,
            text_content=text_content,
            template_type=EmailTemplate.OTP_VERIFICATION,
            attachments=[]
        )
    
    async def send_welcome_email(
        self,
        to_email: str,
        user_name: str,
        company_name: str,
        login_url: str
    ) -> Dict[str, Any]:
        """Send welcome email after successful signup."""
        subject = f"Welcome to SynteraIQ, {user_name}!"
        
        login_url = login_url or "https://app.synteraiq.com/login"
        
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>Welcome to SynteraIQ</title>
            <style>
                body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; margin: 0; padding: 0; background-color: #f8fafc; }}
                .container {{ max-width: 600px; margin: 0 auto; background-color: white; }}
                .header {{ background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); padding: 40px 30px; text-align: center; }}
                .header h1 {{ color: white; margin: 0; font-size: 28px; font-weight: 600; }}
                .content {{ padding: 40px 30px; }}
                .button {{ display: inline-block; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 12px 30px; text-decoration: none; border-radius: 6px; font-weight: 600; margin: 20px 0; }}
                .footer {{ background-color: #f8fafc; padding: 30px; text-align: center; color: #64748b; font-size: 14px; }}
                .feature-list {{ background-color: #f8fafc; padding: 20px; border-radius: 8px; margin: 20px 0; }}
                .feature-list li {{ margin: 8px 0; }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h1>🎉 Welcome to SynteraIQ!</h1>
                </div>
                <div class="content">
                    <h2>Hello {user_name},</h2>
                    <p>Congratulations! Your SynteraIQ account for <strong>{company_name}</strong> has been successfully created.</p>
                    
                    <p>You now have access to our powerful AI-driven business intelligence platform. Here's what you can do:</p>
                    
                    <div class="feature-list">
                        <ul>
                            <li>📊 <strong>Smart Analytics:</strong> Get AI-powered insights from your data</li>
                            <li>🤖 <strong>Intelligent Automation:</strong> Streamline your workflows</li>
                            <li>📈 <strong>Predictive Modeling:</strong> Make data-driven decisions</li>
                            <li>🔒 <strong>Enterprise Security:</strong> Your data is protected with bank-level security</li>
                        </ul>
                    </div>
                    
                    <div style="text-align: center;">
                        <a href="{login_url}" class="button">Access Your Dashboard</a>
                    </div>
                    
                    <p>If you have any questions or need assistance, our support team is here to help at <a href="mailto:support@synteraiq.com">support@synteraiq.com</a>.</p>
                    
                    <p>Best regards,<br>The SynteraIQ Team</p>
                </div>
                <div class="footer">
                    <p>© 2024 SynteraIQ. All rights reserved.</p>
                </div>
            </div>
        </body>
        </html>
        """
        
        text_content = f"""
        Welcome to SynteraIQ!
        
        Hello {user_name},
        
        Congratulations! Your SynteraIQ account for {company_name} has been successfully created.
        
        You now have access to our powerful AI-driven business intelligence platform.
        
        Access your dashboard: {login_url}
        
        If you have any questions, contact us at support@synteraiq.com
        
        Best regards,
        The SynteraIQ Team
        """
        
        return await self.send_email(
            to_email=to_email,
            subject=subject,
            html_content=html_content,
            text_content=text_content,
            template_type=EmailTemplate.WELCOME,
            attachments=[]
        )
    
    async def send_email(
        self,
        to_email: str,
        subject: str,
        html_content: str,
        text_content: str,
        template_type: str,
        attachments: Optional[List[Dict[str, Any]]] = None,
        from_user_id: Optional[UUID] = None
    ) -> Dict[str, Any]:
        """
        Send email via Mail API only. No SMTP, SendGrid, or Azure fallback.

        ``from_user_id`` is accepted for API compatibility but ignored; sender is
        determined by the Mail API / platform configuration.
        """
        _dom = to_email.split("@")[-1] if to_email and "@" in to_email else "invalid"
        logger.info(
            f"EmailService.send_email: domain={_dom} template={template_type} "
            f"mail_api_configured={self.mail_api_enabled}"
        )
        if from_user_id:
            logger.debug("from_user_id ignored for Mail-API-only email send")

        if not self.mail_api_enabled:
            msg = "Mail API not configured. Set MAIL_API_URL or unset MAIL_API_DISABLE."
            logger.error(msg)
            return {
                "success": False,
                "message": msg,
                "message_id": None,
                "provider": None,
            }

        return await self._send_via_mail_api(
            to_email=to_email,
            subject=subject,
            html_content=html_content,
            text_content=text_content,
            template_type=template_type,
            attachments=attachments,
        )

    async def send_email_batch(
        self,
        to_emails: List[str],
        subject: str,
        html_content: str,
        text_content: str,
        template_type: str,
        cc_emails: Optional[List[str]] = None,
        attachments: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Send one Mail API request with multiple To addresses and optional Cc.

        Does not raise on provider failure; returns a dict with success flag.
        """
        seen_to: set[str] = set()
        to_norm: List[str] = []
        for addr in to_emails:
            a = (addr or "").strip()
            if not a:
                continue
            key = a.lower()
            if key in seen_to:
                continue
            seen_to.add(key)
            to_norm.append(a)

        cc_norm: List[str] = []
        cc_seen: set[str] = set()
        if cc_emails:
            for addr in cc_emails:
                a = (addr or "").strip()
                if not a:
                    continue
                lk = a.lower()
                if lk in seen_to or lk in cc_seen:
                    continue
                cc_seen.add(lk)
                cc_norm.append(a)

        if not to_norm:
            return {
                "success": False,
                "message": "No valid To addresses",
                "message_id": None,
                "provider": None,
            }

        if not self.mail_api_enabled:
            msg = "Mail API not configured. Set MAIL_API_URL or unset MAIL_API_DISABLE."
            logger.error(msg)
            return {
                "success": False,
                "message": msg,
                "message_id": None,
                "provider": None,
            }

        logger.info(
            "EmailService.send_email_batch: to_count=%s cc_count=%s template=%s",
            len(to_norm),
            len(cc_norm),
            template_type,
        )

        from core_platform.services.mail_api_client import send_mail as mail_api_send

        if not subject:
            return {
                "success": False,
                "message": "Subject is required",
                "message_id": None,
                "provider": None,
            }
        if not html_content and not text_content:
            return {
                "success": False,
                "message": "Either HTML or text content is required",
                "message_id": None,
                "provider": None,
            }

        message = html_content if html_content else text_content
        attach_tuples: Optional[List[tuple]] = None
        if attachments:
            attach_tuples = []
            for a in attachments:
                content = a.get("content")
                if isinstance(content, str):
                    import base64

                    content = base64.b64decode(content)
                elif not isinstance(content, bytes):
                    continue
                filename = a.get("filename", "attachment")
                attach_tuples.append((filename, content))

        try:
            result = await mail_api_send(
                to=to_norm,
                subject=subject,
                message=message,
                cc=cc_norm if cc_norm else None,
                bcc=None,
                attachments=attach_tuples,
            )
        except Exception as e:
            logger.error("Mail API batch send exception: %s", e, exc_info=True)
            return {
                "success": False,
                "message": str(e),
                "message_id": None,
                "provider": None,
            }

        if not result.get("success"):
            return {
                "success": False,
                "message": result.get("error", "Mail API delivery failed"),
                "message_id": None,
                "provider": None,
            }

        return {
            "success": True,
            "message": "Email sent successfully via Mail API",
            "message_id": result.get("message_id"),
            "provider": "mail_api",
        }

    async def _send_via_mail_api(
        self,
        to_email: str,
        subject: str,
        html_content: str,
        text_content: str,
        template_type: str,
        attachments: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Send email via external Mail API (HTTP multipart POST, e.g. GHIAL sendMail).

        Args:
            to_email: Recipient email address
            subject: Email subject
            html_content: HTML email content
            text_content: Plain text email content (fallback)
            template_type: Email template type for tracking
            attachments: Optional list of {"filename", "content" (base64 or bytes), "type"}

        Returns:
            Dictionary with send result
        """
        from core_platform.services.mail_api_client import send_mail as mail_api_send

        if not to_email or not subject:
            raise ValidationException("Email address and subject are required")
        if not html_content and not text_content:
            raise ValidationException("Either HTML or text content is required")

        message = html_content if html_content else text_content
        attach_tuples: Optional[List[tuple]] = None
        if attachments:
            attach_tuples = []
            for a in attachments:
                content = a.get("content")
                if isinstance(content, str):
                    import base64
                    content = base64.b64decode(content)
                elif not isinstance(content, bytes):
                    continue
                filename = a.get("filename", "attachment")
                attach_tuples.append((filename, content))

        result = await mail_api_send(
            to=[to_email],
            subject=subject,
            message=message,
            cc=None,
            bcc=None,
            attachments=attach_tuples,
        )
        if not result.get("success"):
            raise ExternalServiceException(
                result.get("error", "Mail API delivery failed")
            )
        return {
            "success": True,
            "message": "Email sent successfully via Mail API",
            "message_id": result.get("message_id"),
            "provider": "mail_api",
        }
    
    def is_configured(self) -> bool:
        """True when Mail API URL is configured."""
        return self.mail_api_enabled
