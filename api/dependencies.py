"""
Dependencies for FastAPI endpoints
"""

from typing import Optional

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from api.db.database import get_db as get_db_session
from api.framework.middleware.auth import get_current_user as get_user


def get_db() -> Session:
    """Get database session"""
    return get_db_session()


def get_current_user():
    """Get current authenticated user"""
    return get_user()
