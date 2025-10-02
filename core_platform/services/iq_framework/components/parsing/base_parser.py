"""
Base Parser - Abstract base class for document parsers.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Union
from uuid import UUID
from datetime import datetime, timezone
import logging

from core_platform.entities.knowledge.content_blob import ContentBlob
from core_platform.entities.enums import ContentBlobKind

logger = logging.getLogger(__name__)

class ParsedContent:
    """Container for parsed document content."""
    
    def __init__(
        self,
        text: str,
        metadata: Optional[Dict[str, Any]] = None,
        pages: Optional[List[Dict[str, Any]]] = None,
        sections: Optional[List[Dict[str, Any]]] = None,
        tables: Optional[List[Dict[str, Any]]] = None,
        images: Optional[List[Dict[str, Any]]] = None,
        structure: Optional[Dict[str, Any]] = None
    ):
        self.text = text
        self.metadata = metadata or {}
        self.pages = pages or []
        self.sections = sections or []
        self.tables = tables or []
        self.images = images or []
        self.structure = structure or {}
        
        # Add parsing metadata
        self.metadata.update({
            "parsed_at": datetime.now(timezone.utc),
            "text_length": len(text),
            "page_count": len(self.pages),
            "section_count": len(self.sections),
            "table_count": len(self.tables),
            "image_count": len(self.images)
        })

class ParseResult:
    """Result of document parsing operation."""
    
    def __init__(
        self,
        success: bool,
        content: Optional[ParsedContent] = None,
        error: Optional[str] = None,
        processing_time_ms: Optional[float] = None,
        metadata: Optional[Dict[str, Any]] = None
    ):
        self.success = success
        self.content = content
        self.error = error
        self.processing_time_ms = processing_time_ms or 0.0
        self.metadata = metadata or {}

class BaseParser(ABC):
    """Abstract base class for document parsers."""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        self.logger = logging.getLogger(f"{__name__}.{self.__class__.__name__}")
        
        # Parser capabilities
        self.supported_formats = []
        self.supported_features = []
        
        # Performance settings
        self.max_file_size = self.config.get("max_file_size", 50 * 1024 * 1024)  # 50MB
        self.timeout_seconds = self.config.get("timeout_seconds", 300)  # 5 minutes
    
    @abstractmethod
    async def parse(
        self,
        content_blob: ContentBlob,
        options: Optional[Dict[str, Any]] = None
    ) -> ParseResult:
        """
        Parse a document content blob.
        
        Args:
            content_blob: Content blob to parse
            options: Parsing options
            
        Returns:
            ParseResult with parsed content or error
        """
        pass
    
    @abstractmethod
    def get_supported_formats(self) -> List[str]:
        """Get list of supported file formats."""
        pass
    
    @abstractmethod
    def get_supported_features(self) -> List[str]:
        """Get list of supported parsing features."""
        pass
    
    def can_parse(self, content_blob: ContentBlob) -> bool:
        """
        Check if this parser can handle the given content blob.
        
        Args:
            content_blob: Content blob to check
            
        Returns:
            True if parser can handle this blob
        """
        # Check file size
        if content_blob.size_bytes > self.max_file_size:
            self.logger.warning(f"File too large: {content_blob.size_bytes} bytes")
            return False
        
        # Check content type
        content_type = content_blob.content_type or ""
        supported_formats = self.get_supported_formats()
        
        return any(format_type in content_type.lower() for format_type in supported_formats)
    
    def validate_options(self, options: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Validate and normalize parsing options.
        
        Args:
            options: Raw parsing options
            
        Returns:
            Validated and normalized options
        """
        if not options:
            return {}
        
        validated = {}
        
        # Extract text only
        if "extract_text_only" in options:
            validated["extract_text_only"] = bool(options["extract_text_only"])
        
        # Include metadata
        if "include_metadata" in options:
            validated["include_metadata"] = bool(options["include_metadata"])
        
        # Include structure
        if "include_structure" in options:
            validated["include_structure"] = bool(options["include_structure"])
        
        # Include tables
        if "include_tables" in options:
            validated["include_tables"] = bool(options["include_tables"])
        
        # Include images
        if "include_images" in options:
            validated["include_images"] = bool(options["include_images"])
        
        # OCR settings
        if "use_ocr" in options:
            validated["use_ocr"] = bool(options["use_ocr"])
        
        # Language detection
        if "detect_language" in options:
            validated["detect_language"] = bool(options["detect_language"])
        
        return validated
    
    async def preprocess(self, content_blob: ContentBlob) -> ContentBlob:
        """
        Preprocess content blob before parsing.
        
        Args:
            content_blob: Content blob to preprocess
            
        Returns:
            Preprocessed content blob
        """
        # Default implementation - no preprocessing
        return content_blob
    
    async def postprocess(self, parse_result: ParseResult) -> ParseResult:
        """
        Postprocess parsing result.
        
        Args:
            parse_result: Raw parsing result
            
        Returns:
            Postprocessed parsing result
        """
        if not parse_result.success or not parse_result.content:
            return parse_result
        
        # Clean up text
        if parse_result.content.text:
            parse_result.content.text = self._clean_text(parse_result.content.text)
        
        # Validate structure
        self._validate_structure(parse_result.content)
        
        return parse_result
    
    def _clean_text(self, text: str) -> str:
        """Clean and normalize text content."""
        if not text:
            return text
        
        # Remove excessive whitespace
        import re
        text = re.sub(r'\s+', ' ', text)
        
        # Remove control characters
        text = ''.join(char for char in text if ord(char) >= 32 or char in '\n\t')
        
        # Normalize line endings
        text = text.replace('\r\n', '\n').replace('\r', '\n')
        
        return text.strip()
    
    def _validate_structure(self, content: ParsedContent):
        """Validate parsed content structure."""
        # Check for minimum content
        if len(content.text) < 10:
            self.logger.warning("Parsed content is very short")
        
        # Validate page structure
        if content.pages:
            for i, page in enumerate(content.pages):
                if not isinstance(page, dict):
                    self.logger.warning(f"Invalid page structure at index {i}")
                elif "page_number" not in page:
                    self.logger.warning(f"Page {i} missing page_number")
        
        # Validate section structure
        if content.sections:
            for i, section in enumerate(content.sections):
                if not isinstance(section, dict):
                    self.logger.warning(f"Invalid section structure at index {i}")
                elif "title" not in section:
                    self.logger.warning(f"Section {i} missing title")
    
    def get_parser_info(self) -> Dict[str, Any]:
        """Get parser information and capabilities."""
        return {
            "parser_class": self.__class__.__name__,
            "supported_formats": self.get_supported_formats(),
            "supported_features": self.get_supported_features(),
            "max_file_size": self.max_file_size,
            "timeout_seconds": self.timeout_seconds,
            "config": self.config
        }
