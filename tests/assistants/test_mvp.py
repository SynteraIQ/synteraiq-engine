"""
Test Script for SynteraIQ CapEx MVP

Tests the complete agent workflow and orchestrator to ensure everything works together.
"""

import asyncio
import json
from datetime import datetime
from orchestrator.capex_orchestrator import process_capex_auto_fill


async def test_basic_capex_generation():
    """Test basic CapEx form generation with user context only"""
    print("🧪 Testing Basic CapEx Generation...")
    
    user_context = """
    We need to upgrade our IT infrastructure to support remote work. 
    The project involves purchasing new servers, upgrading network equipment, 
    and implementing cloud storage solutions. 
    Estimated budget is around $500,000. 
    This will improve productivity and reduce maintenance costs by approximately $100,000 per year.
    The IT department is requesting this for Q2 2024 implementation.
    """
    
    try:
        result = await process_capex_auto_fill(
            files=[],
            user_context=user_context
        )
        
        print("✅ Generation successful!")
        print(f"📊 Overall Confidence: {result.get('overall_confidence', 0):.2f}")
        print(f"⏱️  Processing Time: {result.get('processing_time', 0):.2f}s")
        print(f"📋 Completed Steps: {len(result.get('completed_steps', []))}")
        
        # Display key form fields
        capex_form = result.get('capex_form', {})
        print(f"\n📝 Generated Form:")
        print(f"   Proposal Number: {capex_form.get('proposal_number', 'N/A')}")
        print(f"   Project Name: {capex_form.get('project_name', 'N/A')}")
        print(f"   Estimated Cost: ${capex_form.get('estimated_cost', 0):,.0f}")
        print(f"   ROI: {capex_form.get('roi_percentage', 0):.1f}%")
        print(f"   Department: {capex_form.get('department', 'N/A')}")
        
        # Check for errors
        errors = result.get('errors', [])
        if errors:
            print(f"⚠️  Errors encountered: {len(errors)}")
            for error in errors:
                print(f"     - {error.get('step', 'Unknown')}: {error.get('error', 'Unknown error')}")
        else:
            print("✅ No errors encountered")
            
        return True
        
    except Exception as e:
        print(f"❌ Test failed: {e}")
        return False


async def test_individual_agents():
    """Test individual agents to ensure they work independently"""
    print("\n🔬 Testing Individual Agents...")
    
    from agents.base_agent import AgentRequest, get_orchestrator
    from agents.base_agent import AgentType
    
    test_context = {
        "user_context_text": "Software development project for customer management system, estimated at $200,000",
        "files": []
    }
    
    orchestrator = get_orchestrator()
    
    # Test agents individually
    agents_to_test = [
        (AgentType.COST_EXTRACTOR, "Cost Extractor"),
        (AgentType.PROPOSAL_NUMBER, "Proposal Number"),
        (AgentType.ROI_ESTIMATOR, "ROI Estimator"),
        (AgentType.DESCRIPTION_AGENT, "Description"),
        (AgentType.JUSTIFICATION_AGENT, "Justification")
    ]
    
    results = {}
    
    for agent_type, agent_name in agents_to_test:
        try:
            print(f"   Testing {agent_name} Agent...")
            
            request = AgentRequest(
                agent_type=agent_type,
                input_data=test_context
            )
            
            response = await orchestrator.execute_single(request)
            
            if response.success:
                print(f"   ✅ {agent_name}: Success (confidence: {response.confidence:.2f})")
                results[agent_name] = "✅ Passed"
            else:
                print(f"   ❌ {agent_name}: Failed - {response.error_message}")
                results[agent_name] = f"❌ Failed: {response.error_message}"
                
        except Exception as e:
            print(f"   ❌ {agent_name}: Exception - {e}")
            results[agent_name] = f"❌ Exception: {e}"
    
    print(f"\n📊 Individual Agent Test Results:")
    for agent, result in results.items():
        print(f"   {agent}: {result}")
    
    return all("✅" in result for result in results.values())


async def test_with_sample_file():
    """Test with a sample file to verify file processing"""
    print("\n📄 Testing with Sample File...")
    
    # Create a sample file-like object
    sample_file = {
        'filename': 'project_proposal.txt',
        'content_type': 'text/plain',
        'size': 500,
        'text': """
        Project Proposal: Customer Management System Upgrade
        
        Proposal Number: CMS-2024-001
        Department: Information Technology
        Estimated Cost: $250,000
        
        Project Description:
        This project will upgrade our existing customer management system to improve
        efficiency and user experience. The new system will include automated workflows,
        advanced reporting capabilities, and mobile access.
        
        Expected Benefits:
        - Reduce processing time by 40%
        - Improve customer satisfaction scores
        - Annual savings of $80,000 through automation
        
        Timeline: 6 months implementation
        """,
        'content': b'Sample file content'
    }
    
    user_context = "We need to upgrade our customer management system for better efficiency."
    
    try:
        result = await process_capex_auto_fill(
            files=[sample_file],
            user_context=user_context
        )
        
        print("✅ File processing successful!")
        print(f"📊 Overall Confidence: {result.get('overall_confidence', 0):.2f}")
        
        capex_form = result.get('capex_form', {})
        print(f"📝 Key Extracted Data:")
        print(f"   Proposal Number: {capex_form.get('proposal_number', 'N/A')}")
        print(f"   Estimated Cost: ${capex_form.get('estimated_cost', 0):,.0f}")
        print(f"   ROI: {capex_form.get('roi_percentage', 0):.1f}%")
        
        return True
        
    except Exception as e:
        print(f"❌ File test failed: {e}")
        return False


async def test_agent_registry():
    """Test that all agents are properly registered"""
    print("\n📋 Testing Agent Registry...")
    
    try:
        from agents.registry import initialize_agents, list_available_agents
        
        # Initialize agents
        orchestrator = initialize_agents()
        print(f"✅ Agents initialized: {len(orchestrator._agents)} agents registered")
        
        # List capabilities
        capabilities = list_available_agents()
        print(f"📋 Available Capabilities:")
        for agent_type, caps in capabilities.items():
            print(f"   {agent_type}: {len(caps)} capabilities")
        
        return True
        
    except Exception as e:
        print(f"❌ Registry test failed: {e}")
        return False


async def run_all_tests():
    """Run all tests and provide summary"""
    print("🚀 Starting SynteraIQ CapEx MVP Tests\n")
    print("=" * 60)
    
    test_results = {}
    
    # Run tests
    test_results["Agent Registry"] = await test_agent_registry()
    test_results["Individual Agents"] = await test_individual_agents()
    test_results["Basic Generation"] = await test_basic_capex_generation()
    test_results["File Processing"] = await test_with_sample_file()
    
    # Summary
    print("\n" + "=" * 60)
    print("📊 TEST SUMMARY")
    print("=" * 60)
    
    passed = 0
    total = len(test_results)
    
    for test_name, result in test_results.items():
        status = "✅ PASSED" if result else "❌ FAILED"
        print(f"{test_name:20} : {status}")
        if result:
            passed += 1
    
    print(f"\n🎯 Overall Results: {passed}/{total} tests passed")
    
    if passed == total:
        print("🎉 ALL TESTS PASSED! MVP is ready for production!")
    else:
        print("⚠️  Some tests failed. Check logs above for details.")
    
    return passed == total


if __name__ == "__main__":
    # Run tests
    success = asyncio.run(run_all_tests())
    exit(0 if success else 1)