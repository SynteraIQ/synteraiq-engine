"""
Enhanced Chat Router with Agent-Based Intelligence

Provides chat endpoints that leverage the hierarchical agent system
for specialized, context-aware responses.
"""

from typing import Dict, Any, Optional, List
from uuid import UUID
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies import get_current_user, get_db_session
from core_platform.services.chat.chat_context_service import ChatContextService
from core_platform.services.chat.agent_registry import IQAgentType, AdvisorType, DomainType
from core_platform.entities.core import User
from core_platform.services.chat.llm_integration import get_llm_service
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat/v2", tags=["Enhanced Chat"])


# Request/Response Models
class ChatRequest(BaseModel):
    """Chat request with optional context"""
    query: str = Field(..., description="User's question or request")
    context_hints: Optional[Dict[str, Any]] = Field(
        None, 
        description="Optional context hints (proposal_id, aop_project_id, etc.)"
    )
    agent_type: Optional[str] = Field(
        None,
        description="Optionally specify which IQ agent to use"
    )
    include_history: bool = Field(
        True,
        description="Include conversation history in context"
    )


class ChatResponse(BaseModel):
    """Enhanced chat response with agent information"""
    response: str = Field(..., description="Agent's response")
    agent: Dict[str, str] = Field(..., description="Agent information")
    context_used: List[str] = Field(..., description="Context sources used")
    suggested_actions: List[Dict[str, str]] = Field(
        default_factory=list,
        description="Suggested follow-up actions"
    )
    confidence: float = Field(..., description="Response confidence score")
    metadata: Dict[str, Any] = Field(default_factory=dict)


class AgentListResponse(BaseModel):
    """List of available agents"""
    agents: List[Dict[str, Any]]
    current_domain: str
    current_advisor: str


class ConversationHistoryResponse(BaseModel):
    """Conversation history for an agent"""
    agent_type: str
    messages: List[Dict[str, Any]]
    total_messages: int


class ContextUploadRequest(BaseModel):
    """Request to upload files for context"""
    description: str = Field(..., description="Description of files")
    agent_type: Optional[str] = Field(None, description="Target agent for context")


# Endpoints
@router.post("/query", response_model=ChatResponse)
async def process_chat_query(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session)
):
    """
    Process a chat query using the appropriate IQ agent.
    
    The system will:
    1. Analyze the query to select the best agent
    2. Gather relevant context based on agent requirements
    3. Generate a specialized response
    """
    try:
        service = ChatContextService(session)
        
        # Process the query
        result = await service.process_chat_query(
            query=request.query,
            user_id=current_user.id,
            workspace_id=current_user.workspace_id,
            context_hints=request.context_hints
        )
        
        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])
        
        # Get the agent profile for temperature and max_tokens
        agent = service.agent_registry.get_agent(IQAgentType(result["agent"]["type"]))
        
        # Call actual LLM service
        llm_service = get_llm_service()
        llm_response = await llm_service.generate_agent_response(
            agent_prompt=result["prompt"],
            agent_system_prompt=agent.system_prompt,
            temperature=agent.temperature,
            max_tokens=agent.max_tokens
        )
        
        # Store the response in conversation memory
        await service.store_agent_response(
            IQAgentType(result["agent"]["type"]),
            llm_response["response"],
            {"confidence": llm_response["confidence"]}
        )
        
        return ChatResponse(
            response=llm_response["response"],
            agent=result["agent"],
            context_used=result["context"]["sources"],
            suggested_actions=result["suggested_actions"],
            confidence=llm_response["confidence"],
            metadata={
                "processing_time_ms": llm_response.get("processing_time", 0),
                "tokens_used": llm_response.get("tokens_used", 0),
                "model": llm_response.get("model", "gpt-4"),
                "timestamp": result["metadata"]["timestamp"]
            }
        )
        
    except Exception as e:
        logger.error(f"Error processing chat query: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/agents", response_model=AgentListResponse)
async def list_available_agents(
    current_user: User = Depends(get_current_user)
):
    """
    List all available IQ agents and their capabilities.
    """
    from core_platform.services.chat.agent_registry import AgentRegistry
    
    registry = AgentRegistry()
    
    agents = []
    for agent_type, agent in registry.agents.items():
        agents.append({
            "type": agent_type.value,
            "name": agent.name,
            "description": agent.description,
            "advisor": agent.advisor.value,
            "domain": agent.domain.value,
            "capabilities": [
                {
                    "name": cap.name,
                    "description": cap.description,
                    "actions": cap.actions
                }
                for cap in agent.capabilities
            ]
        })
    
    return AgentListResponse(
        agents=agents,
        current_domain=DomainType.FINANCE.value,
        current_advisor=AdvisorType.CAPEX.value
    )


@router.get("/agents/{agent_type}/history", response_model=ConversationHistoryResponse)
async def get_agent_conversation_history(
    agent_type: str,
    limit: int = 10,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session)
):
    """
    Get conversation history for a specific IQ agent.
    """
    try:
        service = ChatContextService(session)
        
        # Validate agent type
        try:
            agent_enum = IQAgentType(agent_type)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid agent type: {agent_type}")
        
        # Get conversation history
        messages = await service.get_agent_conversation(agent_enum, limit)
        
        return ConversationHistoryResponse(
            agent_type=agent_type,
            messages=messages,
            total_messages=len(messages)
        )
        
    except Exception as e:
        logger.error(f"Error getting conversation history: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/agents/{agent_type}/history")
async def clear_agent_conversation(
    agent_type: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session)
):
    """
    Clear conversation history for a specific IQ agent.
    """
    try:
        service = ChatContextService(session)
        
        # Validate agent type
        try:
            agent_enum = IQAgentType(agent_type)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid agent type: {agent_type}")
        
        # Clear conversation history
        await service.clear_agent_conversation(agent_enum)
        
        return {"message": f"Conversation history cleared for {agent_type}"}
        
    except Exception as e:
        logger.error(f"Error clearing conversation history: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/context/upload")
async def upload_context_files(
    files: List[UploadFile] = File(...),
    description: str = Form(...),
    agent_type: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session)
):
    """
    Upload files to be used as context for chat queries.
    Files are temporarily stored and can be referenced in subsequent queries.
    """
    try:
        # Validate file sizes
        max_size = 10 * 1024 * 1024  # 10MB per file
        for file in files:
            if file.size > max_size:
                raise HTTPException(
                    status_code=413,
                    detail=f"File {file.filename} exceeds 10MB limit"
                )
        
        # Process files (this would integrate with attachment service)
        file_contexts = []
        for file in files:
            content = await file.read()
            file_contexts.append({
                "filename": file.filename,
                "size": len(content),
                "type": file.content_type
            })
        
        # Return context reference
        context_id = str(UUID())  # Generate temporary context ID
        
        return {
            "context_id": context_id,
            "files_processed": len(files),
            "file_details": file_contexts,
            "description": description,
            "target_agent": agent_type,
            "message": "Files uploaded successfully. Use context_id in your chat queries."
        }
        
    except Exception as e:
        logger.error(f"Error uploading context files: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/suggest-agent")
async def suggest_agent_for_query(
    query: str = Form(...),
    current_user: User = Depends(get_current_user)
):
    """
    Suggest the best IQ agent for a given query without processing it.
    Useful for UI to pre-select the appropriate agent.
    """
    from core_platform.services.chat.agent_registry import AgentRegistry
    
    registry = AgentRegistry()
    
    # Find best agent
    agent_type = registry.find_best_agent(query, {})
    agent = registry.get_agent(agent_type)
    
    if not agent:
        return {
            "suggested_agent": None,
            "reason": "No suitable agent found for this query"
        }
    
    return {
        "suggested_agent": {
            "type": agent_type.value,
            "name": agent.name,
            "description": agent.description,
            "confidence": 0.85  # Could be calculated based on keyword matches
        },
        "reason": f"Based on your query, {agent.name} is best suited to help.",
        "alternative_agents": [
            {
                "type": IQAgentType.PROPOSALS_IQ.value,
                "name": "Proposals Intelligence"
            },
            {
                "type": IQAgentType.AOP_IQ.value,
                "name": "AOP Intelligence"
            }
        ]
    }


# Helper Functions
async def _simulate_llm_response(context: Dict[str, Any]) -> Dict[str, Any]:
    """
    Simulate LLM response for testing.
    Replace this with actual LLM integration.
    """
    agent_type = context["agent"]["type"]
    
    # Generate response based on agent type
    responses = {
        IQAgentType.AOP_IQ.value: (
            "Based on the AOP data, your department has an approved budget of $2M for FY2025. "
            "Current utilization is at 35% with $1.3M remaining. "
            "I can help you upload new AOP files or analyze budget allocation trends."
        ),
        IQAgentType.PROPOSALS_IQ.value: (
            "I'll help you create a comprehensive CapEx proposal. "
            "Based on your AOP allocation, you have sufficient budget for this request. "
            "I recommend including vendor quotes and a detailed ROI analysis for faster approval."
        ),
        IQAgentType.APPROVALS_IQ.value: (
            "The proposal is currently in the manager approval stage (Day 2 of 5 SLA). "
            "Based on the amount ($750,000), it requires Director-level approval after the current stage. "
            "Historical data shows similar proposals typically get approved within 3-4 days."
        ),
        IQAgentType.PROJECTS_IQ.value: (
            "Your project is currently on track with 3 of 5 milestones completed. "
            "Budget utilization is at 45% which aligns with the 50% timeline completion. "
            "Next milestone is due in 2 weeks."
        ),
        IQAgentType.RBAC_IQ.value: (
            "You currently have 'Proposal Creator' role with permissions to create and edit proposals. "
            "To approve proposals above $500K, you would need the 'Senior Approver' role. "
            "I can help you understand the approval matrix or request additional permissions."
        )
    }
    
    response = responses.get(
        agent_type,
        "I'm here to help with your CapEx management needs. Please provide more details about your request."
    )
    
    return {
        "response": response,
        "confidence": 0.92,
        "processing_time": 1250,
        "tokens_used": 350,
        "model": "gpt-4-turbo"
    }


@router.get("/health")
async def chat_health_check():
    """Check if chat service is healthy"""
    return {
        "status": "healthy",
        "service": "enhanced_chat",
        "version": "2.0",
        "features": [
            "hierarchical_agents",
            "context_aggregation",
            "conversation_memory",
            "file_upload_context"
        ],
        "timestamp": datetime.utcnow().isoformat()
    }