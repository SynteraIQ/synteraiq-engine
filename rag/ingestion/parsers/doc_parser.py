# rag/ingestion/parsers/word_parser.py
"""
Word Document Parser for DOC/DOCX files

Handles text, tables, headers, footers, comments, and tracked changes.
"""

from __future__ import annotations
import logging
import re
import json
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Union
from pathlib import Path
from datetime import datetime
import hashlib

# Import base components
from .pdf_parser import ParsedBlock, BlockType

logger = logging.getLogger(__name__)


class WordParser:
    """
    Word document parser supporting DOC and DOCX formats.

    Features:
    - Text extraction with formatting awareness
    - Table extraction with structure preservation
    - Header/footer extraction
    - Comments and tracked changes
    - Embedded images and objects
    - Style-based content classification
    - Error recovery and confidence scoring
    """

    def __init__(self,
                 extract_tables: bool = True,
                 extract_comments: bool = True,
                 extract_headers_footers: bool = True,
                 extract_styles: bool = True,
                 extract_properties: bool = True,
                 partial_extraction_on_error: bool = True,
                 min_confidence: float = 0.7):
        """
        Initialize Word parser.

        Args:
            extract_tables: Extract tables as structured data
            extract_comments: Extract document comments
            extract_headers_footers: Extract headers and footers
            extract_styles: Extract style information for classification
            extract_properties: Extract document properties/metadata
            partial_extraction_on_error: Continue extraction on element failures
            min_confidence: Minimum confidence threshold for extraction
        """
        self.extract_tables = extract_tables
        self.extract_comments = extract_comments
        self.extract_headers_footers = extract_headers_footers
        self.extract_styles = extract_styles
        self.extract_properties = extract_properties
        self.partial_extraction_on_error = partial_extraction_on_error
        self.min_confidence = min_confidence
        
        # Track extraction errors and statistics
        self.extraction_errors = []
        self.extraction_stats = {
            'total_elements': 0,
            'successful_elements': 0,
            'failed_elements': 0,
            'tables_extracted': 0,
            'paragraphs_extracted': 0
        }

        # Initialize python-docx
        try:
            import docx
            self.docx = docx
            self.docx_available = True
            logger.info("python-docx initialized successfully")
        except ImportError:
            self.docx_available = False
            logger.warning("python-docx not available, trying python-docx2txt")

        # Fallback to docx2txt for simple extraction
        try:
            import docx2txt
            self.docx2txt = docx2txt
            self.docx2txt_available = True
        except ImportError:
            self.docx2txt_available = False

        # For legacy .doc files
        try:
            import doc2docx
            self.doc2docx = doc2docx
            self.doc_support = True
        except ImportError:
            self.doc_support = False
            logger.warning("doc2docx not available, .doc files not supported")

        if not (self.docx_available or self.docx2txt_available):
            raise RuntimeError("No Word parsing library available. Install python-docx or docx2txt")

    def parse(self,
              file_path: Union[str, Path],
              doc_id: Optional[str] = None) -> List[ParsedBlock]:
        """
        Parse Word document and extract structured content with error recovery.

        Args:
            file_path: Path to Word document
            doc_id: Optional document identifier

        Returns:
            List of ParsedBlock objects
        """
        file_path = Path(file_path)

        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        # Reset statistics
        self.extraction_errors = []
        self.extraction_stats = {
            'total_elements': 0,
            'successful_elements': 0,
            'failed_elements': 0,
            'tables_extracted': 0,
            'paragraphs_extracted': 0
        }

        # Generate doc ID if not provided
        if doc_id is None:
            doc_id = self._generate_doc_id(file_path)

        blocks = []

        # Handle .doc files by converting to .docx first
        if file_path.suffix.lower() == '.doc':
            if not self.doc_support:
                logger.warning("Legacy .doc file detected but doc2docx not installed, trying fallback")
                if self.docx2txt_available:
                    return self._parse_with_docx2txt(file_path, doc_id)
                raise ValueError("Legacy .doc files not supported. Install doc2docx")

            try:
                # Convert .doc to .docx temporarily
                temp_docx = file_path.with_suffix('.docx')
                self.doc2docx.convert(str(file_path), str(temp_docx))
                file_path = temp_docx
            except Exception as e:
                logger.error(f"Failed to convert .doc to .docx: {e}")
                if self.docx2txt_available:
                    return self._parse_with_docx2txt(file_path, doc_id)
                raise

        # Try python-docx first for full features
        if self.docx_available:
            try:
                blocks = self._parse_with_python_docx(file_path, doc_id)
            except Exception as e:
                logger.error(f"python-docx parsing failed: {e}")
                self.extraction_errors.append(f"Main parser error: {str(e)}")
                
                # Fallback to simple extraction if available
                if self.docx2txt_available and self.partial_extraction_on_error:
                    logger.info("Falling back to docx2txt")
                    blocks = self._parse_with_docx2txt(file_path, doc_id)
                else:
                    raise
        # Use simple extraction
        elif self.docx2txt_available:
            blocks = self._parse_with_docx2txt(file_path, doc_id)

        # Add extraction statistics to metadata
        if blocks and self.extraction_stats['total_elements'] > 0:
            stats_block = ParsedBlock(
                type=BlockType.METADATA,
                content=json.dumps(self.extraction_stats, indent=2),
                metadata={
                    "doc_id": doc_id,
                    "extraction_stats": self.extraction_stats,
                    "extraction_errors": self.extraction_errors[:10],  # Limit errors
                    "success_rate": self.extraction_stats['successful_elements'] / 
                                  self.extraction_stats['total_elements'] if 
                                  self.extraction_stats['total_elements'] > 0 else 0
                }
            )
            blocks.insert(0, stats_block)

        return blocks

    def _parse_with_python_docx(self, file_path: Path, doc_id: str) -> List[ParsedBlock]:
        """Parse using python-docx for full feature extraction with error recovery"""
        blocks = []
        
        try:
            doc = self.docx.Document(str(file_path))
        except Exception as e:
            logger.error(f"Failed to open document: {e}")
            raise

        # Extract document properties with error recovery
        if self.extract_properties:
            try:
                properties = self._extract_properties(doc)
                if properties:
                    blocks.append(ParsedBlock(
                        type=BlockType.METADATA,
                        content=json.dumps(properties, indent=2, default=str),
                        confidence=1.0,
                        metadata={
                            "doc_id": doc_id,
                            "source": str(file_path),
                            "properties": properties
                        }
                    ))
                    self.extraction_stats['successful_elements'] += 1
            except Exception as e:
                logger.warning(f"Failed to extract properties: {e}")
                self.extraction_errors.append(f"Properties extraction: {str(e)}")
                self.extraction_stats['failed_elements'] += 1

        # Extract headers/footers with error recovery
        if self.extract_headers_footers:
            try:
                for section_idx, section in enumerate(doc.sections):
                    try:
                        header_text = section.header.paragraphs[0].text if section.header.paragraphs else ""
                        if header_text.strip():
                            blocks.append(ParsedBlock(
                                type=BlockType.HEADER,
                                content=header_text,
                                confidence=0.95,
                                metadata={
                                    "doc_id": doc_id, 
                                    "source": str(file_path),
                                    "section_index": section_idx
                                }
                            ))
                            self.extraction_stats['successful_elements'] += 1

                        footer_text = section.footer.paragraphs[0].text if section.footer.paragraphs else ""
                        if footer_text.strip():
                            blocks.append(ParsedBlock(
                                type=BlockType.FOOTER,
                                content=footer_text,
                                confidence=0.95,
                                metadata={
                                    "doc_id": doc_id, 
                                    "source": str(file_path),
                                    "section_index": section_idx
                                }
                            ))
                            self.extraction_stats['successful_elements'] += 1
                    except Exception as e:
                        logger.warning(f"Failed to extract header/footer from section {section_idx}: {e}")
                        self.extraction_errors.append(f"Section {section_idx}: {str(e)}")
                        self.extraction_stats['failed_elements'] += 1
                        if not self.partial_extraction_on_error:
                            raise
            except Exception as e:
                logger.warning(f"Failed to process sections: {e}")
                self.extraction_errors.append(f"Sections processing: {str(e)}")

        # Process document body with error recovery
        element_count = 0
        for element in self._iter_block_items(doc):
            element_count += 1
            self.extraction_stats['total_elements'] += 1
            
            try:
                if isinstance(element, self.docx.text.paragraph.Paragraph):
                    # Process paragraph
                    para_block = self._process_paragraph(element, doc_id, file_path)
                    if para_block and para_block.confidence >= self.min_confidence:
                        blocks.append(para_block)
                        self.extraction_stats['successful_elements'] += 1
                        self.extraction_stats['paragraphs_extracted'] += 1

                elif isinstance(element, self.docx.table.Table) and self.extract_tables:
                    # Process table
                    table_block = self._process_table(element, doc_id, file_path)
                    if table_block:
                        blocks.append(table_block)
                        self.extraction_stats['successful_elements'] += 1
                        self.extraction_stats['tables_extracted'] += 1
                        
            except Exception as e:
                logger.warning(f"Failed to process element {element_count}: {e}")
                self.extraction_errors.append(f"Element {element_count}: {str(e)[:100]}")
                self.extraction_stats['failed_elements'] += 1
                
                if not self.partial_extraction_on_error:
                    raise
                continue

        # Extract comments with error recovery
        if self.extract_comments:
            try:
                comments = self._extract_comments(doc)
                for comment in comments:
                    blocks.append(ParsedBlock(
                        type=BlockType.TEXT,
                        content=comment['text'],
                        confidence=0.9,
                        metadata={
                            "doc_id": doc_id,
                            "source": str(file_path),
                            "comment_author": comment.get('author'),
                            "comment_date": comment.get('date'),
                            "is_comment": True
                        }
                    ))
                    self.extraction_stats['successful_elements'] += 1
            except Exception as e:
                logger.warning(f"Failed to extract comments: {e}")
                self.extraction_errors.append(f"Comments extraction: {str(e)}")
                self.extraction_stats['failed_elements'] += 1

        return blocks

    def _process_paragraph(self, paragraph, doc_id: str, file_path: Path) -> Optional[ParsedBlock]:
        """Process a paragraph element with confidence scoring"""
        text = paragraph.text.strip()
        if not text:
            return None

        # Determine block type and confidence based on style
        block_type = BlockType.TEXT
        confidence = 0.8  # Base confidence
        
        # Increase confidence if we have style information
        if self.extract_styles and paragraph.style:
            style_name = paragraph.style.name.lower() if paragraph.style.name else ""
            confidence = 0.95  # Higher confidence with style info

            if 'heading' in style_name or 'title' in style_name:
                block_type = BlockType.HEADER
                confidence = 1.0  # Very confident about headers
            elif any(text.startswith(marker) for marker in ['•', '◦', '▪', '▫', '-', '*']):
                block_type = BlockType.LIST
                confidence = 0.9
            elif 'code' in style_name:
                block_type = BlockType.CODE
                confidence = 0.95

        # Check for list formatting (high confidence)
        if paragraph._element.xpath('.//w:numPr'):
            block_type = BlockType.LIST
            confidence = 0.95

        # Additional confidence adjustments
        if len(text) < 10:  # Very short text, lower confidence
            confidence *= 0.9
        
        # Check for financial content (increases confidence for financial docs)
        if self._contains_financial_content(text):
            confidence = min(1.0, confidence * 1.1)

        return ParsedBlock(
            type=block_type,
            content=text,
            confidence=confidence,
            metadata={
                "doc_id": doc_id,
                "source": str(file_path),
                "style": paragraph.style.name if paragraph.style else None,
                "alignment": str(paragraph.alignment) if paragraph.alignment else None,
                "char_count": len(text),
                "word_count": len(text.split())
            }
        )

    def _process_table(self, table, doc_id: str, file_path: Path) -> Optional[ParsedBlock]:
        """Process a table element with confidence scoring"""
        table_data = []

        for row in table.rows:
            row_data = []
            for cell in row.cells:
                cell_text = cell.text.strip()
                row_data.append(cell_text)
            table_data.append(row_data)

        if not table_data:
            return None

        # Convert to CSV format
        csv_content = self._table_to_csv(table_data)

        # Convert to JSON format
        json_content = self._table_to_json(table_data)

        # Detect if it's a financial table
        is_financial = self._is_financial_table(table_data)
        
        # Calculate confidence based on table structure
        confidence = 0.85  # Base confidence for tables
        
        # Well-structured tables have higher confidence
        if len(table_data) > 1 and len(table_data[0]) > 1:
            confidence = 0.95
            
        # Financial tables get even higher confidence
        if is_financial:
            confidence = min(1.0, confidence * 1.05)
            
        # Very small tables might be less reliable
        if len(table_data) < 3 or len(table_data[0]) < 2:
            confidence *= 0.9

        return ParsedBlock(
            type=BlockType.TABLE if not is_financial else BlockType.FINANCIAL_TABLE,
            content=csv_content,
            confidence=confidence,
            metadata={
                "doc_id": doc_id,
                "source": str(file_path),
                "format": "csv",
                "json": json_content,
                "rows": len(table_data),
                "cols": len(table_data[0]) if table_data else 0,
                "is_financial": is_financial,
                "table_quality": "high" if confidence > 0.9 else "medium"
            }
        )

    def _iter_block_items(self, document):
        """
        Iterate through block items (paragraphs and tables) in document order.
        """
        from docx.document import Document
        from docx.oxml.table import CT_Tbl
        from docx.oxml.text.paragraph import CT_P
        from docx.table import Table
        from docx.text.paragraph import Paragraph

        def iter_block_items(parent):
            if isinstance(parent, Document):
                parent_elm = parent.element.body
            else:
                parent_elm = parent._element

            for child in parent_elm.iterchildren():
                if isinstance(child, CT_P):
                    yield Paragraph(child, parent)
                elif isinstance(child, CT_Tbl):
                    yield Table(child, parent)

        return iter_block_items(document)

    def _extract_properties(self, doc) -> Dict[str, Any]:
        """Extract document properties/metadata"""
        properties = {}

        try:
            core_props = doc.core_properties

            properties = {
                "title": core_props.title,
                "author": core_props.author,
                "subject": core_props.subject,
                "keywords": core_props.keywords,
                "created": core_props.created.isoformat() if core_props.created else None,
                "modified": core_props.modified.isoformat() if core_props.modified else None,
                "last_modified_by": core_props.last_modified_by,
                "revision": core_props.revision,
                "category": core_props.category,
                "comments": core_props.comments
            }
        except Exception as e:
            logger.warning(f"Failed to extract properties: {e}")

        return {k: v for k, v in properties.items() if v}

    def _extract_comments(self, doc) -> List[Dict[str, Any]]:
        """Extract comments from document"""
        comments = []

        # This is a simplified version - full comment extraction requires XML parsing
        # For production, you'd parse the document XML to extract comments

        return comments

    def _parse_with_docx2txt(self, file_path: Path, doc_id: str) -> List[ParsedBlock]:
        """Fallback parser using docx2txt with basic confidence"""
        blocks = []

        # Extract text
        text = self.docx2txt.process(str(file_path))

        if text:
            # Split into paragraphs
            paragraphs = text.split('\n\n')

            for para in paragraphs:
                if para.strip():
                    block_type = self._detect_block_type(para)
                    
                    # Lower confidence for fallback parser
                    confidence = 0.7
                    if block_type == BlockType.HEADER:
                        confidence = 0.8
                    elif self._contains_financial_content(para):
                        confidence = 0.75
                    
                    blocks.append(ParsedBlock(
                        type=block_type,
                        content=para.strip(),
                        confidence=confidence,
                        metadata={
                            "doc_id": doc_id,
                            "source": str(file_path),
                            "parser": "docx2txt",
                            "extraction_method": "fallback"
                        }
                    ))
                    self.extraction_stats['paragraphs_extracted'] += 1

        return blocks

    def _detect_block_type(self, text: str) -> BlockType:
        """Detect block type from text content"""
        text_lower = text.lower().strip()

        # Check for headers
        if len(text) < 100 and text.isupper():
            return BlockType.HEADER

        # Check for lists
        if any(text.startswith(marker) for marker in ['•', '◦', '▪', '-', '*', '1.', '2.']):
            return BlockType.LIST

        # Check for code
        if any(keyword in text for keyword in ['def ', 'class ', 'function ', 'import ', 'return ']):
            return BlockType.CODE

        return BlockType.TEXT

    def _table_to_csv(self, table_data: List[List[str]]) -> str:
        """Convert table data to CSV format"""
        import csv
        import io

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerows(table_data)
        return output.getvalue()

    def _table_to_json(self, table_data: List[List[str]]) -> str:
        """Convert table data to JSON format"""
        if not table_data or len(table_data) < 2:
            return json.dumps(table_data)

        # Use first row as headers
        headers = table_data[0]
        rows = []

        for row in table_data[1:]:
            row_dict = {}
            for i, cell in enumerate(row):
                if i < len(headers):
                    row_dict[headers[i]] = cell
            rows.append(row_dict)

        return json.dumps(rows)

    def _is_financial_table(self, table_data: List[List[str]]) -> bool:
        """Check if table contains financial data"""
        financial_keywords = ['amount', 'cost', 'price', 'total', 'budget', 'revenue', '$', '€']

        # Check headers and cells
        flat_text = ' '.join(str(cell) for row in table_data for cell in row).lower()

        keyword_count = sum(1 for kw in financial_keywords if kw in flat_text)
        return keyword_count >= 2

    def _contains_financial_content(self, text: str) -> bool:
        """Check if text contains financial indicators"""
        financial_indicators = [
            '$', '€', '£', '¥', 'USD', 'EUR', 'GBP',
            'budget', 'cost', 'expense', 'revenue', 'profit',
            'capex', 'opex', 'roi', 'npv', 'irr',
            'total', 'amount', 'price', 'investment'
        ]
        
        text_lower = text.lower()
        return any(indicator.lower() in text_lower for indicator in financial_indicators)
    
    def _generate_doc_id(self, file_path: Path) -> str:
        """Generate unique document ID"""
        import uuid
        return f"word_{file_path.stem}_{uuid.uuid4().hex[:8]}"


# Example usage
if __name__ == "__main__":
    # Configure logging
    logging.basicConfig(level=logging.INFO)
    
    # Initialize parser with MVP configuration
    parser = WordParser(
        extract_tables=True,
        extract_comments=False,  # Not fully implemented
        extract_headers_footers=True,
        extract_styles=True,
        extract_properties=True,
        partial_extraction_on_error=True,
        min_confidence=0.7
    )
    
    # Example: Parse a Word document
    test_file = Path("sample_capex.docx")
    if test_file.exists():
        try:
            blocks = parser.parse(test_file)
            
            print(f"✅ Extracted {len(blocks)} blocks")
            print(f"📊 Statistics:")
            print(f"  - Total elements: {parser.extraction_stats['total_elements']}")
            print(f"  - Successful: {parser.extraction_stats['successful_elements']}")
            print(f"  - Failed: {parser.extraction_stats['failed_elements']}")
            print(f"  - Tables: {parser.extraction_stats['tables_extracted']}")
            print(f"  - Paragraphs: {parser.extraction_stats['paragraphs_extracted']}")
            
            if parser.extraction_errors:
                print(f"\n⚠️ Extraction errors: {len(parser.extraction_errors)}")
                for error in parser.extraction_errors[:3]:
                    print(f"  - {error}")
            
            # Show sample blocks
            print("\n📝 Sample blocks:")
            for i, block in enumerate(blocks[:5]):
                print(f"\n{i+1}. Type: {block.type.value}")
                print(f"   Confidence: {block.confidence:.2f}")
                print(f"   Content: {block.content[:100]}...")
                if block.metadata.get('is_financial'):
                    print(f"   💰 Financial content detected")
                    
            # Filter high-confidence blocks
            high_confidence_blocks = [b for b in blocks if b.confidence >= 0.9]
            print(f"\n🎯 High confidence blocks: {len(high_confidence_blocks)}/{len(blocks)}")
            
        except Exception as e:
            print(f"❌ Error parsing document: {e}")
            if parser.extraction_errors:
                print("Extraction errors:")
                for error in parser.extraction_errors:
                    print(f"  - {error}")
    else:
        print(f"File not found: {test_file}")
