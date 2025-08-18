"""
Chat Service for processing messages with LLM

Simple MVP implementation for chat functionality.
"""

import logging
from typing import Optional, Dict, Any
from uuid import UUID
import os

from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


class ChatService:
    """Service for processing chat messages with AI."""
    
    def __init__(self, session: AsyncSession):
        """
        Initialize chat service.
        
        Args:
            session: Database session
        """
        self.session = session
        self.client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        
    async def process_message(
        self,
        message: str,
        agent_type: str = "general",
        user_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None,
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Process a chat message and generate response.
        
        This is a simplified MVP implementation:
        - No conversation history
        - Each message processed independently
        - Agent type determines system prompt
        
        Args:
            message: User message
            agent_type: Type of assistant (general, capex, aop)
            user_id: User ID for context
            account_id: Account ID for context
            context: Additional context data
            
        Returns:
            Response dictionary with content and metadata
        """
        try:
            # Get system prompt based on agent type
            system_prompt = self._get_system_prompt(agent_type, context)
            
            # Call OpenAI API
            response = await self.client.chat.completions.create(
                model="gpt-4o-mini",  # Using smaller model for MVP
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": message}
                ],
                temperature=0.7,
                max_tokens=1000
            )
            
            # Extract response
            content = response.choices[0].message.content
            
            # Log for debugging (remove in production)
            logger.info(f"Chat processed - Agent: {agent_type}, User: {user_id}")
            
            return {
                "content": content,
                "metadata": {
                    "model": "gpt-4o-mini",
                    "agent": agent_type,
                    "tokens_used": response.usage.total_tokens if response.usage else None
                }
            }
            
        except Exception as e:
            logger.error(f"Error processing chat message: {e}", exc_info=True)
            
            # Return fallback response
            return {
                "content": self._get_fallback_response(agent_type),
                "metadata": {
                    "error": str(e),
                    "fallback": True
                }
            }
    
    def _get_system_prompt(self, agent_type: str, context: Optional[Dict] = None) -> str:
        """
        Get system prompt based on agent type.
        
        Args:
            agent_type: Type of assistant
            context: Additional context
            
        Returns:
            System prompt string
        """
        prompts = {
            "general": """You are a helpful AI assistant for SynteraIQ platform. 
            You help users with general questions about the platform, navigation, and features.
            Be concise, friendly, and professional. If you don't know something, say so honestly.""",
            
            "capex": """You are a CapEx (Capital Expenditure) specialist assistant.
            You help users create, validate, and understand capital expenditure proposals.
            Focus on:
            - Guiding users through the CapEx proposal process
            - Explaining financial terms and calculations
            - Validating proposal data
            - Suggesting improvements to proposals
            Be precise with financial information and follow accounting best practices.""",
            
            "aop": """You are an AOP (Annual Operating Plan) specialist assistant.
            You help users with annual operating plan management.
            Focus on:
            - Explaining AOP structure and requirements
            - Helping with budget planning and allocation
            - Validating AOP data uploads
            - Analyzing budget vs actual performance
            Provide clear guidance on fiscal planning and budget management."""
        }
        
        base_prompt = prompts.get(agent_type, prompts["general"])
        
        # Add context if provided
        if context:
            if context.get("current_page"):
                base_prompt += f"\n\nUser is currently on: {context['current_page']}"
            if context.get("form_data"):
                base_prompt += f"\n\nUser is working with form data: {context['form_data']}"
        
        return base_prompt
    
    def _get_fallback_response(self, agent_type: str) -> str:
        """
        Get fallback response when AI fails.
        
        Args:
            agent_type: Type of assistant
            
        Returns:
            Fallback response string
        """
        responses = {
            "general": "I apologize, but I'm having trouble processing your request right now. Please try again in a moment, or contact support if the issue persists.",
            "capex": "I'm sorry, I couldn't process your CapEx-related question. Please try rephrasing your question or contact the finance team for immediate assistance.",
            "aop": "I'm sorry, I couldn't process your AOP-related question. Please try rephrasing your question or contact the planning team for immediate assistance."
        }
        
        return responses.get(agent_type, responses["general"])
    
    async def get_agent_suggestions(self, agent_type: str) -> Dict[str, Any]:
        """
        Get contextual suggestions for a specific agent.
        
        Args:
            agent_type: Type of assistant
            
        Returns:
            Suggestions dictionary
        """
        suggestions = {
            "general": [
                "How do I create a new CapEx proposal?",
                "What's the approval workflow process?",
                "How can I upload AOP data?",
                "Show me the dashboard overview"
            ],
            "capex": [
                "Help me create a new IT infrastructure proposal",
                "What documents do I need for CapEx approval?",
                "Calculate ROI for a 5-year equipment purchase",
                "Review my proposal for completeness"
            ],
            "aop": [
                "Upload FY2025 budget planning file",
                "Show budget vs actual analysis",
                "Validate my AOP Excel template",
                "Generate department-wise budget report"
            ]
        }
        
        return {
            "agent": agent_type,
            "suggestions": suggestions.get(agent_type, suggestions["general"])
        }