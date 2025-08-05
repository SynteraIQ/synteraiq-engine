"""
Base Assistant Router
Unified API for AI assistants management
"""

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from api.db.database import get_db
from api.entities.core.user import User
from api.entities.integrations.assistant import Assistant, AssistantType
from api.framework.middleware.auth import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/assistants", tags=["Assistants"])


@router.get("/")
async def list_assistants(
    assistant_type: Optional[AssistantType] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List all available assistants"""
    query = db.query(Assistant).filter(Assistant.account_id == current_user.account_id)

    if assistant_type:
        query = query.filter(Assistant.type == assistant_type)

    assistants = query.all()

    return {"assistants": assistants, "total": len(assistants)}


@router.get("/types")
async def get_assistant_types(current_user: User = Depends(get_current_user)):
    """Get available assistant types"""
    return {
        "types": [
            {"name": "CAPEX", "description": "Capital Expenditure Assistant"},
            {"name": "OPEX", "description": "Operational Expenditure Assistant"},
            {"name": "HR", "description": "Human Resources Assistant"},
            {"name": "GENERAL", "description": "General Purpose Assistant"},
        ]
    }


@router.get("/{assistant_id}")
async def get_assistant(
    assistant_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get assistant details"""
    assistant = (
        db.query(Assistant)
        .filter(
            Assistant.id == assistant_id,
            Assistant.account_id == current_user.account_id,
        )
        .first()
    )

    if not assistant:
        raise HTTPException(status_code=404, detail="Assistant not found")

    return assistant


@router.post("/")
async def create_assistant(
    assistant_data: Dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a new assistant"""
    try:
        assistant = Assistant(
            **assistant_data,
            account_id=current_user.account_id,
            created_by=current_user.id,
        )

        db.add(assistant)
        db.commit()
        db.refresh(assistant)

        return {"success": True, "assistant": assistant}

    except Exception as e:
        db.rollback()
        logger.error(f"Failed to create assistant: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/{assistant_id}")
async def update_assistant(
    assistant_id: str,
    assistant_data: Dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update assistant configuration"""
    assistant = (
        db.query(Assistant)
        .filter(
            Assistant.id == assistant_id,
            Assistant.account_id == current_user.account_id,
        )
        .first()
    )

    if not assistant:
        raise HTTPException(status_code=404, detail="Assistant not found")

    for key, value in assistant_data.items():
        if hasattr(assistant, key):
            setattr(assistant, key, value)

    try:
        db.commit()
        db.refresh(assistant)
        return {"success": True, "assistant": assistant}
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to update assistant: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/{assistant_id}")
async def delete_assistant(
    assistant_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete an assistant"""
    assistant = (
        db.query(Assistant)
        .filter(
            Assistant.id == assistant_id,
            Assistant.account_id == current_user.account_id,
        )
        .first()
    )

    if not assistant:
        raise HTTPException(status_code=404, detail="Assistant not found")

    try:
        db.delete(assistant)
        db.commit()
        return {"success": True, "message": "Assistant deleted successfully"}
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to delete assistant: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/health")
async def health_check():
    """Check if assistant service is healthy"""
    return {"status": "healthy", "service": "assistants", "timestamp": datetime.now()}
