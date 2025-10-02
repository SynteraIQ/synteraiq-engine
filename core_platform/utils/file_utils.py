"""
File Utility Functions

Common file handling utilities for the platform.
"""

import os
import mimetypes
from pathlib import Path
from typing import Any, List, Optional


def get_file_extension(filename: str) -> str:
    """
    Extract file extension from filename.
    
    Args:
        filename: The filename to extract extension from
        
    Returns:
        File extension with dot (e.g., '.pdf', '.docx')
    """
    if not filename:
        return ""
    
    # Use pathlib for robust extension extraction
    path = Path(filename)
    extension = path.suffix.lower()
    
    # Handle cases where extension might be missing
    if not extension and '.' in filename:
        # Fallback for edge cases
        extension = '.' + filename.split('.')[-1].lower()
    
    return extension


def is_safe_file_type(filename: str, allowed_extensions: List[str]) -> bool:
    """
    Check if file type is safe based on allowed extensions.
    
    Args:
        filename: The filename to check
        allowed_extensions: List of allowed file extensions (with or without dot)
        
    Returns:
        True if file type is safe, False otherwise
    """
    if not filename:
        return False
    
    file_extension = get_file_extension(filename)
    
    # Normalize allowed extensions to include dot
    normalized_allowed = []
    for ext in allowed_extensions:
        if not ext.startswith('.'):
            ext = '.' + ext
        normalized_allowed.append(ext.lower())
    
    return file_extension.lower() in normalized_allowed


def get_mime_type(filename: str) -> str:
    """
    Get MIME type for a file based on its extension.
    
    Args:
        filename: The filename to get MIME type for
        
    Returns:
        MIME type string (e.g., 'application/pdf')
    """
    if not filename:
        return 'application/octet-stream'
    
    # Use Python's mimetypes module
    mime_type, _ = mimetypes.guess_type(filename)
    
    # Fallback for common types
    if not mime_type:
        extension = get_file_extension(filename)
        mime_type_map = {
            '.pdf': 'application/pdf',
            '.doc': 'application/msword',
            '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            '.xls': 'application/vnd.ms-excel',
            '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            '.txt': 'text/plain',
            '.csv': 'text/csv',
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.png': 'image/png',
            '.gif': 'image/gif',
            '.bmp': 'image/bmp',
            '.webp': 'image/webp'
        }
        mime_type = mime_type_map.get(extension, 'application/octet-stream')
    
    return mime_type


def sanitize_filename(filename: str) -> str:
    """
    Sanitize filename for safe storage.
    
    Args:
        filename: The original filename
        
    Returns:
        Sanitized filename safe for filesystem
    """
    if not filename:
        return "unnamed_file"
    
    # Remove or replace unsafe characters
    unsafe_chars = ['<', '>', ':', '"', '|', '?', '*', '\\', '/']
    sanitized = filename
    
    for char in unsafe_chars:
        sanitized = sanitized.replace(char, '_')
    
    # Limit length
    if len(sanitized) > 255:
        name, ext = os.path.splitext(sanitized)
        sanitized = name[:255-len(ext)] + ext
    
    return sanitized


def get_file_size_mb(file_size_bytes: int) -> float:
    """
    Convert file size from bytes to megabytes.
    
    Args:
        file_size_bytes: File size in bytes
        
    Returns:
        File size in megabytes
    """
    return file_size_bytes / (1024 * 1024)


def ensure_directory_exists(directory_path: str) -> bool:
    """
    Ensure a directory exists, creating it if necessary.
    
    Args:
        directory_path: Path to the directory
        
    Returns:
        True if directory exists or was created, False otherwise
    """
    try:
        Path(directory_path).mkdir(parents=True, exist_ok=True)
        return True
    except Exception:
        return False


def is_valid_file_size(file_size_bytes: int, max_size_mb: int) -> bool:
    """
    Check if file size is within acceptable limits.
    
    Args:
        file_size_bytes: File size in bytes
        max_size_mb: Maximum allowed size in megabytes
        
    Returns:
        True if file size is acceptable, False otherwise
    """
    max_size_bytes = max_size_mb * 1024 * 1024
    return file_size_bytes <= max_size_bytes
