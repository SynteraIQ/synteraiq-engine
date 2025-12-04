from pathlib import Path
from typing import Dict, Any, Union, List, Optional
from datetime import datetime
import tempfile
import os

import fitz

from ai_platform.core.extraction.base_extractor import BaseExtractor
from ai_platform.core.model.metadata import PDFMetadata, DocumentMetadata
from core_platform.services.iq_framework.utils.document_converter import convert_doc_to_pdf_for_processing, cleanup_temp_file

class PdfExtractor(BaseExtractor):
    """
    Extracts text from PDF files (fitz).
    """
    
    def __init__(self):
        # Load supported extensions from centralized configuration
        supported_extensions = BaseExtractor.load_supported_extensions("pdf_extractor")
        super().__init__(supported_extensions)
    
    def extract_text(self, document: Union[str, Path], metadata: DocumentMetadata = None) -> str:
        """
        Extracts text from a PDF file or DOCX file (converted to PDF).
        
        Args:
            document: Path to the PDF or DOCX file
            metadata: Document metadata containing file type information (optional)
            
        Returns:
            Extracted text content
            
        Raises:
            FileNotFoundError: If the document doesn't exist
            Exception: If PDF processing fails
        """
        document_path = Path(document) if isinstance(document, str) else document

        if not document_path.exists():
            raise FileNotFoundError(f"Document not found: {document_path}")
        
        pdf_path = str(document_path)
        is_temporary = False
        
        try:
            # If metadata is provided and detected file type is DOCX, convert to PDF first
            if metadata and metadata.file_info.detected_file_type == "docx":
                pdf_path, is_temporary = convert_doc_to_pdf_for_processing(str(document_path))
                if not pdf_path:
                    raise Exception(f"Failed to convert DOCX file {document_path} to PDF")

            with fitz.open(pdf_path) as doc:
                if doc.page_count == 0:
                    return ""
                
                # Extract text from all pages
                text_parts = []
                for page_num in range(doc.page_count):
                    page = doc[page_num]
                    page_text = page.get_text()
                    if page_text.strip():  # Only add non-empty pages
                        text_parts.append(page_text)
                
                return "\n".join(text_parts)
                
        except Exception as e:
            raise Exception(f"Error extracting text from PDF {document_path}: {str(e)}")
        finally:
            # Clean up temporary PDF file if it was created
            if is_temporary and pdf_path and os.path.exists(pdf_path):
                cleanup_temp_file(pdf_path, is_temporary)

    def extract_pages(self, document: Union[str, Path], metadata: DocumentMetadata) -> List[str]:
        """
        Extracts individual pages from a PDF file or DOCX file (converted to PDF).

        Args:
            document: The path to the PDF or DOCX file.
            metadata: Document metadata containing file type information.

        Returns:
            A list of text content from each page of the PDF file.
            
        Raises:
            FileNotFoundError: If the document doesn't exist
            Exception: If PDF processing fails
        """
        document_path = Path(document) if isinstance(document, str) else document

        if not document_path.exists():
            raise FileNotFoundError(f"Document not found: {document_path}")
        
        pdf_path = str(document_path)
        is_temporary = False
        
        try:
            # If detected file type is DOCX, convert to PDF first
            if metadata.file_info.detected_file_type == "docx":
                pdf_path, is_temporary = convert_doc_to_pdf_for_processing(str(document_path))
                if not pdf_path:
                    raise Exception(f"Failed to convert DOCX file {document_path} to PDF")

            with fitz.open(pdf_path) as doc:
                pages = []
                for page_num in range(doc.page_count):
                    page = doc[page_num]
                    page_text = page.get_text()
                    pages.append(page_text)
                
                return pages

        except Exception as e:
            raise Exception(f"Error extracting pages from {document_path}: {str(e)}")
        finally:
            # Clean up temporary PDF file if it was created
            if is_temporary and pdf_path and os.path.exists(pdf_path):
                cleanup_temp_file(pdf_path, is_temporary)

    def extract_metadata(self, document: Union[str, Path], metadata: DocumentMetadata = None) -> PDFMetadata:
        """
        Extracts metadata from a PDF file or DOCX file (converted to PDF).

        Args:
            document: The path to the PDF or DOCX file.
            metadata: Document metadata containing file type information (optional)

        Returns:
            PDFMetadata object containing PDF metadata.
            
        Raises:
            FileNotFoundError: If the document doesn't exist
            Exception: If PDF processing fails
        """
        document_path = Path(document) if isinstance(document, str) else document

        if not document_path.exists():
            raise FileNotFoundError(f"Document not found: {document_path}")
        
        pdf_path = str(document_path)
        is_temporary = False
        
        try:
            # If metadata is provided and detected file type is DOCX, convert to PDF first
            if metadata and metadata.file_info.detected_file_type == "docx":
                pdf_path, is_temporary = convert_doc_to_pdf_for_processing(str(document_path))
                if not pdf_path:
                    raise Exception(f"Failed to convert DOCX file {document_path} to PDF")

            with fitz.open(pdf_path) as doc:
                # Get basic document metadata
                meta = doc.metadata
                
                return PDFMetadata(
                    page_count=doc.page_count,
                    is_encrypted=doc.is_encrypted,
                    is_pdf=doc.is_pdf,
                    version=str(doc.version) if hasattr(doc, 'version') else None,
                    needs_pass=doc.needs_pass,
                    title=meta.get('title'),
                    author=meta.get('author'),
                    subject=meta.get('subject'),
                    keywords=meta.get('keywords'),
                    creator=meta.get('creator'),
                    producer=meta.get('producer'),
                    creation_date=self._parse_pdf_date(meta.get('creationDate', '')),
                    modification_date=self._parse_pdf_date(meta.get('modDate', '')),
                    version_count=doc.version_count,
                    chapter_count=doc.chapter_count
                )
                
        except Exception as e:
            raise Exception(f"Error extracting metadata from PDF {document_path}: {str(e)}")
        finally:
            # Clean up temporary PDF file if it was created
            if is_temporary and pdf_path and os.path.exists(pdf_path):
                cleanup_temp_file(pdf_path, is_temporary)

    def _parse_pdf_date(self, date_str: str) -> Optional[datetime]:
        """Parse PDF date string to datetime object."""
        if not date_str or date_str.strip() == '':
            return None
        
        try:
            # PDF dates are in format: D:YYYYMMDDHHmmSSOHH'mm'
            # Example: "D:20250913213010+03'00'"
            if date_str.startswith('D:'):
                date_str = date_str[2:]  # Remove 'D:' prefix
            
            # Handle timezone info
            if '+' in date_str or '-' in date_str:
                # Find timezone separator
                tz_pos = max(date_str.rfind('+'), date_str.rfind('-'))
                if tz_pos > 0:
                    date_part = date_str[:tz_pos]
                    tz_part = date_str[tz_pos:]
                    # Remove quotes from timezone
                    tz_part = tz_part.replace("'", "")
                    date_str = date_part
            
            # Parse the date part (YYYYMMDDHHmmSS)
            if len(date_str) >= 14:
                year = int(date_str[:4])
                month = int(date_str[4:6])
                day = int(date_str[6:8])
                hour = int(date_str[8:10])
                minute = int(date_str[10:12])
                second = int(date_str[12:14])
                
                return datetime(year, month, day, hour, minute, second)
            elif len(date_str) >= 8:
                # Just date part
                year = int(date_str[:4])
                month = int(date_str[4:6])
                day = int(date_str[6:8])
                return datetime(year, month, day)
                
        except (ValueError, IndexError):
            pass
        
        return None

        