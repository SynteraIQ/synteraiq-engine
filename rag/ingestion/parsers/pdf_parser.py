# rag/ingestion/parsers/base/pdf_parser.py
"""
Enhanced PDF Parser with Multiple Backend Support

A robust, production-ready PDF parser with advanced features for extracting
text, tables, images, and metadata from PDF documents.
"""

from __future__ import annotations
import logging
import hashlib
import json
import re
import asyncio
import io
import csv
import yaml
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Union, Tuple, Callable, AsyncIterator
from pathlib import Path
from enum import Enum
from datetime import datetime
from concurrent.futures import ProcessPoolExecutor
import time

logger = logging.getLogger(__name__)

class BlockType(Enum):
    """Enumeration for content block types"""
    TEXT = "text"
    TABLE = "table"
    IMAGE = "image"
    HEADER = "header"
    FOOTER = "footer"
    METADATA = "metadata"
    FORM_FIELD = "form_field"
    SIGNATURE = "signature"
    LIST = "list"
    CODE = "code"
    EQUATION = "equation"
    FINANCIAL_TABLE = "financial_table"

@dataclass
class ParsedBlock:
    """Represents a parsed content block from PDF"""
    type: BlockType
    content: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    confidence: float = 1.0
    bbox: Optional[Dict[str, float]] = None
    page_number: Optional[int] = None

    def __post_init__(self):
        if isinstance(self.type, str):
            self.type = BlockType(self.type)

    @property
    def char_count(self) -> int:
        return len(self.content)

    @property
    def word_count(self) -> int:
        return len(self.content.split())

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        data = asdict(self)
        data['type'] = self.type.value
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ParsedBlock':
        """Create from dictionary"""
        if 'type' in data and isinstance(data['type'], str):
            data['type'] = BlockType(data['type'])
        return cls(**data)

@dataclass
class PDFMetadata:
    """PDF document metadata"""
    title: Optional[str] = None
    author: Optional[str] = None
    subject: Optional[str] = None
    keywords: Optional[List[str]] = None
    creator: Optional[str] = None
    producer: Optional[str] = None
    creation_date: Optional[datetime] = None
    modification_date: Optional[datetime] = None
    total_pages: int = 0
    page_size: Optional[Dict[str, float]] = None
    file_size: int = 0
    file_hash: Optional[str] = None
    is_encrypted: bool = False
    is_signed: bool = False
    pdf_version: Optional[str] = None
    failed_pages: List[int] = field(default_factory=list)
    extraction_timestamp: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        data = asdict(self)
        if self.creation_date:
            data['creation_date'] = self.creation_date.isoformat()
        if self.modification_date:
            data['modification_date'] = self.modification_date.isoformat()
        data['extraction_timestamp'] = datetime.utcnow().isoformat()
        return data

@dataclass
class PDFParserConfig:
    """Centralized parser configuration"""
    # Backend preferences
    backend_priority: List[str] = field(default_factory=lambda: ['pdfplumber', 'pymupdf', 'pypdf2'])

    # Extraction settings
    extract_images: bool = False
    extract_tables: bool = True
    extract_forms: bool = True
    detect_headers: bool = True
    detect_lists: bool = True
    detect_signatures: bool = False

    # Performance settings
    cache_enabled: bool = True
    max_cache_size: int = 100  # MB
    parallel_processing: bool = False
    max_workers: int = 4

    # Quality settings
    min_confidence: float = 0.7
    min_table_rows: int = 2
    ocr_languages: List[str] = field(default_factory=lambda: ['eng'])
    prefer_ocr: bool = False

    # Error handling
    max_retries: int = 3
    retry_delay: float = 1.0
    partial_extraction_on_error: bool = True
    fallback_on_error: bool = True

    # Chunking for RAG
    enable_smart_chunking: bool = False
    max_chunk_tokens: int = 512
    chunk_overlap_tokens: int = 50

    @classmethod
    def from_yaml(cls, path: str) -> 'PDFParserConfig':
        """Load config from YAML file"""
        with open(path) as f:
            data = yaml.safe_load(f)
        return cls(**data)

@dataclass
class ChunkConfig:
    """Configuration for smart chunking"""
    max_tokens: int = 512
    overlap_tokens: int = 50
    respect_boundaries: bool = True

class PDFParser:
    """
    Enhanced PDF parser with multiple backend support and advanced features.

    Features:
    - Multiple backend support with automatic fallback
    - Parallel processing for multiple PDFs
    - Smart chunking for RAG systems
    - Advanced table extraction with financial table detection
    - OCR support with quality enhancement
    - Streaming parser for large files
    - Comprehensive error recovery
    """

    def __init__(self, config: Optional[PDFParserConfig] = None):
        """
        Initialize PDF parser with configuration.

        Args:
            config: Parser configuration object
        """
        self.config = config or PDFParserConfig()

        # Initialize cache if enabled
        self._page_cache = {} if self.config.cache_enabled else None
        self._cache_size = 0

        # Initialize backends
        self._backends = self._initialize_backends()

        if not self._backends:
            raise RuntimeError(
                "No PDF backend available. Install at least one of: "
                "pdfplumber, PyPDF2, pymupdf, or pdfminer.six"
            )

        # Initialize executor for parallel processing
        self._executor = None
        if self.config.parallel_processing:
            self._executor = ProcessPoolExecutor(max_workers=self.config.max_workers)

        logger.info(f"PDF Parser initialized with backends: {list(self._backends.keys())}")

    def _initialize_backends(self) -> Dict[str, Any]:
        """Initialize available PDF parsing backends"""
        backends = {}

        # Try pdfplumber (best for tables and layout)
        try:
            import pdfplumber
            backends['pdfplumber'] = pdfplumber
            logger.debug("pdfplumber backend available")
        except ImportError:
            pass

        # Try PyMuPDF (fast and feature-rich)
        try:
            import fitz  # PyMuPDF
            backends['pymupdf'] = fitz
            logger.debug("PyMuPDF backend available")
        except ImportError:
            pass

        # Try PyPDF2 (lightweight fallback)
        try:
            import PyPDF2
            backends['pypdf2'] = PyPDF2
            logger.debug("PyPDF2 backend available")
        except ImportError:
            pass

        # Try pdfminer.six (detailed text extraction)
        try:
            from pdfminer.high_level import extract_text
            from pdfminer.layout import LAParams
            backends['pdfminer'] = {
                'extract_text': extract_text,
                'LAParams': LAParams
            }
            logger.debug("pdfminer.six backend available")
        except ImportError:
            pass

        # Try OCR backend if requested
        if self.config.prefer_ocr:
            try:
                import pytesseract
                from pdf2image import convert_from_path
                backends['ocr'] = {
                    'pytesseract': pytesseract,
                    'convert_from_path': convert_from_path
                }
                logger.debug("OCR backend available")
            except ImportError:
                logger.warning("OCR requested but pytesseract/pdf2image not available")

        return backends

    def parse(self,
              file_path: Union[str, Path],
              *,
              doc_id: Optional[str] = None,
              max_pages: Optional[int] = None,
              start_page: int = 1,
              end_page: Optional[int] = None,
              backend: Optional[str] = None) -> List[ParsedBlock]:
        """
        Parse PDF and extract structured content blocks.

        Args:
            file_path: Path to PDF file
            doc_id: Optional document identifier
            max_pages: Maximum pages to parse
            start_page: Starting page (1-indexed)
            end_page: Ending page (inclusive)
            backend: Force specific backend

        Returns:
            List of ParsedBlock objects
        """
        file_path = Path(file_path)

        if not file_path.exists():
            raise FileNotFoundError(f"PDF file not found: {file_path}")

        if not file_path.suffix.lower() == '.pdf':
            raise ValueError(f"File is not a PDF: {file_path}")

        # Generate document ID if not provided
        if doc_id is None:
            doc_id = self._generate_doc_id(file_path)

        blocks: List[ParsedBlock] = []
        failed_pages: List[int] = []

        # Extract metadata first
        metadata = self._extract_metadata(file_path)

        # Parse content with error recovery
        if self.config.partial_extraction_on_error:
            blocks, failed_pages = self._parse_with_error_recovery(
                file_path, doc_id, max_pages, start_page, end_page, backend
            )
        else:
            blocks = self._parse_without_error_recovery(
                file_path, doc_id, max_pages, start_page, end_page, backend
            )

        # Update metadata with failed pages
        if metadata:
            metadata.failed_pages = failed_pages
            metadata.extraction_timestamp = datetime.utcnow().isoformat()

            # Add metadata block
            blocks.insert(0, ParsedBlock(
                type=BlockType.METADATA,
                content=json.dumps(metadata.to_dict(), indent=2),
                metadata={
                    "doc_id": doc_id,
                    "source": str(file_path),
                    "metadata": metadata.to_dict()
                }
            ))

        # Post-process blocks
        blocks = self._post_process_blocks(blocks)

        # Enrich metadata
        blocks = self._enrich_metadata(blocks, file_path)

        # Apply smart chunking if enabled
        if self.config.enable_smart_chunking:
            chunk_config = ChunkConfig(
                max_tokens=self.config.max_chunk_tokens,
                overlap_tokens=self.config.chunk_overlap_tokens
            )
            blocks = self._smart_chunk_blocks(blocks, chunk_config)

        return blocks

    def _parse_with_error_recovery(self,
                                   file_path: Path,
                                   doc_id: str,
                                   max_pages: Optional[int],
                                   start_page: int,
                                   end_page: Optional[int],
                                   backend: Optional[str]) -> Tuple[List[ParsedBlock], List[int]]:
        """Parse with per-page error recovery"""
        blocks = []
        failed_pages = []

        # Determine backend to use
        backend_name = backend if backend and backend in self._backends else None

        if not backend_name:
            # Use priority order
            for name in self.config.backend_priority:
                if name in self._backends:
                    backend_name = name
                    break

        if not backend_name:
            backend_name = list(self._backends.keys())[0]

        # Get total pages for iteration
        total_pages = self._get_page_count(file_path)
        end_page = min(end_page or total_pages, total_pages)
        if max_pages:
            end_page = min(start_page + max_pages - 1, end_page)

        # Parse each page with error recovery
        for page_num in range(start_page, end_page + 1):
            retries = 0
            while retries < self.config.max_retries:
                try:
                    page_blocks = self._parse_single_page(
                        backend_name, file_path, doc_id, page_num
                    )
                    blocks.extend(page_blocks)
                    break
                except Exception as e:
                    retries += 1
                    if retries >= self.config.max_retries:
                        logger.error(f"Failed to parse page {page_num} after {retries} retries: {e}")
                        failed_pages.append(page_num)
                    else:
                        time.sleep(self.config.retry_delay)

        return blocks, failed_pages

    def _parse_without_error_recovery(self,
                                      file_path: Path,
                                      doc_id: str,
                                      max_pages: Optional[int],
                                      start_page: int,
                                      end_page: Optional[int],
                                      backend: Optional[str]) -> List[ParsedBlock]:
        """Parse without error recovery (original behavior)"""
        blocks = []

        if backend and backend in self._backends:
            blocks = self._parse_with_backend(
                backend, file_path, doc_id, max_pages, start_page, end_page
            )
        else:
            # Try backends in priority order
            parse_errors = []
            parsed_successfully = False

            for backend_name in self.config.backend_priority:
                if backend_name not in self._backends:
                    continue

                try:
                    blocks = self._parse_with_backend(
                        backend_name, file_path, doc_id, max_pages, start_page, end_page
                    )
                    parsed_successfully = True
                    break
                except Exception as e:
                    parse_errors.append(f"{backend_name}: {str(e)}")
                    logger.warning(f"{backend_name} parsing failed: {e}")

                    if not self.config.fallback_on_error:
                        raise

            if not parsed_successfully:
                error_msg = f"All PDF parsing backends failed for {file_path}:\n" + "\n".join(parse_errors)
                logger.error(error_msg)
                raise RuntimeError(error_msg)

        return blocks

    def _parse_single_page(self,
                          backend_name: str,
                          file_path: Path,
                          doc_id: str,
                          page_num: int) -> List[ParsedBlock]:
        """Parse a single page"""
        # Check cache first
        cache_key = f"{file_path}:{page_num}"
        if self._page_cache and cache_key in self._page_cache:
            return self._page_cache[cache_key]

        blocks = []

        if backend_name == 'pdfplumber':
            blocks = self._parse_page_with_pdfplumber(file_path, doc_id, page_num)
        elif backend_name == 'pymupdf':
            blocks = self._parse_page_with_pymupdf(file_path, doc_id, page_num)
        elif backend_name == 'pypdf2':
            blocks = self._parse_page_with_pypdf2(file_path, doc_id, page_num)
        elif backend_name == 'ocr':
            blocks = self._parse_page_with_ocr(file_path, doc_id, page_num)

        # Cache if enabled
        if self._page_cache is not None:
            self._page_cache[cache_key] = blocks

        return blocks

    def _parse_page_with_pdfplumber(self,
                                    file_path: Path,
                                    doc_id: str,
                                    page_num: int) -> List[ParsedBlock]:
        """Parse single page with pdfplumber"""
        blocks = []
        pdfplumber = self._backends['pdfplumber']

        with pdfplumber.open(file_path) as pdf:
            if page_num > len(pdf.pages):
                return blocks

            page = pdf.pages[page_num - 1]

            # Extract text
            text = page.extract_text() or ""

            if text.strip():
                paragraphs = self._split_into_paragraphs(text)
                for para in paragraphs:
                    if para.strip():
                        block_type = self._detect_block_type(para)
                        block = ParsedBlock(
                            type=block_type,
                            content=para,
                            page_number=page_num,
                            metadata={
                                "page": page_num,
                                "source": str(file_path),
                                "doc_id": doc_id,
                                "backend": "pdfplumber"
                            }
                        )
                        blocks.append(block)

            # Extract tables
            if self.config.extract_tables:
                try:
                    tables = page.extract_tables() or []
                    for table_idx, table in enumerate(tables):
                        if len(table) >= self.config.min_table_rows:
                            # Detect if it's a financial table
                            is_financial = self._is_financial_table_data(table)
                            block_type = BlockType.FINANCIAL_TABLE if is_financial else BlockType.TABLE

                            block = ParsedBlock(
                                type=block_type,
                                content=self._table_to_csv(table),
                                page_number=page_num,
                                metadata={
                                    "page": page_num,
                                    "source": str(file_path),
                                    "doc_id": doc_id,
                                    "backend": "pdfplumber",
                                    "table_index": table_idx,
                                    "format": "csv",
                                    "json": self._table_to_json(table),
                                    "markdown": self._table_to_markdown(table),
                                    "rows": len(table),
                                    "cols": len(table[0]) if table else 0,
                                    "is_financial": is_financial
                                }
                            )
                            blocks.append(block)
                except Exception as e:
                    logger.warning(f"Table extraction failed on page {page_num}: {e}")

        return blocks

    def _parse_page_with_pymupdf(self,
                                 file_path: Path,
                                 doc_id: str,
                                 page_num: int) -> List[ParsedBlock]:
        """Parse single page with PyMuPDF"""
        blocks = []
        fitz = self._backends['pymupdf']

        doc = fitz.open(file_path)
        try:
            if page_num > doc.page_count:
                return blocks

            page = doc[page_num - 1]

            # Extract text
            text = page.get_text("text")

            if text.strip():
                paragraphs = self._split_into_paragraphs(text)
                for para in paragraphs:
                    if para.strip():
                        block_type = self._detect_block_type(para)
                        block = ParsedBlock(
                            type=block_type,
                            content=para,
                            page_number=page_num,
                            metadata={
                                "page": page_num,
                                "source": str(file_path),
                                "doc_id": doc_id,
                                "backend": "pymupdf"
                            }
                        )
                        blocks.append(block)

            # Extract images if requested
            if self.config.extract_images:
                image_list = page.get_images()
                for img_idx, img in enumerate(image_list):
                    xref = img[0]
                    pix = fitz.Pixmap(doc, xref)
                    if pix.n - pix.alpha < 4:  # GRAY or RGB
                        block = ParsedBlock(
                            type=BlockType.IMAGE,
                            content=f"Image_{page_num}_{img_idx}",
                            page_number=page_num,
                            metadata={
                                "page": page_num,
                                "source": str(file_path),
                                "doc_id": doc_id,
                                "backend": "pymupdf",
                                "image_index": img_idx,
                                "width": pix.width,
                                "height": pix.height
                            }
                        )
                        blocks.append(block)
                    pix = None
        finally:
            doc.close()

        return blocks

    def _parse_page_with_pypdf2(self,
                                file_path: Path,
                                doc_id: str,
                                page_num: int) -> List[ParsedBlock]:
        """Parse single page with PyPDF2"""
        blocks = []
        PyPDF2 = self._backends['pypdf2']

        with open(file_path, 'rb') as f:
            reader = PyPDF2.PdfReader(f)

            if page_num > len(reader.pages):
                return blocks

            page = reader.pages[page_num - 1]
            text = page.extract_text()

            if text.strip():
                paragraphs = self._split_into_paragraphs(text)
                for para in paragraphs:
                    if para.strip():
                        block_type = self._detect_block_type(para)
                        block = ParsedBlock(
                            type=block_type,
                            content=para,
                            page_number=page_num,
                            metadata={
                                "page": page_num,
                                "source": str(file_path),
                                "doc_id": doc_id,
                                "backend": "pypdf2"
                            }
                        )
                        blocks.append(block)

        return blocks

    def _parse_page_with_ocr(self,
                            file_path: Path,
                            doc_id: str,
                            page_num: int) -> List[ParsedBlock]:
        """Parse single page with OCR"""
        blocks = []
        ocr = self._backends['ocr']

        # Convert specific page to image
        images = ocr['convert_from_path'](
            file_path,
            first_page=page_num,
            last_page=page_num
        )

        if images:
            image = images[0]

            # Enhance image quality for better OCR
            text = self._enhance_ocr_quality(image, ocr['pytesseract'])

            if text.strip():
                paragraphs = self._split_into_paragraphs(text)
                for para in paragraphs:
                    if para.strip():
                        block_type = self._detect_block_type(para)
                        block = ParsedBlock(
                            type=block_type,
                            content=para,
                            page_number=page_num,
                            metadata={
                                "page": page_num,
                                "source": str(file_path),
                                "doc_id": doc_id,
                                "backend": "ocr",
                                "extraction_method": "ocr"
                            },
                            confidence=0.8
                        )
                        blocks.append(block)

        return blocks

    def _enhance_ocr_quality(self, image, pytesseract) -> str:
        """Pre-process image for better OCR results"""
        try:
            import cv2
            import numpy as np

            # Convert PIL to OpenCV
            img = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)

            # Grayscale
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

            # Noise removal
            denoised = cv2.fastNlMeansDenoising(gray)

            # Thresholding
            _, thresh = cv2.threshold(denoised, 0, 255,
                                     cv2.THRESH_BINARY + cv2.THRESH_OTSU)

            # OCR with confidence scores
            data = pytesseract.image_to_data(thresh, output_type=pytesseract.Output.DICT)

            # Filter by confidence
            words = []
            for i, conf in enumerate(data['conf']):
                if int(conf) > 60:  # Confidence threshold
                    words.append(data['text'][i])

            return ' '.join(words)
        except ImportError:
            # Fallback to simple OCR if OpenCV not available
            return pytesseract.image_to_string(image)

    def _parse_with_backend(self,
                           backend_name: str,
                           file_path: Path,
                           doc_id: str,
                           max_pages: Optional[int],
                           start_page: int,
                           end_page: Optional[int]) -> List[ParsedBlock]:
        """Parse with specific backend (existing implementation)"""
        # This calls the original implementation from your base parser
        # Modified to use the new single-page methods for better error recovery
        blocks = []

        total_pages = self._get_page_count(file_path)
        end_page = min(end_page or total_pages, total_pages)
        if max_pages:
            end_page = min(start_page + max_pages - 1, end_page)

        for page_num in range(start_page, end_page + 1):
            try:
                page_blocks = self._parse_single_page(backend_name, file_path, doc_id, page_num)
                blocks.extend(page_blocks)
            except Exception as e:
                if not self.config.partial_extraction_on_error:
                    raise
                logger.warning(f"Failed to parse page {page_num}: {e}")

        return blocks

    async def parse_stream(self,
                          file_path: Union[str, Path],
                          chunk_size: int = 10,
                          callback: Optional[Callable] = None) -> AsyncIterator[List[ParsedBlock]]:
        """Stream parse large PDFs without loading entire document"""
        file_path = Path(file_path)
        total_pages = self._get_page_count(file_path)
        doc_id = self._generate_doc_id(file_path)

        for start in range(1, total_pages + 1, chunk_size):
            end = min(start + chunk_size - 1, total_pages)

            # Parse chunk
            blocks = self.parse(
                file_path,
                doc_id=doc_id,
                start_page=start,
                end_page=end
            )

            # Call callback if provided (for progress updates)
            if callback:
                await callback(start, end, total_pages)

            yield blocks

    async def parse_parallel(self,
                           file_paths: List[Path]) -> Dict[str, List[ParsedBlock]]:
        """Parse multiple PDFs in parallel"""
        if not self._executor:
            self._executor = ProcessPoolExecutor(max_workers=self.config.max_workers)

        results = {}
        futures = []

        for file_path in file_paths:
            future = self._executor.submit(self.parse, file_path)
            futures.append((file_path, future))

        for file_path, future in futures:
            try:
                blocks = future.result()
                results[str(file_path)] = blocks
            except Exception as e:
                logger.error(f"Failed to parse {file_path}: {e}")
                results[str(file_path)] = []

        return results

    def _extract_metadata(self, file_path: Path) -> PDFMetadata:
        """Extract PDF metadata (enhanced version)"""
        metadata = PDFMetadata()
        metadata.file_size = file_path.stat().st_size
        metadata.file_hash = self._calculate_file_hash(file_path)

        # Try to extract with available backends
        if 'pypdf2' in self._backends:
            PyPDF2 = self._backends['pypdf2']
            try:
                with open(file_path, 'rb') as f:
                    reader = PyPDF2.PdfReader(f)
                    metadata.total_pages = len(reader.pages)
                    metadata.is_encrypted = reader.is_encrypted

                    if reader.metadata:
                        metadata.title = reader.metadata.get('/Title')
                        metadata.author = reader.metadata.get('/Author')
                        metadata.subject = reader.metadata.get('/Subject')
                        metadata.creator = reader.metadata.get('/Creator')
                        metadata.producer = reader.metadata.get('/Producer')

                        # Parse dates
                        if '/CreationDate' in reader.metadata:
                            try:
                                date_str = reader.metadata['/CreationDate']
                                if date_str.startswith('D:'):
                                    date_str = date_str[2:]
                                metadata.creation_date = datetime.strptime(date_str[:14], '%Y%m%d%H%M%S')
                            except:
                                pass
            except Exception as e:
                logger.warning(f"Metadata extraction with PyPDF2 failed: {e}")

        elif 'pymupdf' in self._backends:
            fitz = self._backends['pymupdf']
            try:
                doc = fitz.open(file_path)
                metadata.total_pages = doc.page_count
                metadata.is_encrypted = doc.is_encrypted

                meta = doc.metadata
                if meta:
                    metadata.title = meta.get('title')
                    metadata.author = meta.get('author')
                    metadata.subject = meta.get('subject')
                    metadata.creator = meta.get('creator')
                    metadata.producer = meta.get('producer')
                    metadata.keywords = meta.get('keywords', '').split(',') if meta.get('keywords') else None

                doc.close()
            except Exception as e:
                logger.warning(f"Metadata extraction with PyMuPDF failed: {e}")

        return metadata

    def _split_into_paragraphs(self, text: str) -> List[str]:
        """Split text into paragraphs"""
        # Split by double newlines or significant whitespace
        paragraphs = re.split(r'\n\s*\n', text)

        # Further split long paragraphs
        result = []
        for para in paragraphs:
            if len(para) > 1500:
                # Split by sentences for very long paragraphs
                sentences = re.split(r'(?<=[.!?])\s+', para)
                current = []
                current_len = 0

                for sentence in sentences:
                    if current_len + len(sentence) > 1000 and current:
                        result.append(' '.join(current))
                        current = [sentence]
                        current_len = len(sentence)
                    else:
                        current.append(sentence)
                        current_len += len(sentence)

                if current:
                    result.append(' '.join(current))
            else:
                result.append(para)

        return result

    def _detect_block_type(self, text: str, page_layout: Optional[Any] = None) -> BlockType:
        """Enhanced block type detection"""
        text_lower = text.lower().strip()

        # Financial content detection
        if self._is_financial_table(text):
            return BlockType.FINANCIAL_TABLE

        # Form field detection
        if self._is_form_field(text):
            return BlockType.FORM_FIELD

        # Signature block detection
        if self._is_signature_block(text):
            return BlockType.SIGNATURE

        # Pattern-based detection
        patterns = {
            BlockType.HEADER: [
                r'^(?:CHAPTER|SECTION|ARTICLE|PART)\s+[IVX\d]+',
                r'^\d+\.\d+(?:\.\d+)*\s+[A-Z]',
                r'^(?:chapter|section|\d+\.?\d*)\s+',
            ],
            BlockType.LIST: [
                r'^[\d•◦▪▫◆]+[\s.)]',
                r'^[a-z]\)\s+',
                r'^[ivx]+\.\s+',
            ],
            BlockType.CODE: [
                r'^(?:public|private|protected|class|def|function|var|let|const)\s+',
                r'^\s*(?:if|for|while|switch|case|try|catch)\s*\(',
                r'(?:def |class |function |import |from |return |if |for |while )',
            ],
            BlockType.EQUATION: [
                r'\\[a-zA-Z]+\{',
                r'[\∑∏∫∂∇]',
                r'\$.*\$',
            ],
        }

        for block_type, pattern_list in patterns.items():
            for pattern in pattern_list:
                if re.search(pattern, text, re.MULTILINE | re.IGNORECASE):
                    return block_type

        # Check for headers (short lines, often in caps)
        if len(text) < 100:
            if text.isupper() and len(text) < 50:
                return BlockType.HEADER

        # Default to text
        return BlockType.TEXT

    def _is_financial_table(self, text: str) -> bool:
        """Detect financial tables"""
        financial_keywords = [
            'total', 'amount', 'budget', 'cost', 'revenue',
            'expense', 'profit', 'loss', 'margin', 'roi',
            'capex', 'opex', '$', '€', '£', '¥'
        ]
        keyword_count = sum(1 for kw in financial_keywords if kw in text.lower())
        return keyword_count >= 3

    def _is_financial_table_data(self, table: List[List[Any]]) -> bool:
        """Check if table data is financial"""
        if not table:
            return False

        # Flatten table and check for financial indicators
        flat_text = ' '.join(str(cell) for row in table for cell in row if cell)
        return self._is_financial_table(flat_text)

    def _is_form_field(self, text: str) -> bool:
        """Detect form fields"""
        form_patterns = [
            r'^\s*\[[\s\□\☐\✓\✗\X]\]\s*',  # Checkboxes
            r'^\s*\([\s\○\◯\●\◉]\)\s*',     # Radio buttons
            r'_{3,}',                        # Fill-in lines
            r'^\s*Name:\s*_{3,}',           # Form fields
        ]
        return any(re.search(p, text) for p in form_patterns)

    def _is_signature_block(self, text: str) -> bool:
        """Detect signature blocks"""
        signature_keywords = [
            'signature', 'signed', 'authorized by',
            'approved by', 'witnessed by', 'date:'
        ]
        return any(kw in text.lower() for kw in signature_keywords)

    def _post_process_blocks(self, blocks: List[ParsedBlock]) -> List[ParsedBlock]:
        """Post-process blocks for cleanup and enhancement"""
        processed = []

        for i, block in enumerate(blocks):
            # Clean up whitespace (except for code blocks)
            if block.type != BlockType.CODE:
                block.content = re.sub(r'\s+', ' ', block.content).strip()

            # Skip empty blocks (except images)
            if not block.content.strip() and block.type != BlockType.IMAGE:
                continue

            # Merge adjacent text blocks if they're continuations
            if processed and block.type == BlockType.TEXT:
                last_block = processed[-1]
                if last_block.type == BlockType.TEXT and last_block.page_number == block.page_number:
                    # Check if this looks like a continuation
                    if not last_block.content.rstrip().endswith(('.', '!', '?')) and \
                       block.content and block.content[0].islower():
                        # Merge blocks
                        last_block.content += ' ' + block.content
                        # Update metadata
                        last_block.metadata['merged'] = True
                        continue

            processed.append(block)

        return processed

    def _enrich_metadata(self, blocks: List[ParsedBlock], file_path: Path) -> List[ParsedBlock]:
        """Add semantic metadata to blocks"""
        for i, block in enumerate(blocks):
            # Add reading order
            block.metadata['reading_order'] = i

            # Add content hash for deduplication
            block.metadata['content_hash'] = hashlib.md5(
                block.content.encode()
            ).hexdigest()[:16]

            # Add extraction timestamp
            block.metadata['extracted_at'] = datetime.utcnow().isoformat()

            # Add word and char counts
            block.metadata['char_count'] = block.char_count
            block.metadata['word_count'] = block.word_count

            # Add semantic classification
            if block.type == BlockType.TEXT:
                block.metadata['semantic_type'] = self._classify_semantic_type(block.content)

        return blocks

    def _classify_semantic_type(self, text: str) -> str:
        """Classify semantic type of text"""
        text_lower = text.lower()

        # Check for different semantic types
        if any(word in text_lower for word in ['conclusion', 'summary', 'in conclusion']):
            return 'conclusion'
        elif any(word in text_lower for word in ['introduction', 'overview', 'abstract']):
            return 'introduction'
        elif any(word in text_lower for word in ['methodology', 'method', 'approach']):
            return 'methodology'
        elif any(word in text_lower for word in ['result', 'finding', 'outcome']):
            return 'results'
        elif any(word in text_lower for word in ['discussion', 'analysis', 'interpretation']):
            return 'discussion'
        else:
            return 'body'

    def _smart_chunk_blocks(self, blocks: List[ParsedBlock], config: ChunkConfig) -> List[ParsedBlock]:
        """Apply smart chunking for RAG systems"""
        chunks = []
        current_chunk = []
        current_tokens = 0

        for block in blocks:
            # Skip metadata blocks from chunking
            if block.type == BlockType.METADATA:
                chunks.append(block)
                continue

            block_tokens = self._estimate_tokens(block.content)

            if current_tokens + block_tokens > config.max_tokens:
                # Save current chunk
                if current_chunk:
                    merged = self._merge_blocks_into_chunk(current_chunk)
                    chunks.append(merged)

                # Start new chunk with overlap
                if config.overlap_tokens > 0 and current_chunk:
                    overlap_blocks = self._get_overlap_blocks(
                        current_chunk, config.overlap_tokens
                    )
                    current_chunk = overlap_blocks + [block]
                else:
                    current_chunk = [block]

                current_tokens = sum(self._estimate_tokens(b.content)
                                   for b in current_chunk)
            else:
                current_chunk.append(block)
                current_tokens += block_tokens

        # Don't forget last chunk
        if current_chunk:
            merged = self._merge_blocks_into_chunk(current_chunk)
            chunks.append(merged)

        return chunks

    def _estimate_tokens(self, text: str) -> int:
        """Estimate token count (rough approximation)"""
        # Rough estimate: 1 token ≈ 4 characters
        return len(text) // 4

    def _merge_blocks_into_chunk(self, blocks: List[ParsedBlock]) -> ParsedBlock:
        """Merge multiple blocks into a single chunk"""
        content = '\n\n'.join(b.content for b in blocks)

        # Combine metadata
        metadata = {
            'chunk_type': 'merged',
            'source_blocks': len(blocks),
            'block_types': [b.type.value for b in blocks],
            'pages': list(set(b.page_number for b in blocks if b.page_number)),
        }

        # Use the most common block type
        block_types = [b.type for b in blocks]
        most_common_type = max(set(block_types), key=block_types.count)

        return ParsedBlock(
            type=most_common_type,
            content=content,
            metadata=metadata,
            page_number=blocks[0].page_number if blocks else None
        )

    def _get_overlap_blocks(self, blocks: List[ParsedBlock], overlap_tokens: int) -> List[ParsedBlock]:
        """Get blocks for overlap in next chunk"""
        overlap_blocks = []
        tokens_collected = 0

        # Collect blocks from the end until we have enough overlap
        for block in reversed(blocks):
            block_tokens = self._estimate_tokens(block.content)
            if tokens_collected + block_tokens <= overlap_tokens:
                overlap_blocks.insert(0, block)
                tokens_collected += block_tokens
            else:
                break

        return overlap_blocks

    def _table_to_csv(self, table: List[List[Any]]) -> str:
        """Convert table to CSV format"""
        output = io.StringIO()
        writer = csv.writer(output)

        for row in table:
            cleaned_row = [str(cell) if cell is not None else "" for cell in row]
            writer.writerow(cleaned_row)

        return output.getvalue()

    def _table_to_json(self, table: List[List[Any]]) -> str:
        """Convert table to JSON with headers as keys"""
        if not table or len(table) < 2:
            return json.dumps(table)

        headers = [str(h) if h else f"col_{i}" for i, h in enumerate(table[0])]
        rows = []

        for row in table[1:]:
            row_dict = {}
            for i, cell in enumerate(row):
                if i < len(headers):
                    row_dict[headers[i]] = str(cell) if cell is not None else ""
            rows.append(row_dict)

        return json.dumps(rows)

    def _table_to_markdown(self, table: List[List[Any]],
                          alignment: Optional[List[str]] = None) -> str:
        """Convert table to Markdown format with alignment"""
        if not table:
            return ""

        # Clean data
        cleaned_table = []
        for row in table:
            cleaned_row = [str(cell) if cell is not None else "" for cell in row]
            cleaned_table.append(cleaned_row)

        if not cleaned_table:
            return ""

        # Auto-detect numeric columns for alignment
        if not alignment:
            alignment = []
            for col_idx in range(len(cleaned_table[0])):
                col_values = [row[col_idx] for row in cleaned_table[1:]
                            if col_idx < len(row)]
                is_numeric = all(self._is_numeric(val) for val in col_values if val)
                alignment.append(':---:' if is_numeric else '---')

        # Create markdown
        md_lines = []

        # Header
        md_lines.append("| " + " | ".join(cleaned_table[0]) + " |")
        md_lines.append("|" + "|".join(alignment) + "|")

        # Rows
        for row in cleaned_table[1:]:
            md_lines.append("| " + " | ".join(row) + " |")

        return "\n".join(md_lines)

    def _is_numeric(self, value: str) -> bool:
        """Check if string value is numeric"""
        try:
            float(value.replace(',', '').replace('$', '').replace('€', ''))
            return True
        except:
            return False

    def _get_page_count(self, file_path: Path) -> int:
        """Get total page count of PDF"""
        if 'pypdf2' in self._backends:
            PyPDF2 = self._backends['pypdf2']
            with open(file_path, 'rb') as f:
                reader = PyPDF2.PdfReader(f)
                return len(reader.pages)
        elif 'pymupdf' in self._backends:
            fitz = self._backends['pymupdf']
            doc = fitz.open(file_path)
            count = doc.page_count
            doc.close()
            return count
        else:
            # Fallback: try to parse and count
            return 999  # Large number as fallback

    def _generate_doc_id(self, file_path: Path) -> str:
        """Generate unique document ID"""
        import uuid
        return f"pdf_{file_path.stem}_{uuid.uuid4().hex[:8]}"

    def _calculate_file_hash(self, file_path: Path) -> str:
        """Calculate SHA-256 hash of file"""
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()

    def export_to_format(self, blocks: List[ParsedBlock],
                        format: str = 'json') -> Union[str, bytes]:
        """Export parsed content to various formats"""
        exporters = {
            'json': self._export_json,
            'markdown': self._export_markdown,
            'csv': self._export_csv,
        }

        if format not in exporters:
            raise ValueError(f"Unsupported format: {format}")

        return exporters[format](blocks)

    def _export_json(self, blocks: List[ParsedBlock]) -> str:
        """Export to JSON format"""
        data = [block.to_dict() for block in blocks]
        return json.dumps(data, indent=2, default=str)

    def _export_markdown(self, blocks: List[ParsedBlock]) -> str:
        """Export to Markdown format"""
        md_lines = []

        for block in blocks:
            if block.type == BlockType.HEADER:
                md_lines.append(f"## {block.content}")
            elif block.type == BlockType.LIST:
                md_lines.append(block.content)
            elif block.type == BlockType.CODE:
                md_lines.append(f"```\n{block.content}\n```")
            elif block.type == BlockType.TABLE:
                md_lines.append(block.metadata.get('markdown', block.content))
            else:
                md_lines.append(block.content)

            md_lines.append("")  # Empty line between blocks

        return "\n".join(md_lines)

    def _export_csv(self, blocks: List[ParsedBlock]) -> str:
        """Export to CSV format"""
        output = io.StringIO()
        writer = csv.writer(output)

        # Header
        writer.writerow(['Type', 'Content', 'Page', 'Confidence', 'Metadata'])

        # Data
        for block in blocks:
            writer.writerow([
                block.type.value,
                block.content[:500],  # Truncate long content
                block.page_number,
                block.confidence,
                json.dumps(block.metadata)
            ])

        return output.getvalue()

    def __del__(self):
        """Cleanup resources"""
        if hasattr(self, '_executor') and self._executor:
            self._executor.shutdown(wait=False)


# Example usage
if __name__ == "__main__":
    import asyncio

    # Configure logging
    logging.basicConfig(level=logging.INFO)

    # Create configuration
    config = PDFParserConfig(
        extract_tables=True,
        detect_headers=True,
        detect_lists=True,
        partial_extraction_on_error=True,
        enable_smart_chunking=True,
        max_chunk_tokens=512
    )

    # Initialize parser
    parser = PDFParser(config)

    # Example: Parse a single PDF
    test_file = Path("sample.pdf")
    if test_file.exists():
        blocks = parser.parse(test_file)
        print(f"Extracted {len(blocks)} blocks")

        # Export to different formats
        json_output = parser.export_to_format(blocks, 'json')
        md_output = parser.export_to_format(blocks, 'markdown')

        print("First 3 blocks:")
        for block in blocks[:3]:
            print(f"\nType: {block.type.value}")
            print(f"Content: {block.content[:200]}...")
            print(f"Metadata: {block.metadata}")

    # Example: Stream parse large PDF
    async def stream_example():
        async for chunk_blocks in parser.parse_stream("large.pdf", chunk_size=10):
            print(f"Processed chunk with {len(chunk_blocks)} blocks")

    # Run async example
    # asyncio.run(stream_example())
