from __future__ import annotations

from io import BytesIO
from typing import Optional

from fastapi import UploadFile
try:
    from pptx import Presentation
except ImportError:
    Presentation = None  # type: ignore

from ..models import DocumentType, ExtractionMethod
from .base import ExtractionResult, ExtractionStrategy


class PowerPointExtractionStrategy(ExtractionStrategy):
    def extract(self, file: UploadFile, content_bytes: bytes) -> Optional[ExtractionResult]:
        filename = (file.filename or "").lower()
        content_type = (file.content_type or "").lower()

        # Check if file is PowerPoint format
        is_powerpoint = (
            filename.endswith(".pptx") or
            "presentationml.presentation" in content_type
        )

        if not is_powerpoint:
            return None

        if not content_bytes:
            return None

        if Presentation is None:
            # python-pptx not installed
            return None

        # Extract text from all slides
        slide_texts = []
        try:
            presentation = Presentation(BytesIO(content_bytes))

            for slide_idx, slide in enumerate(presentation.slides, start=1):
                slide_content = []

                # Extract slide title if present
                title = None
                if slide.shapes.title is not None:
                    title = slide.shapes.title.text.strip()
                    if title:
                        slide_content.append(f"Slide {slide_idx}: {title}")

                if not title:
                    slide_content.append(f"Slide {slide_idx}")

                # Extract text from all shapes (text boxes, placeholders, etc.)
                shape_texts = []
                for shape in slide.shapes:
                    # Skip title shape if already processed
                    if shape == slide.shapes.title:
                        continue

                    # Extract text from shape
                    if hasattr(shape, "text") and shape.text:
                        text = shape.text.strip()
                        if text:
                            shape_texts.append(text)

                    # Handle tables
                    if shape.has_table:
                        table = shape.table
                        for row in table.rows:
                            row_cells = []
                            for cell in row.cells:
                                cell_text = cell.text.strip()
                                if cell_text:
                                    row_cells.append(cell_text)
                            if row_cells:
                                shape_texts.append("\t".join(row_cells))

                if shape_texts:
                    slide_content.append("\n".join(shape_texts))

                # Extract notes if available
                if slide.has_notes_slide:
                    notes_slide = slide.notes_slide
                    if notes_slide.notes_text_frame:
                        notes_text = notes_slide.notes_text_frame.text.strip()
                        if notes_text:
                            slide_content.append(f"Notes: {notes_text}")

                if len(slide_content) > 1:  # More than just the slide header
                    slide_texts.append("\n".join(slide_content))

        except Exception:
            # If extraction fails, return None to allow fallback
            return None

        if not slide_texts:
            return None

        text_value = "\n\n".join(slide_texts)
        return ExtractionResult(
            text=text_value,
            extraction_method=ExtractionMethod.POWERPOINT_PARSER,
            document_type=DocumentType.PPTX,
        )

