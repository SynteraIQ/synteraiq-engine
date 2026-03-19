"""
Professional Email Service with SendGrid, Azure, and SMTP Integration

Provides secure, reliable email delivery for OTP verification,
password resets, notifications, and other transactional emails.

Supports multiple providers:
1. Azure/Outlook (Microsoft Graph API) - Primary
2. SMTP - Fallback
3. SendGrid - Secondary fallback
"""

from __future__ import annotations
from typing import Optional, Dict, Any, List
import logging
import smtplib
import ssl
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timezone
from uuid import UUID
import os
from pathlib import Path

import sendgrid
from sendgrid.helpers.mail import Mail, Email, To, Content, Attachment, FileContent, FileName, FileType, Disposition
from python_http_client import exceptions as sendgrid_exceptions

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
    """
    Professional email service with SendGrid integration.
    
    Features:
    - Template-based emails
    - OTP verification emails
    - Attachment support
    - Delivery tracking
    - Fallback handling
    """
    
    def __init__(self, session=None):
        super().__init__(session=session)

        # Common settings
        self.from_email = getattr(settings, 'FROM_EMAIL', 'no-reply@synteraiq.com')
        self.from_name = getattr(settings, 'FROM_NAME', 'SynteraIQ')

        # Check if Azure email is enabled
        self.azure_email_enabled = getattr(settings, 'AZURE_EMAIL_ENABLED', False)
        if self.azure_email_enabled:
            self.from_email = getattr(settings, 'AZURE_EMAIL_FROM_ADDRESS', self.from_email)
            logger.info("Azure email service enabled (via Microsoft Graph API)")

        # SMTP configuration
        self.smtp_host = getattr(settings, 'SMTP_HOST', None)
        self.smtp_port = int(getattr(settings, 'SMTP_PORT', 587))
        self.smtp_user = getattr(settings, 'SMTP_USER', None)
        self.smtp_password = getattr(settings, 'SMTP_PASSWORD', None)
        self.smtp_use_tls = getattr(settings, 'SMTP_USE_TLS', True)
        self.smtp_enabled = bool(self.smtp_host and self.smtp_user)
        if self.smtp_enabled:
            logger.info(f"SMTP email service configured: {self.smtp_host}:{self.smtp_port}")

        # Initialize SendGrid client
        self.api_key = getattr(settings, 'SENDGRID_API_KEY', None)
        self.sg = None
        if self.api_key:
            try:
                self.sg = sendgrid.SendGridAPIClient(api_key=self.api_key)
                logger.info("SendGrid email service initialized successfully")
            except Exception as e:
                logger.error(f"Failed to initialize SendGrid: {str(e)}")

        # Mail API (external HTTP sendMail endpoint)
        self.mail_api_url = (getattr(settings, "MAIL_API_URL", None) or "").strip()
        self.mail_api_enabled = bool(self.mail_api_url)
        if self.mail_api_enabled:
            logger.info("Mail API email service enabled: %s", self.mail_api_url.split("/")[0] + "/...")

        # Determine if any email provider is available
        self.enabled = (
            self.mail_api_enabled
            or self.azure_email_enabled
            or self.smtp_enabled
            or bool(self.sg)
        )
        if not self.enabled:
            logger.warning("No email provider configured - email service disabled")
    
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
        Send email using Azure Graph API or SendGrid.
        
        Args:
            to_email: Recipient email address
            subject: Email subject
            html_content: HTML email content
            text_content: Plain text email content
            template_type: Email template type for tracking
            attachments: List of attachments (optional)
            from_user_id: User ID to send on behalf of (optional)
                         If None: sends via system account
                         If UUID: sends via user's Outlook integration
            
        Returns:
            Dictionary with send result
        """
        _dom = to_email.split("@")[-1] if to_email and "@" in to_email else "invalid"
        logger.info(
            "EmailService.send_email: domain=%s template=%s mail_api=%s azure=%s smtp=%s sendgrid=%s",
            _dom,
            template_type,
            self.mail_api_enabled,
            self.azure_email_enabled,
            self.smtp_enabled,
            bool(self.sg),
        )
        # Use Mail API if configured (e.g. GHIAL sendMail endpoint)
        if self.mail_api_enabled:
            try:
                return await self._send_via_mail_api(
                    to_email=to_email,
                    subject=subject,
                    html_content=html_content,
                    text_content=text_content,
                    template_type=template_type,
                    attachments=attachments,
                )
            except Exception as e:
                logger.warning(f"Mail API email failed, trying fallback: {e}")
                # Fall through to Azure / SMTP / SendGrid

        # Use Azure email if enabled
        if self.azure_email_enabled:
            try:
                return await self._send_via_azure(
                    to_email=to_email,
                    subject=subject,
                    html_content=html_content,
                    text_content=text_content,
                    template_type=template_type,
                    from_user_id=from_user_id
                )
            except Exception as e:
                logger.warning(f"Azure email failed, trying fallback: {e}")
                # Fall through to SMTP/SendGrid

        # Try SMTP if configured
        if self.smtp_enabled:
            try:
                return await self._send_via_smtp(
                    to_email=to_email,
                    subject=subject,
                    html_content=html_content,
                    text_content=text_content,
                    template_type=template_type
                )
            except Exception as e:
                logger.warning(f"SMTP email failed, trying SendGrid fallback: {e}")
                # Fall through to SendGrid

        # Otherwise use SendGrid
        if not self.sg:
            if settings.DEBUG:
                # Development mode - log email instead of sending
                logger.info(f"[DEVELOPMENT MODE] Email would be sent to: {to_email}")
                logger.info(f"[DEVELOPMENT MODE] Subject: {subject}")
                if template_type:
                    logger.info(f"[DEVELOPMENT MODE] Template: {template_type}")
                
                # Log a portion of the content for debugging
                if html_content:
                    content_preview = html_content[:200] + "..." if len(html_content) > 200 else html_content
                    logger.info(f"[DEVELOPMENT MODE] HTML Content Preview: {content_preview}")
                
                return {
                    "success": True,
                    "message": f"Email logged successfully (development mode) - {to_email}",
                    "message_id": f"dev-{hash(to_email + subject)}"
                }
            else:
                logger.warning(
                    "Email not sent (no provider): domain=%s subject=%s — enable Mail API, Azure, SMTP, or SendGrid",
                    _dom,
                    subject[:120] if subject else "",
                )
                return {
                    "success": False,
                    "message": "Email service not configured",
                    "message_id": None
                }
        
        try:
            # Validate inputs
            if not to_email or not subject:
                raise ValidationException("Email address and subject are required")
            
            if not html_content and not text_content:
                raise ValidationException("Either HTML or text content is required")
            
            # Create email message
            from_email_obj = Email(self.from_email, self.from_name)
            to_email_obj = To(to_email)
            
            # Create mail object
            if html_content and text_content:
                mail = Mail(
                    from_email=from_email_obj,
                    to_emails=to_email_obj,
                    subject=subject,
                    html_content=Content("text/html", html_content),
                    plain_text_content=Content("text/plain", text_content)
                )
            elif html_content:
                mail = Mail(
                    from_email=from_email_obj,
                    to_emails=to_email_obj,
                    subject=subject,
                    html_content=Content("text/html", html_content)
                )
            else:
                mail = Mail(
                    from_email=from_email_obj,
                    to_emails=to_email_obj,
                    subject=subject,
                    plain_text_content=Content("text/plain", text_content)
                )
            
            # Add attachments if provided
            if attachments:
                for attachment_data in attachments:
                    attachment = Attachment(
                        FileContent(attachment_data.get("content")),
                        FileName(attachment_data.get("filename")),
                        FileType(attachment_data.get("type", "application/octet-stream")),
                        Disposition("attachment")
                    )
                    mail.attachment = attachment
            
            # Send email
            response = self.sg.send(mail)
            
            # Check response
            if response.status_code in [200, 201, 202]:
                logger.info(f"Email sent successfully to {to_email} (template: {template_type})")
                return {
                    "success": True,
                    "message": "Email sent successfully",
                    "message_id": response.headers.get("X-Message-Id"),
                    "status_code": response.status_code
                }
            else:
                logger.error(f"SendGrid returned status {response.status_code}: {response.body}")
                return {
                    "success": False,
                    "message": f"Email delivery failed with status {response.status_code}",
                    "message_id": None
                }
        
        except sendgrid_exceptions.ForbiddenError as e:
            logger.error(f"SendGrid 403 Forbidden error: {str(e)}")
            logger.error("This usually indicates sender authentication issues. Please verify your sender email in SendGrid dashboard.")
            
            # In development, fall back to logging
            if settings.DEBUG:
                logger.warning("Falling back to development mode due to SendGrid authentication error")
                return {
                    "success": True,
                    "message": f"Email logged due to SendGrid auth error - {to_email}",
                    "message_id": f"fallback-{hash(to_email + subject)}",
                    "note": "SendGrid authentication failed - email was logged instead"
                }
            
            raise ExternalServiceException(
                "Email delivery failed: SendGrid sender authentication required. "
                "Please verify your sender email in SendGrid dashboard."
            )
        
        except sendgrid_exceptions.BadRequestsError as e:
            logger.error(f"SendGrid bad request error: {str(e)}")
            raise ValidationException(f"Email validation error: {str(e)}")
        
        except Exception as e:
            logger.error(f"Failed to send email to {to_email}: {str(e)}")
            
            # Check if it's a SendGrid-related error
            if "403" in str(e) or "Forbidden" in str(e):
                logger.error("SendGrid authentication error detected")
                
                # In development, fall back to logging
                if settings.DEBUG:
                    logger.warning("Falling back to development mode due to SendGrid error")
                    return {
                        "success": True,
                        "message": f"Email logged due to SendGrid error - {to_email}",
                        "message_id": f"fallback-{hash(to_email + subject)}",
                        "note": "SendGrid error - email was logged instead"
                    }
            
            raise ExternalServiceException(f"Email delivery failed: {str(e)}")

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
    
    async def _send_via_azure(
        self,
        to_email: str,
        subject: str,
        html_content: str,
        text_content: str,
        template_type: str,
        from_user_id: Optional[UUID] = None
    ) -> Dict[str, Any]:
        """
        Send email via Microsoft Graph API (Azure email).
        
        Can send on behalf of:
        - System account (from_user_id=None): Uses system service account
        - Specific user (from_user_id=UUID): Uses user's Outlook integration
        
        Args:
            to_email: Recipient email address
            subject: Email subject
            html_content: HTML email content
            text_content: Plain text email content (fallback)
            template_type: Email template type for tracking
            
        Returns:
            Dictionary with send result
        """
        try:
            # Validate inputs
            if not to_email or not subject:
                raise ValidationException("Email address and subject are required")
            
            if not html_content and not text_content:
                raise ValidationException("Either HTML or text content is required")
            
            from core_platform.services.connect_iq.mcp.mcp_wrapper import MCPWrapper
            from core_platform.services.connect_iq.core.integration_manager import IntegrationManager
            
            # Determine which integration to use
            user_integration_id = None
            send_mode = "system"  # system or user
            
            if from_user_id:
                # Send on behalf of specific user
                send_mode = "user"
                logger.info(f"📧 Sending email on behalf of user {from_user_id}")
                
                # Ensure session is available
                if not self.session:
                    raise ExternalServiceException(
                        "Database session required to send email on behalf of user"
                    )
                
                # Get user's Outlook integration
                integration_manager = IntegrationManager(self.session)
                user_integration = await integration_manager.get_user_integration(
                    user_id=from_user_id,
                    provider_name="microsoft_365"
                )
                
                if not user_integration or str(user_integration.status) != "connected":
                    logger.warning(
                        f"User {from_user_id} doesn't have Outlook connected. "
                        f"Falling back to system account."
                    )
                    # Fall back to system integration
                    send_mode = "system_fallback"
                    from_user_id = None
                else:
                    # Verify user has Mail.Send permission
                    if not user_integration.has_scope("Mail.Send"):
                        logger.warning(
                            f"User {from_user_id} missing Mail.Send scope. "
                            f"Falling back to system account."
                        )
                        send_mode = "system_fallback"
                        from_user_id = None
                    else:
                        user_integration_id = user_integration.id
                        logger.info(f"✅ Using user's Outlook integration: {user_integration_id}")
            
            # If no user integration or fallback needed, use system integration
            if not user_integration_id:
                send_mode = "system" if send_mode != "system_fallback" else "system_fallback"
                logger.info(f"📧 Sending email using system account (mode: {send_mode})")
                
                # Ensure session is available
                if not self.session:
                    raise ExternalServiceException(
                        "Database session required to send email via Azure"
                    )
                
                # Get account from context
                from core_platform.repositories import AccountRepository
                account_repo = AccountRepository(self.session)
                
                # For now, use first active account
                from sqlalchemy import select
                from core_platform.entities.core.account import Account
                stmt = select(Account).where(Account.status == "active").limit(1)
                result = await self.session.execute(stmt)
                account = result.scalar_one_or_none()
                
                if not account:
                    logger.error("No active account found for system email")
                    raise ExternalServiceException("System account not configured for Azure email")
                
                # Get system integration
                from core_platform.services.connect_iq.core.system_integration_manager import (
                    SystemIntegrationManager,
                    SystemIntegrationNotFoundError
                )
                
                system_integration_manager = SystemIntegrationManager(self.session)
                
                try:
                    system_integration = await system_integration_manager.get_system_outlook_integration(
                        account_id=account.id
                    )
                    user_integration_id = system_integration.id
                    
                except SystemIntegrationNotFoundError as e:
                    logger.error(f"System Outlook integration not configured: {e}")
                    
                    # Fallback to development mode logging
                    if settings.DEBUG:
                        logger.warning("Azure email not configured - logging email in development mode")
                        logger.info(f"[AZURE EMAIL] Would send to: {to_email}")
                        logger.info(f"[AZURE EMAIL] Subject: {subject}")
                        return {
                            "success": True,
                            "message": f"Email logged (Azure not configured) - {to_email}",
                            "message_id": f"azure-fallback-{hash(to_email + subject)}"
                        }
                    
                    raise ExternalServiceException(
                        "Azure email not configured. Please set up system service account integration."
                    )
            
            # Ensure session is available (should always be true at this point)
            if not self.session:
                raise ExternalServiceException(
                    "Database session required for email operations"
                )
            
            # Initialize MCP wrapper (it will create its own Redis client)
            mcp = MCPWrapper(self.session, redis_client=None)
            
            # Send email via Outlook service
            # Use HTML content if available, otherwise text
            body_content = html_content if html_content else text_content
            body_type = "HTML" if html_content else "Text"
            
            await mcp.outlook.send_message(
                user_integration_id=user_integration_id,
                to=[to_email],
                subject=subject,
                body=body_content,
                body_type=body_type
            )
            
            logger.info(
                f"✅ Email sent via Azure Graph API | "
                f"to={to_email} | mode={send_mode} | template={template_type}",
                extra={
                    "recipient": to_email,
                    "send_mode": send_mode,
                    "from_user_id": str(from_user_id) if from_user_id else None,
                    "template_type": template_type
                }
            )
            
            return {
                "success": True,
                "message": "Email sent successfully via Azure",
                "message_id": f"azure-{template_type}-{hash(to_email + subject)}",
                "provider": "microsoft_graph",
                "send_mode": send_mode,
                "from_user_id": str(from_user_id) if from_user_id else None
            }
            
        except ValidationException:
            raise
        except ExternalServiceException:
            raise
        except Exception as e:
            logger.error(f"Failed to send email via Azure: {e}")
            
            # In development, fall back to logging
            if settings.DEBUG:
                logger.warning("Azure email failed - logging in development mode")
                logger.info(f"[AZURE EMAIL FALLBACK] To: {to_email}")
                logger.info(f"[AZURE EMAIL FALLBACK] Subject: {subject}")
                return {
                    "success": True,
                    "message": f"Email logged (Azure failed) - {to_email}",
                    "message_id": f"azure-error-fallback-{hash(to_email + subject)}"
                }
            
            raise ExternalServiceException(f"Azure email delivery failed: {str(e)}")

    async def _send_via_smtp(
        self,
        to_email: str,
        subject: str,
        html_content: str,
        text_content: str,
        template_type: str,
    ) -> Dict[str, Any]:
        """
        Send email via SMTP.

        Args:
            to_email: Recipient email address
            subject: Email subject
            html_content: HTML email content
            text_content: Plain text email content (fallback)
            template_type: Email template type for tracking

        Returns:
            Dictionary with send result
        """
        try:
            # Validate inputs
            if not to_email or not subject:
                raise ValidationException("Email address and subject are required")

            if not html_content and not text_content:
                raise ValidationException("Either HTML or text content is required")

            # Create multipart message
            message = MIMEMultipart("alternative")
            message["Subject"] = subject
            message["From"] = f"{self.from_name} <{self.from_email}>"
            message["To"] = to_email

            # Attach text and HTML parts
            if text_content:
                part_text = MIMEText(text_content, "plain")
                message.attach(part_text)

            if html_content:
                part_html = MIMEText(html_content, "html")
                message.attach(part_html)

            # Send via SMTP
            if self.smtp_use_tls:
                # Use STARTTLS
                context = ssl.create_default_context()
                with smtplib.SMTP(self.smtp_host, self.smtp_port) as server:
                    server.starttls(context=context)
                    if self.smtp_user and self.smtp_password:
                        server.login(self.smtp_user, self.smtp_password)
                    server.sendmail(self.from_email, to_email, message.as_string())
            else:
                # Use SSL directly (port 465 typically)
                context = ssl.create_default_context()
                with smtplib.SMTP_SSL(self.smtp_host, self.smtp_port, context=context) as server:
                    if self.smtp_user and self.smtp_password:
                        server.login(self.smtp_user, self.smtp_password)
                    server.sendmail(self.from_email, to_email, message.as_string())

            logger.info(
                f"Email sent via SMTP | to={to_email} | template={template_type}",
                extra={
                    "recipient": to_email,
                    "template_type": template_type,
                    "provider": "smtp"
                }
            )

            return {
                "success": True,
                "message": "Email sent successfully via SMTP",
                "message_id": f"smtp-{template_type}-{hash(to_email + subject)}",
                "provider": "smtp"
            }

        except ValidationException:
            raise
        except smtplib.SMTPAuthenticationError as e:
            logger.error(f"SMTP authentication failed: {e}")
            raise ExternalServiceException(f"SMTP authentication failed: {str(e)}")
        except smtplib.SMTPException as e:
            logger.error(f"SMTP error: {e}")
            raise ExternalServiceException(f"SMTP delivery failed: {str(e)}")
        except Exception as e:
            logger.error(f"Failed to send email via SMTP: {e}")
            raise ExternalServiceException(f"SMTP email delivery failed: {str(e)}")

    def is_configured(self) -> bool:
        """Check if email service is properly configured."""
        if self.azure_email_enabled:
            return True  # Azure email configuration validated at runtime
        if self.smtp_enabled:
            return True
        return self.enabled and bool(self.api_key)
