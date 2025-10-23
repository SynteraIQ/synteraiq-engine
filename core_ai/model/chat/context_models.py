"""
Context Models - Pydantic models for Context operations.
"""

from typing import List, Dict, Any, Literal, Optional, Union
from pydantic import BaseModel, Field
import uuid
from datetime import datetime

class ContextManagerConfig(BaseModel):
    """Context manager configuration."""
    id: str = Field(default=str(uuid.uuid4()), description="Context manager ID")
    store_option: Literal["fixed_window", "summary", "hybrid"] = Field(default="fixed_window", description="Store option")
    max_messages: int = Field(default=5, description="Maximum messages in context")
