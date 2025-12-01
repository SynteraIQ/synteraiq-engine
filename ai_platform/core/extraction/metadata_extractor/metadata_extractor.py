import os
import mimetypes
from pathlib import Path
from typing import Union, Dict, Any, Optional, Tuple, List
from datetime import datetime, timezone
import hashlib
import re

from ai_platform.core.extraction.base_extractor import BaseExtractor
from ai_platform.core.model.metadata import DocumentMetadata, BaseFileMetadata, ContentAnalysis

class MetadataExtractor(BaseExtractor):
    """
    Extracts metadata from various document types.
    
    This extractor focuses on extracting file metadata, content analysis,
    and document properties rather than the actual text content.
    """
    
    def __init__(self):
        # Load supported extensions from centralized configuration
        supported_extensions = BaseExtractor.load_supported_extensions("all")
        super().__init__(supported_extensions)
    
    def extract_text(self, document: Union[str, Path]) -> str:
        pass

    def extract_pages(self, document: Union[str, Path]) -> List[str]:
        pass

    def extract_metadata(self, document: Union[str, Path]) -> DocumentMetadata:
        """
        Extract comprehensive metadata from a document.
        
        Args:
            document: Path to the document file
            
        Returns:
            DocumentMetadata object containing extracted metadata
        """
        document_path = Path(document) if isinstance(document, str) else document
        
        if not document_path.exists():
            raise FileNotFoundError(f"Document not found: {document_path}")
        
        # Get existing dict data
        file_info_dict = self._extract_file_info(document_path)
        content_analysis_dict = self._analyze_content(document_path)
        document_properties = self._extract_document_properties(document_path)
        
        # Convert to Pydantic models
        file_info = BaseFileMetadata(**file_info_dict)
        content_analysis = ContentAnalysis(**content_analysis_dict)
        
        return DocumentMetadata(
            extraction_timestamp=datetime.now(timezone.utc),
            extractor_type="metadata_extractor",
            file_info=file_info,
            content_analysis=content_analysis,
            document_properties=document_properties
        )
    
    def _extract_file_info(self, document_path: Path) -> Dict[str, Any]:
        """Extract basic file information."""
        stat = document_path.stat()
        
        # Detect actual file type vs extension
        detected_type, confidence = self._detect_file_type(document_path)
        file_extension = document_path.suffix.lower()
        
        return {
            "filename": document_path.name,
            "file_extension": file_extension,
            "detected_file_type": detected_type,
            "type_confidence": confidence,
            "extension_matches_type": self._validate_extension_match(file_extension, detected_type),
            "file_size_bytes": stat.st_size,
            "file_size_mb": round(stat.st_size / (1024 * 1024), 2),
            "created_at": datetime.fromtimestamp(stat.st_ctime, tz=timezone.utc),
            "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc),
            "accessed_at": datetime.fromtimestamp(stat.st_atime, tz=timezone.utc),
            "mime_type": mimetypes.guess_type(str(document_path))[0] or "unknown",
            "detected_mime_type": self._get_detected_mime_type(detected_type),
            "file_hash": self._calculate_file_hash(document_path),
            "is_readable": os.access(document_path, os.R_OK),
            "is_writable": os.access(document_path, os.W_OK),
            "is_executable": os.access(document_path, os.X_OK),
            "parent_directory": str(document_path.parent),
            "absolute_path": str(document_path.absolute())
        }
    
    def _analyze_content(self, document_path: Path) -> Dict[str, Any]:
        """Analyze document content for metadata."""
        try:
            content = self.extract_text(document_path)
            
            # Basic content analysis
            word_count = len(content.split()) if content else 0
            char_count = len(content) if content else 0
            line_count = len(content.splitlines()) if content else 0
            
            # Language detection (simple heuristic)
            language = self._detect_language(content)
            
            # Get detected file type for more accurate document type detection
            detected_type, _ = self._detect_file_type(document_path)
            
            # Document type detection using both content and detected file type
            doc_type = self._detect_document_type(content, document_path.suffix, detected_type)
            
            # Content features
            has_numbers = bool(re.search(r'\d', content)) if content else False
            has_dates = bool(re.search(r'\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b|\b\d{4}[/-]\d{1,2}[/-]\d{1,2}\b', content)) if content else False
            has_emails = bool(re.search(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b', content)) if content else False
            has_urls = bool(re.search(r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\\(\\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+', content)) if content else False
            
            return {
                "word_count": word_count,
                "character_count": char_count,
                "line_count": line_count,
                "language": language,
                "document_type": doc_type,
                "detected_file_type": detected_type,
                "has_numbers": has_numbers,
                "has_dates": has_dates,
                "has_emails": has_emails,
                "has_urls": has_urls,
                "is_empty": char_count == 0,
                "content_preview": content[:200] + "..." if len(content) > 200 else content
            }
            
        except Exception as e:
            return {
                "error": f"Content analysis failed: {str(e)}",
                "word_count": 0,
                "character_count": 0,
                "line_count": 0,
                "language": "unknown",
                "document_type": "unknown",
                "detected_file_type": "unknown"
            }
    
    def _extract_document_properties(self, document_path: Path) -> Dict[str, Any]:
        """Extract document-specific properties."""
        properties = {
            "is_readable": os.access(document_path, os.R_OK),
            "is_writable": os.access(document_path, os.W_OK),
            "is_executable": os.access(document_path, os.X_OK),
            "parent_directory": str(document_path.parent),
            "absolute_path": str(document_path.absolute())
        }
        
        # Add file-specific properties based on extension
        extension = document_path.suffix.lower()
        
        if extension in ['.pdf']:
            properties.update(self._extract_pdf_properties(document_path))
        elif extension in ['.docx', '.doc']:
            properties.update(self._extract_word_properties(document_path))
        elif extension in ['.xlsx', '.xls']:
            properties.update(self._extract_excel_properties(document_path))
        elif extension in ['.txt', '.md', '.rst']:
            properties.update(self._extract_text_properties(document_path))
        
        return properties
    
    def _extract_pdf_properties(self, document_path: Path) -> Dict[str, Any]:
        """Extract PDF-specific properties."""
        return {
            "document_format": "PDF",
            "estimated_pages": "unknown",  # Would require PyPDF2 or similar
            "is_encrypted": False,  # Would require PDF analysis
            "has_forms": False,  # Would require PDF analysis
            "has_images": False  # Would require PDF analysis
        }
    
    def _extract_word_properties(self, document_path: Path) -> Dict[str, Any]:
        """Extract Word document properties."""
        return {
            "document_format": "Microsoft Word",
            "estimated_pages": "unknown",  # Would require python-docx
            "has_tables": False,  # Would require document analysis
            "has_images": False,  # Would require document analysis
            "has_headers_footers": False  # Would require document analysis
        }
    
    def _extract_excel_properties(self, document_path: Path) -> Dict[str, Any]:
        """Extract Excel document properties."""
        return {
            "document_format": "Microsoft Excel",
            "estimated_sheets": "unknown",  # Would require openpyxl
            "has_charts": False,  # Would require document analysis
            "has_formulas": False,  # Would require document analysis
            "has_macros": False  # Would require document analysis
        }
    
    def _extract_text_properties(self, document_path: Path) -> Dict[str, Any]:
        """Extract text file properties."""
        return {
            "document_format": "Plain Text",
            "encoding": "utf-8",  # Assumed, could be detected
            "line_endings": "unknown",  # Could be detected
            "has_bom": False  # Could be detected
        }
    
    def _calculate_file_hash(self, document_path: Path) -> str:
        """Calculate SHA-256 hash of the file."""
        hash_sha256 = hashlib.sha256()
        try:
            with open(document_path, "rb") as f:
                for chunk in iter(lambda: f.read(4096), b""):
                    hash_sha256.update(chunk)
            return hash_sha256.hexdigest()
        except Exception:
            return "unknown"
    
    def _detect_language(self, content: str) -> str:
        """Simple language detection based on common words."""
        if not content:
            return "unknown"
        
        # Simple heuristic based on common words
        content_lower = content.lower()
        
        # English indicators
        english_words = ['the', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by']
        english_count = sum(1 for word in english_words if word in content_lower)
        
        # Spanish indicators
        spanish_words = ['el', 'la', 'de', 'que', 'y', 'a', 'en', 'un', 'es', 'se', 'no', 'te', 'lo', 'le']
        spanish_count = sum(1 for word in spanish_words if word in content_lower)
        
        # French indicators
        french_words = ['le', 'de', 'et', 'à', 'un', 'il', 'être', 'et', 'en', 'avoir', 'que', 'pour', 'dans']
        french_count = sum(1 for word in french_words if word in content_lower)
        
        if english_count > spanish_count and english_count > french_count:
            return "en"
        elif spanish_count > french_count:
            return "es"
        elif french_count > 0:
            return "fr"
        else:
            return "unknown"
    
    def _detect_document_type(self, content: str, extension: str, detected_type: str = None) -> str:
        """Detect document type based on content, extension, and detected file type."""
        if not content:
            return "empty"
        
        content_lower = content.lower()
        
        # Financial document detection
        if any(word in content_lower for word in ['invoice', 'bill', 'receipt', 'payment', 'amount', 'total']):
            return "financial"
        elif any(word in content_lower for word in ['contract', 'agreement', 'terms', 'conditions']):
            return "legal"
        elif any(word in content_lower for word in ['proposal', 'quote', 'estimate', 'budget']):
            return "proposal"
        elif any(word in content_lower for word in ['report', 'analysis', 'summary', 'findings']):
            return "report"
        elif any(word in content_lower for word in ['email', 'message', 'subject', 'dear']):
            return "correspondence"
        
        # Use detected file type if available, otherwise fall back to extension
        file_type_to_check = detected_type if detected_type and detected_type != 'unknown' else extension
        
        # Check based on detected file type or extension
        if file_type_to_check in ['xlsx', 'xls', '.xlsx', '.xls'] or 'csv' in file_type_to_check:
            return "spreadsheet"
        elif file_type_to_check in ['pdf', '.pdf']:
            return "pdf_document"
        elif file_type_to_check in ['docx', 'doc', '.docx', '.doc']:
            return "word_document"
        elif file_type_to_check in ['txt', 'md', '.txt', '.md'] or file_type_to_check.startswith('txt'):
            return "text_document"
        elif file_type_to_check in ['html', '.html', '.htm']:
            return "web_document"
        elif file_type_to_check in ['json', '.json']:
            return "data_document"
        elif file_type_to_check in ['xml', '.xml']:
            return "markup_document"
        elif file_type_to_check in ['jpg', 'png', 'gif', 'bmp', '.jpg', '.jpeg', '.png', '.gif', '.bmp']:
            return "image_document"
        else:
            return "unknown"
    
    def _detect_file_type(self, document_path: Path) -> Tuple[str, float]:
        """
        Detect file type based on file signature (magic numbers).
        
        Args:
            document_path: Path to the file
            
        Returns:
            Tuple of (detected_type, confidence_score)
        """
        try:
            with open(document_path, 'rb') as f:
                header = f.read(32)  # Read first 32 bytes for signature detection
            
            # File signature mappings
            signatures = {
                # PDF
                b'%PDF-': ('pdf', 1.0),
                
                # Microsoft Office documents (ZIP-based)
                b'PK\x03\x04': self._detect_office_type(header),
                
                # Text files (check for common encodings)
                b'\xef\xbb\xbf': ('txt_utf8_bom', 0.9),  # UTF-8 BOM
                
                # Images
                b'\xff\xd8\xff': ('jpg', 1.0),
                b'\x89PNG\r\n\x1a\n': ('png', 1.0),
                b'GIF87a': ('gif', 1.0),
                b'GIF89a': ('gif', 1.0),
                b'BM': ('bmp', 1.0),
                
                # Archives
                b'PK\x03\x04': ('zip', 0.8),  # ZIP (could be Office doc)
                b'\x1f\x8b': ('gz', 1.0),
                b'Rar!\x1a\x07\x00': ('rar', 1.0),
                b'7z\xbc\xaf\x27\x1c': ('7z', 1.0),
                
                # Executables
                b'MZ': ('exe', 1.0),
                b'\x7fELF': ('elf', 1.0),
                
                # Audio/Video
                b'ID3': ('mp3', 0.9),
                b'\x00\x00\x00\x20ftypmp41': ('mp4', 1.0),
                b'\x00\x00\x00\x18ftypisom': ('mp4', 1.0),
                
                # Web formats
                b'<!DOCTYPE html': ('html', 0.9),
                b'<html': ('html', 0.8),
                b'<?xml': ('xml', 0.8),
                
                # JSON
                b'{': ('json', 0.7),  # Weak detection
                b'[': ('json', 0.6),  # Weak detection
            }
            
            # Check for exact matches first
            for signature, (file_type, confidence) in signatures.items():
                if header.startswith(signature):
                    return file_type, confidence
            
            # Check for partial matches
            for signature, (file_type, confidence) in signatures.items():
                if signature in header:
                    return file_type, confidence * 0.8  # Lower confidence for partial match
            
            # Try to detect text files by checking if content is mostly printable
            try:
                text_content = header.decode('utf-8', errors='ignore')
                printable_chars = sum(1 for c in text_content if c.isprintable() or c.isspace())
                if printable_chars / len(text_content) > 0.8:
                    return 'txt', 0.6
            except:
                pass
            
            # Default to unknown
            return 'unknown', 0.0
            
        except Exception as e:
            return 'unknown', 0.0
    
    def _detect_office_type(self, header: bytes) -> Tuple[str, float]:
        """
        Detect specific Office document type from ZIP signature.
        
        Args:
            header: First 32 bytes of the file
            
        Returns:
            Tuple of (detected_type, confidence_score)
        """
        try:
            # This is a simplified detection - in practice, you'd need to
            # examine the ZIP structure to determine the exact Office type
            if b'word/' in header or b'document.xml' in header:
                return 'docx', 0.9
            elif b'xl/' in header or b'worksheets/' in header:
                return 'xlsx', 0.9
            elif b'ppt/' in header or b'slides/' in header:
                return 'pptx', 0.9
            else:
                return 'office_document', 0.7
        except:
            return 'office_document', 0.5
    
    def _validate_extension_match(self, extension: str, detected_type: str) -> bool:
        """
        Validate if file extension matches detected file type.
        
        Args:
            extension: File extension (e.g., '.pdf')
            detected_type: Detected file type from signature
            
        Returns:
            True if extension matches type, False otherwise
        """
        if not extension or detected_type == 'unknown':
            return False
        
        # Remove leading dot from extension
        ext = extension.lstrip('.')
        
        # Mapping of detected types to expected extensions
        type_to_extensions = {
            'pdf': ['pdf'],
            'docx': ['docx'],
            'xlsx': ['xlsx'],
            'pptx': ['pptx'],
            'office_document': ['docx', 'xlsx', 'pptx', 'doc', 'xls', 'ppt'],
            'txt': ['txt', 'md', 'rst', 'log', 'ini', 'cfg', 'conf'],
            'txt_utf8_bom': ['txt', 'md', 'rst'],
            'html': ['html', 'htm'],
            'xml': ['xml'],
            'json': ['json'],
            'jpg': ['jpg', 'jpeg'],
            'png': ['png'],
            'gif': ['gif'],
            'bmp': ['bmp'],
            'zip': ['zip'],
            'gz': ['gz'],
            'rar': ['rar'],
            '7z': ['7z'],
            'exe': ['exe'],
            'elf': ['elf', 'bin'],
            'mp3': ['mp3'],
            'mp4': ['mp4'],
        }
        
        expected_extensions = type_to_extensions.get(detected_type, [])
        return ext in expected_extensions
    
    def _get_detected_mime_type(self, detected_type: str) -> str:
        """
        Get MIME type based on detected file type.
        
        Args:
            detected_type: Detected file type from signature
            
        Returns:
            MIME type string
        """
        mime_mapping = {
            'pdf': 'application/pdf',
            'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            'pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
            'office_document': 'application/vnd.openxmlformats-officedocument',
            'txt': 'text/plain',
            'txt_utf8_bom': 'text/plain; charset=utf-8',
            'html': 'text/html',
            'xml': 'application/xml',
            'json': 'application/json',
            'jpg': 'image/jpeg',
            'png': 'image/png',
            'gif': 'image/gif',
            'bmp': 'image/bmp',
            'zip': 'application/zip',
            'gz': 'application/gzip',
            'rar': 'application/vnd.rar',
            '7z': 'application/x-7z-compressed',
            'exe': 'application/x-msdownload',
            'elf': 'application/x-executable',
            'mp3': 'audio/mpeg',
            'mp4': 'video/mp4',
        }
        
        return mime_mapping.get(detected_type, 'application/octet-stream')
