"""
Microsoft Graph API Scope Management

Defines scope profiles for different Microsoft 365 services and
provides utilities for scope validation.
"""

from typing import List, Dict, Set

# Microsoft Graph API Scope Profiles
MICROSOFT_SCOPE_PROFILES = {
    "outlook": {
        "read": ["Mail.Read", "User.Read"],
        "write": ["Mail.Read", "Mail.Send", "User.Read"],
        "offline": ["offline_access"]
    },
    "onedrive": {
        "read": ["Files.Read", "User.Read"],
        "write": ["Files.ReadWrite", "User.Read"],
        "offline": ["offline_access"]
    },
    "teams": {
        "read": ["Team.ReadBasic.All", "ChannelMessage.Read.All", "Chat.Read", "User.Read"],
        "write": ["Team.ReadBasic.All", "ChannelMessage.Send", "Chat.ReadWrite", "User.Read"],
        "offline": ["offline_access"]
    },
    "calendar": {
        "read": ["Calendars.Read", "User.Read"],
        "write": ["Calendars.ReadWrite", "User.Read"],
        "offline": ["offline_access"]
    }
}

# Operation to scope mapping
OPERATION_SCOPES = {
    # Outlook operations
    "outlook.list_messages": ["Mail.Read"],
    "outlook.get_message": ["Mail.Read"],
    "outlook.send_message": ["Mail.Send"],
    "outlook.delete_message": ["Mail.ReadWrite"],
    "outlook.mark_as_read": ["Mail.ReadWrite"],
    
    # OneDrive operations
    "onedrive.list_files": ["Files.Read"],
    "onedrive.get_file": ["Files.Read"],
    "onedrive.upload_file": ["Files.ReadWrite"],
    "onedrive.delete_file": ["Files.ReadWrite"],
    "onedrive.create_folder": ["Files.ReadWrite"],
    
    # Teams operations
    "teams.list_teams": ["Team.ReadBasic.All"],
    "teams.list_channels": ["Team.ReadBasic.All"],
    "teams.get_channel": ["Team.ReadBasic.All"],
    "teams.send_message": ["ChannelMessage.Send"],
    "teams.list_messages": ["ChannelMessage.Read.All"],
    "teams.reply_to_message": ["ChannelMessage.Send"],
    "teams.get_members": ["TeamMember.Read.All"],
    "teams.create_channel": ["Channel.Create"],
    "teams.send_chat_message": ["Chat.ReadWrite"],
    "teams.list_chats": ["Chat.Read"],
    
    # Calendar operations
    "calendar.list_events": ["Calendars.Read"],
    "calendar.get_event": ["Calendars.Read"],
    "calendar.create_event": ["Calendars.ReadWrite"],
    "calendar.update_event": ["Calendars.ReadWrite"],
    "calendar.delete_event": ["Calendars.ReadWrite"],
}

# Permission management scopes (requires admin consent)
PERMISSION_MANAGEMENT_SCOPES = {
    "revoke_permissions": ["DelegatedPermissionGrant.ReadWrite.All"],
    "manage_app_role_assignments": ["AppRoleAssignment.ReadWrite.All"]
}

# Common scope combinations
COMMON_SCOPE_SETS = {
    "basic": ["User.Read"],
    "sso": ["openid", "profile", "email", "User.Read", "offline_access"],
    "email_read": ["Mail.Read", "User.Read", "offline_access"],
    "email_full": ["Mail.Read", "Mail.Send", "User.Read", "offline_access"],
    "email_full_with_revocation": ["Mail.Read", "Mail.Send", "Mail.ReadWrite", "User.Read", "offline_access", "DelegatedPermissionGrant.ReadWrite.All"],
    "files_read": ["Files.Read", "User.Read", "offline_access"],
    "files_full": ["Files.ReadWrite", "User.Read", "offline_access"],
    "files_full_with_revocation": ["Files.Read", "Files.ReadWrite", "User.Read", "offline_access", "DelegatedPermissionGrant.ReadWrite.All"],
    "chat_read": ["Chat.Read", "User.Read", "offline_access"],
    "chat_full": ["Chat.ReadWrite", "User.Read", "offline_access"],
    "calendar_read": ["Calendars.Read", "User.Read", "offline_access"],
    "calendar_full": ["Calendars.ReadWrite", "User.Read", "offline_access"],
    "all": [
        "Mail.Read", "Mail.Send",
        "Files.ReadWrite",
        "Chat.ReadWrite",
        "Calendars.ReadWrite",
        "User.Read",
        "offline_access"
    ],
    "all_with_revocation": [
        "Mail.Read", "Mail.Send", "Mail.ReadWrite",
        "Files.ReadWrite",
        "Chat.ReadWrite",
        "Calendars.ReadWrite",
        "User.Read",
        "offline_access",
        "DelegatedPermissionGrant.ReadWrite.All"
    ]
}


def get_scopes_for_service(
    service: str,
    access_level: str = "write",
    include_offline: bool = True
) -> List[str]:
    """
    Get scopes for a service.
    
    Args:
        service: Service name (outlook, onedrive, teams, calendar)
        access_level: Access level (read, write)
        include_offline: Include offline_access scope
        
    Returns:
        List of scopes
        
    Example:
        >>> get_scopes_for_service("outlook", "write", True)
        ['Mail.Read', 'Mail.Send', 'User.Read', 'offline_access']
    """
    if service not in MICROSOFT_SCOPE_PROFILES:
        raise ValueError(f"Unknown service: {service}")
    
    profile = MICROSOFT_SCOPE_PROFILES[service]
    
    if access_level not in profile:
        raise ValueError(f"Unknown access level: {access_level}")
    
    scopes = profile[access_level].copy()
    
    if include_offline and "offline" in profile:
        scopes.extend(profile["offline"])
    
    # Remove duplicates while preserving order
    seen: Set[str] = set()
    unique_scopes = []
    for scope in scopes:
        if scope not in seen:
            seen.add(scope)
            unique_scopes.append(scope)
    
    return unique_scopes


def validate_scopes_for_operation(
    operation: str,
    granted_scopes: List[str]
) -> bool:
    """
    Validate that granted scopes are sufficient for an operation.
    
    Args:
        operation: Operation name (e.g., "outlook.send_message")
        granted_scopes: List of scopes granted to user
        
    Returns:
        True if user has required scopes, False otherwise
        
    Example:
        >>> validate_scopes_for_operation(
        ...     "outlook.send_message",
        ...     ["Mail.Send", "User.Read"]
        ... )
        True
    """
    if operation not in OPERATION_SCOPES:
        # Unknown operation - allow by default (for extensibility)
        return True
    
    required_scopes = OPERATION_SCOPES[operation]
    granted_set = set(granted_scopes)
    
    # Check if all required scopes are in granted scopes
    return all(scope in granted_set for scope in required_scopes)


def get_missing_scopes(
    operation: str,
    granted_scopes: List[str]
) -> List[str]:
    """
    Get missing scopes for an operation.
    
    Args:
        operation: Operation name
        granted_scopes: List of scopes granted to user
        
    Returns:
        List of missing scopes
    """
    if operation not in OPERATION_SCOPES:
        return []
    
    required_scopes = OPERATION_SCOPES[operation]
    granted_set = set(granted_scopes)
    
    return [scope for scope in required_scopes if scope not in granted_set]


def merge_scopes(*scope_lists: List[str]) -> List[str]:
    """
    Merge multiple scope lists, removing duplicates.
    
    Args:
        *scope_lists: Variable number of scope lists
        
    Returns:
        Merged list of unique scopes
    """
    all_scopes = []
    for scope_list in scope_lists:
        all_scopes.extend(scope_list)
    
    # Remove duplicates while preserving order
    seen: Set[str] = set()
    unique_scopes = []
    for scope in all_scopes:
        if scope not in seen:
            seen.add(scope)
            unique_scopes.append(scope)
    
    return unique_scopes

