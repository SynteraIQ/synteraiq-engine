"""
Base Storage - Abstract base class for file storage operations.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, BinaryIO
from uuid import UUID
from datetime import datetime, timezone
import logging
import os

logger = logging.getLogger(__name__)

class StorageResult:
    """Result of storage operation."""
    
    def __init__(
        self,
        success: bool,
        file_url: Optional[str] = None,
        file_path: Optional[str] = None,
        file_size: Optional[int] = None,
        file_hash: Optional[str] = None,
        error: Optional[str] = None,
        processing_time_ms: Optional[float] = None,
        metadata: Optional[Dict[str, Any]] = None
    ):
        self.success = success
        self.file_url = file_url
        self.file_path = file_path
        self.file_size = file_size
        self.file_hash = file_hash
        self.error = error
        self.processing_time_ms = processing_time_ms or 0.0
        self.metadata = metadata or {}

class BaseStorage(ABC):
    """Abstract base class for file storage operations."""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        self.logger = logging.getLogger(f"{__name__}.{self.__class__.__name__}")
        
        # Storage settings
        self.base_path = self.config.get("base_path", "./public")
        self.max_file_size = self.config.get("max_file_size", 100 * 1024 * 1024)  # 100MB
        self.bucket_name = self.config.get("bucket_name", "synteraiq")  # Default bucket name
        self.allowed_extensions = self.config.get("allowed_extensions", [
            ".pdf", ".docx", ".txt", ".md", ".json", ".csv", ".xlsx", 
            ".png", ".jpg", ".jpeg", ".gif", ".svg", ".mp4", ".mp3"
        ])
        self.allowed_mime_types = self.config.get("allowed_mime_types", [
            "application/pdf",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "text/plain", "text/markdown", "text/csv",
            "application/json", "application/vnd.ms-excel",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "image/png", "image/jpeg", "image/gif", "image/svg+xml",
            "video/mp4", "audio/mpeg"
        ])
        
        # Performance settings
        self.timeout_seconds = self.config.get("timeout_seconds", 30)
        self.retry_attempts = self.config.get("retry_attempts", 3)
    
    @abstractmethod
    async def store_file(
        self,
        file_content: bytes,
        filename: str,
        workspace_id: UUID,
        knowledge_item_id: Optional[UUID] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> StorageResult:
        """
        Store a file.
        
        Args:
            file_content: File content as bytes
            filename: Original filename
            workspace_id: Workspace ID for organization
            knowledge_item_id: Optional knowledge item ID
            metadata: Optional file metadata
            
        Returns:
            StorageResult with storage information
        """
        pass
    
    @abstractmethod
    async def retrieve_file(
        self,
        file_path: str,
        workspace_id: UUID
    ) -> StorageResult:
        """
        Retrieve a file.
        
        Args:
            file_path: Path to the file
            workspace_id: Workspace ID for access control
            
        Returns:
            StorageResult with file content
        """
        pass
    
    @abstractmethod
    async def delete_file(
        self,
        file_path: str,
        workspace_id: UUID
    ) -> StorageResult:
        """
        Delete a file.
        
        Args:
            file_path: Path to the file
            workspace_id: Workspace ID for access control
            
        Returns:
            StorageResult with deletion status
        """
        pass
    
    @abstractmethod
    async def list_files(
        self,
        workspace_id: UUID,
        knowledge_item_id: Optional[UUID] = None,
        prefix: Optional[str] = None
    ) -> StorageResult:
        """
        List files in storage.
        
        Args:
            workspace_id: Workspace ID for access control
            knowledge_item_id: Optional knowledge item ID filter
            prefix: Optional path prefix filter
            
        Returns:
            StorageResult with file list
        """
        pass
    
    def validate_file(
        self,
        filename: str,
        file_content: bytes,
        mime_type: Optional[str] = None
    ) -> tuple[bool, Optional[str]]:
        """
        Validate file before storage.
        
        Args:
            filename: Original filename
            file_content: File content as bytes
            mime_type: Optional MIME type
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        # Check if filename is provided
        if not filename:
            return False, "Filename is required"
        
        # Check file size
        if len(file_content) > self.max_file_size:
            return False, f"File size {len(file_content)} exceeds maximum {self.max_file_size}"
        
        # Check file extension
        file_ext = os.path.splitext(filename)[1].lower()
        if not file_ext:
            return False, f"File extension is missing from filename: {filename}"
        
        if file_ext not in self.allowed_extensions:
            return False, f"File extension {file_ext} not allowed. Allowed: {self.allowed_extensions}"
        
        # Check MIME type if provided
        if mime_type and mime_type not in self.allowed_mime_types:
            return False, f"MIME type {mime_type} not allowed. Allowed: {self.allowed_mime_types}"
        
        return True, None
    
    def generate_s3_key(
        self,
        filename: str,
        workspace_id: UUID,
        knowledge_item_id: Optional[UUID] = None,
        service_type: Optional[str] = None
    ) -> str:
        """Alias for generate_file_path for S3 compatibility."""
        return self.generate_file_path(filename, workspace_id, knowledge_item_id, service_type)
    
    def generate_file_path(
        self,
        filename: str,
        workspace_id: UUID,
        knowledge_item_id: Optional[UUID] = None,
        service_type: Optional[str] = None
    ) -> str:
        """
        Generate storage path for file.
        
        Args:
            filename: Original filename
            workspace_id: Workspace ID
            knowledge_item_id: Optional knowledge item ID
            service_type: Optional service type (e.g., 'knowledge', 'finance', 'workflow')
            
        Returns:
            Generated file path
        """
        # Create safe filename with timestamp prefix
        safe_filename = self._sanitize_filename(filename)
        
        # Add timestamp prefix to filename
        from datetime import datetime
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        timestamped_filename = f"{timestamp}_{safe_filename}"
        
        # Generate path structure: service_type/workspace_id/entity_id/filename
        if service_type:
            if knowledge_item_id:
                return f"{service_type}/{workspace_id}/{knowledge_item_id}/{timestamped_filename}"
            else:
                return f"{service_type}/{workspace_id}/{timestamped_filename}"
        else:
            # Default to knowledge service
            if knowledge_item_id:
                return f"knowledge/{workspace_id}/{knowledge_item_id}/{timestamped_filename}"
            else:
                return f"knowledge/{workspace_id}/temp/{timestamped_filename}"
    
    def _sanitize_filename(self, filename: str) -> str:
        """Sanitize filename for safe storage."""
        import re
        
        # Remove or replace unsafe characters
        safe_filename = re.sub(r'[^\w\-_\.]', '_', filename)
        
        # Ensure filename is not empty
        if not safe_filename:
            safe_filename = f"file_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        return safe_filename
    
    def get_storage_info(self) -> Dict[str, Any]:
        """Get storage information and capabilities."""
        return {
            "storage_class": self.__class__.__name__,
            "base_path": self.base_path,
            "max_file_size": self.max_file_size,
            "allowed_extensions": self.allowed_extensions,
            "allowed_mime_types": self.allowed_mime_types,
            "config": self.config
        }
    
    def get_storage_type(self) -> str:
        """Get the type of storage."""
        return "base"
    
    def get_supported_features(self) -> List[str]:
        """Get list of supported storage features."""
        return [
            "file_storage",
            "file_retrieval",
            "file_deletion",
            "file_listing"
        ]