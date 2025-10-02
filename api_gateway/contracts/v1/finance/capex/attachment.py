"""
Attachment Contracts - Request/Response models for attachment operations
"""

from typing import Optional
from uuid import UUID
from pydantic import BaseModel, Field, validator


class UploadAttachmentRequest(BaseModel):
    """Contract for upload attachment request"""
    entity_type: str = Field(..., min_length=1, max_length=50)
    entity_id: str = Field(..., description="UUID as string")
    description: Optional[str] = Field(None, max_length=500)
    category: str = Field("document", max_length=50)
    filename: str = Field(..., min_length=1, max_length=255)
    content_type: Optional[str] = Field(None, max_length=100)

    @validator('entity_type')
    def validate_entity_type(cls, v):
        allowed_types = ['proposal', 'project', 'budget', 'document']
        if v.lower() not in allowed_types:
            raise ValueError(f'Entity type must be one of: {", ".join(allowed_types)}')
        return v.lower()

    @validator('category')
    def validate_category(cls, v):
        allowed_categories = ['document', 'image', 'spreadsheet', 'presentation', 'other']
        if v.lower() not in allowed_categories:
            raise ValueError(f'Category must be one of: {", ".join(allowed_categories)}')
        return v.lower()

    @validator('filename')
    def validate_filename(cls, v):
        if not v or v.strip() == '':
            raise ValueError('Filename cannot be empty')
        # Basic security check - no path traversal
        if '..' in v or '/' in v or '\\' in v:
            raise ValueError('Filename contains invalid characters')
        return v.strip()


class UpdateAttachmentRequest(BaseModel):
    """Contract for update attachment request"""
    description: Optional[str] = Field(None, max_length=500)
    category: Optional[str] = Field(None, max_length=50)

    @validator('category')
    def validate_category(cls, v):
        if v is not None:
            allowed_categories = ['document', 'image', 'spreadsheet', 'presentation', 'other']
            if v.lower() not in allowed_categories:
                raise ValueError(f'Category must be one of: {", ".join(allowed_categories)}')
            return v.lower()
        return v