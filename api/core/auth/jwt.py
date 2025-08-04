from jwt import encode, decode, ExpiredSignatureError, InvalidTokenError
import os
from datetime import datetime, timedelta
from typing import Dict, Any, Optional

# JWT Configuration
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "your-secret-key-change-in-production")
JWT_ALGORITHM = "HS256"
JWT_EXPIRATION_HOURS = 24

def create_jwt_token(payload: Dict[str, Any]) -> str:
    """Create a JWT token with the given payload."""
    expiration = datetime.utcnow() + timedelta(hours=JWT_EXPIRATION_HOURS)
    
    token_payload = {
        **payload,
        "exp": expiration,
        "iat": datetime.utcnow(),
        "iss": "synteraiq-engine"
    }
    
    return encode(token_payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)

def decode_jwt_token(token: str) -> Optional[Dict[str, Any]]:
    """Decode and validate a JWT token."""
    try:
        payload = decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        return payload
    except ExpiredSignatureError:
        return None
    except InvalidTokenError:
        return None

def verify_jwt_token(token: str) -> bool:
    """Verify if a JWT token is valid."""
    return decode_jwt_token(token) is not None 