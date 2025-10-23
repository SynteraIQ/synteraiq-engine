"""
Pydantic models for document metadata schemas.
"""

from datetime import datetime
from typing import Optional, Dict, Any, List, Union
from pathlib import Path
from pydantic import BaseModel, Field, validator

class BaseFileMetadata(BaseModel):
    """Base file metadata schema."""
    
    # File identification
    filename: str = Field(..., description="Name of the file")
    file_extension: str = Field(..., description="File extension (e.g., '.pdf', '.txt')")
    file_size_bytes: int = Field(..., ge=0, description="File size in bytes")
    file_size_mb: float = Field(..., ge=0, description="File size in megabytes")
    
    # File timestamps
    created_at: datetime = Field(..., description="File creation timestamp")
    modified_at: datetime = Field(..., description="File modification timestamp")
    accessed_at: datetime = Field(..., description="File access timestamp")
    
    # File properties
    mime_type: Optional[str] = Field(None, description="MIME type of the file")
    file_hash: str = Field(..., description="SHA-256 hash of the file")
    
    # File permissions
    is_readable: bool = Field(..., description="Whether file is readable")
    is_writable: bool = Field(..., description="Whether file is writable")
    is_executable: bool = Field(..., description="Whether file is executable")
    
    # File paths
    parent_directory: str = Field(..., description="Parent directory path")
    absolute_path: str = Field(..., description="Absolute file path")
    
    # File type detection
    detected_file_type: Optional[str] = Field(None, description="Detected file type from content signature")
    type_confidence: float = Field(0.0, ge=0.0, le=1.0, description="Confidence score for file type detection")
    extension_matches_type: bool = Field(..., description="Whether file extension matches detected type")
    detected_mime_type: Optional[str] = Field(None, description="MIME type based on detected file type")
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat(),
            Path: lambda v: str(v)
        }

class ContentAnalysis(BaseModel):
    """Content analysis metadata schema."""
    
    # Basic content metrics
    word_count: int = Field(0, ge=0, description="Number of words in the document")
    character_count: int = Field(0, ge=0, description="Number of characters in the document")
    line_count: int = Field(0, ge=0, description="Number of lines in the document")
    
    # Content classification
    language: str = Field("unknown", description="Detected language of the content")
    document_type: str = Field("unknown", description="Classified document type")
    detected_file_type: Optional[str] = Field(None, description="Detected file type from content")
    
    # Content features
    has_numbers: bool = Field(False, description="Whether document contains numbers")
    has_dates: bool = Field(False, description="Whether document contains dates")
    has_emails: bool = Field(False, description="Whether document contains email addresses")
    has_urls: bool = Field(False, description="Whether document contains URLs")
    is_empty: bool = Field(False, description="Whether document is empty")
    
    # Content preview
    content_preview: str = Field("", max_length=500, description="Preview of document content")
    
    # Error handling
    error: Optional[str] = Field(None, description="Error message if content analysis failed")

class PDFMetadata(BaseModel):
    """PDF-specific metadata schema."""
    
    # Basic PDF properties
    page_count: int = Field(0, ge=0, description="Number of pages in the PDF")
    is_encrypted: bool = Field(False, description="Whether PDF is encrypted")
    is_pdf: bool = Field(True, description="Whether file is a valid PDF")
    version: Optional[str] = Field(None, description="PDF version")
    needs_pass: bool = Field(False, description="Whether PDF requires a password")
    
    # PDF document metadata
    title: Optional[str] = Field(None, description="PDF title")
    author: Optional[str] = Field(None, description="PDF author")
    subject: Optional[str] = Field(None, description="PDF subject")
    keywords: Optional[str] = Field(None, description="PDF keywords")
    creator: Optional[str] = Field(None, description="PDF creator")
    producer: Optional[str] = Field(None, description="PDF producer")
    creation_date: Optional[datetime] = Field(None, description="PDF creation date")
    modification_date: Optional[datetime] = Field(None, description="PDF modification date")
    
    # PDF structure
    version_count: Optional[int] = Field(None, description="Number of versions in PDF")
    chapter_count: Optional[int] = Field(None, description="Number of chapters in PDF")
    
    # Page information
    first_page_rect: Optional[Dict[str, float]] = Field(None, description="First page rectangle dimensions")
    first_page_rotation: Optional[int] = Field(None, description="First page rotation angle")
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None
        }

class DocumentMetadata(BaseModel):
    """Complete document metadata schema."""
    
    # Extraction metadata
    extraction_timestamp: datetime = Field(..., description="When metadata was extracted")
    extractor_type: str = Field(..., description="Type of extractor used")
    
    # File metadata
    file_info: BaseFileMetadata = Field(..., description="Basic file information")
    content_analysis: ContentAnalysis = Field(..., description="Content analysis results")
    
    # Document-specific metadata
    document_properties: Dict[str, Any] = Field(default_factory=dict, description="Document-specific properties")
    pdf_metadata: Optional[PDFMetadata] = Field(None, description="PDF-specific metadata (if applicable)")
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat(),
            Path: lambda v: str(v)
        }

class MetadataExtractionResult(BaseModel):
    """Result of metadata extraction operation."""
    
    success: bool = Field(..., description="Whether extraction was successful")
    metadata: Optional[DocumentMetadata] = Field(None, description="Extracted metadata")
    error: Optional[str] = Field(None, description="Error message if extraction failed")
    processing_time: Optional[float] = Field(None, description="Time taken for extraction in seconds")
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat(),
            Path: lambda v: str(v)
        }

# Utility functions for creating metadata models
def create_base_file_metadata(
    file_path: Path,
    detected_type: Optional[str] = None,
    type_confidence: float = 0.0,
    extension_matches: bool = True
) -> BaseFileMetadata:
    """Create BaseFileMetadata from file path and detection results."""
    stat = file_path.stat()
    
    return BaseFileMetadata(
        filename=file_path.name,
        file_extension=file_path.suffix.lower(),
        file_size_bytes=stat.st_size,
        file_size_mb=round(stat.st_size / (1024 * 1024), 2),
        created_at=datetime.fromtimestamp(stat.st_ctime),
        modified_at=datetime.fromtimestamp(stat.st_mtime),
        accessed_at=datetime.fromtimestamp(stat.st_atime),
        file_hash="",  # Will be calculated separately
        is_readable=file_path.is_file() and file_path.stat().st_mode & 0o444,
        is_writable=file_path.is_file() and file_path.stat().st_mode & 0o222,
        is_executable=file_path.is_file() and file_path.stat().st_mode & 0o111,
        parent_directory=str(file_path.parent),
        absolute_path=str(file_path.absolute()),
        detected_file_type=detected_type,
        type_confidence=type_confidence,
        extension_matches_type=extension_matches
    )

def create_content_analysis(
    content: str,
    detected_type: Optional[str] = None,
    language: str = "unknown",
    document_type: str = "unknown"
) -> ContentAnalysis:
    """Create ContentAnalysis from content string."""
    return ContentAnalysis(
        word_count=len(content.split()) if content else 0,
        character_count=len(content) if content else 0,
        line_count=len(content.splitlines()) if content else 0,
        language=language,
        document_type=document_type,
        detected_file_type=detected_type,
        has_numbers=bool(content and any(c.isdigit() for c in content)),
        has_dates=bool(content and any(word in content.lower() for word in ['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december'])),
        has_emails=bool(content and '@' in content),
        has_urls=bool(content and ('http://' in content or 'https://' in content)),
        is_empty=not content or len(content.strip()) == 0,
        content_preview=content[:200] + "..." if content and len(content) > 200 else content or ""
    )
