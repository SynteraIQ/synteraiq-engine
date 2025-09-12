"""
Storage Components - File storage and management.

Provides storage backends for different systems:
- FileSystem: Local file system storage
- S3: AWS S3 storage (future)
- StorageIQ: High-level storage service
"""

from .base_storage import BaseStorage, StorageResult
from .filesystem_storage import FileSystemStorage
from .storage_factory import StorageFactory

__all__ = [
    "BaseStorage",
    "StorageResult", 
    "FileSystemStorage",
    "StorageFactory",
]
