"""
Chat Service for handling AI-powered conversations.

Implements business logic for chat interactions following the layered architecture.
"""

from __future__ import annotations
from typing import Optional, List, Dict, Any
from uuid import UUID, uuid4
from datetime import datetime, timezone
import json

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, desc, func

from ..entities.chat import ChatMessage, ChatSession, ChatContext
from ..repositories.chat_repository import ChatRepository
from ..exceptions import (
    ValidationException,
    ResourceNotFoundException,
    DatabaseException
)
from ..utils.logging import get_logger, log_timing
from ..utils.transaction import transactional, TransactionMode
from .base_service import BaseService
from llm.client import EnhancedLLMClient

logger = get_logger(__name__)


class ChatService(BaseService):
    """
    Service for managing chat interactions with AI assistants.
    
    Features:
    - Multi-agent support for specialized responses
    - Conversation history management
    - Context-aware responses
    - File upload for additional context
    - Agent suggestion based on query analysis
    """
    
    # Available agents configuration
    AGENTS = {
        "general": {
            "id": "general",
            "name": "General Assistant",
            "description": "General purpose chat assistant for various queries",
            "capabilities": ["general_qa", "help", "guidance", "information"],
            "domain": None,
            "system_prompt": "You are a helpful assistant providing accurate and concise information."
        },
        "capex": {
            "id": "capex",
            "name": "CapEx Assistant",
            "description": "Specialized assistant for capital expenditure proposals and workflows",
            "capabilities": ["capex_creation", "capex_validation", "capex_guidance", "approval_tracking"],
            "domain": "finance",
            "system_prompt": "You are a CapEx specialist assistant helping with capital expenditure proposals, approvals, and financial planning."
        },
        "aop": {
            "id": "aop",
            "name": "AOP Assistant",
            "description": "Annual operating plan assistant for budget management",
            "capabilities": ["aop_upload", "aop_validation", "budget_analysis", "allocation_tracking"],
            "domain": "finance",
            "system_prompt": "You are an AOP specialist assistant helping with annual operating plans, budget allocation, and financial planning."
        },
        "workflow": {
            "id": "workflow",
            "name": "Workflow Assistant",
            "description": "Assistant for workflow creation and management",
            "capabilities": ["workflow_design", "process_optimization", "status_tracking", "sla_management"],
            "domain": "operations",
            "system_prompt": "You are a workflow specialist assistant helping with process automation, workflow design, and operational efficiency."
        },
        "rbac": {
            "id": "rbac",
            "name": "RBAC Assistant",
            "description": "Role-based access control and permissions assistant",
            "capabilities": ["role_management", "permission_queries", "access_requests", "security_guidance"],
            "domain": "security",
            "system_prompt": "You are a security and access control specialist helping with roles, permissions, and security best practices."
        }
    }
    
    DEFAULT_AGENT = "general"
    MAX_CONTEXT_FILES = 5
    MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
    
    def __init__(
        self,
        session: AsyncSession,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
        session_id: Optional[str] = None
    ):
        """Initialize chat service."""
        super().__init__(session, current_user_id, request_id, session_id)
        self.chat_repository = ChatRepository(session)
        self.llm_client = None  # Will initialize on demand
        self._context_cache: Dict[str, Any] = {}
    
    def get_service_name(self) -> str:
        """Get service name for logging."""
        return "ChatService"
    
    @log_timing("process_message")
    async def process_message(
        self,
        message: str,
        agent_type: str,
        user_id: UUID,
        account_id: Optional[UUID] = None,
        context: Optional[Dict[str, Any]] = None,
        session_id: Optional[str] = None,
        include_history: bool = True
    ) -> Dict[str, Any]:
        """
        Process a chat message and generate AI response.
        
        Args:
            message: User's message
            agent_type: Type of agent to use
            user_id: ID of the user
            account_id: ID of the account
            context: Additional context for the message
            session_id: Session ID for conversation continuity
            include_history: Whether to include conversation history
            
        Returns:
            Dict containing response and metadata
        """
        try:
            # Validate agent type
            if agent_type not in self.AGENTS:
                agent_type = self.DEFAULT_AGENT
            
            agent = self.AGENTS[agent_type]
            
            # Create or get session
            if not session_id:
                session_id = str(uuid4())
            
            chat_session = await self._get_or_create_session(
                session_id=session_id,
                user_id=user_id,
                account_id=account_id,
                agent_type=agent_type
            )
            
            # Get conversation history if requested
            history = []
            if include_history:
                history = await self._get_conversation_history(
                    session_id=chat_session.id,
                    limit=10
                )
            
            # Prepare context for LLM
            llm_context = self._prepare_llm_context(
                message=message,
                agent=agent,
                history=history,
                additional_context=context
            )
            
            # Generate response using LLM
            llm_response = await self._generate_llm_response(
                prompt=llm_context["prompt"],
                system_prompt=agent["system_prompt"],
                conversation_id=str(chat_session.id),
                agent_type=agent_type
            )
            
            # Save message and response
            message_id = str(uuid4())
            
            # Save user message
            user_message = ChatMessage(
                id=UUID(message_id),
                session_id=chat_session.id,
                user_id=user_id,
                role="user",
                content=message,
                agent_type=agent_type,
                meta_data={"context": context} if context else None
            )
            self.session.add(user_message)
            
            # Save assistant response
            assistant_message = ChatMessage(
                id=uuid4(),
                session_id=chat_session.id,
                user_id=user_id,
                role="assistant",
                content=llm_response["content"],
                agent_type=agent_type,
                meta_data={
                    "model": llm_response.get("model"),
                    "tokens": llm_response.get("tokens_used")
                }
            )
            self.session.add(assistant_message)
            
            # Update session last activity
            chat_session.last_activity = datetime.now(timezone.utc)
            chat_session.message_count = (chat_session.message_count or 0) + 2
            
            await self.session.flush()
            
            # Prepare response
            response = {
                "message_id": message_id,
                "content": llm_response["content"],
                "agent_name": agent["name"],
                "agent_domain": agent.get("domain"),
                "session_id": str(chat_session.id),
                "metadata": {
                    "model": llm_response.get("model", "gpt-4"),
                    "tokens_used": llm_response.get("tokens_used", 0),
                    "processing_time": llm_response.get("processing_time", 0)
                },
                "suggested_actions": self._get_suggested_actions(agent_type, message)
            }
            
            logger.info(
                f"Processed chat message",
                extra={
                    "user_id": str(user_id),
                    "agent_type": agent_type,
                    "session_id": str(chat_session.id)
                }
            )
            
            return response
            
        except Exception as e:
            logger.error(f"Error processing message: {e}", exc_info=True)
            raise DatabaseException(f"Failed to process message: {str(e)}")
    
    async def get_available_agents(self, user_id: UUID) -> Dict[str, Any]:
        """
        Get list of available agents for the user.
        
        Args:
            user_id: ID of the user
            
        Returns:
            Dict containing list of agents and default agent
        """
        try:
            # In future, this could filter based on user permissions
            agents = [
                {
                    "id": agent["id"],
                    "name": agent["name"],
                    "description": agent["description"],
                    "capabilities": agent["capabilities"],
                    "domain": agent.get("domain"),
                    "status": "active"
                }
                for agent in self.AGENTS.values()
            ]
            
            return {
                "agents": agents,
                "default_agent": self.DEFAULT_AGENT
            }
            
        except Exception as e:
            logger.error(f"Error getting agents: {e}", exc_info=True)
            raise DatabaseException(f"Failed to get agents: {str(e)}")
    
    async def get_conversation_history(
        self,
        user_id: UUID,
        session_id: Optional[str] = None,
        agent_type: Optional[str] = None,
        limit: int = 10,
        offset: int = 0
    ) -> Dict[str, Any]:
        """
        Get conversation history for the user.
        
        Args:
            user_id: ID of the user
            session_id: Optional session ID to filter
            agent_type: Optional agent type to filter
            limit: Maximum number of messages
            offset: Offset for pagination
            
        Returns:
            Dict containing messages and metadata
        """
        try:
            query = select(ChatMessage).where(
                ChatMessage.user_id == user_id
            )
            
            if session_id:
                query = query.where(ChatMessage.session_id == UUID(session_id))
            
            if agent_type:
                query = query.where(ChatMessage.agent_type == agent_type)
            
            # Get total count
            count_query = select(func.count()).select_from(ChatMessage).where(
                ChatMessage.user_id == user_id
            )
            if session_id:
                count_query = count_query.where(ChatMessage.session_id == UUID(session_id))
            if agent_type:
                count_query = count_query.where(ChatMessage.agent_type == agent_type)
            
            total = await self.session.scalar(count_query)
            
            # Get messages with pagination
            query = query.order_by(desc(ChatMessage.created_at))
            query = query.limit(limit).offset(offset)
            
            result = await self.session.execute(query)
            messages = result.scalars().all()
            
            # Format messages
            formatted_messages = [
                {
                    "id": str(msg.id),
                    "role": msg.role,
                    "content": msg.content,
                    "agent_type": msg.agent_type,
                    "timestamp": msg.created_at.isoformat(),
                    "metadata": msg.meta_data
                }
                for msg in reversed(messages)  # Reverse to get chronological order
            ]
            
            return {
                "messages": formatted_messages,
                "total": total,
                "has_more": (offset + limit) < total
            }
            
        except Exception as e:
            logger.error(f"Error getting history: {e}", exc_info=True)
            raise DatabaseException(f"Failed to get history: {str(e)}")
    
    async def clear_conversation_history(
        self,
        user_id: UUID,
        session_id: Optional[str] = None,
        agent_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Clear conversation history.
        
        Args:
            user_id: ID of the user
            session_id: Optional session ID to clear
            agent_type: Optional agent type to clear
            
        Returns:
            Dict with clear status
        """
        try:
            # Build delete query
            conditions = [ChatMessage.user_id == user_id]
            
            if session_id:
                conditions.append(ChatMessage.session_id == UUID(session_id))
            
            if agent_type:
                conditions.append(ChatMessage.agent_type == agent_type)
            
            # Count messages to be deleted
            count_query = select(func.count()).select_from(ChatMessage).where(and_(*conditions))
            count = await self.session.scalar(count_query)
            
            # Delete messages
            if count > 0:
                delete_query = select(ChatMessage).where(and_(*conditions))
                result = await self.session.execute(delete_query)
                messages = result.scalars().all()
                
                for msg in messages:
                    await self.session.delete(msg)
                
                await self.session.flush()
            
            message = "Conversation history cleared"
            if session_id:
                message += f" for session {session_id}"
            elif agent_type:
                message += f" for agent {agent_type}"
            
            logger.info(f"Cleared {count} messages for user {user_id}")
            
            return {
                "message": message,
                "cleared_count": count
            }
            
        except Exception as e:
            logger.error(f"Error clearing history: {e}", exc_info=True)
            raise DatabaseException(f"Failed to clear history: {str(e)}")
    
    async def process_context_files(
        self,
        files: List[Any],
        description: str,
        agent_type: Optional[str],
        user_id: UUID
    ) -> Dict[str, Any]:
        """
        Process uploaded files for context.
        
        Args:
            files: List of uploaded files
            description: Description of the files
            agent_type: Target agent type
            user_id: ID of the user
            
        Returns:
            Dict with context ID and file details
        """
        try:
            context_id = str(uuid4())
            file_details = []
            
            for file in files:
                content = await file.read()
                
                # Process file based on type
                file_info = {
                    "filename": file.filename,
                    "size": len(content),
                    "type": file.content_type or "unknown"
                }
                
                # Store in context cache (temporary storage)
                # In production, this would use proper file storage
                self._context_cache[f"{context_id}:{file.filename}"] = {
                    "content": content,
                    "metadata": file_info,
                    "user_id": str(user_id),
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
                
                file_details.append(file_info)
            
            # Create context record
            chat_context = ChatContext(
                id=UUID(context_id),
                user_id=user_id,
                description=description,
                agent_type=agent_type,
                files=file_details,
                meta_data={
                    "file_count": len(files),
                    "total_size": sum(f["size"] for f in file_details)
                }
            )
            self.session.add(chat_context)
            await self.session.flush()
            
            logger.info(f"Processed {len(files)} context files for user {user_id}")
            
            return {
                "context_id": context_id,
                "files_processed": len(files),
                "file_details": file_details
            }
            
        except Exception as e:
            logger.error(f"Error processing files: {e}", exc_info=True)
            raise DatabaseException(f"Failed to process files: {str(e)}")
    
    async def suggest_agent(self, query: str, user_id: UUID) -> Dict[str, Any]:
        """
        Suggest the best agent for a query.
        
        Args:
            query: User's query
            user_id: ID of the user
            
        Returns:
            Dict with suggested agent and alternatives
        """
        try:
            # Simple keyword-based suggestion
            # In production, this could use NLP/ML for better classification
            
            query_lower = query.lower()
            
            # Check for specific keywords
            if any(word in query_lower for word in ["capex", "capital", "expenditure", "proposal"]):
                suggested = "capex"
            elif any(word in query_lower for word in ["aop", "budget", "annual", "operating", "plan"]):
                suggested = "aop"
            elif any(word in query_lower for word in ["workflow", "process", "automation", "flow"]):
                suggested = "workflow"
            elif any(word in query_lower for word in ["role", "permission", "access", "rbac", "security"]):
                suggested = "rbac"
            else:
                suggested = "general"
            
            agent = self.AGENTS[suggested]
            
            # Get alternatives
            alternatives = [
                {
                    "id": a["id"],
                    "name": a["name"]
                }
                for key, a in self.AGENTS.items()
                if key != suggested
            ][:2]  # Top 2 alternatives
            
            return {
                "suggested_agent": {
                    "id": agent["id"],
                    "name": agent["name"],
                    "description": agent["description"]
                },
                "confidence": 0.85,  # Could be calculated based on keyword matches
                "reason": f"Based on your query, {agent['name']} is best suited to help.",
                "alternatives": alternatives
            }
            
        except Exception as e:
            logger.error(f"Error suggesting agent: {e}", exc_info=True)
            raise DatabaseException(f"Failed to suggest agent: {str(e)}")
    
    # Private helper methods
    
    async def _generate_llm_response(
        self,
        prompt: str,
        system_prompt: str,
        conversation_id: str,
        agent_type: str
    ) -> Dict[str, Any]:
        """Generate response using LLM"""
        try:
            # Try to initialize and use the actual LLM client
            if self.llm_client is None:
                try:
                    self.llm_client = EnhancedLLMClient()
                except Exception as init_error:
                    logger.warning(f"Failed to initialize LLM client: {init_error}")
            
            if self.llm_client:
                from llm.client import LLMExecutorRequest
                
                request = LLMExecutorRequest(
                    task_type="conversation",
                    prompt=prompt,
                    conversation_id=conversation_id,
                    context={"agent_type": agent_type, "system_prompt": system_prompt}
                )
                
                result = await self.llm_client.process_request(request)
                
                if result and "response" in result:
                    return {
                        "content": result["response"]["content"],
                        "model": result.get("model", "gpt-4"),
                        "tokens_used": result.get("tokens_used", 0),
                        "processing_time": result.get("processing_time", 0)
                    }
        except Exception as e:
            logger.warning(f"LLM processing error: {e}, using fallback response")
        
        # Fallback response if LLM fails
        fallback_responses = {
            "general": "I'm here to help you with various tasks. How can I assist you today?",
            "capex": "I can help you with capital expenditure proposals, including creating new proposals, tracking approvals, and providing guidance on the CapEx process.",
            "aop": "I can assist with annual operating plans, budget management, and allocation tracking. What would you like to know about your AOP?",
            "workflow": "I can help with workflow design, process automation, and tracking workflow status. What workflow would you like to work on?",
            "rbac": "I can help with role-based access control, permissions, and security settings. What access-related question do you have?"
        }
        
        return {
            "content": fallback_responses.get(agent_type, fallback_responses["general"]),
            "model": "fallback",
            "tokens_used": 0,
            "processing_time": 0
        }
    
    async def _get_or_create_session(
        self,
        session_id: str,
        user_id: UUID,
        account_id: Optional[UUID],
        agent_type: str
    ) -> ChatSession:
        """Get existing session or create new one."""
        try:
            # Try to get existing session
            query = select(ChatSession).where(
                ChatSession.id == UUID(session_id)
            )
            result = await self.session.execute(query)
            chat_session = result.scalar_one_or_none()
            
            if not chat_session:
                # Create new session
                chat_session = ChatSession(
                    id=UUID(session_id),
                    user_id=user_id,
                    account_id=account_id,
                    agent_type=agent_type,
                    meta_data={"created_at": datetime.now(timezone.utc).isoformat()}
                )
                self.session.add(chat_session)
                await self.session.flush()
            
            return chat_session
            
        except Exception as e:
            logger.error(f"Error managing session: {e}", exc_info=True)
            raise
    
    async def _get_conversation_history(
        self,
        session_id: UUID,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """Get recent conversation history for a session."""
        try:
            query = select(ChatMessage).where(
                ChatMessage.session_id == session_id
            ).order_by(desc(ChatMessage.created_at)).limit(limit)
            
            result = await self.session.execute(query)
            messages = result.scalars().all()
            
            return [
                {
                    "role": msg.role,
                    "content": msg.content,
                    "timestamp": msg.created_at.isoformat()
                }
                for msg in reversed(messages)
            ]
            
        except Exception as e:
            logger.error(f"Error getting history: {e}", exc_info=True)
            return []
    
    def _prepare_llm_context(
        self,
        message: str,
        agent: Dict[str, Any],
        history: List[Dict[str, Any]],
        additional_context: Optional[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Prepare context for LLM request."""
        
        # Build conversation history string
        history_text = ""
        if history:
            history_text = "\n".join([
                f"{msg['role']}: {msg['content']}"
                for msg in history[-5:]  # Last 5 messages
            ])
        
        # Build context string
        context_text = ""
        if additional_context:
            context_text = f"\nContext: {json.dumps(additional_context, indent=2)}"
        
        # Build final prompt
        prompt = f"""
        Agent: {agent['name']}
        Capabilities: {', '.join(agent['capabilities'])}
        
        {f'Previous conversation:\n{history_text}' if history_text else ''}
        
        {context_text}
        
        User: {message}
        
        Assistant:"""
        
        return {
            "prompt": prompt.strip(),
            "system_prompt": agent["system_prompt"]
        }
    
    def _get_suggested_actions(self, agent_type: str, message: str) -> List[Dict[str, str]]:
        """Get suggested follow-up actions based on agent and message."""
        
        suggestions = []
        
        if agent_type == "capex":
            suggestions = [
                {"action": "create_proposal", "label": "Create New CapEx Proposal"},
                {"action": "view_status", "label": "View Proposal Status"},
                {"action": "upload_quote", "label": "Upload Vendor Quote"}
            ]
        elif agent_type == "aop":
            suggestions = [
                {"action": "upload_aop", "label": "Upload AOP File"},
                {"action": "view_budget", "label": "View Budget Status"},
                {"action": "analyze_allocation", "label": "Analyze Budget Allocation"}
            ]
        elif agent_type == "workflow":
            suggestions = [
                {"action": "create_workflow", "label": "Create New Workflow"},
                {"action": "view_workflows", "label": "View Active Workflows"},
                {"action": "check_sla", "label": "Check SLA Status"}
            ]
        elif agent_type == "rbac":
            suggestions = [
                {"action": "view_permissions", "label": "View My Permissions"},
                {"action": "request_access", "label": "Request Access"},
                {"action": "view_roles", "label": "View Available Roles"}
            ]
        else:
            suggestions = [
                {"action": "help", "label": "Get Help"},
                {"action": "view_agents", "label": "View Available Agents"},
                {"action": "clear_history", "label": "Clear Conversation"}
            ]
        
        return suggestions[:3]  # Return top 3 suggestions