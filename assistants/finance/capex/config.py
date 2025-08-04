"""
Configuration for CapEx autofill service
"""
import os
from typing import Dict, Any

class AutofillConfig:
    """Configuration for autofill service"""
    
    # Token limits
    MAX_INPUT_TOKENS = int(os.getenv("AUTOFILL_MAX_INPUT_TOKENS", "100000"))
    MAX_TOTAL_TOKENS = int(os.getenv("AUTOFILL_MAX_TOTAL_TOKENS", "120000"))
    
    # File size limits
    MAX_FILE_SIZE_MB = int(os.getenv("AUTOFILL_MAX_FILE_SIZE_MB", "10"))
    
    # Content limits
    MAX_EXCEL_ROWS = int(os.getenv("AUTOFILL_MAX_EXCEL_ROWS", "1000"))
    MAX_EXCEL_COLUMNS = int(os.getenv("AUTOFILL_MAX_EXCEL_COLUMNS", "20"))
    MAX_PDF_PAGES = int(os.getenv("AUTOFILL_MAX_PDF_PAGES", "50"))
    MAX_WORD_PARAGRAPHS = int(os.getenv("AUTOFILL_MAX_WORD_PARAGRAPHS", "500"))
    
    # Model selection thresholds
    GPT35_THRESHOLD_TOKENS = int(os.getenv("AUTOFILL_GPT35_THRESHOLD", "50000"))
    
    # Default models
    DEFAULT_MODEL = os.getenv("AUTOFILL_DEFAULT_MODEL", "gpt-4o")
    FALLBACK_MODEL = os.getenv("AUTOFILL_FALLBACK_MODEL", "gpt-3.5-turbo-16k")
    
    # Temperature settings
    DEFAULT_TEMPERATURE = float(os.getenv("AUTOFILL_TEMPERATURE", "0.3"))
    
    @classmethod
    def get_config(cls) -> Dict[str, Any]:
        """Get all configuration as dictionary"""
        return {
            "max_input_tokens": cls.MAX_INPUT_TOKENS,
            "max_total_tokens": cls.MAX_TOTAL_TOKENS,
            "max_file_size_mb": cls.MAX_FILE_SIZE_MB,
            "max_excel_rows": cls.MAX_EXCEL_ROWS,
            "max_excel_columns": cls.MAX_EXCEL_COLUMNS,
            "max_pdf_pages": cls.MAX_PDF_PAGES,
            "max_word_paragraphs": cls.MAX_WORD_PARAGRAPHS,
            "gpt35_threshold_tokens": cls.GPT35_THRESHOLD_TOKENS,
            "default_model": cls.DEFAULT_MODEL,
            "fallback_model": cls.FALLBACK_MODEL,
            "default_temperature": cls.DEFAULT_TEMPERATURE,
        } 