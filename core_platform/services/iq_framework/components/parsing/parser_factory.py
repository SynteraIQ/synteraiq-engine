"""
Parser Factory - Factory for creating document parsers.
"""

from typing import Any, Dict, List, Optional, Type
import logging

from .base_parser import BaseParser
from .pdf_parser import PDFParser
from .word_parser import WordParser
from .text_parser import TextParser
from .excel_parser import ExcelParser

logger = logging.getLogger(__name__)

class ParserFactory:
    """Factory for creating document parsers based on content type."""
    
    # Registry of available parsers
    _parsers: Dict[str, Type[BaseParser]] = {
        "pdf": PDFParser,
        "application/pdf": PDFParser,
        "word": WordParser,
        "docx": WordParser,
        "doc": WordParser,
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": WordParser,
        "application/msword": WordParser,
        "excel": ExcelParser,
        "xlsx": ExcelParser,
        "xls": ExcelParser,
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ExcelParser,
        "application/vnd.ms-excel": ExcelParser,
        "application/excel": ExcelParser,
        "application/x-excel": ExcelParser,
        "application/x-msexcel": ExcelParser,
        "text": TextParser,
        "txt": TextParser,
        "md": TextParser,
        "markdown": TextParser,
        "text/plain": TextParser,
        "text/markdown": TextParser,
        "text/x-markdown": TextParser,
        "application/x-markdown": TextParser,
    }
    
    @classmethod
    def create_parser(
        self,
        content_type: str,
        config: Optional[Dict[str, Any]] = None
    ) -> Optional[BaseParser]:
        """
        Create a parser for the given content type.
        
        Args:
            content_type: MIME type or file extension
            config: Parser configuration
            
        Returns:
            Parser instance or None if not supported
        """
        try:
            # Normalize content type
            normalized_type = self._normalize_content_type(content_type)
            
            # Get parser class
            parser_class = self._parsers.get(normalized_type)
            if not parser_class:
                logger.warning(f"No parser available for content type: {content_type}")
                return None
            
            # Create parser instance
            parser = parser_class(config or {})
            logger.info(f"Created {parser_class.__name__} for content type: {content_type}")
            
            return parser
            
        except Exception as e:
            logger.error(f"Failed to create parser for {content_type}: {e}")
            return None
    
    @classmethod
    def get_parser_for_content_blob(
        self,
        content_blob,
        config: Optional[Dict[str, Any]] = None
    ) -> Optional[BaseParser]:
        """
        Get the best parser for a content blob.
        
        Args:
            content_blob: Content blob to parse
            config: Parser configuration
            
        Returns:
            Parser instance or None if not supported
        """
        try:
            # Try content type first
            if hasattr(content_blob, 'content_type') and content_blob.content_type:
                parser = self.create_parser(content_blob.content_type, config)
                if parser and parser.can_parse(content_blob):
                    return parser
            
            # Try filename extension
            if hasattr(content_blob, 'filename') and content_blob.filename:
                import os
                _, ext = os.path.splitext(content_blob.filename)
                if ext:
                    parser = self.create_parser(ext[1:], config)  # Remove dot
                    if parser and parser.can_parse(content_blob):
                        return parser
            
            # Try to detect from content
            parser = self._detect_parser_from_content(content_blob, config)
            if parser:
                return parser
            
            logger.warning(f"No suitable parser found for content blob")
            return None
            
        except Exception as e:
            logger.error(f"Failed to get parser for content blob: {e}")
            return None
    
    @classmethod
    def get_supported_types(self) -> List[str]:
        """Get list of supported content types."""
        return list(self._parsers.keys())
    
    @classmethod
    def register_parser(
        self,
        content_type: str,
        parser_class: Type[BaseParser]
    ) -> None:
        """
        Register a new parser for a content type.
        
        Args:
            content_type: Content type to register
            parser_class: Parser class to register
        """
        if not issubclass(parser_class, BaseParser):
            raise ValueError(f"Parser class must inherit from BaseParser")
        
        self._parsers[content_type] = parser_class
        logger.info(f"Registered {parser_class.__name__} for content type: {content_type}")
    
    @classmethod
    def unregister_parser(self, content_type: str) -> None:
        """
        Unregister a parser for a content type.
        
        Args:
            content_type: Content type to unregister
        """
        if content_type in self._parsers:
            del self._parsers[content_type]
            logger.info(f"Unregistered parser for content type: {content_type}")
    
    @classmethod
    def get_parser_info(self) -> Dict[str, Any]:
        """Get information about available parsers."""
        info = {
            "supported_types": self.get_supported_types(),
            "parser_count": len(self._parsers),
            "parsers": {}
        }
        
        # Get info for each parser
        for content_type, parser_class in self._parsers.items():
            try:
                # Create temporary instance to get info
                temp_parser = parser_class()
                info["parsers"][content_type] = {
                    "class": parser_class.__name__,
                    "supported_formats": temp_parser.get_supported_formats(),
                    "supported_features": temp_parser.get_supported_features()
                }
            except Exception as e:
                logger.warning(f"Failed to get info for {parser_class.__name__}: {e}")
                info["parsers"][content_type] = {
                    "class": parser_class.__name__,
                    "error": str(e)
                }
        
        return info
    
    @classmethod
    def _normalize_content_type(self, content_type: str) -> str:
        """Normalize content type for lookup."""
        if not content_type:
            return ""
        
        # Convert to lowercase
        normalized = content_type.lower().strip()
        
        # Remove common prefixes
        if normalized.startswith('.'):
            normalized = normalized[1:]
        
        return normalized
    
    @classmethod
    def _detect_parser_from_content(
        self,
        content_blob,
        config: Optional[Dict[str, Any]] = None
    ) -> Optional[BaseParser]:
        """
        Detect parser from content blob data.
        
        Args:
            content_blob: Content blob to analyze
            config: Parser configuration
            
        Returns:
            Parser instance or None
        """
        try:
            if not hasattr(content_blob, 'content_data') or not content_blob.content_data:
                return None
            
            # Check file signatures
            file_signature = content_blob.content_data[:8] if len(content_blob.content_data) >= 8 else b""
            
            # PDF signature
            if file_signature.startswith(b'%PDF-'):
                return self.create_parser("pdf", config)
            
            # ZIP-based formats (.docx, .xlsx, etc.)
            elif file_signature.startswith(b'PK\x03\x04'):
                # Could be .docx, .xlsx, .pptx, etc.
                # Try to detect based on filename if available
                if hasattr(content_blob, 'filename') and content_blob.filename:
                    filename_lower = content_blob.filename.lower()
                    if filename_lower.endswith('.xlsx'):
                        return self.create_parser("xlsx", config)
                    elif filename_lower.endswith('.docx'):
                        return self.create_parser("docx", config)
                # Default to Excel for ZIP-based formats
                return self.create_parser("xlsx", config)
            
            # OLE-based formats (.doc, .xls, etc.)
            elif file_signature.startswith(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'):
                # Could be .doc, .xls, .ppt, etc.
                # Try to detect based on filename if available
                if hasattr(content_blob, 'filename') and content_blob.filename:
                    filename_lower = content_blob.filename.lower()
                    if filename_lower.endswith('.xls'):
                        return self.create_parser("xls", config)
                    elif filename_lower.endswith('.doc'):
                        return self.create_parser("doc", config)
                # Default to Word for OLE-based formats
                return self.create_parser("doc", config)
            
            # Try to detect text content
            try:
                # Try to decode as UTF-8
                text_content = content_blob.content_data.decode('utf-8', errors='ignore')
                
                # Check if it looks like markdown
                if any(marker in text_content for marker in ['#', '*', '```', '[', ']']):
                    return self.create_parser("markdown", config)
                
                # Otherwise, treat as plain text
                return self.create_parser("text", config)
                
            except UnicodeDecodeError:
                # Not text content
                pass
            
            return None
            
        except Exception as e:
            logger.error(f"Failed to detect parser from content: {e}")
            return None
