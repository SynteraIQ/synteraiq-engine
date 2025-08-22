"""
End-to-End Test: Enhanced Chat with Agent Routing

Tests the complete flow of the hierarchical agent chat system.
"""

import pytest
from uuid import uuid4
import os

from core_platform.services.chat.agent_registry import AgentRegistry, IQAgentType
from core_platform.services.chat.chat_context_service import ChatContextService
from core_platform.services.chat.llm_integration import get_llm_service
from core_platform.entities.finance.capex import AOPProject, CapExProposal


@pytest.mark.asyncio
async def test_agent_selection_for_queries(session):
    """Test that correct agents are selected for different queries"""
    
    registry = AgentRegistry()
    
    test_cases = [
        # (query, expected_agent, context_hints)
        ("How much budget do I have for IT projects?", IQAgentType.AOP_IQ, {}),
        ("Help me create a proposal for new servers", IQAgentType.PROPOSALS_IQ, {}),
        ("What's the approval status of PRO-2025-001?", IQAgentType.APPROVALS_IQ, {}),
        ("Show me project milestones", IQAgentType.PROJECTS_IQ, {}),
        ("I need access to approve proposals", IQAgentType.RBAC_IQ, {}),
        
        # With context hints
        ("Tell me about the budget", IQAgentType.AOP_IQ, {"aop_project_id": "test-id"}),
        ("Review this", IQAgentType.PROPOSALS_IQ, {"proposal_id": "test-id"}),
        ("Status update", IQAgentType.APPROVALS_IQ, {"workflow_id": "test-id"}),
    ]
    
    for query, expected_agent, hints in test_cases:
        selected = registry.find_best_agent(query, hints)
        assert selected == expected_agent, f"Query '{query}' should select {expected_agent} but got {selected}"


@pytest.mark.asyncio
async def test_agent_capabilities_and_requirements():
    """Test that agents have proper capabilities and context requirements"""
    
    registry = AgentRegistry()
    
    # Test AOP_IQ agent
    aop_agent = registry.get_agent(IQAgentType.AOP_IQ)
    assert aop_agent is not None
    assert len(aop_agent.capabilities) > 0
    
    # Check AOP agent capabilities
    capability_names = {cap.name for cap in aop_agent.capabilities}
    assert "budget_analysis" in capability_names
    assert "upload_assistance" in capability_names
    assert "budget_forecasting" in capability_names
    
    # Check context requirements
    requirements = aop_agent.get_context_requirements()
    assert "aop_data" in requirements
    assert "fiscal_year" in requirements
    
    # Test PROPOSALS_IQ agent
    proposals_agent = registry.get_agent(IQAgentType.PROPOSALS_IQ)
    capability_names = {cap.name for cap in proposals_agent.capabilities}
    assert "proposal_creation" in capability_names
    assert "document_extraction" in capability_names
    
    # Test temperature settings
    assert aop_agent.temperature == 0.5  # Lower for financial accuracy
    assert proposals_agent.temperature == 0.7  # Moderate for creativity


@pytest.mark.asyncio
async def test_chat_context_gathering_with_aop(
    session, test_account, test_workspace, test_user
):
    """Test chat context service gathering AOP data"""
    
    # Create AOP project
    aop_project = AOPProject(
        id=uuid4(),
        account_id=test_account.id,
        workspace_id=test_workspace.id,
        department="IT",
        project_no="AOP-2025-001",
        name="Infrastructure Budget",
        type="GROWTH",
        status="approved"
    )
    session.add(aop_project)
    await session.commit()
    
    # Initialize chat context service
    chat_service = ChatContextService(session)
    
    # Process query with AOP context
    result = await chat_service.process_chat_query(
        query="What's my remaining budget for infrastructure?",
        user_id=test_user.id,
        workspace_id=test_workspace.id,
        context_hints={"aop_project_id": str(aop_project.id)}
    )
    
    # Verify agent selection
    assert result["agent"]["type"] == IQAgentType.AOP_IQ.value
    assert result["agent"]["name"] == "AOP Intelligence"
    
    # Verify context sources
    assert "aop_project" in result["context"]["sources"]
    
    # Verify prompt includes AOP data
    assert "AOP PROJECT DETAILS" in result["prompt"]
    assert "Infrastructure Budget" in result["prompt"]


@pytest.mark.asyncio
async def test_chat_context_with_proposal(
    session, test_account, test_workspace, test_user
):
    """Test chat context service with proposal data"""
    
    # Create proposal
    from core_platform.services.finance.capex.proposal_service import ProposalService
    
    proposal_service = ProposalService(session)
    proposal = await proposal_service.create_proposal(
        account_id=test_account.id,
        workspace_id=test_workspace.id,
        user_id=test_user.id,
        name="Server Upgrade",
        instructions="Implement by Q2 2025",
        budget_requested=500000,
        category="budgeted"
    )
    await session.commit()
    
    # Initialize chat context service
    chat_service = ChatContextService(session)
    
    # Process query
    result = await chat_service.process_chat_query(
        query="What are the instructions for my server upgrade proposal?",
        user_id=test_user.id,
        workspace_id=test_workspace.id,
        context_hints={"proposal_id": str(proposal.id)}
    )
    
    # Verify agent selection
    assert result["agent"]["type"] == IQAgentType.PROPOSALS_IQ.value
    
    # Verify context includes proposal
    assert "proposal" in result["context"]["sources"]
    
    # Verify prompt includes proposal details
    assert "PROPOSAL DETAILS" in result["prompt"]
    assert "Server Upgrade" in result["prompt"]
    assert "Implement by Q2 2025" in result["prompt"]


@pytest.mark.asyncio
async def test_conversation_memory(
    session, test_account, test_workspace, test_user
):
    """Test conversation memory per agent"""
    
    chat_service = ChatContextService(session)
    
    # First query to AOP agent
    await chat_service.process_chat_query(
        query="What's the budget for 2025?",
        user_id=test_user.id,
        workspace_id=test_workspace.id
    )
    
    # Store response
    await chat_service.store_agent_response(
        IQAgentType.AOP_IQ,
        "The total budget for 2025 is $2M with $1.3M available.",
        {"confidence": 0.95}
    )
    
    # Second query to same agent
    result = await chat_service.process_chat_query(
        query="How much of that is for IT?",
        user_id=test_user.id,
        workspace_id=test_workspace.id
    )
    
    # Verify conversation history included
    assert "RECENT CONVERSATION" in result["prompt"]
    assert result["history_length"] > 0
    
    # Get conversation history
    history = await chat_service.get_agent_conversation(IQAgentType.AOP_IQ)
    assert len(history) >= 2
    
    # Clear history
    await chat_service.clear_agent_conversation(IQAgentType.AOP_IQ)
    history = await chat_service.get_agent_conversation(IQAgentType.AOP_IQ)
    assert len(history) == 0


@pytest.mark.asyncio
async def test_suggested_actions_by_agent():
    """Test that agents suggest appropriate actions"""
    
    chat_service = ChatContextService(None)  # No session needed for this test
    registry = AgentRegistry()
    
    # Test AOP agent actions
    aop_agent = registry.get_agent(IQAgentType.AOP_IQ)
    aop_actions = chat_service._suggest_actions(aop_agent, {})
    action_types = {a["action"] for a in aop_actions}
    assert "upload_aop" in action_types
    assert "view_budget" in action_types
    
    # Test Proposals agent actions with draft proposal
    proposals_agent = registry.get_agent(IQAgentType.PROPOSALS_IQ)
    draft_context = {"proposal": {"status": "draft"}}
    proposal_actions = chat_service._suggest_actions(proposals_agent, draft_context)
    action_types = {a["action"] for a in proposal_actions}
    assert "submit_proposal" in action_types
    assert "add_attachment" in action_types
    assert "run_autofill" in action_types
    
    # Test Approvals agent actions
    approvals_agent = registry.get_agent(IQAgentType.APPROVALS_IQ)
    approval_actions = chat_service._suggest_actions(approvals_agent, {})
    action_types = {a["action"] for a in approval_actions}
    assert "approve" in action_types
    assert "reject" in action_types
    assert "view_pending" in action_types


@pytest.mark.asyncio
async def test_llm_integration_mock_provider():
    """Test LLM integration with mock provider"""
    
    # Set mock mode
    os.environ["LLM_MOCK_MODE"] = "true"
    
    # Get LLM service
    llm_service = get_llm_service()
    
    # Verify mock provider
    provider_info = llm_service.get_provider_info()
    assert provider_info["is_mock"] is True
    
    # Test response generation
    result = await llm_service.generate_agent_response(
        agent_prompt="What is the budget for IT?",
        agent_system_prompt="You are a budget analysis expert.",
        temperature=0.7,
        max_tokens=500
    )
    
    # Verify response structure
    assert "response" in result
    assert "confidence" in result
    assert "tokens_used" in result
    assert result["provider"] == "mock"
    
    # Clean up
    del os.environ["LLM_MOCK_MODE"]


@pytest.mark.asyncio
async def test_structured_output_generation():
    """Test structured output generation for data extraction"""
    
    os.environ["LLM_MOCK_MODE"] = "true"
    llm_service = get_llm_service()
    
    # Define schema
    schema = {
        "proposal_data": {
            "name": "string",
            "budget": "number",
            "priority": "high|medium|low"
        }
    }
    
    # Generate structured output
    result = await llm_service.generate_structured_output(
        prompt="Extract proposal details from: We need servers for $500k with high priority",
        system_prompt="Extract structured data",
        output_schema=schema,
        temperature=0.3
    )
    
    # Verify response
    assert "response" in result
    assert result["provider"] == "mock"
    
    # Clean up
    del os.environ["LLM_MOCK_MODE"]


@pytest.mark.asyncio
async def test_agent_intro_messages():
    """Test agent introduction messages"""
    
    registry = AgentRegistry()
    
    # Test each agent's intro
    intros = {
        IQAgentType.AOP_IQ: "AOP Intelligence",
        IQAgentType.PROPOSALS_IQ: "Proposals Intelligence",
        IQAgentType.APPROVALS_IQ: "Approvals Intelligence",
        IQAgentType.PROJECTS_IQ: "Projects Intelligence",
        IQAgentType.RBAC_IQ: "RBAC Intelligence"
    }
    
    for agent_type, expected_name in intros.items():
        intro = registry.get_agent_intro(agent_type)
        assert expected_name in intro
        assert "How can I assist you today?" in intro


@pytest.mark.asyncio
async def test_complete_chat_flow(
    session, test_account, test_workspace, test_user
):
    """Test complete chat flow from query to response"""
    
    # Set up mock LLM
    os.environ["LLM_MOCK_MODE"] = "true"
    
    # Create test data
    aop_project = AOPProject(
        id=uuid4(),
        account_id=test_account.id,
        workspace_id=test_workspace.id,
        department="Engineering",
        project_no="AOP-2025-ENG-001",
        name="R&D Budget",
        type="STRATEGIC",
        status="approved"
    )
    session.add(aop_project)
    await session.commit()
    
    # Initialize chat service
    chat_service = ChatContextService(session)
    
    # Process complex query
    result = await chat_service.process_chat_query(
        query="I need to understand the R&D budget allocation and create a proposal for AI research",
        user_id=test_user.id,
        workspace_id=test_workspace.id,
        context_hints={"aop_project_id": str(aop_project.id)}
    )
    
    # This query mentions both budget (AOP) and proposal creation
    # Agent selection should pick one (likely PROPOSALS_IQ due to "create a proposal")
    assert result["agent"]["type"] in [IQAgentType.AOP_IQ.value, IQAgentType.PROPOSALS_IQ.value]
    
    # Verify complete response structure
    assert "agent" in result
    assert "context" in result
    assert "prompt" in result
    assert "suggested_actions" in result
    assert len(result["suggested_actions"]) > 0
    
    # Clean up
    del os.environ["LLM_MOCK_MODE"]