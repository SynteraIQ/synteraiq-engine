"""
Microsoft 365 Services

Service facades for Microsoft 365 integrations:
- OutlookService: Email operations (Mail.Read, Mail.Send)
- OneDriveService: File operations (Files.ReadWrite)
- TeamsService: Teams chat (Chat.ReadWrite)
- CalendarService: Calendar events (Calendars.ReadWrite)
"""

from .outlook_service import OutlookService
from .onedrive_service import OneDriveService

__all__ = [
    "OutlookService",
    "OneDriveService",
]

