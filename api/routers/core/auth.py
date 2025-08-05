"""
Authentication Router

This module provides FastAPI endpoints for authentication.
"""

import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from api.db.database import get_db
from api.entities.core.user import User
from api.framework.auth import create_jwt_token, decode_jwt_token
from api.services.core import AuthService


class LoginRequest(BaseModel):
    email: str
    password: str

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Authentication"])


@router.get("/test-token")
async def get_test_token(db: Session = Depends(get_db)):
    """
    Get a test JWT token for development/testing purposes (GET method for frontend)
    """
    try:
        # Use the admin demo user by default
        email = "admin@demo.com"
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
                "roles": ["super_admin", "organization_admin"],
            }
            
            jwt_token = create_jwt_token(token_payload)
            
            return {
                "success": True,
                "access_token": jwt_token,
                "token_type": "bearer",
                "user": {
                    "id": token_payload["user_id"],
                    "email": email,
                    "first_name": "Test",
                    "last_name": "User",
                    "is_verified": True,
                    "is_active": True
                },
                "account": {
                    "id": token_payload["account_id"],
                    "name": "Test Account",
                    "slug": token_payload["account_slug"]
                },
                "organization": {
                    "id": token_payload["organization_id"],
                    "name": "Test Organization",
                    "slug": token_payload["organization_slug"]
                },
                "roles": token_payload["roles"]
            }
        else:
            # Use real user data
            token_payload = {
                "user_id": auth_data["user"]["id"],
                "email": auth_data["user"]["email"],
                "account_id": auth_data["account"]["id"],
                "account_slug": auth_data["account"]["slug"],
                "roles": auth_data["roles"],
            }

            if auth_data.get("organization"):
                token_payload["organization_id"] = auth_data["organization"]["id"]
                token_payload["organization_slug"] = auth_data["organization"]["slug"]

            jwt_token = create_jwt_token(token_payload)

            return {
                "success": True,
                "access_token": jwt_token,
                "token_type": "bearer",
                "user": auth_data["user"],
                "account": auth_data["account"],
                "organization": auth_data.get("organization"),
                "roles": auth_data["roles"]
            }

    except Exception as e:
        logger.error(f"Error generating test token: {str(e)}")
        raise HTTPException(
            status_code=500, detail=f"Failed to generate test token: {str(e)}"
        )


@router.post("/test-token")
async def generate_test_token(
    email: str = "admin@demo.com", db: Session = Depends(get_db)
):
    """
    Generate a test JWT token for development/testing purposes (POST method)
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
                "roles": ["super_admin", "organization_admin"],
            }
            
            jwt_token = create_jwt_token(token_payload)
            
            return {
                "success": True,
                "access_token": jwt_token,
                "token_type": "bearer",
                "user": {
                    "id": token_payload["user_id"],
                    "email": email,
                    "first_name": "Test",
                    "last_name": "User",
                    "is_verified": True,
                    "is_active": True
                },
                "account": {
                    "id": token_payload["account_id"],
                    "name": "Test Account",
                    "slug": token_payload["account_slug"]
                },
                "organization": {
                    "id": token_payload["organization_id"],
                    "name": "Test Organization",
                    "slug": token_payload["organization_slug"]
                },
                "roles": token_payload["roles"]
            }
        else:
            # Use real user data
            token_payload = {
                "user_id": auth_data["user"]["id"],
                "email": auth_data["user"]["email"],
                "account_id": auth_data["account"]["id"],
                "account_slug": auth_data["account"]["slug"],
                "roles": auth_data["roles"],
            }

            if auth_data.get("organization"):
                token_payload["organization_id"] = auth_data["organization"]["id"]
                token_payload["organization_slug"] = auth_data["organization"]["slug"]

            jwt_token = create_jwt_token(token_payload)

            return {
                "success": True,
                "access_token": jwt_token,
                "token_type": "bearer",
                "user": auth_data["user"],
                "account": auth_data["account"],
                "organization": auth_data.get("organization"),
                "roles": auth_data["roles"]
            }

    except Exception as e:
        logger.error(f"Error generating test token: {str(e)}")
        raise HTTPException(
            status_code=500, detail=f"Failed to generate test token: {str(e)}"
        )


@router.get("/me")
async def get_current_user_info(request: Request, db: Session = Depends(get_db)):
    """
    Get current user information from JWT token
    """
    try:  # Get token from Authorization header
        auth_header = request.headers.get("Authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            raise HTTPException(
                status_code=401, detail="Missing or invalid Authorization header"
            )

        token = auth_header.replace("Bearer ", "")  # Decode JWT token
        payload = decode_jwt_token(token)
        if not payload:
            raise HTTPException(status_code=401, detail="Invalid token")

        return {"success": True, "user": payload}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting user info: {str(e)}")
        raise HTTPException(
            status_code=500, detail=f"Failed to get user info: {str(e)}"
        )


@router.post("/login")
async def login(
    request: LoginRequest,
    db: Session = Depends(get_db)
):
    """
    Login user with email and password
    """
    try:
        from api.framework.auth.auth import verify_password
        
        # Check if user exists
        user = db.query(User).filter(User.email == request.email).first()
        if not user:
            raise HTTPException(
                status_code=401,
                detail="Invalid email or password"
            )
        
        # Verify password
        if not verify_password(request.password, user.password_hash):
            raise HTTPException(
                status_code=401,
                detail="Invalid email or password"
            )
        
        # Authenticate and get user data
        auth_service = AuthService(db)
        auth_data = auth_service.authenticate_user(request.email)
        
        if not auth_data:
            raise HTTPException(
                status_code=401,
                detail="Authentication failed"
            )
        
        # Update last login
        auth_service.update_last_login(auth_data["user"]["id"])
        
        # Generate JWT token
        token_payload = {
            "user_id": auth_data["user"]["id"],
            "email": auth_data["user"]["email"],
            "account_id": auth_data["account"]["id"],
            "account_slug": auth_data["account"]["slug"],
            "roles": auth_data["roles"],
        }
        
        if auth_data.get("organization"):
            token_payload["organization_id"] = auth_data["organization"]["id"]
            token_payload["organization_slug"] = auth_data["organization"]["slug"]
        
        jwt_token = create_jwt_token(token_payload)
        
        return {
            "success": True,
            "access_token": jwt_token,
            "token_type": "bearer",
            "user": auth_data["user"],
            "account": auth_data["account"],
            "organization": auth_data.get("organization"),
            "roles": auth_data["roles"]
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Login error: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Login failed: {str(e)}"
        )


@router.post("/logout")
async def logout(request: Request, db: Session = Depends(get_db)):
    """
    Logout user (placeholder endpoint)
    """
    try:  # Get token from Authorization header
        auth_header = request.headers.get("Authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            raise HTTPException(
                status_code=401, detail="Missing or invalid Authorization header"
            )

        token = auth_header.replace("Bearer ", "")  # Decode JWT token to validate
        payload = decode_jwt_token(token)
        if not payload:
            raise HTTPException(
                status_code=401, detail="Invalid token"
            )  # For now, just return success
        return {"success": True, "message": "Logout successful"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error during logout: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to logout: {str(e)}")
