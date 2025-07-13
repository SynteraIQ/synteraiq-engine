from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from typing import Optional
import logging
from pydantic import BaseModel

from services.auth_service import AuthService
from services.user_service import UserService
from services.account_service import AccountService
from db.database import get_db
from utils.jwt import create_jwt_token

class LoginRequest(BaseModel):
    email: str

logger = logging.getLogger(__name__)
router = APIRouter()

@router.post("/login")
async def login(request: LoginRequest, db: Session = Depends(get_db)):
    """
    Authenticate user by email and return tenant information
    """
    try:
        auth_service = AuthService(db)
        user_service = UserService(db)
        account_service = AccountService(db)
        
        # Authenticate user
        auth_data = auth_service.authenticate_user(request.email)
        if not auth_data:
            return {
                "success": False,
                "message": "User not found or account inactive"
            }
        
        # Update last login
        auth_service.update_last_login(auth_data["user"]["id"])
        
        # Generate JWT token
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
        
        # Determine redirect URL based on user roles
        redirect_url = "/dashboard"
        if any(role == "admin" for role in auth_data["roles"]):
            redirect_url = "/admin/schemas"
        elif any(role == "capex_admin" for role in auth_data["roles"]):
            redirect_url = "/capex"
        elif not auth_data["roles"]:  # New users or public access
            redirect_url = "/"  # Website landing page
        
        return {
            "success": True,
            "message": "Authentication successful",
            "token": jwt_token,
            "user": auth_data["user"],
            "account": auth_data["account"],
            "organization": auth_data.get("organization"),
            "redirect_url": redirect_url
        }
        
    except Exception as e:
        logger.error(f"Login error: {str(e)}")
        return {
            "success": False,
            "message": "Authentication failed"
        }

@router.post("/validate")
async def validate_token(token: str, db: Session = Depends(get_db)):
    """
    Validate JWT token and return user information
    """
    try:
        from utils.jwt import decode_jwt_token
        
        payload = decode_jwt_token(token)
        if not payload:
            raise HTTPException(status_code=401, detail="Invalid token")
        
        # Validate user access
        auth_service = AuthService(db)
        has_access = auth_service.validate_user_access(
            payload["user_id"], 
            payload["account_id"]
        )
        
        if not has_access:
            raise HTTPException(status_code=403, detail="Access denied")
        
        return {
            "success": True,
            "user_id": payload["user_id"],
            "email": payload["email"],
            "account_id": payload["account_id"],
            "account_slug": payload["account_slug"],
            "roles": payload["roles"]
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Token validation error: {str(e)}")
        raise HTTPException(status_code=401, detail="Token validation failed")

@router.get("/me")
async def get_current_user(token: str, db: Session = Depends(get_db)):
    """
    Get current user information from token
    """
    try:
        from utils.jwt import decode_jwt_token
        
        payload = decode_jwt_token(token)
        if not payload:
            raise HTTPException(status_code=401, detail="Invalid token")
        
        # Get user details
        user_service = UserService(db)
        user = user_service.get_user_by_id(payload["user_id"])
        
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        
        return {
            "success": True,
            "user": {
                "id": str(user.id),
                "email": user.email,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "is_verified": user.is_verified,
                "is_active": user.is_active
            },
            "account_id": payload["account_id"],
            "account_slug": payload["account_slug"],
            "roles": payload["roles"]
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get user error: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to get user information") 