from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from pydantic import BaseModel
import logging
from assistants.capex.chains.autofill_chain import get_autofill_chain
from assistants.capex.services.full_autofill_service import handle_full_autofill
import re
from typing import List

router = APIRouter()

def parse_llm_output(output: str):
    """
    Parse the LLM output into Description, Cost Details, and Justification fields.
    Returns a dict with these fields if found, else returns the raw output.
    """
    fields = {"Description": "", "Cost Details": "", "Justification": ""}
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

class AutoFillRequest(BaseModel):
    user_text: str
    text_extracted_from_file: str = ""
    similar_examples: str = ""
    temperature: float = 0.3
    model: str = "gpt-4o"

async def fetch_similar_proposals(user_text: str) -> str:
    # Placeholder for vector DB or retrieval logic
    # For now, just return an empty string or a mock
    # In production, replace with actual retrieval logic
    return ""

@router.post("/autofill/proposal")
async def autofill_proposal(req: AutoFillRequest):
    try:
        # Fetch similar proposals from vector DB (placeholder)
        similar_examples = req.similar_examples
        if not similar_examples:
            similar_examples = await fetch_similar_proposals(req.user_text)

        # Augment and combine the prompt input
        user_input = f"""
User Free Text:
{req.user_text}

Uploaded Document Content:
{req.text_extracted_from_file}
"""
        chain = get_autofill_chain(temperature=req.temperature, model=req.model)
        # Use async if available
        if hasattr(chain, "arun"):
            result = await chain.arun({
                "user_input": user_input,
                "similar_examples": similar_examples
            })
        else:
            result = chain.run({
                "user_input": user_input,
                "similar_examples": similar_examples
            })
        logging.info("Autofill LLM result: %s", result)
        parsed = parse_llm_output(result)
        return {"suggestion": parsed}
    except Exception as e:
        logging.error(f"Autofill proposal error: {e}")
        raise HTTPException(status_code=500, detail="Autofill proposal failed.")


@router.post("/autofill/full")
async def autofill_with_files(
    files: List[UploadFile] = File(...),
    user_notes: str = Form("")
):
    """
    Full autofill endpoint that processes multiple file uploads and user notes.
    
    Args:
        files: List of uploaded files (Excel, PDF, Word, etc.)
        user_notes: Additional notes from the user
        
    Returns:
        Dict containing structured autofill suggestions
    """
    result = await handle_full_autofill(files=files, user_notes=user_notes)
    return {"suggestion": result}

