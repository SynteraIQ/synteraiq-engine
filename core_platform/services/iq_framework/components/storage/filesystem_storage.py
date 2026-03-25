"""
FileSystem Storage - Local file system storage implementation.
"""

from typing import Any, Dict, List, Optional
from uuid import UUID
from datetime import datetime, timezone
import logging
import os
import shutil
from pathlib import Path

from .base_storage import BaseStorage, StorageResult
from core_platform.knowledge_scope import knowledge_storage_scope_segment

logger = logging.getLogger(__name__)

class FileSystemStorage(BaseStorage):
    """Local file system storage implementation."""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        
        # FileSystem-specific settings
        self.base_path = self.config.get("base_path", "/")
        self.create_directories = self.config.get("create_directories", True)
        self.file_permissions = self.config.get("file_permissions", 0o644)
        self.directory_permissions = self.config.get("directory_permissions", 0o755)
        
        # Initialize storage directory
        self._ensure_base_directory()
    
    def _ensure_base_directory(self):
        """Ensure base storage directory exists."""
        try:
            Path(self.base_path).mkdir(parents=True, exist_ok=True)
            os.chmod(self.base_path, self.directory_permissions)
            logger.info(f"Storage directory ready: {self.base_path}")
        except Exception as e:
            logger.error(f"Failed to create storage directory: {e}")
            raise
    
    async def store_file(
        self,
        file_content: bytes,
        filename: str,
        workspace_id: Optional[UUID],
        knowledge_item_id: Optional[UUID] = None,
        metadata: Optional[Dict[str, Any]] = None,
        service_type: Optional[str] = None
    ) -> StorageResult:
        """
        Store a file in the local file system.
        
        Args:
            file_content: File content as bytes
            filename: Original filename
            workspace_id: Workspace ID for organization, or None for account-level
            knowledge_item_id: Optional knowledge item ID
            metadata: Optional file metadata
            
        Returns:
            StorageResult with storage information
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            # Validate file
            is_valid, error_message = self.validate_file(filename, file_content)
            if not is_valid:
                return StorageResult(
                    success=False,
                    error=error_message,
                    processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
                )
            
            # Generate file path
            relative_path = self.generate_file_path(filename, workspace_id, knowledge_item_id, service_type)
            full_path = os.path.join(self.base_path, relative_path)
            
            # Ensure directory exists
            directory = os.path.dirname(full_path)
            Path(directory).mkdir(parents=True, exist_ok=True)
            try:
                os.chmod(directory, self.directory_permissions)
            except PermissionError:
                # Ignore permission errors for temp directories
                logger.debug(f"Could not set permissions for directory: {directory}")
            
            # Write file
            with open(full_path, 'wb') as f:
                f.write(file_content)
            
            # Set file permissions
            try:
                os.chmod(full_path, self.file_permissions)
            except PermissionError:
                # Ignore permission errors for temp files
                logger.debug(f"Could not set permissions for file: {full_path}")
            
            # Generate file hash
            import hashlib
            file_hash = hashlib.sha256(file_content).hexdigest()
            
            # Generate file URL (relative to base path)
            file_url = f"/storage/{relative_path}"
            
            logger.info(f"File stored successfully: {full_path}")
            
            return StorageResult(
                success=True,
                file_url=file_url,
                file_path=relative_path,
                file_size=len(file_content),
                file_hash=file_hash,
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                metadata={
                    "full_path": full_path,
                    "workspace_id": knowledge_storage_scope_segment(workspace_id),
                    "knowledge_item_id": str(knowledge_item_id) if knowledge_item_id else None,
                    "original_filename": filename,
                    "stored_at": datetime.now(timezone.utc).isoformat(),
                    **(metadata or {})
                }
            )
            
        except Exception as e:
            logger.error(f"File storage failed: {e}", exc_info=True)
            return StorageResult(
                success=False,
                error=f"File storage failed: {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    async def retrieve_file(
        self,
        file_path: str,
        workspace_id: Optional[UUID]
    ) -> StorageResult:
        """
        Retrieve a file from the local file system.
        
        Args:
            file_path: Path to the file
            workspace_id: Workspace ID for access control (optional; path validated separately)
            
        Returns:
            StorageResult with file content
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            # Construct full path
            full_path = os.path.join(self.base_path, file_path)
            
            # Security check: ensure path is within base directory
            if not os.path.abspath(full_path).startswith(os.path.abspath(self.base_path)):
                return StorageResult(
                    success=False,
                    error="Invalid file path: outside storage directory",
                    processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
                )
            
            # Check if file exists
            if not os.path.exists(full_path):
                return StorageResult(
                    success=False,
                    error="File not found",
                    processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
                )
            
            # Read file content
            with open(full_path, 'rb') as f:
                file_content = f.read()
            
            # Get file info
            file_stat = os.stat(full_path)
            
            logger.info(f"File retrieved successfully: {full_path}")
            
            return StorageResult(
                success=True,
                file_path=file_path,
                file_size=len(file_content),
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                metadata={
                    "full_path": full_path,
                    "file_content": file_content,  # Include content for retrieval
                    "created_at": datetime.fromtimestamp(file_stat.st_ctime, tz=timezone.utc).isoformat(),
                    "modified_at": datetime.fromtimestamp(file_stat.st_mtime, tz=timezone.utc).isoformat(),
                    "file_mode": oct(file_stat.st_mode)
                }
            )
            
        except Exception as e:
            logger.error(f"File retrieval failed: {e}", exc_info=True)
            return StorageResult(
                success=False,
                error=f"File retrieval failed: {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    async def delete_file(
        self,
        file_path: str,
        workspace_id: Optional[UUID]
    ) -> StorageResult:
        """
        Delete a file from the local file system.
        
        Args:
            file_path: Path to the file
            workspace_id: Workspace ID for access control (optional; path validated separately)
            
        Returns:
            StorageResult with deletion status
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            # Construct full path
            full_path = os.path.join(self.base_path, file_path)
            
            # Security check: ensure path is within base directory
            if not os.path.abspath(full_path).startswith(os.path.abspath(self.base_path)):
                return StorageResult(
                    success=False,
                    error="Invalid file path: outside storage directory",
                    processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
                )
            
            # Check if file exists
            if not os.path.exists(full_path):
                return StorageResult(
                    success=False,
                    error="File not found",
                    processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
                )
            
            # Delete file
            os.remove(full_path)
            
            # Try to remove empty parent directories
            self._cleanup_empty_directories(os.path.dirname(full_path))
            
            logger.info(f"File deleted successfully: {full_path}")
            
            return StorageResult(
                success=True,
                file_path=file_path,
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                metadata={
                    "deleted_at": datetime.now(timezone.utc).isoformat(),
                    "full_path": full_path
                }
            )
            
        except Exception as e:
            logger.error(f"File deletion failed: {e}", exc_info=True)
            return StorageResult(
                success=False,
                error=f"File deletion failed: {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    async def list_files(
        self,
        workspace_id: Optional[UUID],
        knowledge_item_id: Optional[UUID] = None,
        prefix: Optional[str] = None
    ) -> StorageResult:
        """
        List files in the local file system.
        
        Args:
            workspace_id: Workspace ID for access control (optional; path validated separately)
            knowledge_item_id: Optional knowledge item ID filter
            prefix: Optional path prefix filter
            
        Returns:
            StorageResult with file list
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            scope = knowledge_storage_scope_segment(workspace_id)
            # Construct search path
            if knowledge_item_id:
                search_path = os.path.join(self.base_path, scope, str(knowledge_item_id))
            else:
                search_path = os.path.join(self.base_path, scope)
            
            # Check if directory exists
            if not os.path.exists(search_path):
                return StorageResult(
                    success=True,
                    processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                    metadata={"files": []}
                )
            
            # List files
            files = []
            for root, dirs, filenames in os.walk(search_path):
                for filename in filenames:
                    file_path = os.path.join(root, filename)
                    relative_path = os.path.relpath(file_path, self.base_path)
                    
                    # Apply prefix filter if provided
                    if prefix and not relative_path.startswith(prefix):
                        continue
                    
                    # Get file info
                    file_stat = os.stat(file_path)
                    files.append({
                        "filename": filename,
                        "path": relative_path,
                        "size": file_stat.st_size,
                        "created_at": datetime.fromtimestamp(file_stat.st_ctime, tz=timezone.utc).isoformat(),
                        "modified_at": datetime.fromtimestamp(file_stat.st_mtime, tz=timezone.utc).isoformat(),
                        "url": f"/storage/{relative_path}"
                    })
            
            logger.info(f"Listed {len(files)} files for workspace {workspace_id}")
            
            return StorageResult(
                success=True,
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                metadata={"files": files, "count": len(files)}
            )
            
        except Exception as e:
            logger.error(f"File listing failed: {e}", exc_info=True)
            return StorageResult(
                success=False,
                error=f"File listing failed: {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    def _cleanup_empty_directories(self, directory_path: str):
        """Remove empty parent directories."""
        try:
            # Don't remove the base directory
            if directory_path == self.base_path:
                return
            
            # Check if directory is empty
            if os.path.exists(directory_path) and not os.listdir(directory_path):
                os.rmdir(directory_path)
                # Recursively clean up parent directories
                self._cleanup_empty_directories(os.path.dirname(directory_path))
        except Exception as e:
            # Ignore cleanup errors
            logger.debug(f"Directory cleanup failed: {e}")
    
    def get_storage_type(self) -> str:
        """Get the type of storage."""
        return "filesystem"
    
    def get_supported_features(self) -> List[str]:
        """Get list of supported storage features."""
        return [
            "file_storage",
            "file_retrieval",
            "file_deletion",
            "file_listing",
            "directory_management",
            "permission_control",
            "path_validation"
        ]
