#!/usr/bin/env python3
"""
Test LLM Service
"""

import asyncio
import os
from typing import Optional

from llm import create_llm_client, ModelSize, TaskType


async def test_extraction():
    """Test extraction capability"""
    print("\n📊 Testing Extraction...")
    
    client = create_llm_client(preset="development")
    
    text = """
    Project Name: Enterprise Data Platform Upgrade
    Department: Information Technology
    Total Cost: $2,500,000
    Fiscal Year: 2024
    Priority: High
    
    This project aims to modernize our data infrastructure by upgrading
    the existing platform to support real-time analytics and AI capabilities.
    """
    
    # Test extracting different fields
    fields = ["project_name", "department", "total_cost", "fiscal_year", "priority"]
    
    for field in fields:
        value, confidence = await client.extract(text, field)
        print(f"  {field}: {value} (confidence: {confidence:.2f})")


async def test_generation():
    """Test generation capability"""
    print("\n✍️ Testing Generation...")
    
    client = create_llm_client(preset="production")
    
    context = {
        "project_name": "Enterprise Data Platform",
        "department": "IT",
        "cost": 2500000,
        "purpose": "modernize data infrastructure"
    }
    
    result = await client.generate(
        task="Write a brief project description",
        context=context,
        style="professional"
    )
    
    print(f"  Generated: {result[:200]}...")


async def test_classification():
    """Test classification capability"""
    print("\n🏷️ Testing Classification...")
    
    client = create_llm_client(preset="development")
    
    text = "We need to upgrade our servers to handle increased traffic"
    categories = ["Infrastructure", "Software", "Personnel", "Marketing"]
    
    category, confidence = await client.classify(text, categories)
    print(f"  Category: {category} (confidence: {confidence:.2f})")


async def test_analysis():
    """Test analysis capability"""
    print("\n🔍 Testing Analysis...")
    
    client = create_llm_client(preset="production")
    
    text = """
    The proposed budget of $2.5M seems high compared to similar projects.
    However, given the critical nature of the infrastructure and potential
    cost savings of $500K annually, the ROI is favorable.
    """
    
    result = await client.analyze(text, "risk assessment")
    print(f"  Analysis: {result}")


async def test_cost_estimation():
    """Test cost estimation"""
    print("\n💰 Testing Cost Estimation...")
    
    client = create_llm_client(preset="development")
    
    text = "Extract project budget from this document"
    
    # Estimate for different task types
    for task_type in [TaskType.EXTRACTION, TaskType.GENERATION, TaskType.ANALYSIS]:
        cost = await client.estimate_cost(text, task_type)
        print(f"  {task_type.value}: ${cost:.6f}")


async def main():
    """Run all tests"""
    print("🧪 Testing LLM Service")
    print("=" * 50)
    
    # Check for API keys
    has_claude = bool(os.getenv("CLAUDE_API_KEY") or os.getenv("ANTHROPIC_API_KEY"))
    has_openai = bool(os.getenv("OPENAI_API_KEY"))
    
    print(f"✅ Claude API: {'Available' if has_claude else 'Not configured'}")
    print(f"✅ OpenAI API: {'Available' if has_openai else 'Not configured'}")
    
    if not (has_claude or has_openai):
        print("\n⚠️ No API keys found. Please set CLAUDE_API_KEY or OPENAI_API_KEY")
        print("Example: export CLAUDE_API_KEY='your-key-here'")
        return
    
    try:
        # Run tests
        await test_extraction()
        await test_generation()
        await test_classification()
        await test_analysis()
        await test_cost_estimation()
        
        print("\n✅ All tests completed successfully!")
        
    except Exception as e:
        print(f"\n❌ Test failed: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())