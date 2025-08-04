"""
Token Service - JWT token management
"""

from datetime import datetime, timedelta
from typing import Dict, Any, Optional
import jwt
from jwt.exceptions import InvalidTokenError

from .exceptions import TokenError


class TokenService:
    """JWT Token management service"""
    
    def __init__(self, secret_key: str = None, algorithm: str = "HS256"):
        self.secret_key = secret_key or "your-secret-key"  # Should come from config
        self.algorithm = algorithm
        self.token_expiry = timedelta(hours=24)  # Default 24 hours
    
    def create_token(self, user_id: str, claims: Dict[str, Any] = None) -> str:
        """
        Create JWT token with user_id and additional claims
        """
        payload = {
            "sub": user_id,  # Subject (user ID)
            "iat": datetime.utcnow(),  # Issued at
            "exp": datetime.utcnow() + self.token_expiry,  # Expiration
        }
        
        # Add additional claims
        if claims:
            payload.update(claims)
        
        # Create token
        token = jwt.encode(payload, self.secret_key, algorithm=self.algorithm)
        
        return token
    
    def verify_token(self, token: str) -> Dict[str, Any]:
        """
        Verify and decode JWT token
        Returns payload if valid
        """
        try:
            # Decode token
            payload = jwt.decode(
                token,
                self.secret_key,
                algorithms=[self.algorithm]
            )
            
            return payload
            
        except jwt.ExpiredSignatureError:
            raise TokenError("Token has expired")
        except InvalidTokenError as e:
            raise TokenError(f"Invalid token: {str(e)}")
    
    def refresh_token(self, token: str) -> str:
        """
        Refresh token by creating new one with same claims
        """
        # Verify current token
        payload = self.verify_token(token)
        
        # Remove old timestamps
        payload.pop("iat", None)
        payload.pop("exp", None)
        
        # Extract user_id
        user_id = payload.pop("sub")
        
        # Create new token with refreshed expiry
        return self.create_token(user_id, payload)
    
    def get_token_expiry(self, token: str) -> Optional[datetime]:
        """Get token expiration time"""
        try:
            payload = jwt.decode(
                token,
                self.secret_key,
                algorithms=[self.algorithm],
                options={"verify_exp": False}  # Don't verify expiry
            )
            
            exp = payload.get("exp")
            if exp:
                return datetime.fromtimestamp(exp)
            
            return None
            
        except Exception:
            return None