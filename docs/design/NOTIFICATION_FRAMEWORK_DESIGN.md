# Notification Framework Design Document

## Document Metadata
- **Version:** 1.0
- **Date:** 2025-11-18
- **Author:** System Architect
- **Status:** Design Phase - Ready for Implementation
- **System:** SynteraIQ CapEx Platform
- **Principles:** KISS (Keep It Simple, Stupid) + YAGNI (You Aren't Gonna Need It)

---

## Table of Contents

1. [Executive Summary](#executive-summary)
2. [Architecture Overview](#architecture-overview)
3. [SMTP Email Service Design](#smtp-email-service-design)
4. [ConnectIQ Teams Integration](#connectiq-teams-integration)
5. [Notification Dispatcher](#notification-dispatcher)
6. [Event Consumer (Temporal)](#event-consumer-temporal)
7. [User Notification Preferences](#user-notification-preferences)
8. [Deployment Guide](#deployment-guide)
9. [Future Enhancement: MCP Gateway](#future-enhancement-mcp-gateway)
10. [Implementation Phases](#implementation-phases)
11. [Notification Requirements Matrix](#notification-requirements-matrix)

---

## Executive Summary

### What We're Building

An **event-driven notification system** that automatically notifies users when important events occur in the CapEx workflow, supporting both SaaS and on-premise deployments.

**Key Features:**
- Automatic notifications on workflow events (submissions, approvals, rejections)
- Multi-channel delivery (Email + Teams + In-App)
- User preferences (control which channels to receive)
- Provider-agnostic email (works with any SMTP server)
- Single codebase for all deployment scenarios

### Why This Approach

**Email via SMTP (Universal Standard):**
- ✅ Works everywhere (SendGrid, Exchange, Office 365, Gmail, Postfix)
- ✅ No vendor lock-in (just SMTP configuration)
- ✅ Customer-friendly (they already have SMTP servers)
- ✅ Same code for SaaS and on-premise

**Teams via ConnectIQ (Already Implemented):**
- ✅ Already works in codebase
- ✅ Microsoft Graph API integration
- ✅ OAuth token management
- ✅ Don't fix what isn't broken

**MCP Gateway (Future):**
- ⏳ Add when you need Slack/Google Chat/etc.
- ⏳ Not needed now (YAGNI)
- ⏳ Easy to add later

### Deployment Scenarios

**Scenario 1: Your SaaS (Development/Production)**
- Email: SendGrid SMTP
- Teams: ConnectIQ → Microsoft Graph API
- In-App: PostgreSQL notifications

**Scenario 2: Customer On-Premise (1 customer currently)**
- Email: Customer's Exchange Server SMTP (or Office 365 SMTP)
- Teams: ConnectIQ → Microsoft Graph API
- In-App: PostgreSQL notifications

**Same CapEx Engine codebase, different configuration!**

---

## Architecture Overview

### High-Level Flow

```
┌─────────────────────────────────────────────────────────────┐
│ STEP 1: EVENT GENERATION (Already Exists)                   │
├─────────────────────────────────────────────────────────────┤
│  User Action (e.g., Submit Proposal)                        │
│       ↓                                                      │
│  ProposalService.submit_proposal()                          │
│       ↓                                                      │
│  EventPublisher.publish_event()                             │
│       ↓                                                      │
│  Redis Streams (audit:account_id:proposal)                  │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ STEP 2: EVENT CONSUMPTION (NEW - Temporal Activity)         │
├─────────────────────────────────────────────────────────────┤
│  Temporal Cron Workflow (every minute)                      │
│       ↓                                                      │
│  consume_notification_events_activity()                     │
│       ↓                                                      │
│  Read from Redis Streams (XREAD)                            │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ STEP 3: ROUTING (NEW - NotificationDispatcher)              │
├─────────────────────────────────────────────────────────────┤
│  NotificationDispatcher.dispatch(event_type, payload)       │
│       ↓                                                      │
│  Match event to handler (hardcoded mapping)                 │
│       ↓                                                      │
│  _handle_approval_assigned(payload)                         │
│       ↓                                                      │
│  Determine recipients (approver_id from payload)            │
│       ↓                                                      │
│  Check user preferences (email_enabled? teams_enabled?)     │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ STEP 4: MULTI-CHANNEL DELIVERY                              │
├─────────────────────────────────────────────────────────────┤
│  ┌─────────────┬──────────────┬─────────────┐              │
│  │   Email     │    Teams     │   In-App    │              │
│  │   (SMTP)    │(ConnectIQ)   │ (Existing)  │              │
│  └─────────────┴──────────────┴─────────────┘              │
└─────────────────────────────────────────────────────────────┘
```

### Component Diagram

```
┌─────────────────────────────────────────────────────────────┐
│                    EXISTING COMPONENTS                       │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  EventPublisher → Redis Streams                      │  │
│  └──────────────────────────────────────────────────────┘  │
│                                                              │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐ │
│  │ ConnectIQ    │    │ Notification │    │ Temporal     │ │
│  │ (Teams)      │    │   Service    │    │ Workers      │ │
│  └──────────────┘    └──────────────┘    └──────────────┘ │
│                                                              │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│                     NEW COMPONENTS                           │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  SMTPEmailService (NEW)                              │  │
│  │  - Universal SMTP support                            │  │
│  │  - Works with any SMTP server                        │  │
│  └──────────────────────────────────────────────────────┘  │
│                              ↓                               │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  Temporal Activity: consume_notification_events()    │  │
│  │  (runs in existing Temporal worker)                  │  │
│  └──────────────────────────────────────────────────────┘  │
│                              ↓                               │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  NotificationDispatcher                              │  │
│  │  - Hardcoded event→handler mapping                   │  │
│  │  - Hardcoded recipient resolution                    │  │
│  │  - Simple multi-channel delivery                     │  │
│  └──────────────────────────────────────────────────────┘  │
│                              ↓                               │
│  ┌──────────────────────────────────────────────────────┐  │
│  │  UserNotificationPreferenceService                   │  │
│  │  - Check if channel enabled                          │  │
│  │  - Simple on/off switches                            │  │
│  └──────────────────────────────────────────────────────┘  │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

---

## SMTP Email Service Design

### Why SMTP (Not Email APIs)

**Email delivery requires a mail server (SMTP server):**

```
Your App → SMTP Server → Recipient's Mail Server → Recipient
```

**Email APIs (SendGrid, AWS SES) are:**
- Cloud services (not suitable for on-premise customers)
- Just SMTP wrappers with nice APIs
- Still use SMTP protocol underneath

**SMTP is universal:**
- Every organization has SMTP servers
- Works on-premise and cloud
- No vendor lock-in
- Simple configuration

### SMTP Configuration Settings

#### Core Settings (Required)

```python
# File: core_platform/config.py

class SMTPConfig(BaseModel):
    """SMTP email configuration."""

    # Server connection
    smtp_server: str  # e.g., "smtp.sendgrid.net", "exchange.customer.com"
    smtp_port: int = 587  # 25, 587 (STARTTLS), 465 (SSL)

    # Authentication
    smtp_username: str  # e.g., "apikey", "user@domain.com"
    smtp_password: str  # Password or API key

    # Email headers
    smtp_from_email: str  # e.g., "noreply@synteraiq.com"
    smtp_from_name: Optional[str] = "SynteraIQ CapEx"  # Display name

    # Security
    smtp_security: Literal["none", "starttls", "ssl"] = "starttls"
    smtp_tls_verify: bool = True  # Verify TLS certificates

    # Connection settings
    smtp_timeout: int = 30  # Connection timeout in seconds
    smtp_max_retries: int = 3  # Retry failed sends
    smtp_retry_delay: int = 5  # Delay between retries (seconds)
```

#### Environment Variables

```bash
# Required
SMTP_SERVER=smtp.sendgrid.net
SMTP_PORT=587
SMTP_USERNAME=apikey
SMTP_PASSWORD=SG.xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
SMTP_FROM_EMAIL=noreply@synteraiq.com

# Optional but Recommended
SMTP_FROM_NAME="SynteraIQ CapEx"
SMTP_SECURITY=starttls  # "none", "starttls", or "ssl"
SMTP_TLS_VERIFY=true
SMTP_TIMEOUT=30
SMTP_MAX_RETRIES=3
SMTP_RETRY_DELAY=5
```

### Provider-Specific Configurations

#### SendGrid (Your SaaS Environment)

```bash
# SendGrid SMTP Configuration
SMTP_SERVER=smtp.sendgrid.net
SMTP_PORT=587
SMTP_USERNAME=apikey  # Always "apikey" for SendGrid
SMTP_PASSWORD=SG.xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx  # Your SendGrid API key
SMTP_FROM_EMAIL=noreply@synteraiq.com
SMTP_FROM_NAME="SynteraIQ CapEx"
SMTP_SECURITY=starttls
SMTP_TLS_VERIFY=true
```

**Features:**
- Email tracking (opens, clicks)
- Webhook events (delivered, bounced)
- High deliverability
- Analytics dashboard

**Cost:** ~$15-20/month for 40,000 emails

---

#### Microsoft Office 365 (Customer Cloud)

```bash
# Office 365 SMTP Configuration
SMTP_SERVER=smtp.office365.com
SMTP_PORT=587
SMTP_USERNAME=capex@customer.com  # Office 365 email address
SMTP_PASSWORD=xxxxxxxxxx  # Email password or app password
SMTP_FROM_EMAIL=noreply@customer.com  # Must be same domain
SMTP_FROM_NAME="CapEx System"
SMTP_SECURITY=starttls
SMTP_TLS_VERIFY=true
```

**Authentication Options:**

1. **Basic Authentication** (Simple but being deprecated)
   - Username: Office 365 email
   - Password: Account password

2. **App Password** (Recommended if MFA enabled)
   - Username: Office 365 email
   - Password: 16-character app password
   - Generate: Microsoft Account Security → App Passwords

3. **OAuth 2.0** (Most Secure - Future Enhancement)
   - No password storage
   - Uses access tokens
   - More complex setup

**Notes:**
- From email must be in same domain as authenticated user
- Microsoft is deprecating basic auth → plan for OAuth 2.0
- May require MFA → use app passwords

---

#### Microsoft Exchange Server (Customer On-Premise)

```bash
# Exchange Server SMTP Configuration
SMTP_SERVER=exchange.customer.com  # Internal Exchange server
SMTP_PORT=587
SMTP_USERNAME=DOMAIN\\capex-svc  # Domain\username format
SMTP_PASSWORD=xxxxxxxxxx
SMTP_FROM_EMAIL=noreply@customer.com
SMTP_FROM_NAME="CapEx System"
SMTP_SECURITY=starttls
SMTP_TLS_VERIFY=false  # May need to disable for self-signed certs
```

**Authentication Methods:**

1. **Domain Account** (Windows Domain)
   ```bash
   SMTP_USERNAME=DOMAIN\\capex-svc
   SMTP_PASSWORD=xxxxxxxxxx
   ```

2. **Email Format** (Modern Exchange)
   ```bash
   SMTP_USERNAME=capex-svc@customer.com
   SMTP_PASSWORD=xxxxxxxxxx
   ```

3. **Service Account** (Recommended)
   - Create dedicated service account
   - Grant "Send As" permission
   - More secure than user accounts

**Notes:**
- May need to disable TLS verification for self-signed certificates
- Port 25 often used internally (no auth required)
- Port 587 requires authentication
- Check Exchange server's accepted authentication methods

---

#### Gmail / Google Workspace (If Customer Uses Google)

```bash
# Gmail SMTP Configuration
SMTP_SERVER=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=capex@customer.com  # Gmail address
SMTP_PASSWORD=xxxx-xxxx-xxxx-xxxx  # App password (16 chars)
SMTP_FROM_EMAIL=capex@customer.com
SMTP_FROM_NAME="CapEx System"
SMTP_SECURITY=starttls
SMTP_TLS_VERIFY=true
```

**Setup Steps:**
1. Enable 2-Step Verification (required for app passwords)
2. Generate App Password:
   - Google Account → Security → 2-Step Verification
   - App Passwords → Select app: Mail, Select device: Other
   - Copy 16-character password
3. Use App Password (not regular password)

**Limits:**
- Gmail (free): ~500 emails/day
- Google Workspace (paid): ~2000 emails/day

---

#### AWS SES (Alternative Cloud Service)

```bash
# AWS SES SMTP Configuration
SMTP_SERVER=email-smtp.us-east-1.amazonaws.com  # Region-specific
SMTP_PORT=587
SMTP_USERNAME=AKIAXXXXXXXXXXXXXXXX  # SMTP username (from SES)
SMTP_PASSWORD=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxx  # SMTP password (from SES)
SMTP_FROM_EMAIL=noreply@synteraiq.com
SMTP_FROM_NAME="SynteraIQ CapEx"
SMTP_SECURITY=starttls
SMTP_TLS_VERIFY=true
```

**Setup Steps:**
1. Verify domain in SES
2. Create SMTP credentials (IAM user)
3. Move out of sandbox (request limit increase)
4. Configure bounce/complaint handling

**Cost:** ~$0.10 per 1000 emails (very cheap)

---

### SMTP Port Reference

| Port | Protocol | Usage | Security |
|------|----------|-------|----------|
| **25** | SMTP | Mail server to mail server (relay) | No encryption (plaintext) |
| **587** | SMTP (Submission) | Client to server (modern standard) | STARTTLS (recommended) ✅ |
| **465** | SMTPS | Client to server (legacy SSL) | SSL/TLS (deprecated but still used) |
| **2525** | SMTP | Alternative port (firewalls often block 25) | STARTTLS |

**Recommendation:** Use port **587 with STARTTLS** (modern standard, secure)

---

### Security Modes Explained

#### STARTTLS (Recommended) ✅

```bash
SMTP_SECURITY=starttls
SMTP_PORT=587
```

**How it works:**
1. Connect to SMTP server on port 587 (plaintext initially)
2. Send `STARTTLS` command
3. Upgrade connection to TLS
4. All subsequent communication encrypted

**Code:**
```python
with smtplib.SMTP(smtp_server, 587) as server:
    server.starttls()  # Upgrade to TLS
    server.login(username, password)
    server.send_message(msg)
```

---

#### SSL/TLS (Legacy but Common)

```bash
SMTP_SECURITY=ssl
SMTP_PORT=465
```

**How it works:**
1. Connect to SMTP server on port 465
2. TLS handshake immediately (no plaintext phase)
3. All communication encrypted from start

**Code:**
```python
with smtplib.SMTP_SSL(smtp_server, 465) as server:
    server.login(username, password)
    server.send_message(msg)
```

---

#### None (No Encryption - Internal Only)

```bash
SMTP_SECURITY=none
SMTP_PORT=25
```

**Use Cases:**
- Internal mail servers on trusted network
- Airgapped environments
- Postfix on localhost

**⚠️ Warning:** Only use on trusted networks!

---

### SMTPEmailService Implementation

**File:** `core_platform/services/notification/smtp_email_service.py`

```python
import smtplib
import asyncio
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.utils import formatdate
from typing import Optional, List
from pydantic import EmailStr
import uuid
import re
import logging

logger = logging.getLogger(__name__)

class SMTPEmailService:
    """
    Universal SMTP email service.

    Supports:
    - SendGrid SMTP
    - Office 365 SMTP
    - Exchange Server SMTP
    - Gmail SMTP
    - AWS SES SMTP
    - Postfix/custom SMTP

    Configuration via environment variables.
    """

    def __init__(self, config: SMTPConfig):
        self.smtp_server = config.smtp_server
        self.smtp_port = config.smtp_port
        self.smtp_username = config.smtp_username
        self.smtp_password = config.smtp_password
        self.from_email = config.smtp_from_email
        self.from_name = config.smtp_from_name
        self.security = config.smtp_security
        self.tls_verify = config.smtp_tls_verify
        self.timeout = config.smtp_timeout
        self.max_retries = config.smtp_max_retries
        self.retry_delay = config.smtp_retry_delay

    async def send_email(
        self,
        to: EmailStr,
        subject: str,
        html: str,
        text: Optional[str] = None,
        cc: Optional[List[EmailStr]] = None,
        bcc: Optional[List[EmailStr]] = None,
        reply_to: Optional[EmailStr] = None
    ) -> dict:
        """
        Send email via SMTP.

        Args:
            to: Recipient email
            subject: Email subject
            html: HTML content
            text: Plain text content (fallback)
            cc: CC recipients
            bcc: BCC recipients
            reply_to: Reply-to address

        Returns:
            {"success": True, "message_id": "..."}

        Raises:
            EmailDeliveryError: If all retry attempts fail
        """
        # Build message
        msg = self._build_message(
            to=to,
            subject=subject,
            html=html,
            text=text,
            cc=cc,
            bcc=bcc,
            reply_to=reply_to
        )

        # Send with retries
        for attempt in range(self.max_retries):
            try:
                await self._send_smtp(msg)

                logger.info(
                    f"Email sent successfully",
                    extra={
                        "to": to,
                        "subject": subject,
                        "smtp_server": self.smtp_server,
                        "attempt": attempt + 1
                    }
                )

                return {
                    "success": True,
                    "message_id": msg.get("Message-ID"),
                    "to": to,
                    "attempt": attempt + 1
                }

            except smtplib.SMTPException as e:
                logger.warning(
                    f"SMTP error on attempt {attempt + 1}/{self.max_retries}: {e}",
                    extra={"to": to, "smtp_server": self.smtp_server}
                )

                if attempt < self.max_retries - 1:
                    # Wait before retry
                    await asyncio.sleep(self.retry_delay)
                else:
                    # All retries exhausted
                    raise EmailDeliveryError(
                        f"Failed to send email after {self.max_retries} attempts: {e}"
                    )

    def _build_message(
        self,
        to: EmailStr,
        subject: str,
        html: str,
        text: Optional[str] = None,
        cc: Optional[List[EmailStr]] = None,
        bcc: Optional[List[EmailStr]] = None,
        reply_to: Optional[EmailStr] = None
    ) -> MIMEMultipart:
        """Build MIME message."""

        msg = MIMEMultipart('alternative')

        # Headers
        if self.from_name:
            msg['From'] = f"{self.from_name} <{self.from_email}>"
        else:
            msg['From'] = self.from_email

        msg['To'] = to
        msg['Subject'] = subject
        msg['Date'] = formatdate(localtime=True)

        if cc:
            msg['Cc'] = ', '.join(cc)

        if reply_to:
            msg['Reply-To'] = reply_to

        # Generate Message-ID
        msg['Message-ID'] = f"<{uuid.uuid4()}@{self.smtp_server}>"

        # Body parts (text first, then HTML as fallback)
        if text:
            msg.attach(MIMEText(text, 'plain', 'utf-8'))
        else:
            # Generate plain text from HTML (simple strip tags)
            text = re.sub('<[^<]+?>', '', html)
            msg.attach(MIMEText(text, 'plain', 'utf-8'))

        msg.attach(MIMEText(html, 'html', 'utf-8'))

        return msg

    async def _send_smtp(self, msg: MIMEMultipart):
        """
        Send email via SMTP (sync operation in thread pool).

        SMTP operations are blocking, so we run in executor.
        """
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, self._send_smtp_sync, msg)

    def _send_smtp_sync(self, msg: MIMEMultipart):
        """Synchronous SMTP send."""

        if self.security == "ssl":
            # SSL/TLS connection (port 465)
            with smtplib.SMTP_SSL(
                self.smtp_server,
                self.smtp_port,
                timeout=self.timeout
            ) as server:
                if self.smtp_username and self.smtp_password:
                    server.login(self.smtp_username, self.smtp_password)
                server.send_message(msg)

        elif self.security == "starttls":
            # STARTTLS connection (port 587)
            with smtplib.SMTP(
                self.smtp_server,
                self.smtp_port,
                timeout=self.timeout
            ) as server:
                server.starttls()  # Upgrade to TLS

                # Verify certificate if enabled
                if not self.tls_verify:
                    import ssl
                    context = ssl._create_unverified_context()
                    server.starttls(context=context)

                if self.smtp_username and self.smtp_password:
                    server.login(self.smtp_username, self.smtp_password)

                server.send_message(msg)

        else:  # security == "none"
            # No encryption (port 25, internal networks)
            with smtplib.SMTP(
                self.smtp_server,
                self.smtp_port,
                timeout=self.timeout
            ) as server:
                if self.smtp_username and self.smtp_password:
                    server.login(self.smtp_username, self.smtp_password)
                server.send_message(msg)

    async def test_connection(self) -> dict:
        """
        Test SMTP connection.

        Returns:
            {"success": True, "message": "..."}
        """
        try:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, self._test_connection_sync)

            return {
                "success": True,
                "message": f"Successfully connected to {self.smtp_server}:{self.smtp_port}"
            }

        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "smtp_server": self.smtp_server,
                "smtp_port": self.smtp_port
            }

    def _test_connection_sync(self):
        """Test SMTP connection (sync)."""

        if self.security == "ssl":
            with smtplib.SMTP_SSL(
                self.smtp_server,
                self.smtp_port,
                timeout=10
            ) as server:
                if self.smtp_username and self.smtp_password:
                    server.login(self.smtp_username, self.smtp_password)

        elif self.security == "starttls":
            with smtplib.SMTP(
                self.smtp_server,
                self.smtp_port,
                timeout=10
            ) as server:
                server.starttls()
                if self.smtp_username and self.smtp_password:
                    server.login(self.smtp_username, self.smtp_password)

        else:
            with smtplib.SMTP(
                self.smtp_server,
                self.smtp_port,
                timeout=10
            ) as server:
                if self.smtp_username and self.smtp_password:
                    server.login(self.smtp_username, self.smtp_password)


class EmailDeliveryError(Exception):
    """Email delivery failed."""
    pass
```

---

## ConnectIQ Teams Integration

### Current Implementation (Keep As-Is)

**ConnectIQ Already Provides:**
- ✅ Microsoft Graph API client
- ✅ OAuth 2.0 authentication (delegated + application flows)
- ✅ Token management (Redis cache + PostgreSQL encrypted storage)
- ✅ Automatic token refresh
- ✅ Teams service with all necessary methods

**Location:** `core_platform/services/connect_iq/mcp/services/teams_service.py`

**Available Methods:**
```python
# Teams operations
async def list_teams(user_integration_id)
async def list_channels(user_integration_id, team_id)
async def send_channel_message(user_integration_id, team_id, channel_id, message, content_type)
async def send_chat_message(user_integration_id, chat_id, message, content_type)
async def reply_to_message(user_integration_id, team_id, channel_id, message_id, reply)
async def list_chats(user_integration_id)
async def get_team_members(user_integration_id, team_id)
async def create_channel(user_integration_id, team_id, channel_name, description)
```

### How to Use (From NotificationDispatcher)

```python
async def _send_teams(
    self,
    user_id: UUID,
    title: str,
    message: str,
    action_url: Optional[str]
):
    """Send Teams message via ConnectIQ."""
    from core_platform.services.connect_iq.core.integration_manager import IntegrationManager
    from core_platform.services.connect_iq.mcp.mcp_wrapper import MCPWrapper

    # Get user's Microsoft integration
    integration_mgr = IntegrationManager(self.session)
    user_integration = await integration_mgr.get_user_integration(
        user_id=user_id,
        provider_name="microsoft_365"
    )

    if not user_integration:
        logger.warning(f"User {user_id} has not connected Microsoft 365 - skipping Teams notification")
        return

    # Format Teams message (HTML)
    teams_message = self._build_teams_message(title, message, action_url)

    # Send via ConnectIQ Teams service
    mcp = MCPWrapper(self.session, redis_client=None)
    await mcp.teams.send_chat_message(
        user_integration_id=user_integration.id,
        chat_id=None,  # Will create 1:1 chat with user
        message=teams_message,
        content_type="html"
    )

def _build_teams_message(
    self,
    title: str,
    message: str,
    action_url: Optional[str]
) -> str:
    """Build Teams message (HTML format)."""
    action_link = ""
    if action_url:
        action_link = f'<br><br><a href="{action_url}">View Details →</a>'

    return f'''
    <strong>{title}</strong><br><br>
    {message.replace(chr(10), '<br>')}
    {action_link}
    '''
```

### User Integration Setup

**For Teams notifications to work:**
1. User must connect their Microsoft 365 account
2. OAuth flow (already implemented in ConnectIQ)
3. Permissions required:
   - `Team.ReadBasic.All` ✅
   - `Chat.ReadWrite` ✅
   - `ChannelMessage.Send` ✅
   - `offline_access` ✅

**All permissions already configured in ConnectIQ!**

---

## Notification Dispatcher

### Design (Hardcoded Routing - KISS)

**File:** `core_platform/services/notification/dispatcher.py`

**Purpose:** Route events to notification handlers. Simple, hardcoded logic.

```python
import asyncio
from typing import Dict, Any, Optional, List
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.notification.smtp_email_service import SMTPEmailService
from core_platform.services.notification_service import NotificationService
from core_platform.services.notification.preference_service import (
    UserNotificationPreferenceService
)
from core_platform.services.user_service import UserService
from core_platform.config import settings

class NotificationDispatcher:
    """
    Route events to appropriate notification handlers.

    KISS Approach:
    - Hardcoded event → handler mapping (no database rules)
    - Hardcoded recipient resolution (no complex resolvers)
    - Simple template strings (no template engine)
    - All logic in this one file (easy to understand)
    """

    def __init__(
        self,
        session: AsyncSession,
        smtp_email_service: SMTPEmailService,
        notification_service: NotificationService,
        preference_service: UserNotificationPreferenceService,
        user_service: UserService
    ):
        self.session = session
        self.email = smtp_email_service
        self.in_app = notification_service
        self.prefs = preference_service
        self.users = user_service

    async def dispatch(self, event_type: str, payload: Dict[str, Any]):
        """
        Route event to appropriate handler.

        KISS: Simple dictionary mapping, no complex rule engine.
        """
        # Event type → handler mapping
        handlers = {
            "proposal.submitted": self._handle_proposal_submitted,
            "approval.assigned": self._handle_approval_assigned,
            "approval.approved": self._handle_approval_approved,
            "approval.rejected": self._handle_approval_rejected,
            "approval.timeout": self._handle_approval_timeout,
            "proposal.approved": self._handle_proposal_approved,
            "cross_util.request_raised": self._handle_cross_util_request,
            "cross_util.allocation_approved": self._handle_cross_util_approved,
            "io_wbs.generated": self._handle_io_wbs_generated,
            "role.changed": self._handle_role_changed,
            "meeting.requested": self._handle_meeting_requested,
            "question.posted": self._handle_question_posted,
        }

        handler = handlers.get(event_type)
        if handler:
            try:
                await handler(payload)
            except Exception as e:
                logger.error(f"Failed to handle {event_type}: {e}", exc_info=True)
        else:
            logger.debug(f"No handler for event type: {event_type}")

    # -------------------------------------------------------------------------
    # EVENT HANDLERS (Hardcoded Business Logic)
    # -------------------------------------------------------------------------

    async def _handle_approval_assigned(self, payload: Dict):
        """
        Approval assigned - notify approver with high priority.
        """
        await self._send_multi_channel(
            user_id=payload["approver_id"],
            title=f"Approval Required: {payload['proposal_title']}",
            message=(
                f"Proposal: {payload['proposal_no']}\n"
                f"Amount: ₹{payload['amount']}\n"
                f"Department: {payload['department_name']}\n"
                f"SLA: {payload['sla_hours']} hours\n"
                f"Submitted by: {payload['initiator_name']}"
            ),
            action_url=f"{settings.app_url}/approvals/{payload['approval_id']}",
            category="approval",
            priority="high"
        )

    async def _handle_proposal_submitted(self, payload: Dict):
        """Proposal submitted - notify initiator and first approver."""
        # Notify initiator (confirmation)
        await self._send_multi_channel(
            user_id=payload["initiator_id"],
            title="Proposal Submitted Successfully",
            message=f"Your proposal {payload['proposal_no']} has been submitted for approval.",
            action_url=f"{settings.app_url}/proposals/{payload['proposal_id']}",
            category="workflow",
            priority="normal"
        )

        # Notify first approver (if assigned)
        if payload.get("first_approver_id"):
            await self._send_multi_channel(
                user_id=payload["first_approver_id"],
                title=f"New Proposal Awaiting Your Approval",
                message=(
                    f"Proposal: {payload['proposal_no']}\n"
                    f"Title: {payload['title']}\n"
                    f"Amount: ₹{payload['amount']}\n"
                    f"Department: {payload['department_name']}"
                ),
                action_url=f"{settings.app_url}/approvals/{payload['approval_id']}",
                category="approval",
                priority="high"
            )

    # ... (implement other handlers similarly)

    # -------------------------------------------------------------------------
    # MULTI-CHANNEL DELIVERY
    # -------------------------------------------------------------------------

    async def _send_multi_channel(
        self,
        user_id: UUID,
        title: str,
        message: str,
        action_url: Optional[str] = None,
        category: str = "general",
        priority: str = "normal"
    ):
        """
        Send notification via all enabled channels.

        Sends in parallel for better performance.
        """
        tasks = []

        # Check user preferences and build task list
        if await self.prefs.is_channel_enabled(user_id, "email"):
            tasks.append(self._send_email(user_id, title, message, action_url))

        if await self.prefs.is_channel_enabled(user_id, "teams"):
            tasks.append(self._send_teams(user_id, title, message, action_url))

        if await self.prefs.is_channel_enabled(user_id, "in_app"):
            tasks.append(self._send_in_app(user_id, title, message, category, priority))

        # Execute all in parallel (fire-and-forget with exception handling)
        if tasks:
            results = await asyncio.gather(*tasks, return_exceptions=True)

            # Log any failures
            for i, result in enumerate(results):
                if isinstance(result, Exception):
                    channel = ["email", "teams", "in_app"][i]
                    logger.error(f"Failed to send {channel} notification: {result}")

    async def _send_email(
        self,
        user_id: UUID,
        title: str,
        message: str,
        action_url: Optional[str]
    ):
        """Send email notification via SMTP."""
        user = await self.users.get_by_id(user_id)
        html = self._build_email_html(title, message, action_url)

        await self.email.send_email(
            to=user.email,
            subject=title,
            html=html,
            text=message
        )

    async def _send_teams(
        self,
        user_id: UUID,
        title: str,
        message: str,
        action_url: Optional[str]
    ):
        """Send Teams message via ConnectIQ."""
        from core_platform.services.connect_iq.core.integration_manager import IntegrationManager
        from core_platform.services.connect_iq.mcp.mcp_wrapper import MCPWrapper

        integration_mgr = IntegrationManager(self.session)
        user_integration = await integration_mgr.get_user_integration(
            user_id=user_id,
            provider_name="microsoft_365"
        )

        if not user_integration:
            logger.warning(f"User {user_id} has not connected Microsoft 365 - skipping Teams")
            return

        teams_message = self._build_teams_message(title, message, action_url)

        mcp = MCPWrapper(self.session, redis_client=None)
        await mcp.teams.send_chat_message(
            user_integration_id=user_integration.id,
            chat_id=None,
            message=teams_message,
            content_type="html"
        )

    async def _send_in_app(
        self,
        user_id: UUID,
        title: str,
        message: str,
        category: str,
        priority: str
    ):
        """Send in-app notification."""
        await self.in_app.create_notification(
            user_id=user_id,
            type="info",
            title=title,
            message=message,
            category=category,
            priority=priority
        )

    # -------------------------------------------------------------------------
    # TEMPLATE HELPERS (Simple HTML/Text Strings)
    # -------------------------------------------------------------------------

    def _build_email_html(
        self,
        title: str,
        message: str,
        action_url: Optional[str]
    ) -> str:
        """Build simple HTML email. KISS: No template engine."""
        action_button = ""
        if action_url:
            action_button = f'''
            <p style="margin-top: 20px;">
                <a href="{action_url}"
                   style="background: #007bff; color: white; padding: 12px 24px;
                          text-decoration: none; border-radius: 5px; display: inline-block;">
                    View Details
                </a>
            </p>
            '''

        return f'''
        <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                <h2 style="color: #007bff; margin-bottom: 20px;">{title}</h2>
                <div style="background: #f8f9fa; padding: 15px; border-left: 4px solid #007bff; margin-bottom: 20px;">
                    <p style="margin: 0; white-space: pre-line;">{message}</p>
                </div>
                {action_button}
                <hr style="border: none; border-top: 1px solid #dee2e6; margin: 30px 0;">
                <p style="color: #6c757d; font-size: 12px; margin: 0;">
                    This is an automated notification from SynteraIQ CapEx Management System.
                    <br>
                    You can manage your notification preferences in Settings.
                </p>
            </div>
        </body>
        </html>
        '''

    def _build_teams_message(
        self,
        title: str,
        message: str,
        action_url: Optional[str]
    ) -> str:
        """Build Teams message (HTML format). KISS: Simple HTML."""
        action_link = ""
        if action_url:
            action_link = f'<br><br><a href="{action_url}">View Details →</a>'

        return f'''
        <strong>{title}</strong><br><br>
        {message.replace(chr(10), '<br>')}
        {action_link}
        '''
```

---

## Event Consumer (Temporal)

### Design (Runs in Existing Temporal Worker)

**No Separate Deployment!** Runs as Temporal activity in existing worker.

**File:** `flow/temporal/activities/notification_consumer.py`

```python
from temporalio import activity
from sqlalchemy.ext.asyncio import AsyncSession
import json

from core_platform.database import get_async_session_context
from core_platform.services.redis.base_redis_client import get_redis_client
from core_platform.services.notification.dispatcher import NotificationDispatcher
from core_platform.services.notification.smtp_email_service import SMTPEmailService
from core_platform.services.notification_service import NotificationService
from core_platform.services.notification.preference_service import (
    UserNotificationPreferenceService
)
from core_platform.services.user_service import UserService
from core_platform.config import settings, smtp_config

@activity.defn(name="consume_notification_events")
async def consume_notification_events_activity():
    """
    Consume events from Redis Streams and dispatch notifications.

    Runs as Temporal activity (scheduled via cron workflow).
    No separate deployment needed - runs in existing Temporal worker.
    """
    async with get_async_session_context() as session:
        # Initialize services
        smtp_email_service = SMTPEmailService(smtp_config)
        notification_service = NotificationService(session)
        preference_service = UserNotificationPreferenceService(session)
        user_service = UserService(session)

        # Initialize dispatcher
        dispatcher = NotificationDispatcher(
            session=session,
            smtp_email_service=smtp_email_service,
            notification_service=notification_service,
            preference_service=preference_service,
            user_service=user_service
        )

        # Get Redis client
        redis = await get_redis_client()

        # Find all audit streams
        stream_keys = await redis.keys("audit:*")

        if not stream_keys:
            activity.logger.info("No audit streams found")
            return {"events_processed": 0}

        events_processed = 0

        # Read from each stream
        for stream_key in stream_keys:
            stream_name = stream_key.decode() if isinstance(stream_key, bytes) else stream_key

            try:
                # Read latest 100 messages from stream
                # Using "0" as ID means read from beginning
                # In production, you'd want to track last processed ID
                messages = await redis.xread(
                    {stream_name: "0"},
                    count=100,
                    block=0  # Non-blocking
                )

                if not messages:
                    continue

                for stream, message_list in messages:
                    for message_id, data in message_list:
                        try:
                            # Extract event data
                            event_type = data.get(b"event_type", b"").decode()
                            payload_str = data.get(b"payload", b"{}").decode()
                            payload = json.loads(payload_str)

                            # Dispatch notification
                            await dispatcher.dispatch(event_type, payload)

                            events_processed += 1

                        except Exception as e:
                            activity.logger.error(
                                f"Failed to process message {message_id}: {e}",
                                exc_info=True
                            )
                            # Continue processing other messages
                            continue

            except Exception as e:
                activity.logger.error(
                    f"Failed to read from stream {stream_name}: {e}",
                    exc_info=True
                )
                # Continue with other streams
                continue

        activity.logger.info(f"Processed {events_processed} events from {len(stream_keys)} streams")

        return {
            "events_processed": events_processed,
            "streams_checked": len(stream_keys)
        }
```

### Cron Workflow

**File:** `flow/temporal/workflows/notification_consumer_workflow.py`

```python
from temporalio import workflow
from datetime import timedelta
from flow.temporal.activities.notification_consumer import (
    consume_notification_events_activity
)

@workflow.defn(name="notification-consumer-workflow")
class NotificationConsumerWorkflow:
    """
    Notification consumer cron workflow.

    Runs every minute to check for new events and dispatch notifications.
    """

    @workflow.run
    async def run(self):
        """Execute notification consumer activity."""
        result = await workflow.execute_activity(
            consume_notification_events_activity,
            start_to_close_timeout=timedelta(seconds=45),
            retry_policy=workflow.RetryPolicy(
                maximum_attempts=3,
                initial_interval=timedelta(seconds=1),
                maximum_interval=timedelta(seconds=10)
            )
        )

        workflow.logger.info(f"Consumer result: {result}")
        return result
```

### Start Cron (One-Time Setup)

**File:** `scripts/start_notification_consumer.py`

```python
from temporalio.client import Client
from flow.temporal.workflows.notification_consumer_workflow import (
    NotificationConsumerWorkflow
)
from flow.temporal.config import ACTIVITY_TASK_QUEUE

async def start_notification_consumer_cron():
    """Start the notification consumer cron workflow."""
    client = await Client.connect("localhost:7233")

    await client.start_workflow(
        NotificationConsumerWorkflow.run,
        id="notification-consumer-cron",
        task_queue=ACTIVITY_TASK_QUEUE,
        cron_schedule="* * * * *"  # Every minute
    )

    print("✅ Notification consumer cron started (runs every minute)")

if __name__ == "__main__":
    import asyncio
    asyncio.run(start_notification_consumer_cron())
```

**Run once:**
```bash
./venv/bin/python scripts/start_notification_consumer.py
```

---

## User Notification Preferences

### Database Schema (Minimal)

**Table:** `user_notification_preferences`

```sql
CREATE TABLE user_notification_preferences (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,

    -- Simple on/off switches (KISS approach)
    email_enabled BOOLEAN NOT NULL DEFAULT true,
    teams_enabled BOOLEAN NOT NULL DEFAULT true,
    in_app_enabled BOOLEAN NOT NULL DEFAULT true,

    -- Metadata
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_user_notif_pref UNIQUE (user_id, account_id)
);

CREATE INDEX idx_user_notif_pref_user ON user_notification_preferences(user_id);
```

### Migration

**File:** `alembic/versions/XXXXXX_add_user_notification_preferences.py`

```python
def upgrade():
    op.create_table(
        'user_notification_preferences',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('user_id', sa.UUID(), nullable=False),
        sa.Column('account_id', sa.UUID(), nullable=False),
        sa.Column('email_enabled', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('teams_enabled', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('in_app_enabled', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('user_id', 'account_id', name='uq_user_notif_pref')
    )
    op.create_index('idx_user_notif_pref_user', 'user_notification_preferences', ['user_id'])

def downgrade():
    op.drop_index('idx_user_notif_pref_user')
    op.drop_table('user_notification_preferences')
```

### Preference Service

**File:** `core_platform/services/notification/preference_service.py`

```python
from typing import Optional
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from core_platform.repositories.notification.preference_repository import (
    UserNotificationPreferenceRepository
)
from core_platform.entities.notification.user_notification_preference import (
    UserNotificationPreference
)

class UserNotificationPreferenceService:
    """Simple service for user notification preferences. KISS: Just check if channel is enabled."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = UserNotificationPreferenceRepository(session)

    async def get_preferences(self, user_id: UUID) -> Optional[UserNotificationPreference]:
        """Get user's notification preferences (returns None if not set)."""
        return await self.repository.get_by_user_id(user_id)

    async def is_channel_enabled(self, user_id: UUID, channel: str) -> bool:
        """
        Check if user has enabled a specific channel.

        Args:
            user_id: User ID
            channel: Channel name ('email', 'teams', 'in_app')

        Returns:
            True if enabled (or no preference set - default enabled)
        """
        prefs = await self.get_preferences(user_id)

        if not prefs:
            # No preferences set - default to enabled
            return True

        # Check channel-specific preference
        channel_attr = f"{channel}_enabled"
        return getattr(prefs, channel_attr, True)

    async def create_default_preferences(
        self,
        user_id: UUID,
        account_id: UUID
    ) -> UserNotificationPreference:
        """Create default preferences (all enabled)."""
        return await self.repository.create({
            'user_id': user_id,
            'account_id': account_id,
            'email_enabled': True,
            'teams_enabled': True,
            'in_app_enabled': True
        })

    async def update_preferences(
        self,
        user_id: UUID,
        updates: dict
    ) -> UserNotificationPreference:
        """Update user's notification preferences."""
        prefs = await self.get_preferences(user_id)

        if not prefs:
            raise ValueError(f"No preferences found for user {user_id}")

        return await self.repository.update(prefs.id, updates)
```

### API Endpoints

**File:** `api_gateway/routers/core/notification_preferences.py`

```python
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from uuid import UUID

from api_gateway.dependencies.auth import get_current_user
from api_gateway.dependencies.database import get_session
from core_platform.entities.core.user import User
from core_platform.services.notification.preference_service import (
    UserNotificationPreferenceService
)

router = APIRouter(prefix="/notification-preferences", tags=["Notifications"])

class NotificationPreferencesResponse(BaseModel):
    user_id: UUID
    email_enabled: bool
    teams_enabled: bool
    in_app_enabled: bool

class NotificationPreferencesUpdate(BaseModel):
    email_enabled: bool | None = None
    teams_enabled: bool | None = None
    in_app_enabled: bool | None = None

@router.get("/my", response_model=NotificationPreferencesResponse)
async def get_my_preferences(
    current_user: User = Depends(get_current_user),
    session = Depends(get_session)
):
    """Get my notification preferences."""
    service = UserNotificationPreferenceService(session)
    prefs = await service.get_preferences(current_user.id)

    if not prefs:
        # Create default preferences
        prefs = await service.create_default_preferences(
            user_id=current_user.id,
            account_id=current_user.account_id
        )

    return NotificationPreferencesResponse(
        user_id=prefs.user_id,
        email_enabled=prefs.email_enabled,
        teams_enabled=prefs.teams_enabled,
        in_app_enabled=prefs.in_app_enabled
    )

@router.patch("/my", response_model=NotificationPreferencesResponse)
async def update_my_preferences(
    updates: NotificationPreferencesUpdate,
    current_user: User = Depends(get_current_user),
    session = Depends(get_session)
):
    """Update my notification preferences."""
    service = UserNotificationPreferenceService(session)

    # Get existing preferences (create if not exists)
    prefs = await service.get_preferences(current_user.id)
    if not prefs:
        prefs = await service.create_default_preferences(
            user_id=current_user.id,
            account_id=current_user.account_id
        )

    # Update with provided values
    update_data = updates.dict(exclude_unset=True)
    if update_data:
        prefs = await service.update_preferences(current_user.id, update_data)

    return NotificationPreferencesResponse(
        user_id=prefs.user_id,
        email_enabled=prefs.email_enabled,
        teams_enabled=prefs.teams_enabled,
        in_app_enabled=prefs.in_app_enabled
    )
```

---

## Deployment Guide

### Your SaaS Environment Setup

**1. Environment Variables**

```bash
# File: .env

# SMTP Email (SendGrid)
SMTP_SERVER=smtp.sendgrid.net
SMTP_PORT=587
SMTP_USERNAME=apikey
SMTP_PASSWORD=SG.xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
SMTP_FROM_EMAIL=noreply@synteraiq.com
SMTP_FROM_NAME="SynteraIQ CapEx"
SMTP_SECURITY=starttls
SMTP_TLS_VERIFY=true

# Teams (ConnectIQ - Already Configured)
MICROSOFT_CLIENT_ID=${AZURE_CLIENT_ID}
MICROSOFT_CLIENT_SECRET=${AZURE_CLIENT_SECRET}
MICROSOFT_TENANT_ID=${AZURE_TENANT_ID}

# Application URL
APP_URL=https://capex.synteraiq.com
```

**2. Database Migration**

```bash
./venv/bin/python -m alembic upgrade head
```

**3. Start Notification Consumer**

```bash
./venv/bin/python scripts/start_notification_consumer.py
```

**4. Test**

```bash
# Test SMTP connection
curl -X POST http://localhost:8000/api/v1/admin/smtp/test \
  -H "Authorization: Bearer ${ADMIN_TOKEN}"

# Send test email
curl -X POST http://localhost:8000/api/v1/admin/smtp/test-send \
  -H "Authorization: Bearer ${ADMIN_TOKEN}" \
  -H "Content-Type: application/json" \
  -d '{"to_email": "your-email@example.com"}'
```

---

### Customer On-Premise Setup

**Scenario:** Customer has Exchange Server on-premise

**1. Get Customer's SMTP Details**

Ask customer IT team:
- SMTP server hostname/IP
- SMTP port (usually 587 or 25)
- Service account credentials
- Security method (STARTTLS/SSL/None)

**Example Response:**
```
SMTP Server: exchange.customer.com
SMTP Port: 587
Security: STARTTLS
Service Account: capex-svc@customer.com
Password: [provided securely]
```

**2. Configure Environment Variables**

```bash
# File: .env (Customer Deployment)

# SMTP Email (Customer's Exchange Server)
SMTP_SERVER=exchange.customer.com
SMTP_PORT=587
SMTP_USERNAME=capex-svc@customer.com
SMTP_PASSWORD=xxxxxxxxxx
SMTP_FROM_EMAIL=noreply@customer.com
SMTP_FROM_NAME="CapEx System"
SMTP_SECURITY=starttls
SMTP_TLS_VERIFY=false  # May need false for self-signed certs

# Teams (Customer's Microsoft 365)
MICROSOFT_CLIENT_ID=${CUSTOMER_CLIENT_ID}
MICROSOFT_CLIENT_SECRET=${CUSTOMER_CLIENT_SECRET}
MICROSOFT_TENANT_ID=${CUSTOMER_TENANT_ID}

# Application URL
APP_URL=https://capex.customer.com
```

**3. Test SMTP Before Deployment**

```bash
# From customer network
./venv/bin/python -c "
import smtplib
server = smtplib.SMTP('exchange.customer.com', 587)
server.starttls()
server.login('capex-svc@customer.com', 'password')
print('✅ SMTP connection successful')
server.quit()
"
```

**4. Deploy Application**

```bash
# Same Docker image, different .env file
docker-compose up -d
```

**5. Database Migration**

```bash
docker-compose exec capex-engine ./venv/bin/python -m alembic upgrade head
```

**6. Start Notification Consumer**

```bash
docker-compose exec capex-engine ./venv/bin/python scripts/start_notification_consumer.py
```

**7. Verify**

```bash
# Test SMTP
curl -X POST https://capex.customer.com/api/v1/admin/smtp/test \
  -H "Authorization: Bearer ${ADMIN_TOKEN}"

# Send test email to customer admin
curl -X POST https://capex.customer.com/api/v1/admin/smtp/test-send \
  -H "Authorization: Bearer ${ADMIN_TOKEN}" \
  -H "Content-Type: application/json" \
  -d '{"to_email": "it-admin@customer.com"}'
```

---

### Deployment Checklist

**For Each Deployment (SaaS or Customer):**

✅ **1. Get SMTP Details**
- [ ] SMTP server hostname/IP
- [ ] SMTP port
- [ ] Security method (STARTTLS/SSL/None)
- [ ] Service account username
- [ ] Service account password
- [ ] From email address

✅ **2. Configure Environment**
- [ ] Update `.env` file with SMTP settings
- [ ] Verify Microsoft/Teams settings (if applicable)
- [ ] Set correct APP_URL

✅ **3. Test SMTP**
- [ ] Test connection from application server
- [ ] Verify authentication works
- [ ] Check TLS/SSL settings

✅ **4. Deploy Application**
- [ ] Deploy CapEx Engine
- [ ] Run database migrations
- [ ] Start Temporal worker
- [ ] Start notification consumer cron

✅ **5. Verification**
- [ ] Test SMTP endpoint
- [ ] Send test email
- [ ] Check test email received (inbox and spam)
- [ ] Verify sender name/address correct

✅ **6. Monitor**
- [ ] Check Temporal UI for consumer workflow
- [ ] Monitor application logs for SMTP errors
- [ ] Track notification delivery

---

## Future Enhancement: MCP Gateway

### When to Add MCP Gateway

**Add MCP Gateway when:**
- You need to support **Slack** (not just Teams)
- You need to support **Google Chat**
- You have **3+ messaging platforms**
- You need **polyglot MCP servers** (Node.js for Teams, Go for Slack)
- You need **hot-swappable providers** (A/B testing, gradual rollout)

**Don't add it now (YAGNI):**
- You only have Teams messaging
- ConnectIQ already works
- One potential on-premise customer
- KISS approach is working

### Architecture with MCP Gateway

```
CapEx Engine (Core Product)
    ↓ (MCP Protocol - generic)
MCP Gateway (Customer-Specific Config)
    ↓ (Routes to provider)
Provider MCP Servers:
    ├─ Email MCP (SendGrid, Exchange, Gmail, etc.)
    ├─ Teams MCP (ConnectIQ wrapped as MCP server)
    ├─ Slack MCP (New)
    └─ Google Chat MCP (New)
```

### Migration Strategy (When Ready)

**Phase 1: Keep Current, Add MCP Gateway (Parallel)**
```python
if settings.mcp_gateway_enabled:
    await mcp_gateway_client.call_tool(...)
else:
    await smtp_email_service.send_email(...)  # Current
```

**Phase 2: MCP Gateway Primary, Current as Fallback**
```python
try:
    await mcp_gateway_client.call_tool(...)
except MCPError:
    await smtp_email_service.send_email(...)  # Fallback
```

**Phase 3: MCP Gateway Only**
```python
await mcp_gateway_client.call_tool(...)  # No fallback
```

**See detailed MCP Gateway design in separate document when needed.**

---

## Implementation Phases

### Phase 1: Foundation (Week 1-2)

**Goal:** Get basic infrastructure in place

**Tasks:**
1. ✅ Create `user_notification_preferences` table
2. ✅ Create `UserNotificationPreference` entity
3. ✅ Create `UserNotificationPreferenceRepository`
4. ✅ Create `UserNotificationPreferenceService`
5. ✅ Create API endpoints (GET /my, PATCH /my)
6. ✅ Create `SMTPEmailService`
7. ✅ Add SMTP configuration to settings
8. ✅ Test SMTP with SendGrid (your environment)

**Deliverables:**
- Users can view/update notification preferences
- Email sending via SMTP works
- Default preferences auto-created

---

### Phase 2: Event Consumer & Dispatcher (Week 2-3)

**Goal:** Start consuming events and routing to notifications

**Tasks:**
1. ✅ Create `consume_notification_events_activity`
2. ✅ Create `NotificationConsumerWorkflow` (cron)
3. ✅ Start cron workflow (one-time setup)
4. ✅ Create `NotificationDispatcher` class
5. ✅ Implement first 5 event handlers:
   - `_handle_proposal_submitted`
   - `_handle_approval_assigned`
   - `_handle_approval_approved`
   - `_handle_approval_rejected`
   - `_handle_approval_timeout`
6. ✅ Implement `_send_multi_channel` (email + in-app)
7. ✅ Test end-to-end flow

**Deliverables:**
- Events automatically consumed every minute
- Email + In-app notifications sent
- Users can disable channels via preferences

---

### Phase 3: Teams Integration (Week 3-4)

**Goal:** Add Teams notifications via ConnectIQ

**Tasks:**
1. ✅ Implement `_send_teams` method in dispatcher
2. ✅ Add Teams message formatting
3. ✅ Test with users who have Microsoft 365 connected
4. ✅ Handle gracefully when user hasn't connected
5. ✅ Update `_send_multi_channel` to include Teams

**Deliverables:**
- Teams notifications working for connected users
- Graceful fallback for non-connected users
- Teams messages properly formatted

---

### Phase 4: Complete Notification Handlers (Week 4-5)

**Goal:** Implement all notification types

**Tasks:**
1. ✅ Implement remaining handlers:
   - `_handle_proposal_approved`
   - `_handle_cross_util_request`
   - `_handle_cross_util_approved`
   - `_handle_io_wbs_generated`
   - `_handle_role_changed`
   - `_handle_meeting_requested`
   - `_handle_question_posted`
2. ✅ Test each notification type
3. ✅ Refine message templates
4. ✅ Add missing recipient resolution helpers

**Deliverables:**
- All notification types implemented
- Complete test coverage
- Documentation for each type

---

### Phase 5: Customer On-Premise Deployment (Week 5-6)

**Goal:** Deploy to first on-premise customer

**Tasks:**
1. ✅ Get customer's SMTP details
2. ✅ Configure customer environment variables
3. ✅ Test SMTP from customer network
4. ✅ Deploy application
5. ✅ Run database migrations
6. ✅ Start notification consumer
7. ✅ Verify email delivery
8. ✅ Monitor for issues

**Deliverables:**
- Customer on-premise deployment successful
- Emails sent via customer's Exchange server
- Teams notifications working (if applicable)
- Documentation for customer IT team

---

## Notification Requirements Matrix

**From Requirements Table → Implementation Mapping:**

| Event | Recipients | Channels | Handler Method | Status |
|-------|-----------|----------|----------------|--------|
| Proposal Submitted | Initiator, Approver | Email, Teams, In-App | `_handle_proposal_submitted` | Phase 2 |
| Approval Assigned | Approver | Email, Teams, In-App | `_handle_approval_assigned` | Phase 2 |
| Proposal Approved | Initiator, SPG | Email, Teams, In-App | `_handle_proposal_approved` | Phase 4 |
| Proposal Rejected | Initiator | Email, Teams, In-App | `_handle_approval_rejected` | Phase 2 |
| Approval Timeout | Approver | Email, Teams, In-App | `_handle_approval_timeout` | Phase 2 |
| Cross-Util Request | Donor HODs | Email, Teams, In-App | `_handle_cross_util_request` | Phase 4 |
| Cross-Util Approved | Initiator | Email, Teams, In-App | `_handle_cross_util_approved` | Phase 4 |
| IO/WBS Generated | Initiator | Email, Teams, In-App | `_handle_io_wbs_generated` | Phase 4 |
| Role Changed | User | Email, Teams, In-App | `_handle_role_changed` | Phase 4 |
| Meeting Requested | Initiator | Email, Teams, In-App | `_handle_meeting_requested` | Phase 4 |
| Question Posted | Initiator | Email, Teams, In-App | `_handle_question_posted` | Phase 4 |

---

## Summary

### What We're Building

**Simple, practical notification framework:**
- ✅ Event-driven (automatic notifications)
- ✅ Multi-channel (Email + Teams + In-App)
- ✅ User preferences (control channels)
- ✅ Universal email (SMTP - works everywhere)
- ✅ Single codebase (SaaS and on-premise)

### Key Design Decisions

1. **SMTP for Email** (not APIs)
   - Universal standard
   - Works on-premise and cloud
   - Customer-friendly

2. **ConnectIQ for Teams** (keep as-is)
   - Already implemented
   - Already works
   - Don't over-engineer

3. **Hardcoded Routing** (not database)
   - Simple to understand
   - Easy to modify
   - Version controlled

4. **Temporal Worker** (no separate deployment)
   - Reuse existing infrastructure
   - KISS approach
   - Easy to manage

5. **MCP Gateway Later** (YAGNI)
   - Add when needed (3+ platforms)
   - Not needed now
   - Easy to add later

### Implementation Timeline

- **Week 1-2:** Foundation (preferences, SMTP)
- **Week 2-3:** Event consumer & dispatcher
- **Week 3-4:** Teams integration
- **Week 4-5:** Complete all notification types
- **Week 5-6:** Customer on-premise deployment

### Success Metrics

**Technical:**
- Event processing latency < 2 minutes
- Email delivery rate > 95%
- Teams delivery rate > 90%

**Business:**
- Approval response time -20%
- User preference adoption > 40%
- Teams adoption > 60%

---

**Document End**

*For questions or implementation support, contact: Architecture Team*
