"""
Chat Validator - Validates chat-related requests using contracts

This layer validates plain dicts against Pydantic contracts
without exposing Pydantic models to the router.
"""

from typing import Dict, Any, Tuple, Optional

from api_gateway.contracts.v1.chat import ChatMessageRequest, ExecuteChatToolRequest


class ChatValidator:
    """Validates chat-related requests using contracts"""

    @staticmethod
    def validate_chat_message(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate chat message request

        Args:
            data: Plain dictionary with message data

        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = ChatMessageRequest(**data)

            # Return validated data as dict
            return True, contract.dict(), ""

        except Exception as e:
            # Extract field-specific errors
            error_msg = str(e)
            if "message" in error_msg.lower():
                if "min_length" in error_msg.lower():
                    return False, {}, "Message cannot be empty"
                elif "max_length" in error_msg.lower():
                    return False, {}, "Message too long (max 5000 characters)"
                else:
                    return False, {}, "Message is required"
            elif "agent_type" in error_msg.lower():
                return False, {}, "Invalid agent type"
            return False, {}, f"Validation error: {error_msg}"

    @staticmethod
    def validate_agent_type(agent_type: str) -> Tuple[bool, str]:
        """
        Validate agent type

        Args:
            agent_type: Agent type to validate

        Returns:
            Tuple of (is_valid, error_message)
        """
        valid_agents = ["general", "capex", "aop", "projects", "proposals", "approvals"]

        if agent_type not in valid_agents:
            return False, f"Invalid agent type. Must be one of: {', '.join(valid_agents)}"

        return True, ""

    @staticmethod
    def validate_tool_execution(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """Validate a tool execution request body."""
        try:
            contract = ExecuteChatToolRequest(**data)
            return True, contract.to_service_dict(), ""
        except Exception as exc:
            return False, {}, f"Validation error: {exc}"
