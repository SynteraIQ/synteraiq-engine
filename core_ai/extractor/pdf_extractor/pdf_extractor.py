from pathlib import Path
from typing import Dict, Any, Union, List

import fitz  # PyMuPDF

from core_ai.extractor.base_extractor import BaseExtractor

class PdfExtractor(BaseExtractor):
    """
    Extracts text from PDF files (fitz).
    """
    
    def __init__(self):
        # Load supported extensions from centralized configuration
        supported_extensions = BaseExtractor.load_supported_extensions("pdf_extractor")
        super().__init__(supported_extensions)
    
    def extract_text(self, document: Union[str, Path]) -> str:
        """
        Extracts text from a PDF file.
        
        Args:
            document: Path to the PDF file
            
        Returns:
            Extracted text content
            
        Raises:
            FileNotFoundError: If the document doesn't exist
            Exception: If PDF processing fails
        """
        document_path = Path(document) if isinstance(document, str) else document

        if not document_path.exists():
            raise FileNotFoundError(f"Document not found: {document_path}")
        
        try:
            with fitz.open(document_path) as doc:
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

    def extract_pages(self, document: Union[str, Path]) -> List[str]:
        """
        Extracts individual pages from a PDF file.

        Args:
            document: The path to the PDF file.

        Returns:
            A list of text content from each page of the PDF file.
            
        Raises:
            FileNotFoundError: If the document doesn't exist
            Exception: If PDF processing fails
        """
        document_path = Path(document) if isinstance(document, str) else document

        if not document_path.exists():
            raise FileNotFoundError(f"Document not found: {document_path}")
        
        try:
            with fitz.open(document_path) as doc:
                pages = []
                for page_num in range(doc.page_count):
                    page = doc[page_num]
                    page_text = page.get_text()
                    pages.append(page_text)
                
                return pages

        except Exception as e:
            raise Exception(f"Error extracting pages from {document_path}: {str(e)}")

    def extract_metadata(self, document: Union[str, Path]) -> Dict[str, Any]:
        """
        Extracts metadata from a PDF file.

        Args:
            document: The path to the PDF file.

        Returns:
            A dictionary of metadata from the PDF file.
            
        Raises:
            FileNotFoundError: If the document doesn't exist
            Exception: If PDF processing fails
        """
        document_path = Path(document) if isinstance(document, str) else document

        if not document_path.exists():
            raise FileNotFoundError(f"Document not found: {document_path}")
        
        try:
            with fitz.open(document_path) as doc:
                # Get basic document metadata
                meta = doc.metadata
                
                meta["name"] = doc.name
                meta["page_count"] = doc.page_count
                meta["version_count"] = doc.version_count
                meta["chapter_count"] = doc.chapter_count
                
                return meta
                
        except Exception as e:
            raise Exception(f"Error extracting metadata from PDF {document_path}: {str(e)}")
        