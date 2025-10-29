"""
Microsoft 365 Services

Service facades for Microsoft 365 integrations:
- OutlookService: Email operations (Mail.Read, Mail.Send)
- OneDriveService: File operations (Files.ReadWrite)
- TeamsService: Teams chat (Chat.ReadWrite)
- CalendarService: Calendar events (Calendars.ReadWrite) - future
"""

from .outlook_service import OutlookService
from .onedrive_service import OneDriveService
from .teams_service import TeamsService

__all__ = [
    "OutlookService",
    "OneDriveService",
    "TeamsService",
]

