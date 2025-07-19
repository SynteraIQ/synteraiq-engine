from fastapi import APIRouter, Request, HTTPException, Depends
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session
import logging
from typing import Optional

from apps.api.services.oauth_service import oauth_service
from apps.api.config.oauth import validate_oauth_config
from apps.api.services.auth_service import AuthService
from apps.api.services.user_service import UserService
from apps.api.db.database import get_db
from apps.api.utils.jwt import create_jwt_token

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/oauth", tags=["OAuth"])

@router.get("/google")
async def google_oauth_initiate(request: Request, email: Optional[str] = None):
    """Initiate Google OAuth login flow."""
    try:
        missing_config = validate_oauth_config("google")
        if missing_config:
            raise HTTPException(
                status_code=500,
                detail=f"Missing required OAuth configuration: {', '.join(missing_config)}"
            )
        
        state = oauth_service.generate_state()
        request.session["oauth_state"] = state
        request.session["oauth_email"] = email
        
        auth_url = oauth_service.get_google_auth_url(state, email)
        return RedirectResponse(url=auth_url)
        
    except Exception as e:
        logger.error(f"Google OAuth initiation error: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to initiate OAuth flow")

@router.get("/microsoft")
async def microsoft_oauth_initiate(request: Request, email: Optional[str] = None):
    """Initiate Microsoft OAuth login flow."""
    try:
        missing_config = validate_oauth_config("microsoft")
        if missing_config:
            raise HTTPException(
                status_code=500,
                detail=f"Missing required OAuth configuration: {', '.join(missing_config)}"
            )
        
        state = oauth_service.generate_state()
        request.session["oauth_state"] = state
        request.session["oauth_email"] = email
        
        auth_url = oauth_service.get_microsoft_auth_url(state, email)
        return RedirectResponse(url=auth_url)
        
    except Exception as e:
        logger.error(f"Microsoft OAuth initiation error: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to initiate OAuth flow")

@router.get("/callback/google")
async def google_oauth_callback(
    request: Request,
    code: str,
    state: str,
    db: Session = Depends(get_db)
):
    """Handle Google OAuth callback."""
    try:
        # Validate state
        stored_state = request.session.get("oauth_state")
        if not oauth_service.validate_state(state, stored_state):
            raise HTTPException(status_code=400, detail="Invalid OAuth state")
        
        # Exchange code for token
        token_data = await oauth_service.exchange_code_for_token("google", code)
        access_token = token_data["access_token"]
        
        # Get user info
        user_info = await oauth_service.get_google_user_info(access_token)
        
        # Extract user data
        email = user_info.get("email")
        first_name = user_info.get("given_name", "")
        last_name = user_info.get("family_name", "")
        
        if not email:
            raise HTTPException(status_code=400, detail="Email not provided by Google")
        
        # Authenticate user
        auth_service = AuthService(db)
        user_service = UserService(db)
        
        auth_data = auth_service.authenticate_user(email)
        if not auth_data:
            # Create user if doesn't exist (optional - you might want to restrict this)
            user_data = {
                "email": email,
                "first_name": first_name,
                "last_name": last_name,
                "is_verified": True,
                "oauth_provider": "google",
                "oauth_id": user_info.get("id")
            }
            # You might want to create a default account or require admin approval
            raise HTTPException(status_code=403, detail="User not found. Please contact administrator.")
        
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
        
        # Clear OAuth state
        request.session.pop("oauth_state", None)
        request.session.pop("oauth_email", None)
        
        # Redirect to frontend with token
        redirect_url = f"http://localhost:3001/auth/callback?token={jwt_token}&success=true"
        return RedirectResponse(url=redirect_url)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Google OAuth callback error: {str(e)}")
        redirect_url = f"http://localhost:3001/auth/callback?error=oauth_failed"
        return RedirectResponse(url=redirect_url)

@router.get("/callback/microsoft")
async def microsoft_oauth_callback(
    request: Request,
    code: str,
    state: str,
    db: Session = Depends(get_db)
):
    """Handle Microsoft OAuth callback."""
    try:
        # Validate state
        stored_state = request.session.get("oauth_state")
        if not oauth_service.validate_state(state, stored_state):
            raise HTTPException(status_code=400, detail="Invalid OAuth state")
        
        # Exchange code for token
        token_data = await oauth_service.exchange_code_for_token("microsoft", code)
        access_token = token_data["access_token"]
        
        # Get user info
        user_info = await oauth_service.get_microsoft_user_info(access_token)
        
        # Extract user data
        email = user_info.get("mail") or user_info.get("userPrincipalName")
        first_name = user_info.get("givenName", "")
        last_name = user_info.get("surname", "")
        
        if not email:
            raise HTTPException(status_code=400, detail="Email not provided by Microsoft")
        
        # Authenticate user
        auth_service = AuthService(db)
        user_service = UserService(db)
        
        auth_data = auth_service.authenticate_user(email)
        if not auth_data:
            # Create user if doesn't exist (optional - you might want to restrict this)
            user_data = {
                "email": email,
                "first_name": first_name,
                "last_name": last_name,
                "is_verified": True,
                "oauth_provider": "microsoft",
                "oauth_id": user_info.get("id")
            }
            # You might want to create a default account or require admin approval
            raise HTTPException(status_code=403, detail="User not found. Please contact administrator.")
        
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
        
        # Clear OAuth state
        request.session.pop("oauth_state", None)
        request.session.pop("oauth_email", None)
        
        # Redirect to frontend with token
        redirect_url = f"http://localhost:3001/auth/callback?token={jwt_token}&success=true"
        return RedirectResponse(url=redirect_url)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Microsoft OAuth callback error: {str(e)}")
        redirect_url = f"http://localhost:3001/auth/callback?error=oauth_failed"
        return RedirectResponse(url=redirect_url)

@router.post("/refresh")
async def refresh_token(
    provider: str,
    refresh_token: str
):
    """Refresh OAuth access token."""
    try:
        new_token_data = await oauth_service.refresh_access_token(provider, refresh_token)
        return {"success": True, "token_data": new_token_data}
    except Exception as e:
        logger.error(f"Token refresh error: {str(e)}")
        raise HTTPException(status_code=400, detail="Failed to refresh token") 