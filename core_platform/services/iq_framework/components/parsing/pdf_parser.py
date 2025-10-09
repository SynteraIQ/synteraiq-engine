"""
PDF Parser - PDF document parsing with text and layout extraction.
"""

from typing import Any, Dict, List, Optional
from datetime import datetime, timezone
import logging

from .base_parser import BaseParser, ParseResult, ParsedContent

logger = logging.getLogger(__name__)

class PDFParser(BaseParser):
    """PDF document parser with advanced text and layout extraction."""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        
        # PDF-specific settings
        self.extract_images = self.config.get("extract_images", True)
        self.extract_tables = self.config.get("extract_tables", True)
        self.use_ocr = self.config.get("use_ocr", False)
        self.ocr_language = self.config.get("ocr_language", "eng")
        
        # Layout analysis settings
        self.detect_headers = self.config.get("detect_headers", True)
        self.detect_footers = self.config.get("detect_footers", True)
        self.detect_columns = self.config.get("detect_columns", True)
        
        # Performance settings
        self.max_pages = self.config.get("max_pages", 1000)
        self.dpi = self.config.get("dpi", 150)
    
    async def parse(
        self,
        content_blob,
        options: Optional[Dict[str, Any]] = None
    ) -> ParseResult:
        """
        Parse PDF document.
        
        Args:
            content_blob: PDF content blob
            options: Parsing options
            
        Returns:
            ParseResult with parsed PDF content
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            # Validate input
            if not self.can_parse(content_blob):
                return ParseResult(
                    success=False,
                    error=f"PDF parser cannot handle this content blob"
                )
            
            # Validate options
            validated_options = self.validate_options(options)
            
            # Preprocess
            processed_blob = await self.preprocess(content_blob)
            
            # Parse PDF content
            parsed_content = await self._parse_pdf_content(processed_blob, validated_options)
            
            # Postprocess
            parse_result = ParseResult(
                success=True,
                content=parsed_content,
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
            
            return await self.postprocess(parse_result)
            
        except Exception as e:
            logger.error(f"PDF parsing failed: {e}", exc_info=True)
            return ParseResult(
                success=False,
                error=f"PDF parsing failed: {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    async def _parse_pdf_content(
        self,
        content_blob,
        options: Dict[str, Any]
    ) -> ParsedContent:
        """Parse PDF content using PyMuPDF (fitz)."""
        # Use PyMuPDF - if it's not installed, fail fast
        # Import errors should not be caught - they indicate missing dependencies
        return await self._parse_with_pymupdf(content_blob, options)
    
    async def _parse_with_pymupdf(self, content_blob, options: Dict[str, Any]) -> ParsedContent:
        """Parse PDF using PyMuPDF (fitz)."""
        try:
            import fitz  # PyMuPDF
            
            # Validate content is not empty
            if not content_blob.content_data or len(content_blob.content_data) == 0:
                raise ValueError("Cannot read an empty file")
            
            # Open PDF from bytes
            pdf_document = fitz.open(stream=content_blob.content_data, filetype="pdf")
            
            text_content = []
            pages = []
            sections = []
            tables = []
            images = []
            
            # Track text position for page mapping
            current_text_position = 0
            
            # Process each page
            for page_num in range(min(pdf_document.page_count, self.max_pages)):
                page = pdf_document[page_num]
                
                # Extract text
                page_text = page.get_text()
                text_content.append(page_text)
                
                # Calculate text positions for this page
                text_start_pos = current_text_position
                text_end_pos = current_text_position + len(page_text)
                
                # Create page structure with position mapping
                page_info = {
                    "page_number": page_num + 1,
                    "text": page_text,
                    "text_length": len(page_text),
                    "text_start_pos": text_start_pos,
                    "text_end_pos": text_end_pos,
                    "width": page.rect.width,
                    "height": page.rect.height
                }
                
                # Update current position for next page
                current_text_position = text_end_pos + 2  # +2 for "\n\n" separator
                
                # Extract text blocks for structure analysis
                if options.get("include_structure", True):
                    page_dict = page.get_text("dict")
                    blocks = page_dict.get("blocks", []) if isinstance(page_dict, dict) else []
                    page_info["blocks"] = blocks
                    
                    # Create ONE section per page containing all text (not separate blocks)
                    # This preserves all text for the page as a single unified section
                    if page_text.strip():  # Only if page has text
                        page_section = {
                            "page_number": page_num + 1,
                            "text": page_text.strip(),
                            "is_header": False,
                            "is_page_section": True,  # Mark as unified page section
                            "text_length": len(page_text.strip())
                        }
                        sections.append(page_section)
                
                # Extract tables if requested
                if options.get("include_tables", self.extract_tables):
                    page_tables = await self._extract_tables_from_page(page, page_num + 1)
                    tables.extend(page_tables)
                
                # Extract images if requested
                if options.get("include_images", self.extract_images):
                    page_images = await self._extract_images_from_page(page, page_num + 1)
                    images.extend(page_images)
                
                pages.append(page_info)
            
            pdf_document.close()
            
            # Combine all text
            full_text = "\n\n".join(text_content)
            
            # Create metadata
            metadata = {
                "parser": "pymupdf",
                "total_pages": len(pages),
                "extraction_method": "text_extraction"
            }
            
            return ParsedContent(
                text=full_text,
                metadata=metadata,
                pages=pages,
                sections=sections,
                tables=tables,
                images=images
            )
            
        except Exception as e:
            logger.error(f"PyMuPDF parsing failed: {e}")
            raise
    
    async def _parse_with_pdfplumber(self, content_blob, options: Dict[str, Any]) -> ParsedContent:
        """Parse PDF using pdfplumber."""
        try:
            import pdfplumber
            import io
            
            # Validate content is not empty
            if not content_blob.content_data or len(content_blob.content_data) == 0:
                raise ValueError("Cannot read an empty file")
            
            # Open PDF from bytes
            pdf_file = io.BytesIO(content_blob.content_data)
            
            text_content = []
            pages = []
            sections = []
            tables = []
            
            # Track text position for page mapping
            current_text_position = 0
            
            with pdfplumber.open(pdf_file) as pdf:
                for page_num, page in enumerate(pdf.pages[:self.max_pages]):
                    # Extract text
                    page_text = page.extract_text() or ""
                    text_content.append(page_text)
                    
                    # Calculate text positions for this page
                    text_start_pos = current_text_position
                    text_end_pos = current_text_position + len(page_text)
                    
                    # Create page structure with position mapping
                    page_info = {
                        "page_number": page_num + 1,
                        "text": page_text,
                        "text_length": len(page_text),
                        "text_start_pos": text_start_pos,
                        "text_end_pos": text_end_pos,
                        "width": page.width,
                        "height": page.height
                    }
                    
                    # Update current position for next page
                    current_text_position = text_end_pos + 2  # +2 for "\n\n" separator
                    
                    # Extract tables
                    if options.get("include_tables", self.extract_tables):
                        page_tables = page.extract_tables()
                        for table_num, table in enumerate(page_tables):
                            if table:
                                tables.append({
                                    "page_number": page_num + 1,
                                    "table_number": table_num + 1,
                                    "data": table,
                                    "rows": len(table),
                                    "columns": len(table[0]) if table else 0
                                })
                    
                    pages.append(page_info)
            
            # Combine all text
            full_text = "\n\n".join(text_content)
            
            # Create metadata
            metadata = {
                "parser": "pdfplumber",
                "total_pages": len(pages),
                "extraction_method": "text_extraction"
            }
            
            return ParsedContent(
                text=full_text,
                metadata=metadata,
                pages=pages,
                sections=sections,
                tables=tables
            )
            
        except Exception as e:
            logger.error(f"pdfplumber parsing failed: {e}")
            raise
    
    async def _parse_with_pypdf(self, content_blob, options: Dict[str, Any]) -> ParsedContent:
        """Parse PDF using PyPDF2 (fallback)."""
        try:
            import PyPDF2
            import io
            
            # Validate content is not empty
            if not content_blob.content_data or len(content_blob.content_data) == 0:
                raise ValueError("Cannot read an empty file")
            
            # Open PDF from bytes
            pdf_file = io.BytesIO(content_blob.content_data)
            pdf_reader = PyPDF2.PdfReader(pdf_file)
            
            text_content = []
            pages = []
            
            # Process each page
            for page_num in range(min(len(pdf_reader.pages), self.max_pages)):
                page = pdf_reader.pages[page_num]
                
                # Extract text
                page_text = page.extract_text()
                text_content.append(page_text)
                
                # Create page structure
                page_info = {
                    "page_number": page_num + 1,
                    "text": page_text,
                    "text_length": len(page_text)
                }
                
                pages.append(page_info)
            
            # Combine all text
            full_text = "\n\n".join(text_content)
            
            # Create metadata
            metadata = {
                "parser": "PyPDF2",
                "total_pages": len(pages),
                "extraction_method": "text_extraction"
            }
            
            return ParsedContent(
                text=full_text,
                metadata=metadata,
                pages=pages
            )
            
        except Exception as e:
            logger.error(f"pypdf parsing failed: {e}")
            raise
    
    def _extract_sections_from_blocks(self, blocks: List[Dict], page_number: int) -> List[Dict[str, Any]]:
        """Extract sections from text blocks."""
        sections = []
        
        for block in blocks:
            # Skip if block is not a dict (defensive programming)
            if not isinstance(block, dict):
                continue
                
            # PyMuPDF uses type: 0 for text blocks, 1 for image blocks
            if block.get("type") == 0:  # Text block
                # Extract text from lines within the block
                lines = block.get("lines", [])
                block_text = ""
                
                for line in lines:
                    if isinstance(line, dict):
                        spans = line.get("spans", [])
                        for span in spans:
                            if isinstance(span, dict):
                                block_text += span.get("text", "") + " "
                
                text = block_text.strip()
                
                if text and len(text) > 10:  # Filter out very short text
                    # Get font info from first span if available
                    font_size = 0
                    font_name = ""
                    if lines and isinstance(lines[0], dict):
                        spans = lines[0].get("spans", [])
                        if spans and isinstance(spans[0], dict):
                            font_size = spans[0].get("size", 0)
                            font_name = spans[0].get("font", "")
                    
                    # Simple heuristic to detect headers
                    is_header = (
                        len(text) < 100 and  # Short text
                        (text.isupper() or  # All caps
                         text.endswith(":") or  # Ends with colon
                         any(keyword in text.lower() for keyword in ["chapter", "section", "part"]))
                    )
                    
                    sections.append({
                        "page_number": page_number,
                        "text": text,
                        "is_header": is_header,
                        "bbox": block.get("bbox"),
                        "font_size": font_size,
                        "font_name": font_name
                    })
        
        return sections
    
    async def _extract_tables_from_page(self, page, page_number: int) -> List[Dict[str, Any]]:
        """Extract tables from a PDF page."""
        tables = []
        
        try:
            # This is a placeholder - actual table extraction would depend on the PDF library
            # and would involve more complex logic to detect table structures
            tables.append({
                "page_number": page_number,
                "table_number": 1,
                "data": [],
                "rows": 0,
                "columns": 0,
                "extraction_method": "placeholder"
            })
        except Exception as e:
            logger.warning(f"Table extraction failed for page {page_number}: {e}")
        
        return tables
    
    async def _extract_images_from_page(self, page, page_number: int) -> List[Dict[str, Any]]:
        """Extract images from a PDF page."""
        images = []
        
        try:
            # This is a placeholder - actual image extraction would depend on the PDF library
            # and would involve extracting image data and metadata
            images.append({
                "page_number": page_number,
                "image_number": 1,
                "width": 0,
                "height": 0,
                "format": "unknown",
                "extraction_method": "placeholder"
            })
        except Exception as e:
            logger.warning(f"Image extraction failed for page {page_number}: {e}")
        
        return images
    
    def get_supported_formats(self) -> List[str]:
        """Get supported file formats."""
        return ["application/pdf", "pdf"]
    
    def get_supported_features(self) -> List[str]:
        """Get supported parsing features."""
        features = [
            "text_extraction",
            "page_structure",
            "layout_analysis"
        ]
        
        if self.extract_tables:
            features.append("table_extraction")
        
        if self.extract_images:
            features.append("image_extraction")
        
        if self.use_ocr:
            features.append("ocr")
        
        return features
