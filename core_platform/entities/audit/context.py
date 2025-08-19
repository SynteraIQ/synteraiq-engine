from contextvars import ContextVar
from typing import Optional
from uuid import UUID

# Carries the current actor's user_id for the request (or None for system)
current_actor_id: ContextVar[Optional[UUID]] = ContextVar("current_actor_id", default=None)
