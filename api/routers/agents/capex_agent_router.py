"""
CapEx Agent Router
Handles CapEx-specific agent operations including autofill
"""

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, BackgroundTasks
from typing import List, Optional, Dict, Any
from datetime import datetime
from sqlalchemy.orm import Session

from api.db.database import get_db
from api.core.middleware.auth import get_current_user
from api.entities.user import User
from api.services.file_processing_service import FileProcessingService
from orchestrator.capex_orchestrator import process_capex_auto_fill

import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/agents/capex", tags=["CapEx Agents"])

# Response Models
from pydantic import BaseModel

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
    files: Optional[List[UploadFile]] = File(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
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
            file_service = FileProcessingService()
            for file in files:
                content = await file_service.process_file(file)
                file_contents.append({
                    "filename": file.filename,
                    "content": content
                })
        
        # Process through orchestrator
        result = await process_capex_auto_fill(
            files=file_contents,
            user_context=user_context
        )
        
        return CapExFormResponse(
            success=True,
            capex_form=result.get("capex_form", {}),
            processing_time=result.get("processing_time", 0),
            overall_confidence=result.get("overall_confidence", 0),
            completed_steps=result.get("completed_steps", []),
            errors=result.get("errors", []),
            timestamp=datetime.now()
        )
        
    except Exception as e:
        logger.error(f"Autofill failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/test")
async def test_capex_agent(
    test_data: Dict[str, Any],
    agent_name: str = "autofill",
    current_user: User = Depends(get_current_user)
):
    """Test CapEx agent with sample data"""
    try:
        # TODO: Implement agent testing
        return {
            "success": True,
            "agent_name": agent_name,
            "test_result": "Agent test completed",
            "output": {}
        }
    except Exception as e:
        logger.error(f"Agent test failed: {e}")
        return {
            "success": False,
            "error": str(e)
        }

@router.get("/workflow")
async def get_capex_workflow(
    current_user: User = Depends(get_current_user)
):
    """Get the CapEx agent workflow configuration"""
    return {
        "workflow": {
            "name": "CapEx Autofill Workflow",
            "steps": [
                {
                    "step": 1,
                    "agent": "proposal_number",
                    "description": "Generate proposal number"
                },
                {
                    "step": 2,
                    "agent": "description_agent",
                    "description": "Generate description and summary"
                },
                {
                    "step": 3,
                    "agent": "cost_estimator",
                    "description": "Extract and calculate costs"
                },
                {
                    "step": 4,
                    "agent": "roi_estimator",
                    "description": "Calculate ROI and benefits"
                },
                {
                    "step": 5,
                    "agent": "justification_agent",
                    "description": "Generate business justification"
                },
                {
                    "step": 6,
                    "agent": "autofill_agent",
                    "description": "Complete form with all data"
                }
            ]
        }
    }