from pathlib import Path
from typing import Union, List, Dict, Any
import os
import tempfile
from datetime import datetime

from ai_platform.core.extraction.base_extractor import BaseExtractor
from ai_platform.core.extraction.pdf_extractor.pdf_extractor import PdfExtractor
from ai_platform.core.model.metadata import DocumentMetadata, BaseFileMetadata, ContentAnalysis
from core_platform.services.iq_framework.utils.document_converter import convert_doc_to_pdf_for_processing, cleanup_temp_file


class DocxExtractor(BaseExtractor):
    """
    Extracts text, pages, and metadata from DOCX files by converting to PDF first.
    """

    def __init__(self):
        supported_extensions = BaseExtractor.load_supported_extensions("docx_extractor")
        super().__init__(supported_extensions)
        self._pdf_extractor = PdfExtractor()

    def _convert_to_pdf(self, document: Union[str, Path]) -> str:
        doc_path = Path(document)
        if not doc_path.exists():
            raise FileNotFoundError(f"Document not found: {doc_path}")

        pdf_path, is_temp = convert_doc_to_pdf_for_processing(str(doc_path))
        if not pdf_path:
            raise RuntimeError(f"Failed to convert DOCX file {doc_path} to PDF")
        return pdf_path, is_temp

    def _build_doc_metadata(self, document: Union[str, Path]) -> DocumentMetadata:
        doc_path = Path(document)
        base_info = BaseFileMetadata(
            file_name=doc_path.name,
            file_extension=doc_path.suffix.lstrip("."),
            mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            detected_file_type="docx",
            file_size=doc_path.stat().st_size if doc_path.exists() else None,
        )
        return DocumentMetadata(
            extraction_timestamp=datetime.utcnow(),
            extractor_type="docx_extractor",
            file_info=base_info,
            content_analysis=ContentAnalysis(),
            document_properties={},
            pdf_metadata=None,
        )

    def extract_text(self, document: Union[str, Path], metadata: DocumentMetadata = None) -> str:
        pdf_path, is_temp = self._convert_to_pdf(document)
        try:
            return self._pdf_extractor.extract_text(pdf_path)
        finally:
            if is_temp and os.path.exists(pdf_path):
                cleanup_temp_file(pdf_path, is_temp)

    def extract_pages(self, document: Union[str, Path], metadata: DocumentMetadata = None) -> List[str]:
        pdf_path, is_temp = self._convert_to_pdf(document)
        try:
            # Build minimal metadata indicating original docx for downstream
            meta = metadata or self._build_doc_metadata(document)
            return self._pdf_extractor.extract_pages(pdf_path, meta)
        finally:
            if is_temp and os.path.exists(pdf_path):
                cleanup_temp_file(pdf_path, is_temp)

    def extract_metadata(self, document: Union[str, Path], metadata: DocumentMetadata = None) -> Dict[str, Any]:
        pdf_path, is_temp = self._convert_to_pdf(document)
        try:
            meta = metadata or self._build_doc_metadata(document)
            pdf_meta = self._pdf_extractor.extract_metadata(pdf_path, meta)
            meta.pdf_metadata = pdf_meta
            return meta
        finally:
            if is_temp and os.path.exists(pdf_path):
                cleanup_temp_file(pdf_path, is_temp)
