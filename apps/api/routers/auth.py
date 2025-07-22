"""
Authentication Router

This module provides FastAPI endpoints for authentication.
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from typing import Optional
import logging

from apps.api.db.database import get_db
from apps.api.services.auth_service import AuthService
from apps.api.utils.jwt import create_jwt_token, decode_jwt_token

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Authentication"])

@router.post("/test-token")
async def generate_test_token(
    email: str = "test@example.com",
    db: Session = Depends(get_db)
):
    """
    Generate a test JWT token for development/testing purposes
    """
    try:
        logger.info(f"Generating test token for email: {email}")
        auth_service = AuthService(db)
        auth_data = auth_service.authenticate_user(email)
        
        if not auth_data:
            # Create a mock token for testing
            token_payload = {
                "user_id": "550e8400-e29b-41d4-a716-446655440000",
                "email": email,
                "account_id": "550e8400-e29b-41d4-a716-446655440001",
                "account_slug": "test-account",
                "organization_id": "550e8400-e29b-41d4-a716-446655440002",
                "organization_slug": "test-org",
                "roles": ["super_admin", "organization_admin"]
            }
        else:
            # Use real user data
            token_payload = {
                "user_id": auth_data["user"]["id"],
                "email": auth_data["user"]["email"],
                "account_id": auth_data["account"]["id"],
                "account_slug": auth_data["account"]["slug"],
                "roles": auth_data["roles"]
            }
            
            if auth_data.get("organization"):
                token_payload["organization_id"] = auth_data["organization"]["id"]
                token_payload["organization_slug"] = auth_data["organization"]["slug"]
        
        jwt_token = create_jwt_token(token_payload)
        
        return {
            "success": True,
            "token": jwt_token,
            "user": token_payload
        }
        
    except Exception as e:
        logger.error(f"Error generating test token: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to generate test token: {str(e)}"
        )

@router.get("/me")
async def get_current_user_info(
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Get current user information from JWT token
    """
    try:
        # Get token from Authorization header
        auth_header = request.headers.get("Authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            raise HTTPException(
                status_code=401,
                detail="Missing or invalid Authorization header"
            )
        
        token = auth_header.replace("Bearer ", "")
        
        # Decode JWT token
        payload = decode_jwt_token(token)
        if not payload:
            raise HTTPException(
                status_code=401,
                detail="Invalid token"
            )
        
        return {
            "success": True,
            "user": payload
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting user info: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to get user info: {str(e)}"
        )

@router.post("/setup-tier")
async def setup_tier(
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Setup tier for user (placeholder endpoint)
    """
    try:
        # Get token from Authorization header
        auth_header = request.headers.get("Authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            raise HTTPException(
                status_code=401,
                detail="Missing or invalid Authorization header"
            )
        
        token = auth_header.replace("Bearer ", "")
        
        # Decode JWT token
        payload = decode_jwt_token(token)
        if not payload:
            raise HTTPException(
                status_code=401,
                detail="Invalid token"
            )
        
        # For now, just return success
        return {
            "success": True,
            "message": "Tier setup completed",
            "user": payload
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error setting up tier: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to setup tier: {str(e)}"
        )

@router.post("/logout")
async def logout(
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Logout user (placeholder endpoint)
    """
    try:
        # Get token from Authorization header
        auth_header = request.headers.get("Authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            raise HTTPException(
                status_code=401,
                detail="Missing or invalid Authorization header"
            )
        
        token = auth_header.replace("Bearer ", "")
        
        # Decode JWT token to validate
        payload = decode_jwt_token(token)
        if not payload:
            raise HTTPException(
                status_code=401,
                detail="Invalid token"
            )
        
        # For now, just return success
        return {
            "success": True,
            "message": "Logout successful"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error during logout: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to logout: {str(e)}"
        ) 