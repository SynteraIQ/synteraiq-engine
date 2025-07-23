import logging
from typing import List, Dict, Any
from fastapi import UploadFile, HTTPException
import pandas as pd
from io import BytesIO
import PyPDF2
import docx
import re
from assistants.capex.chains.autofill_chain import get_autofill_chain

logger = logging.getLogger(__name__)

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
        for file in files:
            try:
                text = await extract_text_from_file(file)
                if text:
                    extracted_texts.append(f"File: {file.filename}\n{text}")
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
        
        # Get AI suggestions using the autofill chain
        chain = get_autofill_chain(temperature=0.3, model="gpt-4o")
        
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
        
        logger.info("Full autofill LLM result: %s", result)
        
        # Parse the result into structured fields
        parsed = parse_llm_output(result)
        
        return {
            "files_processed": len(files),
            "text_extracted": bool(combined_text.strip()),
            "suggestion": parsed
        }
        
    except Exception as e:
        logger.error(f"Full autofill error: {e}")
        raise HTTPException(status_code=500, detail=f"Full autofill failed: {str(e)}")

async def extract_text_from_file(file: UploadFile) -> str:
    """
    Extract text from various file types.
    
    Args:
        file: Uploaded file
        
    Returns:
        Extracted text content
    """
    try:
        content = await file.read()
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
    """Extract text from Excel files."""
    try:
        df = pd.read_excel(BytesIO(content))
        # Convert DataFrame to string representation
        return df.to_string(index=False)
    except Exception as e:
        logger.error(f"Error reading Excel file: {e}")
        return ""

def extract_text_from_pdf(content: bytes) -> str:
    """Extract text from PDF files."""
    try:
        pdf_reader = PyPDF2.PdfReader(BytesIO(content))
        text = ""
        for page in pdf_reader.pages:
            text += page.extract_text() + "\n"
        return text
    except Exception as e:
        logger.error(f"Error reading PDF file: {e}")
        return ""

def extract_text_from_word(content: bytes) -> str:
    """Extract text from Word documents."""
    try:
        doc = docx.Document(BytesIO(content))
        text = ""
        for paragraph in doc.paragraphs:
            text += paragraph.text + "\n"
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