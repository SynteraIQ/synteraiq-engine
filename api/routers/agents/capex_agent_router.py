"""
CapEx Agent Router
Handles CapEx-specific agent operations including autofill
"""

import base64
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
)
from typing import Union
from sqlalchemy.orm import Session

from api.db.database import get_db
from api.entities.core.user import User
from api.framework.middleware.auth import get_current_user
from api.services.integrations.file_processing_service import FileProcessingService
from assistants.finance.capex.orchestrator import process_capex_auto_fill

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/agents/capex", tags=["CapEx Agents"])

# Response Models
from pydantic import BaseModel, Field


class CapExAutofillRequest(BaseModel):
    """Request model for CapEx autofill"""
    user_context: str = Field(..., min_length=10, max_length=10000)


class CapExFormResponse(BaseModel):
    success: bool
    capex_form: Dict[str, Any]
    processing_time: float
    overall_confidence: float
    completed_steps: List[str]
    errors: List[str]
    timestamp: datetime


@router.post("/autofill", response_model=CapExFormResponse)
async def autofill_capex_form(
    background_tasks: BackgroundTasks,
    user_context: str = Form(..., min_length=10, max_length=10000),
    files: List[UploadFile] = File(default=[]),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Generate CapEx form with intelligent autofill using agents

    Features:
    - Process user context and optional files
    - Extract costs, ROI, timelines automatically
    - Generate proposal numbers
    - Identify departments and priorities
    """
    try:
        # Process files if provided
        file_contents = []
        if files:
            for file in files:
                # Read file content
                content = await file.read()
                
                # Handle different file types
                file_info = {
                    "filename": file.filename,
                    "content_type": file.content_type,
                    "size": len(content)
                }
                
                # Try to decode as text, otherwise store as base64
                if file.content_type and file.content_type.startswith('text/'):
                    try:
                        file_info["content"] = content.decode('utf-8')
                        file_info["is_binary"] = False
                    except UnicodeDecodeError:
                        file_info["content"] = base64.b64encode(content).decode('utf-8')
                        file_info["is_binary"] = True
                else:
                    # Binary files (PDFs, images, etc.)
                    file_info["content"] = base64.b64encode(content).decode('utf-8')
                    file_info["is_binary"] = True
                
                file_contents.append(file_info)

        # Process through orchestrator
        result = await process_capex_auto_fill(
            context=user_context,
            project_data={"files": file_contents} if file_contents else {}
        )

        return CapExFormResponse(
            success=True,
            capex_form=result.get("capex_form", {}),
            processing_time=result.get("processing_time", 0),
            overall_confidence=result.get("overall_confidence", 0),
            completed_steps=result.get("completed_steps", []),
            errors=result.get("errors", []),
            timestamp=datetime.now(),
        )

    except Exception as e:
        logger.error(f"Autofill failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/autofill-json", response_model=CapExFormResponse)
async def autofill_capex_form_json(
    request: CapExAutofillRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Generate CapEx form with intelligent autofill using agents (JSON version)

    Features:
    - Process user context
    - Extract costs, ROI, timelines automatically
    - Generate proposal numbers
    - Identify departments and priorities
    """
    try:
        # Process through orchestrator
        result = await process_capex_auto_fill(
            context=request.user_context,
            project_data={}
        )

        return CapExFormResponse(
            success=True,
            capex_form=result.get("capex_form", {}),
            processing_time=result.get("processing_time", 0),
            overall_confidence=result.get("overall_confidence", 0),
            completed_steps=result.get("completed_steps", []),
            errors=result.get("errors", []),
            timestamp=datetime.now(),
        )

    except Exception as e:
        logger.error(f"Autofill failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/autofill-form", response_model=CapExFormResponse)
async def autofill_capex_form_multipart(
    background_tasks: BackgroundTasks,
    user_context: str = Form(..., min_length=10, max_length=10000),
    files: List[UploadFile] = File(default=[]),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Generate CapEx form with intelligent autofill using agents (Form/multipart version)

    Features:
    - Process user context and optional files
    - Extract costs, ROI, timelines automatically
    - Generate proposal numbers
    - Identify departments and priorities
    """
    try:
        # Process files if provided
        file_contents = []
        if files:
            for file in files:
                # Read file content
                content = await file.read()
                
                # Handle different file types
                file_info = {
                    "filename": file.filename,
                    "content_type": file.content_type,
                    "size": len(content)
                }
                
                # Try to decode as text, otherwise store as base64
                if file.content_type and file.content_type.startswith('text/'):
                    try:
                        file_info["content"] = content.decode('utf-8')
                        file_info["is_binary"] = False
                    except UnicodeDecodeError:
                        file_info["content"] = base64.b64encode(content).decode('utf-8')
                        file_info["is_binary"] = True
                else:
                    # Binary files (PDFs, images, etc.)
                    file_info["content"] = base64.b64encode(content).decode('utf-8')
                    file_info["is_binary"] = True
                
                file_contents.append(file_info)

        # Process through orchestrator
        result = await process_capex_auto_fill(
            context=user_context,
            project_data={"files": file_contents} if file_contents else {}
        )

        return CapExFormResponse(
            success=True,
            capex_form=result.get("capex_form", {}),
            processing_time=result.get("processing_time", 0),
            overall_confidence=result.get("overall_confidence", 0),
            completed_steps=result.get("completed_steps", []),
            errors=result.get("errors", []),
            timestamp=datetime.now(),
        )

    except Exception as e:
        logger.error(f"Autofill failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/test")
async def test_capex_agent(
    test_data: Dict[str, Any],
    agent_name: str = "autofill",
    current_user: User = Depends(get_current_user),
):
    """Test CapEx agent with sample data"""
    try:
        # TODO: Implement agent testing
        return {
            "success": True,
            "agent_name": agent_name,
            "test_result": "Agent test completed",
            "output": {},
        }
    except Exception as e:
        logger.error(f"Agent test failed: {e}")
        return {"success": False, "error": str(e)}


@router.get("/workflow")
async def get_capex_workflow(current_user: User = Depends(get_current_user)):
    """Get the CapEx agent workflow configuration"""
    return {
        "workflow": {
            "name": "CapEx Autofill Workflow",
            "steps": [
                {
                    "step": 1,
                    "agent": "proposal_number",
                    "description": "Generate proposal number",
                },
                {
                    "step": 2,
                    "agent": "description_agent",
                    "description": "Generate description and summary",
                },
                {
                    "step": 3,
                    "agent": "cost_estimator",
                    "description": "Extract and calculate costs",
                },
                {
                    "step": 4,
                    "agent": "roi_estimator",
                    "description": "Calculate ROI and benefits",
                },
                {
                    "step": 5,
                    "agent": "justification_agent",
                    "description": "Generate business justification",
                },
                {
                    "step": 6,
                    "agent": "autofill_agent",
                    "description": "Complete form with all data",
                },
            ],
        }
    }
