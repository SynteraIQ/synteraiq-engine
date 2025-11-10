from __future__ import annotations

from io import BytesIO
from typing import Optional
import zipfile
import xml.etree.ElementTree as ET

from fastapi import UploadFile
import docx

from ..models import DocumentType, ExtractionMethod
from .base import ExtractionResult, ExtractionStrategy


class DocxExtractionStrategy(ExtractionStrategy):
    def extract(self, file: UploadFile, content_bytes: bytes) -> Optional[ExtractionResult]:
        filename = (file.filename or "").lower()
        content_type = (file.content_type or "").lower()

        if "wordprocessingml" not in content_type and not filename.endswith(".docx"):
            return None

        if not content_bytes:
            return None

        # Attempt primary extraction via python-docx
        texts = []
        try:
            document = docx.Document(BytesIO(content_bytes))
            texts.extend(p.text.strip() for p in document.paragraphs if p.text.strip())
            for table in document.tables:
                for row in table.rows:
                    for cell in row.cells:
                        cell_text = cell.text.strip()
                        if cell_text:
                            texts.append(cell_text)
        except Exception:
            texts = []

        if not texts:
            # Fallback to ZIP/XML parsing
            try:
                with zipfile.ZipFile(BytesIO(content_bytes)) as docx_zip:
                    xml_content = docx_zip.read('word/document.xml')
                    tree = ET.fromstring(xml_content)
                    texts = [elem.text for elem in tree.iter('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t') if elem.text]
            except Exception:
                texts = []

        if not texts:
            return None

        text_value = '\n'.join(texts)
        return ExtractionResult(
            text=text_value,
            extraction_method=ExtractionMethod.DOCX_PARSER,
            document_type=DocumentType.DOCX,
        )
