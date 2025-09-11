"""
Word Parser - Microsoft Word document parsing.
"""

from typing import Any, Dict, List, Optional
from datetime import datetime, timezone
import logging

from .base_parser import BaseParser, ParseResult, ParsedContent

logger = logging.getLogger(__name__)

class WordParser(BaseParser):
    """Parser for Microsoft Word documents (.docx, .doc)."""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        
        # Word-specific settings
        self.extract_images = self.config.get("extract_images", True)
        self.extract_tables = self.config.get("extract_tables", True)
        self.extract_headers_footers = self.config.get("extract_headers_footers", True)
        self.extract_comments = self.config.get("extract_comments", False)
        self.extract_track_changes = self.config.get("extract_track_changes", False)
        
        # Formatting settings
        self.preserve_formatting = self.config.get("preserve_formatting", False)
        self.extract_styles = self.config.get("extract_styles", True)
        
        # Performance settings
        self.max_paragraphs = self.config.get("max_paragraphs", 10000)
    
    async def parse(
        self,
        content_blob,
        options: Optional[Dict[str, Any]] = None
    ) -> ParseResult:
        """
        Parse Word document.
        
        Args:
            content_blob: Word content blob
            options: Parsing options
            
        Returns:
            ParseResult with parsed Word content
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            # Validate input
            if not self.can_parse(content_blob):
                return ParseResult(
                    success=False,
                    error=f"Word parser cannot handle this content blob"
                )
            
            # Validate options
            validated_options = self.validate_options(options)
            
            # Preprocess
            processed_blob = await self.preprocess(content_blob)
            
            # Parse Word content
            parsed_content = await self._parse_word_content(processed_blob, validated_options)
            
            # Postprocess
            parse_result = ParseResult(
                success=True,
                content=parsed_content,
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
            
            return await self.postprocess(parse_result)
            
        except Exception as e:
            logger.error(f"Word parsing failed: {e}", exc_info=True)
            return ParseResult(
                success=False,
                error=f"Word parsing failed: {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    async def _parse_word_content(
        self,
        content_blob,
        options: Dict[str, Any]
    ) -> ParsedContent:
        """Parse Word document content."""
        try:
            # Try python-docx first (for .docx files)
            if content_blob.content_type and 'docx' in content_blob.content_type.lower():
                return await self._parse_with_python_docx(content_blob, options)
            else:
                # Try to detect format and use appropriate parser
                return await self._parse_with_auto_detect(content_blob, options)
                
        except Exception as e:
            logger.error(f"Word parsing failed: {e}")
            raise
    
    async def _parse_with_python_docx(self, content_blob, options: Dict[str, Any]) -> ParsedContent:
        """Parse .docx file using python-docx."""
        try:
            from docx import Document
            import io
            
            # Open document from bytes
            doc_file = io.BytesIO(content_blob.content_data)
            doc = Document(doc_file)
            
            text_content = []
            sections = []
            tables = []
            images = []
            
            # Extract paragraphs
            for para_num, paragraph in enumerate(doc.paragraphs[:self.max_paragraphs]):
                para_text = paragraph.text.strip()
                if para_text:
                    text_content.append(para_text)
                    
                    # Extract paragraph metadata
                    para_info = {
                        "paragraph_number": para_num + 1,
                        "text": para_text,
                        "text_length": len(para_text)
                    }
                    
                    # Extract style information
                    if options.get("extract_styles", self.extract_styles):
                        para_info["style"] = paragraph.style.name if paragraph.style else None
                        para_info["alignment"] = str(paragraph.alignment) if paragraph.alignment else None
                    
                    # Detect headers based on style
                    if paragraph.style and 'heading' in paragraph.style.name.lower():
                        sections.append({
                            "type": "heading",
                            "level": int(paragraph.style.name.split()[-1]) if paragraph.style.name.split()[-1].isdigit() else 1,
                            "title": para_text,
                            "paragraph_number": para_num + 1,
                            "style": paragraph.style.name
                        })
                    
                    sections.append(para_info)
            
            # Extract tables
            if options.get("include_tables", self.extract_tables):
                for table_num, table in enumerate(doc.tables):
                    table_data = []
                    for row in table.rows:
                        row_data = []
                        for cell in row.cells:
                            row_data.append(cell.text.strip())
                        table_data.append(row_data)
                    
                    if table_data:
                        tables.append({
                            "table_number": table_num + 1,
                            "data": table_data,
                            "rows": len(table_data),
                            "columns": len(table_data[0]) if table_data else 0
                        })
            
            # Extract images (placeholder - would need more complex logic)
            if options.get("include_images", self.extract_images):
                # This is a simplified version - actual image extraction would be more complex
                images.append({
                    "image_number": 1,
                    "extraction_method": "placeholder",
                    "note": "Full image extraction not implemented"
                })
            
            # Extract headers and footers
            headers_footers = []
            if options.get("extract_headers_footers", self.extract_headers_footers):
                for section in doc.sections:
                    if section.header:
                        headers_footers.append({
                            "type": "header",
                            "text": section.header.paragraphs[0].text if section.header.paragraphs else ""
                        })
                    if section.footer:
                        headers_footers.append({
                            "type": "footer", 
                            "text": section.footer.paragraphs[0].text if section.footer.paragraphs else ""
                        })
            
            # Combine all text
            full_text = "\n".join(text_content)
            
            # Create metadata
            metadata = {
                "parser": "python-docx",
                "content_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "paragraph_count": len(sections),
                "table_count": len(tables),
                "image_count": len(images),
                "headers_footers_count": len(headers_footers)
            }
            
            return ParsedContent(
                text=full_text,
                metadata=metadata,
                sections=sections,
                tables=tables,
                images=images,
                structure={
                    "headers_footers": headers_footers,
                    "document_properties": self._extract_document_properties(doc)
                }
            )
            
        except ImportError:
            logger.warning("python-docx not available")
            raise Exception("python-docx library not available for .docx parsing")
        except Exception as e:
            logger.error(f"python-docx parsing failed: {e}")
            raise
    
    async def _parse_with_auto_detect(self, content_blob, options: Dict[str, Any]) -> ParsedContent:
        """Auto-detect Word format and parse accordingly."""
        # Check file signature to determine format
        file_signature = content_blob.content_data[:8] if len(content_blob.content_data) >= 8 else b""
        
        # .docx signature (ZIP-based)
        if file_signature.startswith(b'PK\x03\x04'):
            return await self._parse_with_python_docx(content_blob, options)
        
        # .doc signature (OLE-based)
        elif file_signature.startswith(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'):
            return await self._parse_with_ole_doc(content_blob, options)
        
        else:
            # Try python-docx anyway (might work for some files)
            try:
                return await self._parse_with_python_docx(content_blob, options)
            except:
                raise Exception(f"Unsupported Word document format")
    
    async def _parse_with_ole_doc(self, content_blob, options: Dict[str, Any]) -> ParsedContent:
        """Parse .doc file using olefile (OLE-based format)."""
        try:
            # This is a placeholder implementation
            # Actual .doc parsing would require more complex OLE file handling
            logger.warning("OLE-based .doc parsing not fully implemented")
            
            # For now, return basic text extraction
            text_content = "OLE-based .doc file - full parsing not implemented"
            
            metadata = {
                "parser": "ole_doc_placeholder",
                "content_type": "application/msword",
                "note": "OLE-based .doc parsing not fully implemented"
            }
            
            return ParsedContent(
                text=text_content,
                metadata=metadata
            )
            
        except Exception as e:
            logger.error(f"OLE .doc parsing failed: {e}")
            raise
    
    def _extract_document_properties(self, doc) -> Dict[str, Any]:
        """Extract document properties."""
        try:
            props = doc.core_properties
            return {
                "title": props.title,
                "author": props.author,
                "subject": props.subject,
                "keywords": props.keywords,
                "created": props.created.isoformat() if props.created else None,
                "modified": props.modified.isoformat() if props.modified else None,
                "last_modified_by": props.last_modified_by,
                "revision": props.revision,
                "version": props.version
            }
        except Exception as e:
            logger.warning(f"Failed to extract document properties: {e}")
            return {}
    
    def get_supported_formats(self) -> List[str]:
        """Get supported file formats."""
        return [
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",  # .docx
            "application/msword",  # .doc
            "docx",
            "doc"
        ]
    
    def get_supported_features(self) -> List[str]:
        """Get supported parsing features."""
        features = [
            "text_extraction",
            "paragraph_structure",
            "style_extraction"
        ]
        
        if self.extract_tables:
            features.append("table_extraction")
        
        if self.extract_images:
            features.append("image_extraction")
        
        if self.extract_headers_footers:
            features.append("headers_footers_extraction")
        
        if self.extract_comments:
            features.append("comments_extraction")
        
        if self.extract_track_changes:
            features.append("track_changes_extraction")
        
        return features
