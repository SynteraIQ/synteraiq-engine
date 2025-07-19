"""
Smart Upload Router

This module provides FastAPI endpoints for intelligent AOP file upload processing
using the multi-agent system for data processing, validation, and enrichment.
"""

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.orm import Session
from typing import List, Dict, Any, Optional
import logging
from datetime import datetime

from apps.api.db.database import get_db
from apps.api.middleware.auth import get_current_user, User
from apps.api.services.smart_upload_service import SmartUploadService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/smart-upload", tags=["Smart Upload"])


@router.post("/aop")
async def upload_aop_with_ai(
    file: UploadFile = File(...),
    description: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Upload AOP file with intelligent multi-agent processing
    
    This endpoint uses AI agents to:
    - Auto-detect and map Excel columns
    - Clean and validate data
    - Enrich data with metadata and insights
    - Create AOP projects automatically
    """
    try:
        # Check if current_user is None
        if current_user is None:
            logger.error("current_user is None - authentication failed")
            raise HTTPException(
                status_code=401,
                detail="Authentication required"
            )
        
        # Validate file type
        if not file.filename.lower().endswith(('.xlsx', '.xls')):
            raise HTTPException(
                status_code=400,
                detail="Only Excel files (.xlsx, .xls) are supported"
            )
        
        # Read file content
        file_content = await file.read()
        
        if len(file_content) == 0:
            raise HTTPException(
                status_code=400,
                detail="File is empty"
            )
        
        # Check file size (10MB limit)
        if len(file_content) > 10 * 1024 * 1024:
            raise HTTPException(
                status_code=400,
                detail="File size exceeds 10MB limit"
            )
        
        logger.info(f"Processing AOP upload: {file.filename} by user {current_user.id}")
        
        # Initialize smart upload service
        smart_upload_service = SmartUploadService(db)
        
        # Process upload with multi-agent system
        result = await smart_upload_service.process_aop_upload(
            file_content=file_content,
            filename=file.filename,
            user_id=str(current_user.id),
            account_id=str(current_user.account_id),
            organization_id=str(current_user.organization_id),
            description=description
        )
        
        if not result['success']:
            raise HTTPException(
                status_code=400,
                detail=f"Upload processing failed: {result.get('error', 'Unknown error')}"
            )
        
        # Prepare response
        response = {
            "success": True,
            "message": f"Successfully processed {result['projects_created']} projects",
            "session_id": result['session_id'],
            "file_upload_id": result['file_upload_id'],
            "projects_created": result['projects_created'],
            "quality_score": result['quality_score'],
            "processing_time": result['processing_time'],
            "insights": result['insights'],
            "recommendations": result['recommendations'],
            "processing_details": {
                "steps_completed": len(result['processing_results'].get('processing_steps', [])),
                "overall_success": result['processing_results'].get('success', False),
                "agent_results": result['processing_results'].get('processing_steps', [])
            }
        }
        
        logger.info(f"AOP upload completed successfully: {result['projects_created']} projects created")
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"AOP upload failed: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Upload processing failed: {str(e)}"
        )


@router.get("/history")
async def get_upload_history(
    limit: int = 10,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get upload history with processing insights
    """
    try:
        smart_upload_service = SmartUploadService(db)
        
        history = await smart_upload_service.get_upload_history(
            account_id=str(current_user.account_id),
            organization_id=str(current_user.organization_id),
            limit=limit
        )
        
        return {
            "success": True,
            "history": history,
            "total_count": len(history)
        }
        
    except Exception as e:
        logger.error(f"Failed to get upload history: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve upload history: {str(e)}"
        )


@router.get("/details/{upload_id}")
async def get_upload_details(
    upload_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get detailed information about a specific upload
    """
    try:
        smart_upload_service = SmartUploadService(db)
        
        details = await smart_upload_service.get_upload_details(upload_id)
        
        if not details:
            raise HTTPException(
                status_code=404,
                detail="Upload not found"
            )
        
        return {
            "success": True,
            "upload_details": details
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get upload details: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve upload details: {str(e)}"
        )


@router.get("/status/{session_id}")
async def get_processing_status(
    session_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get real-time processing status for a specific session
    """
    try:
        # This would typically connect to a real-time status system
        # For now, we'll return a mock status
        return {
            "success": True,
            "session_id": session_id,
            "status": "completed",  # or "processing", "failed"
            "progress": 100,
            "message": "Processing completed successfully"
        }
        
    except Exception as e:
        logger.error(f"Failed to get processing status: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve processing status: {str(e)}"
        )


@router.post("/validate-preview")
async def validate_and_preview(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Validate and preview AOP file without creating projects
    """
    try:
        # Check if current_user is None
        if current_user is None:
            logger.error("current_user is None - authentication failed")
            raise HTTPException(
                status_code=401,
                detail="Authentication required"
            )
        
        logger.info(f"Validating AOP file: {file.filename} for user: {current_user.id}")
        
        # Validate file type
        if not file.filename.lower().endswith(('.xlsx', '.xls')):
            raise HTTPException(
                status_code=400,
                detail="Only Excel files (.xlsx, .xls) are supported"
            )
        
        # Read file content
        file_content = await file.read()
        
        if len(file_content) == 0:
            raise HTTPException(
                status_code=400,
                detail="File is empty"
            )
        
        # Initialize smart upload service
        smart_upload_service = SmartUploadService(db)
        
        # Process upload with multi-agent system (preview mode)
        result = await smart_upload_service.process_aop_upload(
            file_content=file_content,
            filename=file.filename,
            user_id=str(current_user.id),
            account_id=str(current_user.account_id),
            organization_id=str(current_user.organization_id),
            preview_mode=True  # Don't create projects
        )
        

        
        # Prepare preview response
        preview_data = []
        processing_results = result.get('processing_results', {}) if result else {}
        
        if result and result.get('success') and processing_results.get('final_data') is not None:
            # Convert first 10 rows to preview format
            df = processing_results['final_data']
            for _, row in df.head(10).iterrows():
                preview_data.append({
                    'project_name': str(row.get('project_name', '')),
                    'department': str(row.get('department', '')),
                    'budget_amount': float(row.get('budget_amount', 0)),
                    'fiscal_year': int(row.get('fiscal_year', datetime.now().year)),
                    'project_category': str(row.get('project_category', '')),
                    'risk_level': str(row.get('risk_level', 'Low')),
                    'priority_score': float(row.get('priority_score', 0))
                })
        
        # Safe access to processing_steps
        processing_steps = processing_results.get('processing_steps', [])
        validation_errors = []
        if len(processing_steps) > 1 and processing_steps[1]:
            validation_errors = processing_steps[1].get('errors', [])
        
        response = {
            "success": result.get('success', False) if result else False,
            "session_id": result.get('session_id', '') if result else '',
            "quality_score": result.get('quality_score', 0.0) if result else 0.0,
            "processing_time": result.get('processing_time', 0.0) if result else 0.0,
            "preview_data": preview_data,
            "total_rows": len(processing_results.get('final_data', [])) if result and result.get('success') else 0,
            "insights": result.get('insights', {}) if result else {},
            "recommendations": result.get('recommendations', []) if result else [],
            "validation_errors": validation_errors
        }
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"File validation failed: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"File validation failed: {str(e)}"
        ) 