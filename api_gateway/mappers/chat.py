"""
Chat Mapper - Transforms chat service results to response dictionaries

Clean architecture implementation:
- Converts chat service responses to plain dictionaries
- No Pydantic models exposed to routers
- Handles field formatting and transformations
"""

from typing import Any, Dict, List, Type
from datetime import datetime, timezone
import logging

logger = logging.getLogger(__name__)


class ChatMapper:
    """Maps chat service results to response dictionaries"""

    @staticmethod
    def to_message_response_dict(
        response_data: Dict[str, Any],
        agent_type: str = "general",
        session_id: str = None
    ) -> Dict[str, Any]:
        """
        Transform chat service response to message response dictionary.

        Args:
            response_data: Response data from chat service
            agent_type: Type[Any]of agent used
            session_id: Session ID if provided

        Returns:
            Dictionary formatted for API response
        """
        metadata = response_data.get("metadata", {}) or {}
        if isinstance(metadata, dict):
            metadata = dict(metadata)
        else:
            metadata = {}

        logger.info(
            f"🗺️ MAPPER: Received response_data in to_message_response_dict",
            extra={
                "response_data_keys": list(response_data.keys()) if isinstance(response_data, dict) else [],
                "has_dynamic_components": "dynamic_components" in response_data if isinstance(response_data, dict) else False,
                "dynamic_components_value": response_data.get("dynamic_components") if isinstance(response_data, dict) else None,
            }
        )

        dynamic_components = response_data.get("dynamic_components")
        if not isinstance(dynamic_components, list):
            dynamic_components = metadata.pop("dynamic_components", [])
        else:
            metadata.pop("dynamic_components", None)

        logger.info(
            f"📋 MAPPER: Extracted dynamic_components for response",
            extra={
                "dynamic_components_extracted": dynamic_components,
                "dynamic_components_count": len(dynamic_components) if isinstance(dynamic_components, list) else 0,
                "dynamic_components_source": "response_data" if isinstance(response_data.get("dynamic_components"), list) else "metadata",
            }
        )

        session_value = session_id or metadata.pop("session_id", None)

        # Extract applied_filters from response_data or metadata
        applied_filters = response_data.get("applied_filters") or metadata.pop("applied_filters", None)

        final_response = {
            "success": True,
            "response": {
                "id": f"msg-{datetime.now(timezone.utc).timestamp()}",
                "text": response_data.get("content", ""),
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "agent": agent_type,
                "metadata": metadata,
                "dynamic_components": dynamic_components,
                "applied_filters": applied_filters,  # Added for filter chips
            },
            "session_id": session_value
        }

        logger.info(
            f"✅ MAPPER: Final response constructed",
            extra={
                "final_response_has_dynamic_components": "dynamic_components" in final_response.get("response", {}),
                "final_dynamic_components": final_response.get("response", {}).get("dynamic_components"),
                "final_dynamic_components_count": len(final_response.get("response", {}).get("dynamic_components", [])),
            }
        )

        return final_response

    @staticmethod
    def to_agents_response_dict() -> Dict[str, Any]:
        """
        Transform available agents to response dictionary.

        Returns:
            Dictionary with available agents
        """
        return {
            "agents": [
                {
                    "id": "general",
                    "name": "General Assistant",
                    "description": "General purpose chat assistant",
                    "capabilities": ["general_qa", "help", "guidance"]
                },
                {
                    "id": "capex",
                    "name": "CapEx Assistant",
                    "description": "Capital expenditure proposal assistant",
                    "capabilities": ["capex_creation", "capex_validation", "capex_guidance"]
                },
                {
                    "id": "aop",
                    "name": "AOP Assistant",
                    "description": "Annual operating plan assistant",
                    "capabilities": ["aop_upload", "aop_validation", "budget_analysis"]
                },
                {
                    "id": "proposals",
                    "name": "Proposals Assistant",
                    "description": "CapEx proposal management specialist",
                    "capabilities": ["proposal_list", "approval_tracking", "workflow_management"]
                },
                {
                    "id": "approvals",
                    "name": "Approvals Assistant",
                    "description": "Approval workflow management specialist",
                    "capabilities": ["approval_list", "approval_tracking", "workflow_management"]
                }
            ]
        }

    @staticmethod
    def to_health_response_dict() -> Dict[str, Any]:
        """
        Transform health check to response dictionary.

        Returns:
            Dictionary with health status
        """
        return {
            "status": "healthy",
            "service": "chat",
            "timestamp": datetime.now(timezone.utc).isoformat()
        }

    @staticmethod
    def to_tool_list_response(tools: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Transform tool metadata into response dictionary."""
        return {
            "tools": tools,
            "count": len(tools)
        }

    @staticmethod
    def to_tool_execution_response(result: Dict[str, Any]) -> Dict[str, Any]:
        """Transform tool execution result into response dictionary."""
        if result.get("success"):
            return {
                "success": True,
                "result": result.get("result", {}),
            }

        return {
            "success": False,
            "error": result.get("error", "Tool execution failed"),
            "code": result.get("code", "TOOL_EXECUTION_ERROR"),
            "details": result.get("details", {}),
        }

    @staticmethod
    def to_error_response_dict(error_message: str, error_code: str = "PROCESSING_ERROR") -> Dict[str, Any]:
        """
        Transform error to response dictionary.

        Args:
            error_message: Error message
            error_code: Error code

        Returns:
            Dictionary with error information
        """
        return {
            "success": False,
            "response": {
                "error": error_message,
                "code": error_code,
                "timestamp": datetime.now(timezone.utc).isoformat()
            },
            "session_id": None
        }
