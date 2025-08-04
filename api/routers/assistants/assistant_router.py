"""
Assistant API Router

Clean, unified API for all assistants
"""

from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel
from typing import Dict, Any, List, Optional
import logging

from assistants.core import AssistantRequest, AssistantType, get_engine
from assistants.core.registry import list_available_assistants

router = APIRouter(prefix="/assistants", tags=["assistants"])
logger = logging.getLogger(__name__)


class ProcessRequest(BaseModel):
    """Request model for processing assistant requests"""
    assistant_type: str
    user_input: str
    user_id: str
    context: Dict[str, Any] = {}


class ProcessResponse(BaseModel):
    """Response model for assistant processing"""
    assistant_type: str
    suggestions: Dict[str, Any]
    overall_confidence: float
    processing_time_ms: float
    success: bool
    error_message: Optional[str] = None


@router.get("/")
async def list_assistants():
    """List all available assistants and their capabilities"""
    try:
        assistants = list_available_assistants()
        return {
            "success": True,
            "assistants": assistants,
            "count": len(assistants)
        }
    except Exception as e:
        logger.error(f"Error listing assistants: {e}")
        raise HTTPException(status_code=500, detail="Failed to list assistants")


@router.post("/process")
async def process_request(
    request: ProcessRequest,
    background_tasks: BackgroundTasks
) -> ProcessResponse:
    """Process a request using the specified assistant"""
    try:
        # Convert string to AssistantType
        try:
            assistant_type = AssistantType(request.assistant_type.lower())
        except ValueError:
            raise HTTPException(
                status_code=400, 
                detail=f"Invalid assistant type: {request.assistant_type}"
            )
        
        # Create assistant request
        assistant_request = AssistantRequest(
            assistant_type=assistant_type,
            user_input=request.user_input,
            user_id=request.user_id,
            context=request.context
        )
        
        # Process the request
        engine = get_engine()
        response = await engine.process_request(assistant_request)
        
        # Convert suggestions to serializable format
        suggestions_dict = {}
        for field_name, suggestion in response.suggestions.items():
            suggestions_dict[field_name] = {
                "suggested_value": suggestion.suggested_value,
                "confidence": suggestion.confidence,
                "reasoning": suggestion.reasoning,
                "alternatives": suggestion.alternatives
            }
        
        return ProcessResponse(
            assistant_type=response.assistant_type.value,
            suggestions=suggestions_dict,
            overall_confidence=response.overall_confidence,
            processing_time_ms=response.processing_time_ms,
            success=response.success,
            error_message=response.error_message
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error processing assistant request: {e}")
        raise HTTPException(status_code=500, detail=f"Processing failed: {str(e)}")


@router.get("/{assistant_type}/fields")
async def get_assistant_fields(assistant_type: str):
    """Get field definitions for a specific assistant"""
    try:
        engine = get_engine()
        assistant = engine.get_assistant(assistant_type)
        
        if not assistant:
            raise HTTPException(
                status_code=404, 
                detail=f"Assistant type '{assistant_type}' not found"
            )
        
        fields = []
        for field in assistant.fields:
            field_dict = {
                "name": field.name,
                "field_type": field.field_type.value,
                "required": field.required,
                "description": field.description,
                "validation_rules": field.validation_rules
            }
            
            if field.enum_values:
                field_dict["enum_values"] = field.enum_values
            
            fields.append(field_dict)
        
        return {
            "success": True,
            "assistant_type": assistant_type,
            "fields": fields
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting assistant fields: {e}")
        raise HTTPException(status_code=500, detail="Failed to get assistant fields")


@router.post("/{assistant_type}/validate")
async def validate_field_value(
    assistant_type: str,
    field_name: str,
    value: Any,
    context: Dict[str, Any] = {}
):
    """Validate a field value for a specific assistant"""
    try:
        engine = get_engine()
        assistant = engine.get_assistant(assistant_type)
        
        if not assistant:
            raise HTTPException(
                status_code=404, 
                detail=f"Assistant type '{assistant_type}' not found"
            )
        
        is_valid = assistant.validate_suggestion(field_name, value, context)
        
        return {
            "success": True,
            "field_name": field_name,
            "value": value,
            "is_valid": is_valid
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error validating field: {e}")
        raise HTTPException(status_code=500, detail="Validation failed")


# Health check endpoint
@router.get("/health")
async def health_check():
    """Health check for assistant service"""
    try:
        assistants = list_available_assistants()
        return {
            "status": "healthy",
            "assistants_available": len(assistants),
            "timestamp": "2024-01-01T00:00:00Z"  # Replace with actual timestamp
        }
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        raise HTTPException(status_code=503, detail="Service unhealthy")