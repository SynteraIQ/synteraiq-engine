"""
Microsoft 365 Integration Contracts

Request/Response models for Microsoft-specific endpoints.
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, EmailStr


# ============================================================================
# Email Contracts (Outlook)
# ============================================================================

class EmailAddress(BaseModel):
    """Email address model"""
    address: EmailStr
    name: Optional[str] = None


class EmailRecipient(BaseModel):
    """Email recipient model"""
    emailAddress: EmailAddress


class EmailMessageSummary(BaseModel):
    """Email message summary (list view)"""
    id: str
    subject: str
    from_: Optional[EmailRecipient] = Field(None, alias="from")
    received_date_time: Optional[datetime] = Field(None, alias="receivedDateTime")
    body_preview: Optional[str] = Field(None, alias="bodyPreview")
    is_read: bool = Field(False, alias="isRead")
    has_attachments: bool = Field(False, alias="hasAttachments")
    
    class Config:
        populate_by_name = True


class SendEmailRequest(BaseModel):
    """Request model for sending email"""
    to: List[EmailStr] = Field(
        ...,
        description="List of recipient email addresses",
        min_length=1
    )
    subject: str = Field(..., description="Email subject")
    body: str = Field(..., description="Email body content")
    body_type: str = Field(
        "HTML",
        description="Body content type (HTML or Text)"
    )
    cc: Optional[List[EmailStr]] = Field(
        None,
        description="CC recipients"
    )
    bcc: Optional[List[EmailStr]] = Field(
        None,
        description="BCC recipients"
    )
    importance: str = Field(
        "normal",
        description="Email importance (low, normal, high)"
    )


class ListMessagesRequest(BaseModel):
    """Request model for listing messages"""
    folder: str = Field(
        "inbox",
        description="Folder to list (inbox, sent, drafts, deletedItems)"
    )
    filter_query: Optional[str] = Field(
        None,
        description="OData filter query (e.g., 'isRead eq false')"
    )
    top: int = Field(
        10,
        ge=1,
        le=1000,
        description="Number of messages to return"
    )
    skip: int = Field(
        0,
        ge=0,
        description="Number of messages to skip (pagination)"
    )


# ============================================================================
# File Contracts (OneDrive)
# ============================================================================

class FileItem(BaseModel):
    """OneDrive file item model"""
    id: str
    name: str
    size: Optional[int] = None
    created_date_time: Optional[datetime] = Field(None, alias="createdDateTime")
    last_modified_date_time: Optional[datetime] = Field(None, alias="lastModifiedDateTime")
    web_url: Optional[str] = Field(None, alias="webUrl")
    
    class Config:
        populate_by_name = True


# ============================================================================
# Teams Contracts
# ============================================================================

class TeamsMessage(BaseModel):
    """Teams message model"""
    id: str
    created_date_time: Optional[datetime] = Field(None, alias="createdDateTime")
    body: Optional[Dict[str, Any]] = None
    from_: Optional[Dict[str, Any]] = Field(None, alias="from")
    
    class Config:
        populate_by_name = True


class SendTeamsMessageRequest(BaseModel):
    """Request model for sending Teams message"""
    message: str = Field(..., description="Message content")
    content_type: str = Field(
        "text",
        description="Message content type (text or html)"
    )


# ============================================================================
# Calendar Contracts
# ============================================================================

class CalendarEvent(BaseModel):
    """Calendar event model"""
    id: str
    subject: str
    start: Dict[str, Any]  # {dateTime: str, timeZone: str}
    end: Dict[str, Any]    # {dateTime: str, timeZone: str}
    location: Optional[Dict[str, Any]] = None
    attendees: Optional[List[Dict[str, Any]]] = None
    
    class Config:
        populate_by_name = True


class CreateEventRequest(BaseModel):
    """Request model for creating calendar event"""
    subject: str
    start_datetime: datetime = Field(..., alias="startDateTime")
    end_datetime: datetime = Field(..., alias="endDateTime")
    time_zone: str = Field("UTC", description="Time zone")
    location: Optional[str] = None
    attendees: Optional[List[EmailStr]] = None
    body: Optional[str] = None
    
    class Config:
        populate_by_name = True

