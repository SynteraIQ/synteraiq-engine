"""
File Handler - Centralized file upload handling

Provides consistent file validation and processing.
"""
# type: ignore

from typing import Any, Dict, List, Optional
from datetime import datetime, timezone
import re

from fastapi import HTTPException, UploadFile


class FileHandler:
    """
    Centralized file upload validation and processing.
    
    Usage:
        @router.post("/upload")
        async def upload_file(
            file: UploadFile = File(...),
            handler: FileHandler = Depends()
        ):
            # Validate file
            await handler.validate(file, allowed_types=[".pdf", ".xlsx"])
            
            # Process file
            content = await handler.process(file)
            
            # Get safe filename
            safe_name = handler.safe_filename
            
            return {"filename": safe_name, "size": len(content)}
    """
    
    MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB default
    ALLOWED_EXTENSIONS = [
        ".pdf", ".xlsx", ".xls", ".doc", ".docx",
        ".png", ".jpg", ".jpeg", ".gif",
        ".txt", ".csv", ".json", ".xml"
    ]
    
    def __init__(self) -> None:
        self.file: Optional[UploadFile] = None
        self.content: Optional[bytes] = None
        self.safe_filename: Optional[str] = None
        self.file_size: int = 0
        self.file_extension: Optional[str] = None
    
    async def validate(
        self,
        file: UploadFile,
        allowed_types: Optional[List[str]] = None,
        max_size: Optional[int] = None,
        min_size: int = 1
    ):
        """
        Validate uploaded file.
        
        Args:
            file: The uploaded file
            allowed_types: List of allowed file extensions (e.g., [".pdf", ".xlsx"])
            max_size: Maximum file size in bytes
            min_size: Minimum file size in bytes
            
        Raises:
            HTTPException: If validation fails
        """
        self.file = file
        
        # Check filename exists
        if not file.filename:
            raise HTTPException(
                status_code=400,
                detail={
                    "message": "No filename provided",
                    "code": "NO_FILENAME"
                }
            )
        
        # Extract and validate extension
        self.file_extension = self._get_extension(file.filename)
        allowed = allowed_types or self.ALLOWED_EXTENSIONS
        
        if self.file_extension not in allowed:
            raise HTTPException(
                status_code=400,
                detail={
                    "message": f"File type '{self.file_extension}' not allowed",
                    "code": "INVALID_FILE_TYPE",
                    "allowed_types": allowed,
                    "provided_type": self.file_extension
                }
            )
        
        # Read content and check size
        self.content = await file.read()
        await file.seek(0)  # Reset for future reads
        
        self.file_size = len(self.content)
        
        # Check minimum size
        if self.file_size < min_size:
            raise HTTPException(
                status_code=400,
                detail={
                    "message": "File is empty or too small",
                    "code": "FILE_TOO_SMALL",
                    "min_size": min_size,
                    "actual_size": self.file_size
                }
            )
        
        # Check maximum size
        max_size = max_size or self.MAX_FILE_SIZE
        if self.file_size > max_size:
            raise HTTPException(
                status_code=400,
                detail={
                    "message": f"File too large. Maximum size: {self._format_size(max_size)}",
                    "code": "FILE_TOO_LARGE",
                    "max_size": max_size,
                    "actual_size": self.file_size,
                    "max_size_mb": max_size / 1024 / 1024,
                    "actual_size_mb": self.file_size / 1024 / 1024
                }
            )
        
        # Generate safe filename
        self.safe_filename = self._sanitize_filename(file.filename)
    
    async def process(self, file: Optional[UploadFile] = None) -> bytes:
        """
        Process and return file content.
        
        Args:
            file: Optional file to process (uses previously validated file if not provided)
            
        Returns:
            File content as bytes
        """
        if file:
            await self.validate(file)
        
        if not self.content and self.file:
            self.content = await self.file.read()
            self.file_size = len(self.content)
        
        return self.content or b''
    
    def _get_extension(self, filename: str) -> str:
        """Extract file extension."""
        if '.' not in filename:
            return ''
        return '.' + filename.rsplit('.', 1)[-1].lower()
    
    def _sanitize_filename(self, filename: str) -> str:
        """
        Sanitize filename for safe storage.
        
        Args:
            filename: Original filename
            
        Returns:
            Safe filename with timestamp
        """
        # Remove path components
        filename = filename.replace('/', '_').replace('\\', '_')
        
        # Remove special characters except dots, dashes, and underscores
        safe = re.sub(r'[^a-zA-Z0-9._-]', '_', filename)
        
        # Remove multiple underscores
        safe = re.sub(r'_+', '_', safe)
        
        # Add timestamp to ensure uniqueness
        timestamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')
        
        if '.' in safe:
            name, ext = safe.rsplit('.', 1)
            # Limit filename length
            name = name[:100]  # Keep filename reasonable
            return f"{name}_{timestamp}.{ext}"
        else:
            safe = safe[:100]
            return f"{safe}_{timestamp}"
    
    def _format_size(self, size_bytes: int) -> str:
        """Format file size for display."""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size_bytes < 1024.0:
                return f"{size_bytes:.1f}{unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.1f}TB"
    
    def get_metadata(self) -> Dict[str, Any]:
        """Get file metadata."""
        return {
            "filename": self.file.filename if self.file else None,
            "safe_filename": self.safe_filename,
            "size": self.file_size,
            "size_formatted": self._format_size(self.file_size),
            "extension": self.file_extension,
            "content_type": self.file.content_type if self.file else None
        }
    
    async def save_to_temp(self) -> str:
        """
        Save file to temporary location.
        
        Returns:
            Path to temporary file
        """
        import tempfile
        import os
        
        if not self.content:
            await self.process()
        
        # Create temp file with proper extension
        suffix = self.file_extension or '.tmp'
        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=suffix,
            prefix='upload_'
        ) as tmp_file:
            tmp_file.write(self.content)
            return tmp_file.name


# Convenience function for dependency injection
def get_file_handler() -> FileHandler:
    """Get file handler dependency."""
    return FileHandler()