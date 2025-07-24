import logging
from typing import List, Dict, Any
from fastapi import UploadFile, HTTPException
import pandas as pd
from io import BytesIO
import PyPDF2
import docx
import re
import tiktoken
from assistants.capex.chains.autofill_chain import get_autofill_chain
from assistants.capex.config import AutofillConfig

logger = logging.getLogger(__name__)

# Use configuration values
MAX_INPUT_TOKENS = AutofillConfig.MAX_INPUT_TOKENS
MAX_TOTAL_TOKENS = AutofillConfig.MAX_TOTAL_TOKENS
MAX_FILE_SIZE_MB = AutofillConfig.MAX_FILE_SIZE_MB
MAX_EXCEL_ROWS = AutofillConfig.MAX_EXCEL_ROWS
MAX_PDF_PAGES = AutofillConfig.MAX_PDF_PAGES
MAX_WORD_PARAGRAPHS = AutofillConfig.MAX_WORD_PARAGRAPHS
GPT35_THRESHOLD_TOKENS = AutofillConfig.GPT35_THRESHOLD_TOKENS
DEFAULT_MODEL = AutofillConfig.DEFAULT_MODEL
FALLBACK_MODEL = AutofillConfig.FALLBACK_MODEL
DEFAULT_TEMPERATURE = AutofillConfig.DEFAULT_TEMPERATURE

def count_tokens(text: str, model: str = "gpt-4o") -> int:
    """Count tokens in text using tiktoken."""
    try:
        encoding = tiktoken.encoding_for_model(model)
        return len(encoding.encode(text))
    except Exception as e:
        logger.warning(f"Could not count tokens: {e}")
        # Fallback: rough estimate (1 token ≈ 4 characters)
        return len(text) // 4

def truncate_text_to_tokens(text: str, max_tokens: int, model: str = "gpt-4o") -> str:
    """Truncate text to fit within token limit."""
    try:
        encoding = tiktoken.encoding_for_model(model)
        tokens = encoding.encode(text)
        if len(tokens) <= max_tokens:
            return text
        
        # Truncate to max_tokens
        truncated_tokens = tokens[:max_tokens]
        truncated_text = encoding.decode(truncated_tokens)
        
        # Add truncation notice
        truncated_text += "\n\n[Content truncated due to length limits]"
        
        logger.warning(f"Text truncated from {len(tokens)} to {max_tokens} tokens")
        return truncated_text
    except Exception as e:
        logger.warning(f"Could not truncate tokens: {e}")
        # Fallback: character-based truncation
        if len(text) <= max_tokens * 4:
            return text
        return text[:max_tokens * 4] + "\n\n[Content truncated due to length limits]"

async def handle_full_autofill(files: List[UploadFile], user_notes: str = "") -> Dict[str, Any]:
    """
    Handle full autofill with multiple file uploads and user notes.
    
    Args:
        files: List of uploaded files (Excel, PDF, Word, etc.)
        user_notes: Additional notes from the user
        
    Returns:
        Dict containing structured autofill suggestions
    """
    try:
        # Extract text from all uploaded files
        extracted_texts = []
        total_tokens = 0
        
        for file in files:
            try:
                text = await extract_text_from_file(file)
                if text:
                    file_text = f"File: {file.filename}\n{text}"
                    file_tokens = count_tokens(file_text)
                    
                    # Check if adding this file would exceed limits
                    if total_tokens + file_tokens > MAX_INPUT_TOKENS:
                        logger.warning(f"Skipping {file.filename} - would exceed token limit")
                        continue
                    
                    extracted_texts.append(file_text)
                    total_tokens += file_tokens
                    
            except Exception as e:
                logger.warning(f"Failed to extract text from {file.filename}: {e}")
                continue
        
        # Combine all extracted text
        combined_text = "\n\n".join(extracted_texts)
        
        # Prepare input for AI processing
        user_input = f"""
User Notes:
{user_notes}

Extracted Document Content:
{combined_text}
"""
        
        # Check total token count and truncate if necessary
        total_input_tokens = count_tokens(user_input)
        logger.info(f"Total input tokens: {total_input_tokens}")
        
        # Choose model based on token count
        if total_input_tokens > MAX_INPUT_TOKENS:
            user_input = truncate_text_to_tokens(user_input, MAX_INPUT_TOKENS)
            logger.warning(f"Input truncated to {MAX_INPUT_TOKENS} tokens")
            model_name = DEFAULT_MODEL
        elif total_input_tokens > GPT35_THRESHOLD_TOKENS:  # Use GPT-3.5-turbo for large inputs
            model_name = FALLBACK_MODEL
            logger.info(f"Using {FALLBACK_MODEL} for large input ({total_input_tokens} tokens)")
        else:
            model_name = DEFAULT_MODEL
        
        # Get AI suggestions using the autofill chain
        chain = get_autofill_chain(temperature=DEFAULT_TEMPERATURE, model=model_name)
        
        try:
            # Use async if available
            if hasattr(chain, "arun"):
                result = await chain.arun({
                    "user_input": user_input,
                    "similar_examples": ""
                })
            else:
                result = chain.run({
                    "user_input": user_input,
                    "similar_examples": ""
                })
        except Exception as e:
            # If rate limit exceeded, try with fallback model
            if "rate_limit_exceeded" in str(e) or "429" in str(e):
                logger.warning(f"Rate limit exceeded, falling back to {FALLBACK_MODEL}")
                fallback_chain = get_autofill_chain(temperature=DEFAULT_TEMPERATURE, model=FALLBACK_MODEL)
                
                if hasattr(fallback_chain, "arun"):
                    result = await fallback_chain.arun({
                        "user_input": user_input,
                        "similar_examples": ""
                    })
                else:
                    result = fallback_chain.run({
                        "user_input": user_input,
                        "similar_examples": ""
                    })
            else:
                raise e
        
        logger.info("Full autofill LLM result: %s", result)
        
        # Parse the result into structured fields
        parsed = parse_llm_output(result)
        
        return {
            "files_processed": len(files),
            "text_extracted": bool(combined_text.strip()),
            "suggestion": parsed,
            "tokens_used": total_input_tokens,
            "files_skipped": len(files) - len(extracted_texts)
        }
        
    except Exception as e:
        logger.error(f"Full autofill error: {e}")
        raise HTTPException(status_code=500, detail=f"Full autofill failed: {str(e)}")

async def extract_text_from_file(file: UploadFile) -> str:
    """
    Extract text from various file types with size limits.
    
    Args:
        file: Uploaded file
        
    Returns:
        Extracted text content
    """
    try:
        # Check file size
        content = await file.read()
        file_size_mb = len(content) / (1024 * 1024)
        
        if file_size_mb > MAX_FILE_SIZE_MB:
            logger.warning(f"File {file.filename} too large ({file_size_mb:.2f}MB), skipping")
            return ""
        
        file_extension = file.filename.lower().split('.')[-1] if '.' in file.filename else ''
        
        if file_extension in ['xlsx', 'xls']:
            return extract_text_from_excel(content)
        elif file_extension == 'pdf':
            return extract_text_from_pdf(content)
        elif file_extension in ['docx', 'doc']:
            return extract_text_from_word(content)
        elif file_extension in ['txt', 'csv']:
            return content.decode('utf-8', errors='ignore')
        else:
            logger.warning(f"Unsupported file type: {file_extension}")
            return ""
            
    except Exception as e:
        logger.error(f"Error extracting text from {file.filename}: {e}")
        return ""

def extract_text_from_excel(content: bytes) -> str:
    """Extract text from Excel files with row limits."""
    try:
        df = pd.read_excel(BytesIO(content))
        
        # Limit rows to prevent excessive tokens
        if len(df) > MAX_EXCEL_ROWS:
            logger.warning(f"Excel file has {len(df)} rows, limiting to {MAX_EXCEL_ROWS}")
            df = df.head(MAX_EXCEL_ROWS)
        
        # Convert DataFrame to string representation, but limit columns too
        if len(df.columns) > AutofillConfig.MAX_EXCEL_COLUMNS:
            logger.warning(f"Excel file has {len(df.columns)} columns, limiting to first {AutofillConfig.MAX_EXCEL_COLUMNS}")
            df = df.iloc[:, :AutofillConfig.MAX_EXCEL_COLUMNS]
        
        return df.to_string(index=False, max_rows=MAX_EXCEL_ROWS)
    except Exception as e:
        logger.error(f"Error reading Excel file: {e}")
        return ""

def extract_text_from_pdf(content: bytes) -> str:
    """Extract text from PDF files with page limits."""
    try:
        pdf_reader = PyPDF2.PdfReader(BytesIO(content))
        
        # Limit pages to prevent excessive tokens
        if len(pdf_reader.pages) > MAX_PDF_PAGES:
            logger.warning(f"PDF has {len(pdf_reader.pages)} pages, limiting to {MAX_PDF_PAGES}")
            pages_to_process = pdf_reader.pages[:MAX_PDF_PAGES]
        else:
            pages_to_process = pdf_reader.pages
        
        text = ""
        for page in pages_to_process:
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n"
        
        return text
    except Exception as e:
        logger.error(f"Error reading PDF file: {e}")
        return ""

def extract_text_from_word(content: bytes) -> str:
    """Extract text from Word documents with paragraph limits."""
    try:
        doc = docx.Document(BytesIO(content))
        text = ""
        paragraph_count = 0
        
        for paragraph in doc.paragraphs:
            if paragraph_count >= AutofillConfig.MAX_WORD_PARAGRAPHS:
                logger.warning(f"Word document has many paragraphs, limiting to {AutofillConfig.MAX_WORD_PARAGRAPHS}")
                break
            
            if paragraph.text.strip():
                text += paragraph.text + "\n"
                paragraph_count += 1
        
        return text
    except Exception as e:
        logger.error(f"Error reading Word file: {e}")
        return ""

def parse_llm_output(output: str) -> Dict[str, str]:
    """
    Parse the LLM output into structured fields.
    
    Args:
        output: Raw LLM response
        
    Returns:
        Dict with parsed fields
    """
    fields = {
        "Description": "",
        "Cost Details": "", 
        "Justification": "",
        "Project Type": "",
        "Department": "",
        "Priority": "",
        "Timeline": ""
    }
    
    # Try to extract structured fields
    for key in fields:
        # Match lines like 'Description: ...' or '**Description**: ...'
        pattern = rf"{key}\s*[:：\-\n]+(.+?)(?=(\n\s*[A-Z][a-zA-Z ]*\s*[:：\-\n]|$))"
        match = re.search(pattern, output, re.DOTALL | re.IGNORECASE)
        if match:
            fields[key] = match.group(1).strip()
    
    # If all fields are empty, return raw output
    if all(not v for v in fields.values()):
        return {"raw": output}
    
    return fields 