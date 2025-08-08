"""
CapEx Proposal Attachment Schemas

Pydantic schemas for managing file attachments to CapEx proposals.
"""

from typing import Optional, List
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict

from core_platform.entities.finance import AttachmentType


class CapExAttachmentUpload(BaseModel):
    """Schema for uploading a new attachment"""
    
    file_name: str = Field(..., min_length=1, max_length=255)
    file_path: str = Field(..., max_length=500)
    file_type: AttachmentType = Field(
        AttachmentType.SUPPORTING,
        description="Type of attachment"
    )
    file_size: Optional[int] = Field(None, ge=0)
    mime_type: Optional[str] = Field(None, max_length=100)
    description: Optional[str] = None
    is_primary: bool = Field(False, description="Mark as primary document of its type")
    is_confidential: bool = Field(False, description="Contains confidential information")
    
    # Storage information
    storage_provider: str = Field("local", max_length=50)
    storage_bucket: Optional[str] = Field(None, max_length=100)
    storage_key: Optional[str] = Field(None, max_length=500)


class CapExAttachmentUpdate(BaseModel):
    """Schema for updating attachment metadata"""
    
    description: Optional[str] = None
    is_primary: Optional[bool] = None
    is_confidential: Optional[bool] = None
    version: Optional[int] = Field(None, ge=1)


class CapExAttachmentResponse(BaseModel):
    """Response schema for attachment"""
    model_config = ConfigDict(from_attributes=True)
    
    id: UUID
    proposal_id: UUID
    
    # File information
    file_name: str
    file_path: str
    file_type: AttachmentType
    file_size: Optional[int]
    size_mb: float = Field(..., description="File size in megabytes")
    mime_type: Optional[str]
    file_extension: Optional[str]
    
    # Metadata
    description: Optional[str]
    version: int
    is_primary: bool
    is_confidential: bool
    
    # Upload information
    uploaded_by: Optional[UUID]
    uploader_name: Optional[str] = Field(None, description="Name of uploader")
    uploaded_at: datetime
    
    # Storage information
    storage_provider: str
    file_url: Optional[str] = Field(None, description="Access URL for the file")
    
    # Status
    scan_status: str
    scan_result: Optional[str]
    
    # Computed properties
    is_valid: bool = Field(..., description="Whether attachment is valid and accessible")
    is_image: bool = Field(..., description="Whether attachment is an image")
    is_document: bool = Field(..., description="Whether attachment is a document")
    
    # Timestamps
    created_at: datetime
    updated_at: datetime
    deleted_at: Optional[datetime]
    
    @classmethod
    def from_entity(cls, entity, uploader_name: Optional[str] = None):
        """Create response from entity with additional context"""
        data = {
            'id': entity.id,
            'proposal_id': entity.proposal_id,
            'file_name': entity.file_name,
            'file_path': entity.file_path,
            'file_type': entity.file_type,
            'file_size': entity.file_size,
            'size_mb': entity.size_mb,
            'mime_type': entity.mime_type,
            'file_extension': entity.file_extension,
            'description': entity.description,
            'version': entity.version,
            'is_primary': entity.is_primary,
            'is_confidential': entity.is_confidential,
            'uploaded_by': entity.uploaded_by,
            'uploaded_at': entity.uploaded_at,
            'storage_provider': entity.storage_provider,
            'file_url': entity.file_url,
            'scan_status': entity.scan_status,
            'scan_result': entity.scan_result,
            'is_valid': entity.is_valid,
            'is_image': entity.is_image,
            'is_document': entity.is_document,
            'created_at': entity.created_at,
            'updated_at': entity.updated_at,
            'deleted_at': entity.deleted_at
        }
        
        if uploader_name:
            data['uploader_name'] = uploader_name
        # Don't try to lazily load uploader - it causes greenlet issues in async context
        # The uploader_name should be passed explicitly if needed
        
        return cls(**data)


class CapExAttachmentListResponse(BaseModel):
    """Response for list of attachments"""
    
    attachments: List[CapExAttachmentResponse]
    total: int
    total_size_mb: float = Field(..., description="Total size of all attachments in MB")
    
    # Breakdown by type
    by_type: dict = Field(
        default_factory=dict,
        description="Count of attachments by type"
    )


class CapExAttachmentBulkUpload(BaseModel):
    """Schema for uploading multiple attachments"""
    
    attachments: List[CapExAttachmentUpload]
    mark_primary: bool = Field(
        False,
        description="Mark first attachment of each type as primary"
    )