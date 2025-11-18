from __future__ import annotations

from io import BytesIO
from typing import Optional

from fastapi import UploadFile
try:
    from openpyxl import load_workbook
except ImportError:
    load_workbook = None  # type: ignore

from ..models import DocumentType, ExtractionMethod
from .base import ExtractionResult, ExtractionStrategy


class ExcelExtractionStrategy(ExtractionStrategy):
    def extract(self, file: UploadFile, content_bytes: bytes) -> Optional[ExtractionResult]:
        filename = (file.filename or "").lower()
        content_type = (file.content_type or "").lower()

        # Check if file is Excel format
        is_excel = (
            filename.endswith(".xlsx") or
            "spreadsheetml.sheet" in content_type or
            content_type == "application/vnd.ms-excel.sheet.macroenabled.12"  # .xlsm
        )

        if not is_excel:
            return None

        if not content_bytes:
            return None

        if load_workbook is None:
            # openpyxl not installed
            return None

        # Extract text from all sheets
        text_parts = []
        try:
            workbook = load_workbook(BytesIO(content_bytes), data_only=True, read_only=True)

            for sheet_name in workbook.sheetnames:
                sheet = workbook[sheet_name]
                sheet_texts = []

                # Add sheet header
                sheet_texts.append(f"Sheet: {sheet_name}")

                # Extract cell values
                for row in sheet.iter_rows(values_only=True):
                    row_values = []
                    for cell_value in row:
                        if cell_value is not None:
                            # Convert to string, handling different types
                            if isinstance(cell_value, (int, float)):
                                row_values.append(str(cell_value))
                            elif isinstance(cell_value, str):
                                row_values.append(cell_value.strip())
                            else:
                                row_values.append(str(cell_value))

                    if row_values:
                        # Join cells with tab separator for table structure
                        sheet_texts.append("\t".join(row_values))

                if len(sheet_texts) > 1:  # More than just the sheet header
                    text_parts.append("\n".join(sheet_texts))

            workbook.close()

        except Exception:
            # If extraction fails, return None to allow fallback
            return None

        if not text_parts:
            return None

        text_value = "\n\n".join(text_parts)
        return ExtractionResult(
            text=text_value,
            extraction_method=ExtractionMethod.EXCEL_PARSER,
            document_type=DocumentType.XLSX,
        )

