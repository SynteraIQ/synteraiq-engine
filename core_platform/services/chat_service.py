"""
Chat Service

Production-ready service for handling chat interactions with AI assistants.
Provides context-aware responses for business workflows and data queries.
"""

import logging
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_service import BaseService
from core_platform.utils.transaction import transactional
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class ChatMessage:
    """Represents a chat message"""
    def __init__(
        self,
        content: str,
        role: str = "user",
        timestamp: Optional[datetime] = None,
        metadata: Optional[Dict[str, Any]] = None
    ):
        self.content = content
        self.role = role  # "user", "assistant", "system"
        self.timestamp = timestamp or datetime.now(timezone.utc)
        self.metadata = metadata or {}


class ChatResponse:
    """Represents a chat response"""
    def __init__(
        self,
        message: str,
        suggestions: Optional[List[str]] = None,
        actions: Optional[List[Dict[str, Any]]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ):
        self.message = message
        self.suggestions = suggestions or []
        self.actions = actions or []
        self.metadata = metadata or {}


class ChatService(BaseService):
    """
    Production-ready chat service for business AI interactions.
    
    Features:
    - Context-aware responses
    - Business data integration
    - Workflow assistance
    - Multi-tenant support
    - Audit logging
    """
    
    def __init__(self, session: AsyncSession):
        super().__init__(session)
        self.logger = get_logger(f"{__name__}.{self.__class__.__name__}")
    
    def get_service_name(self) -> str:
        """Get service name for logging and identification."""
        return "ChatService"
    
    async def process_message(
        self,
        message: str,
        agent_type: str,
        user_id: UUID,
        # workspace_id: UUID,
        account_id: UUID,
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Process a chat message and return AI response.
        
        Args:
            message: User's message
            agent_type: Type of AI agent to use
            user_id: ID of the user sending the message
            # workspace_id: Current workspace context
            account_id: Account for multi-tenant isolation
            context: Additional context (current page, entity data, etc.)
            
        Returns:
            Dictionary with AI-generated response content and metadata
        """
        self.logger.info(
            "Processing chat message",
            extra={
                "user_id": str(user_id),
                # "workspace_id": str(workspace_id),
                "account_id": str(account_id),
                "agent_type": agent_type,
                "message_length": len(message)
            }
        )
        
        # For MVP, use a simplified approach without workspace_id
        # In production, you'd get workspace_id from user context
        workspace_id = account_id  # Temporary workaround
        
        # Build context for AI
        ai_context = await self._build_context(
            user_id=user_id,
            workspace_id=workspace_id,
            account_id=account_id,
            additional_context=context
        )
        
        # Process message with AI
        response = await self._process_with_ai(
            message=message,
            context=ai_context
        )
        
        # Log interaction for audit
        await self._log_interaction(
            session=self.session,
            user_id=user_id,
            workspace_id=workspace_id,
            message=message,
            response=response.message
        )
        
        # Return format expected by the router
        return {
            "content": response.message,
            "metadata": {
                "suggestions": response.suggestions,
                "actions": response.actions,
                "agent_type": agent_type
            }
        }
    
    async def get_suggestions(
        self,
        user_id: UUID,
        workspace_id: UUID,
        context: Optional[Dict[str, Any]] = None
    ) -> List[str]:
        """Get contextual suggestions for the user"""
        
        suggestions = []
        
        # Context-based suggestions
        if context and context.get("page") == "capex":
            suggestions.extend([
                "How do I create a new CapEx proposal?",
                "What's the approval process for my proposals?",
                "Show me my pending approvals",
                "What are the spending thresholds for approval?"
            ])
        elif context and context.get("page") == "workflow":
            suggestions.extend([
                "How do I check workflow status?",
                "What workflows are available?",
                "Why is my workflow stuck?",
                "How do I approve pending tasks?"
            ])
        else:
            # General suggestions
            suggestions.extend([
                "How can I help you today?",
                "Show me my dashboard",
                "What tasks need my attention?",
                "Help me with CapEx proposals"
            ])
        
        return suggestions[:5]  # Limit to top 5 suggestions
    
    async def _build_context(
        self,
        user_id: UUID,
        workspace_id: UUID,
        account_id: UUID,
        additional_context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Build comprehensive context for AI processing"""
        
        context = {
            "user_id": str(user_id),
            "workspace_id": str(workspace_id),
            "account_id": str(account_id),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "capabilities": [
                "capex_proposals",
                "workflow_management", 
                "approvals",
                "data_queries",
                "help_guidance"
            ]
        }
        
        # Add user context (role, permissions, etc.)
        user_context = await self._get_user_context(user_id, workspace_id)
        context.update(user_context)
        
        # Add additional context if provided
        if additional_context:
            context["page_context"] = additional_context
        
        return context
    
    async def _get_user_context(
        self,
        user_id: UUID,
        workspace_id: UUID
    ) -> Dict[str, Any]:
        """Get user-specific context (role, permissions, recent activity)"""
        
        # TODO: Implement actual user context retrieval
        # This would query the database for user role, permissions,
        # recent proposals, pending approvals, etc.
        
        return {
            "user_role": "member",  # Would be fetched from DB
            "permissions": ["read", "write"],  # Would be fetched from DB
            "recent_activity": []  # Would be fetched from DB
        }
    
    async def _process_with_ai(
        self,
        message: str,
        context: Dict[str, Any]
    ) -> ChatResponse:
        """Process message with AI/LLM integration"""
        
        # Check if we should use LLM or rule-based responses
        # Always try LLM first, fall back to rule-based if it fails
        use_llm = context.get("use_llm", True)  # Default to True
        
        if use_llm:
            return await self._process_with_llm(message, context)
        else:
            return await self._process_rule_based(message, context)
    
    async def _process_with_llm(
        self,
        message: str,
        context: Dict[str, Any]
    ) -> ChatResponse:
        """Process message using actual LLM"""
        
        # Log that we're using LLM
        self.logger.info(
            "🤖 CHAT: Using LLM for response",
            extra={
                "message_length": len(message),
                "user_id": context.get("user_id"),
                "llm_used": True,
                "response_type": "llm_powered"
            }
        )
        
        try:
            # Import and use LLM client
            from llm import EnhancedLLMClient, LLMExecutorRequest, OutputFormat
            import os
            
            # Build system prompt for business assistant
            system_prompt = """You are a helpful business assistant for SynteraIQ, a platform that manages CapEx proposals, workflows, and financial planning. 

            You can help with:
            - CapEx proposal questions and guidance
            - Workflow management and approval processes
            - Financial planning and budgeting
            - System navigation and features
            
            Provide helpful, accurate responses. If you're unsure about specific data or processes, suggest the user check the relevant section or contact support."""
            
            # Build contextual prompt
            user_context = f"""
            User Context:
            - User ID: {context.get('user_id', 'unknown')}
            - Account: {context.get('account_id', 'unknown')}
            - Capabilities: {', '.join(context.get('capabilities', []))}
            
            User Question: {message}
            
            Please provide a helpful response with specific suggestions or next steps where appropriate.
            """
            
            # Try to use OpenAI provider directly to bypass router issues
            from llm.providers.openai import OpenAIProvider
            from llm.base import LLMRequest
            
            # Create OpenAI provider directly
            openai_key = os.getenv("OPENAI_API_KEY")
            if not openai_key:
                raise ValueError("OPENAI_API_KEY not found")
                
            provider = OpenAIProvider(openai_key)
            
            # Create direct LLM request
            llm_request = LLMRequest(
                prompt=user_context,
                system_prompt=system_prompt,
                temperature=0.7,
                max_tokens=500
            )
            
            # Make direct OpenAI API call
            response = await provider.complete(llm_request)
            
            # Generate contextual suggestions based on the message
            suggestions = await self._generate_llm_suggestions(message, context)
            
            return ChatResponse(
                message=response.content,
                suggestions=suggestions,
                actions=[],
                metadata={
                    "llm_used": True,
                    "model": response.model,
                    "provider": response.provider,
                    "tokens": response.usage,
                    "cost": response.cost_usd,
                    "cached": response.cached
                }
            )
                
        except Exception as e:
            # Fall back to rule-based if LLM unavailable
            self.logger.error(f"LLM unavailable, falling back to rule-based: {e}")
            return await self._process_rule_based(message, context)
    
    async def _process_rule_based(
        self,
        message: str,
        context: Dict[str, Any]
    ) -> ChatResponse:
        """Process message with rule-based responses (fallback)"""
        
        # Log that we're using rule-based responses, not LLM
        self.logger.info(
            "📝 CHAT: Using rule-based response (NO LLM call)",
            extra={
                "message_length": len(message),
                "user_id": context.get("user_id"),
                "llm_used": False,
                "response_type": "rule_based"
            }
        )
        
        message_lower = message.lower()
        
        if any(word in message_lower for word in ["capex", "proposal", "capital"]):
            return ChatResponse(
                message="I can help you with CapEx proposals. You can create new proposals, check approval status, or review spending thresholds. What specifically would you like to know?",
                suggestions=[
                    "Create a new CapEx proposal",
                    "Check my proposal status",
                    "View approval thresholds"
                ],
                actions=[
                    {"type": "navigate", "target": "/capex/proposals"},
                    {"type": "create", "entity": "capex_proposal"}
                ]
            )
        
        elif any(word in message_lower for word in ["workflow", "approval", "pending"]):
            return ChatResponse(
                message="I can help you with workflow management and approvals. You can check workflow status, approve pending items, or get help with stuck workflows.",
                suggestions=[
                    "Show pending approvals",
                    "Check workflow status",
                    "Help with stuck workflow"
                ],
                actions=[
                    {"type": "navigate", "target": "/workflows/pending"},
                    {"type": "query", "entity": "pending_approvals"}
                ]
            )
        
        elif any(word in message_lower for word in ["help", "how", "what"]):
            return ChatResponse(
                message="I'm here to help! I can assist with CapEx proposals, workflow management, approvals, and general navigation. What would you like to learn about?",
                suggestions=[
                    "CapEx proposal help",
                    "Workflow help", 
                    "Approval process help",
                    "System navigation help"
                ]
            )
        
        else:
            return ChatResponse(
                message="I understand you're looking for help. I specialize in CapEx proposals, workflow management, and approvals. Could you tell me more about what you need assistance with?",
                suggestions=[
                    "Help with CapEx proposals",
                    "Help with workflows",
                    "Help with approvals",
                    "General system help"
                ]
            )
    
    async def _generate_llm_suggestions(
        self,
        message: str,
        context: Dict[str, Any]
    ) -> List[str]:
        """Generate contextual suggestions based on LLM understanding"""
        
        # For now, return default suggestions
        # In the future, this could use a separate LLM call to generate suggestions
        suggestions = []
        
        message_lower = message.lower()
        
        if any(word in message_lower for word in ["capex", "proposal", "capital"]):
            suggestions = [
                "Create a new CapEx proposal",
                "Check my proposal status", 
                "View approval thresholds",
                "Help with proposal workflow"
            ]
        elif any(word in message_lower for word in ["workflow", "approval", "pending"]):
            suggestions = [
                "Show pending approvals",
                "Check workflow status",
                "Help with stuck workflow",
                "View my tasks"
            ]
        else:
            suggestions = [
                "Help with CapEx proposals",
                "Help with workflows",
                "System navigation help",
                "View my dashboard"
            ]
        
        return suggestions[:4]  # Limit to 4 suggestions
    
    @transactional()
    async def _log_interaction(
        self,
        session: AsyncSession,
        user_id: UUID,
        workspace_id: UUID,
        message: str,
        response: str
    ) -> None:
        """Log chat interaction for audit and analytics"""
        
        # TODO: Implement proper chat history logging
        # This would store interactions in a chat_history table
        
        self.logger.info(
            "Chat interaction logged",
            extra={
                "user_id": str(user_id),
                "workspace_id": str(workspace_id),
                "message_length": len(message),
                "response_length": len(response)
            }
        )