"""
Authentication Service - Core authentication logic
"""

from typing import Optional, Dict, Any
from datetime import datetime, timedelta
import bcrypt
from sqlalchemy.orm import Session

from ..models import User, Role, Permission
from .token_service import TokenService
from .exceptions import AuthenticationError, AuthorizationError


class AuthService:
    """Core authentication and authorization service"""
    
    def __init__(self):
        self.token_service = TokenService()
    
    def authenticate(self, username: str, password: str, db: Session) -> Dict[str, Any]:
        """
        Authenticate user with username/password
        Returns token and user info
        """
        # Find user
        user = db.query(User).filter(User.username == username).first()
        if not user:
            raise AuthenticationError("Invalid credentials")
        
        # Verify password
        if not self._verify_password(password, user.password_hash):
            raise AuthenticationError("Invalid credentials")
        
        # Check if user is active
        if not user.is_active:
            raise AuthenticationError("User account is disabled")
        
        # Create token with claims
        claims = {
            "username": user.username,
            "email": user.email,
            "roles": [role.name for role in user.roles],
            "permissions": self._get_user_permissions(user)
        }
        
        token = self.token_service.create_token(str(user.id), claims)
        
        return {
            "token": token,
            "user": {
                "id": str(user.id),
                "username": user.username,
                "email": user.email,
                "roles": claims["roles"]
            }
        }
    
    def authorize(self, token: str, resource: str, action: str) -> bool:
        """
        Check if token has permission for resource/action
        """
        try:
            payload = self.token_service.verify_token(token)
            permissions = payload.get("permissions", [])
            
            # Check for exact permission match
            permission_string = f"{resource}:{action}"
            if permission_string in permissions:
                return True
            
            # Check for wildcard permissions
            if f"{resource}:*" in permissions:
                return True
            
            if "*:*" in permissions:  # Super admin
                return True
            
            return False
            
        except Exception:
            return False
    
    def get_current_user(self, token: str, db: Session) -> Optional[User]:
        """Get current user from token"""
        try:
            payload = self.token_service.verify_token(token)
            user_id = payload.get("sub")
            
            if not user_id:
                return None
            
            return db.query(User).filter(User.id == user_id).first()
            
        except Exception:
            return None
    
    def _verify_password(self, plain_password: str, hashed_password: str) -> bool:
        """Verify password against hash"""
        return bcrypt.checkpw(
            plain_password.encode('utf-8'),
            hashed_password.encode('utf-8')
        )
    
    def _get_user_permissions(self, user: User) -> list:
        """Get all permissions for user through roles"""
        permissions = set()
        
        for role in user.roles:
            for permission in role.permissions:
                permissions.add(f"{permission.resource}:{permission.action}")
        
        return list(permissions)