from __future__ import annotations

import logging
from io import BytesIO
from typing import Optional

from fastapi import UploadFile
try:
    from pptx import Presentation
except ImportError:
    Presentation = None  # type: ignore

from ..models import DocumentType, ExtractionMethod
from .base import ExtractionResult, ExtractionStrategy

logger = logging.getLogger(__name__)


class PowerPointExtractionStrategy(ExtractionStrategy):
    def extract(self, file: UploadFile, content_bytes: bytes) -> Optional[ExtractionResult]:
        filename = (file.filename or "").lower()
        content_type = (file.content_type or "").lower()

        # Check if file is PowerPoint format
        # Support both .pptx extension and various PowerPoint MIME types
        is_powerpoint = (
            filename.endswith(".pptx") or
            filename.endswith(".ppt") or
            "presentationml" in content_type or
            "ms-powerpoint" in content_type or
            content_type == "application/vnd.ms-powerpoint" or
            content_type == "application/vnd.openxmlformats-officedocument.presentationml.presentation"
        )

        if not is_powerpoint:
            logger.debug(
                f"File {file.filename} not recognized as PowerPoint. "
                f"Filename ends with .pptx: {filename.endswith('.pptx')}, "
                f"Content type: {file.content_type}"
            )
            return None

        if not content_bytes:
            logger.warning(f"PowerPoint file {file.filename} has no content bytes")
            return None

        if Presentation is None:
            # python-pptx not installed - log error but still try to indicate it's PPTX
            logger.error(
                f"python-pptx library not installed. Cannot extract from {file.filename}. "
                f"Please install: pip install python-pptx"
            )
            # Return a result indicating it's PPTX even if we can't extract
            # This prevents "unsupported format" error
            return ExtractionResult(
                text=f"[PowerPoint file detected but python-pptx library not installed]",
                extraction_method=ExtractionMethod.POWERPOINT_PARSER,
                document_type=DocumentType.PPTX,
            )

        # Extract text from all slides
        slide_texts = []
        try:
            presentation = Presentation(BytesIO(content_bytes))

            # Check if presentation has any slides
            if not presentation.slides:
                logger.warning(f"PowerPoint file {file.filename} has no slides")
                # Still return a result to indicate it's a supported format
                return ExtractionResult(
                    text="[Empty presentation - no slides found]",
                    extraction_method=ExtractionMethod.POWERPOINT_PARSER,
                    document_type=DocumentType.PPTX,
                )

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

        except Exception as e:
            # Log the error for debugging
            logger.error(
                f"Failed to extract text from PowerPoint file {file.filename}: {e}",
                exc_info=True
            )
            # If we recognized it as PPTX but extraction failed, still return a result
            # to indicate it's a supported format (even if extraction failed)
            return ExtractionResult(
                text=f"[PowerPoint extraction failed: {str(e)}]",
                extraction_method=ExtractionMethod.POWERPOINT_PARSER,
                document_type=DocumentType.PPTX,
            )

        # If no text was extracted but file is valid PPTX, return minimal result
        if not slide_texts:
            logger.warning(f"PowerPoint file {file.filename} has no extractable text")
            return ExtractionResult(
                text="[PowerPoint file with no extractable text content]",
                extraction_method=ExtractionMethod.POWERPOINT_PARSER,
                document_type=DocumentType.PPTX,
            )

        text_value = "\n\n".join(slide_texts)
        return ExtractionResult(
            text=text_value,
            extraction_method=ExtractionMethod.POWERPOINT_PARSER,
            document_type=DocumentType.PPTX,
        )

