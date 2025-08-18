#!/usr/bin/env python3
"""
Example script to test the enhanced chat system with hierarchical agents.

This demonstrates:
1. Agent selection based on query
2. Context gathering from multiple sources
3. Conversation memory
4. Specialized responses per agent
"""

import asyncio
import json
from typing import Dict, Any
import os
import sys

# Add parent directory to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core_platform.services.chat.agent_registry import AgentRegistry, IQAgentType
from core_platform.services.chat.llm_integration import get_llm_service


async def test_agent_selection():
    """Test agent selection based on different queries"""
    
    print("=" * 60)
    print("Testing Agent Selection")
    print("=" * 60)
    
    registry = AgentRegistry()
    
    test_queries = [
        {
            "query": "How much budget do I have left for Q2?",
            "expected": IQAgentType.AOP_IQ
        },
        {
            "query": "Help me create a proposal for new servers",
            "expected": IQAgentType.PROPOSALS_IQ
        },
        {
            "query": "What's the approval status of my proposal?",
            "expected": IQAgentType.APPROVALS_IQ
        },
        {
            "query": "Show me project timeline and milestones",
            "expected": IQAgentType.PROJECTS_IQ
        },
        {
            "query": "I need access to approve proposals",
            "expected": IQAgentType.RBAC_IQ
        }
    ]
    
    for test in test_queries:
        agent_type = registry.find_best_agent(test["query"], {})
        agent = registry.get_agent(agent_type)
        
        print(f"\nQuery: {test['query']}")
        print(f"Selected Agent: {agent.name}")
        print(f"Expected: {test['expected'].value}")
        print(f"Match: {'✓' if agent_type == test['expected'] else '✗'}")
        
        # Show agent intro
        intro = registry.get_agent_intro(agent_type)
        print(f"Agent Intro: {intro}")


async def test_context_building():
    """Test context building for different agents"""
    
    print("\n" + "=" * 60)
    print("Testing Context Building")
    print("=" * 60)
    
    registry = AgentRegistry()
    
    # Test AOP IQ context requirements
    aop_agent = registry.get_agent(IQAgentType.AOP_IQ)
    print(f"\n{aop_agent.name} Context Requirements:")
    for capability in aop_agent.capabilities:
        print(f"  - {capability.name}:")
        print(f"    Data Access: {', '.join(capability.data_access)}")
        print(f"    Context Needed: {', '.join(capability.context_required)}")
    
    # Test Proposals IQ context requirements
    proposals_agent = registry.get_agent(IQAgentType.PROPOSALS_IQ)
    print(f"\n{proposals_agent.name} Context Requirements:")
    for capability in proposals_agent.capabilities:
        print(f"  - {capability.name}:")
        print(f"    Data Access: {', '.join(capability.data_access)}")
        print(f"    Context Needed: {', '.join(capability.context_required)}")


async def test_llm_integration():
    """Test LLM integration with different providers"""
    
    print("\n" + "=" * 60)
    print("Testing LLM Integration")
    print("=" * 60)
    
    # Get LLM service (will use mock by default if no API keys)
    llm_service = get_llm_service()
    
    # Get provider info
    provider_info = llm_service.get_provider_info()
    print(f"\nProvider Info:")
    print(json.dumps(provider_info, indent=2))
    
    # Test with AOP agent prompt
    aop_agent = AgentRegistry().get_agent(IQAgentType.AOP_IQ)
    
    test_prompt = """
    === CONTEXT ===
    AOP Project: Infrastructure Upgrade (AOP-2025-001)
    Department: IT
    Total Budget: $2,000,000
    Available: $1,300,000
    Utilization: 35%
    
    === USER QUERY ===
    Can I allocate $500,000 for server upgrades in Q2?
    """
    
    print(f"\nTesting with {aop_agent.name}...")
    response = await llm_service.generate_agent_response(
        agent_prompt=test_prompt,
        agent_system_prompt=aop_agent.system_prompt,
        temperature=aop_agent.temperature,
        max_tokens=500
    )
    
    print(f"\nLLM Response:")
    print(f"Response: {response['response'][:200]}...")
    print(f"Confidence: {response.get('confidence', 0):.2f}")
    print(f"Provider: {response.get('provider', 'unknown')}")
    print(f"Tokens Used: {response.get('tokens_used', 0)}")


async def test_conversation_flow():
    """Test a complete conversation flow"""
    
    print("\n" + "=" * 60)
    print("Testing Conversation Flow")
    print("=" * 60)
    
    registry = AgentRegistry()
    
    # Simulate a conversation about creating a proposal
    conversation = [
        {
            "query": "I need to create a proposal for data center expansion",
            "context": {"aop_project_id": "test-aop-123"}
        },
        {
            "query": "What documents should I attach?",
            "context": {"proposal_id": "test-proposal-456"}
        },
        {
            "query": "How long will the approval take?",
            "context": {"proposal_id": "test-proposal-456", "workflow_id": "test-workflow-789"}
        }
    ]
    
    for i, turn in enumerate(conversation, 1):
        print(f"\n--- Turn {i} ---")
        print(f"User: {turn['query']}")
        
        # Find best agent
        agent_type = registry.find_best_agent(turn['query'], turn['context'])
        agent = registry.get_agent(agent_type)
        
        print(f"Agent: {agent.name}")
        
        # Show what context would be gathered
        requirements = agent.get_context_requirements()
        if requirements:
            print(f"Context Requirements: {', '.join(requirements[:3])}")


async def test_structured_output():
    """Test structured output generation"""
    
    print("\n" + "=" * 60)
    print("Testing Structured Output")
    print("=" * 60)
    
    llm_service = get_llm_service()
    
    # Define expected schema
    schema = {
        "proposal_summary": {
            "name": "string",
            "budget": "number",
            "priority": "high|medium|low",
            "risks": ["string"]
        }
    }
    
    prompt = """
    Extract the following information from this proposal description:
    
    We need to upgrade our data center infrastructure with new servers and storage systems.
    The total budget required is $750,000. This is a high priority project due to capacity
    constraints. Main risks include potential downtime during migration and vendor delays.
    """
    
    system_prompt = "You are a data extraction specialist. Extract structured data from text."
    
    print("Testing structured extraction...")
    response = await llm_service.generate_structured_output(
        prompt=prompt,
        system_prompt=system_prompt,
        output_schema=schema,
        temperature=0.3
    )
    
    if response.get("parsed_output"):
        print("\nExtracted Data:")
        print(json.dumps(response["parsed_output"], indent=2))
    else:
        print(f"\nRaw Response: {response.get('response', 'No response')[:200]}...")


async def main():
    """Run all tests"""
    
    print("\n" + "=" * 60)
    print("Enhanced Chat System Test Suite")
    print("=" * 60)
    
    # Set to use mock provider for testing
    os.environ["LLM_MOCK_MODE"] = "true"
    
    try:
        await test_agent_selection()
        await test_context_building()
        await test_llm_integration()
        await test_conversation_flow()
        await test_structured_output()
        
        print("\n" + "=" * 60)
        print("All tests completed successfully!")
        print("=" * 60)
        
    except Exception as e:
        print(f"\nError during testing: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())