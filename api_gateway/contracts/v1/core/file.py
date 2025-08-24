"""File and attachment contracts for API v1"""

from __future__ import annotations
from uuid import UUID
from datetime import datetime
from typing import Optional, List, Dict, Literal, Any
from pydantic import BaseModel, Field, field_validator, HttpUrl
from ..base import BaseRequest, BaseResponse, PaginatedResponse
from ..enums import ActivityAction

# ---------- File Enums ----------

FileStatus = Literal["pending", "uploaded", "processing", "ready", "failed", "deleted"]
FileCategory = Literal["document", "image", "video", "audio", "archive", "other"]
StorageProvider = Literal["local", "s3", "azure", "gcs"]
VirusScanStatus = Literal["pending", "clean", "infected", "error", "skipped"]

# ---------- File Models ----------

class FileMetadata(BaseModel):
    """File metadata information"""
    width: Optional[int] = None  # For images
    height: Optional[int] = None  # For images
    duration: Optional[float] = None  # For video/audio (seconds)
    pages: Optional[int] = None  # For documents
    encoding: Optional[str] = None
    mime_type: str
    extension: str
    
class FileRead(BaseModel):
    """File response model"""
    id: UUID
    filename: str
    original_filename: str
    size_bytes: int
    mime_type: str
    category: FileCategory
    status: FileStatus
    
    # Storage info
    storage_provider: StorageProvider
    storage_path: Optional[str] = None  # Internal path (not exposed to clients)
    
    # URLs
    download_url: Optional[HttpUrl] = None
    thumbnail_url: Optional[HttpUrl] = None
    preview_url: Optional[HttpUrl] = None
    
    # Security
    checksum: str  # SHA-256 hash
    virus_scan_status: VirusScanStatus
    virus_scan_date: Optional[datetime] = None
    
    # Metadata
    metadata: Optional[FileMetadata] = None
    tags: List[str] = Field(default_factory=list)
    
    # Relations
    uploaded_by: UUID
    workspace_id: Optional[UUID] = None
    entity_type: Optional[str] = None  # e.g., "capex_proposal", "workflow"
    entity_id: Optional[UUID] = None
    
    # Timestamps
    created_at: datetime
    updated_at: datetime
    expires_at: Optional[datetime] = None

# ---------- Upload Contracts ----------

class FileUploadRequest(BaseRequest):
    """Request to upload a file"""
    filename: str = Field(..., min_length=1, max_length=255)
    size_bytes: int = Field(..., gt=0, le=104857600)  # Max 100MB default
    mime_type: str = Field(..., min_length=3, max_length=100)
    
    # Optional metadata
    workspace_id: Optional[UUID] = None
    entity_type: Optional[str] = Field(None, max_length=50)
    entity_id: Optional[UUID] = None
    tags: List[str] = Field(default_factory=list, max_items=10)
    
    # Security options
    require_virus_scan: bool = Field(True)
    auto_delete_days: Optional[int] = Field(None, ge=1, le=365)
    
    @field_validator('filename')
    @classmethod
    def validate_filename(cls, v: str) -> str:
        """Validate filename for security"""
        # Remove path traversal attempts
        v = v.replace('..', '').replace('/', '').replace('\\', '')
        
        # Check for dangerous extensions
        dangerous_extensions = {
            '.exe', '.bat', '.cmd', '.com', '.pif', '.scr',
            '.vbs', '.js', '.jar', '.app', '.deb', '.rpm'
        }
        
        lower_name = v.lower()
        for ext in dangerous_extensions:
            if lower_name.endswith(ext):
                raise ValueError(f"File type {ext} is not allowed")
        
        return v
    
    @field_validator('mime_type')
    @classmethod
    def validate_mime_type(cls, v: str) -> str:
        """Validate MIME type"""
        # Block dangerous MIME types
        blocked_types = {
            'application/x-msdownload',
            'application/x-msdos-program',
            'application/x-executable'
        }
        
        if v in blocked_types:
            raise ValueError(f"MIME type {v} is not allowed")
        
        return v
    
    @field_validator('tags')
    @classmethod
    def validate_tags(cls, v: List[str]) -> List[str]:
        """Validate and clean tags"""
        # Clean and deduplicate tags
        cleaned = []
        seen = set()
        
        for tag in v:
            tag = tag.strip().lower()
            if tag and tag not in seen and len(tag) <= 50:
                cleaned.append(tag)
                seen.add(tag)
        
        return cleaned

class FileUploadResponse(BaseResponse):
    """Response after initiating file upload"""
    file_id: UUID
    upload_url: HttpUrl  # Presigned URL for upload
    upload_method: Literal["PUT", "POST"]
    upload_headers: Dict[str, str] = Field(default_factory=dict)
    expires_at: datetime  # URL expiration
    max_size_bytes: int
    
    # Instructions for client
    instructions: List[str] = Field(default_factory=list)

class FileUploadCompleteRequest(BaseRequest):
    """Request to mark upload as complete"""
    file_id: UUID
    checksum: str = Field(..., min_length=64, max_length=64)  # SHA-256
    
class ChunkedUploadInitRequest(BaseRequest):
    """Request to initiate chunked upload for large files"""
    filename: str = Field(..., min_length=1, max_length=255)
    total_size_bytes: int = Field(..., gt=0, le=5368709120)  # Max 5GB
    chunk_size_bytes: int = Field(5242880, ge=1048576, le=10485760)  # 1MB-10MB chunks
    total_chunks: int = Field(..., ge=1)
    mime_type: str
    
class ChunkedUploadInitResponse(BaseResponse):
    """Response for chunked upload initialization"""
    upload_id: str
    chunk_urls: List[HttpUrl]  # Presigned URLs for each chunk
    expires_at: datetime

# ---------- Download Contracts ----------

class FileDownloadRequest(BaseRequest):
    """Request to download a file"""
    file_id: UUID
    version: Optional[int] = Field(None, description="Specific version to download")
    disposition: Literal["inline", "attachment"] = Field("attachment")

class FileDownloadResponse(BaseResponse):
    """Response with download URL"""
    download_url: HttpUrl
    expires_at: datetime
    filename: str
    size_bytes: int
    content_type: str

# ---------- File Operations ----------

class FileCopyRequest(BaseRequest):
    """Request to copy a file"""
    source_file_id: UUID
    target_workspace_id: Optional[UUID] = None
    target_entity_type: Optional[str] = None
    target_entity_id: Optional[UUID] = None
    new_filename: Optional[str] = None

class FileMoveRequest(BaseRequest):
    """Request to move a file"""
    file_id: UUID
    target_workspace_id: Optional[UUID] = None
    target_entity_type: Optional[str] = None
    target_entity_id: Optional[UUID] = None

class FileUpdateRequest(BaseRequest):
    """Request to update file metadata"""
    filename: Optional[str] = Field(None, min_length=1, max_length=255)
    tags: Optional[List[str]] = Field(None, max_items=10)
    metadata: Optional[Dict[str, Any]] = None

class FileBulkOperation(BaseRequest):
    """Bulk operations on files"""
    file_ids: List[UUID] = Field(..., min_items=1, max_items=100)
    operation: Literal["delete", "archive", "restore", "tag", "untag"]
    tags: Optional[List[str]] = Field(None, max_items=5)  # For tag/untag operations
    
# ---------- File Search ----------

class FileSearchRequest(PaginatedResponse):
    """Search files with filters"""
    search: Optional[str] = Field(None, description="Search in filename and tags")
    workspace_id: Optional[UUID] = None
    entity_type: Optional[str] = None
    entity_id: Optional[UUID] = None
    category: Optional[FileCategory] = None
    status: Optional[FileStatus] = None
    mime_type: Optional[str] = None
    uploaded_by: Optional[UUID] = None
    tags: Optional[List[str]] = Field(None, max_items=5)
    
    # Size filters
    min_size_bytes: Optional[int] = Field(None, ge=0)
    max_size_bytes: Optional[int] = Field(None, ge=0)
    
    # Date filters
    created_after: Optional[datetime] = None
    created_before: Optional[datetime] = None
    
    # Sorting
    sort_by: Literal["created_at", "updated_at", "filename", "size_bytes"] = "created_at"

# ---------- Response Models ----------

class FileResponse(BaseResponse):
    """Single file response"""
    file: FileRead

class FileListResponse(PaginatedResponse[FileRead]):
    """Paginated list of files"""
    total_size_bytes: int = Field(0, description="Total size of all files in results")

class FileDeleteResponse(BaseResponse):
    """Response after deleting file(s)"""
    deleted_count: int
    freed_bytes: int

class FileStatsResponse(BaseResponse):
    """File storage statistics"""
    total_files: int
    total_size_bytes: int
    by_category: Dict[FileCategory, int]
    by_status: Dict[FileStatus, int]
    storage_quota_bytes: Optional[int] = None
    storage_used_percent: Optional[float] = None

# ---------- File Sharing ----------

class FileShareRequest(BaseRequest):
    """Request to create a shareable link"""
    file_id: UUID
    expires_in_hours: int = Field(24, ge=1, le=168)  # Max 1 week
    password: Optional[str] = Field(None, min_length=8)
    max_downloads: Optional[int] = Field(None, ge=1, le=100)
    require_email: bool = Field(False)
    notify_on_download: bool = Field(False)

class FileShareResponse(BaseResponse):
    """Response with shareable link"""
    share_id: UUID
    share_url: HttpUrl
    expires_at: datetime
    password_protected: bool
    max_downloads: Optional[int] = None
    downloads_remaining: Optional[int] = None

class FileShareAccessRequest(BaseRequest):
    """Request to access shared file"""
    share_id: UUID
    password: Optional[str] = None
    email: Optional[str] = None  # If required

# ---------- Image Processing ----------

class ImageResizeRequest(BaseRequest):
    """Request to resize an image"""
    file_id: UUID
    width: Optional[int] = Field(None, ge=1, le=4096)
    height: Optional[int] = Field(None, ge=1, le=4096)
    maintain_aspect_ratio: bool = Field(True)
    format: Optional[Literal["jpeg", "png", "webp"]] = None
    quality: int = Field(85, ge=1, le=100)

class ImageThumbnailRequest(BaseRequest):
    """Request to generate thumbnails"""
    file_id: UUID
    sizes: List[int] = Field([128, 256, 512], max_items=5)  # Square thumbnails

# ---------- Document Processing ----------

class DocumentPreviewRequest(BaseRequest):
    """Request to generate document preview"""
    file_id: UUID
    page_numbers: Optional[List[int]] = Field(None, max_items=10)
    format: Literal["pdf", "image"] = "image"
    
class DocumentTextExtractRequest(BaseRequest):
    """Request to extract text from document"""
    file_id: UUID
    pages: Optional[List[int]] = Field(None, description="Specific pages to extract")
    format: Literal["plain", "structured", "markdown"] = "plain"