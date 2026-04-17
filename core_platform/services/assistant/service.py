"""
SynteraIQ website assistant. Stub implementation for import wiring; wire to chat/LLM as needed.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from uuid import uuid4

logger = logging.getLogger(__name__)


class AssistantService:
    async def process_message(
        self,
        *,
        message: str,
        session_id: Optional[str] = None,
        trace_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        sid = session_id or str(uuid4())
        tid = trace_id or str(uuid4())
        logger.info(
            "AssistantService stub reply",
            extra={"session_id": sid, "trace_id": tid},
        )
        return {
            "session_id": sid,
            "text": (
                "Assistant is not fully configured. Connect a knowledge base and LLM "
                "to enable grounded answers."
            ),
            "citations": [],
        }
