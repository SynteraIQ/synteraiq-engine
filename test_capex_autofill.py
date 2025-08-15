#!/usr/bin/env python3
"""
Test script for CapEx Autofill API with OpenAI integration.

Requirements:
1. Set OPENAI_API_KEY environment variable
2. Have the server running: task dev
3. Install required packages: pip install requests python-dotenv
"""

import os
import sys
import json
import time
from pathlib import Path
import requests
from dotenv import load_dotenv

# Load environment variables from .env file
env_path = Path(__file__).parent / '.env'
if env_path.exists():
    load_dotenv(env_path)
    print(f"✓ Loaded environment from {env_path}")
else:
    load_dotenv()  # Try default locations

# Configuration
BASE_URL = "http://localhost:8000"
API_ENDPOINT = f"{BASE_URL}/api/v1/finance/capex/autofill"

# Test credentials
TEST_EMAIL = "test@example.com"
TEST_PASSWORD = "Test@123"


def create_test_document():
    """Create a test CapEx proposal document"""
    test_content = """
    CAPITAL EXPENDITURE PROPOSAL
    
    Project Name: Data Center Infrastructure Upgrade
    
    Executive Summary:
    We propose to upgrade our primary data center infrastructure to support growing 
    business demands and improve system reliability. This investment will modernize 
    our server hardware, enhance network capacity, and implement redundant power systems.
    
    Project Description:
    The project involves replacing aging server equipment (5+ years old) with modern,
    energy-efficient hardware. We will install 20 new high-performance servers,
    upgrade network switches to 100Gbps capacity, and add redundant UPS systems.
    
    Business Justification:
    - Current infrastructure operating at 95% capacity
    - Frequent performance bottlenecks affecting user experience  
    - Maintenance costs increased 40% year-over-year
    - Risk of critical system failures due to aging equipment
    
    Financial Details:
    - Total Investment: $850,000
    - Hardware (Servers): $500,000
    - Network Equipment: $200,000
    - Power/Cooling Systems: $100,000
    - Installation & Services: $50,000
    
    Expected Benefits:
    - 50% improvement in system performance
    - 30% reduction in energy consumption
    - 60% reduction in maintenance costs
    - Support for 3x current user capacity
    
    ROI Analysis:
    - Expected annual savings: $280,000
    - Payback period: 36 months
    - 5-year NPV: $420,000
    - IRR: 22%
    
    Implementation Timeline:
    - Q2 2025: Equipment procurement and planning
    - Q3 2025: Installation and migration
    - Q4 2025: Testing and optimization
    
    Risks and Mitigation:
    - Risk: Service disruption during migration
      Mitigation: Phased migration approach with fallback plans
    - Risk: Integration complexity
      Mitigation: Engage certified consultants for implementation
    
    Vendor: Dell Technologies (primary hardware supplier)
    Department: Information Technology
    Priority: High
    """
    
    # Save as text file
    test_file = Path("test_capex_proposal.txt")
    test_file.write_text(test_content)
    return str(test_file)


def get_auth_token():
    """Get authentication token"""
    print("Getting authentication token...")
    
    response = requests.post(
        f"{BASE_URL}/api/v1/auth/login",
        json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        }
    )
    
    if response.status_code == 200:
        token = response.json()["access_token"]
        print("✓ Authentication successful")
        return token
    else:
        print(f"✗ Authentication failed: {response.status_code}")
        print(response.text)
        sys.exit(1)


def test_autofill(token: str, document_path: str):
    """Test the autofill endpoint"""
    print(f"\nTesting autofill with document: {document_path}")
    
    # Prepare the request
    with open(document_path, 'rb') as f:
        files = {
            'file': ('test_proposal.txt', f, 'text/plain')
        }
        
        data = {
            'proposal_type': 'budgeted',
            'aop_id': 'AOP-2025-IT-001',  # Required for budgeted proposals
            'category': 'infrastructure',
            'priority': 'high',
            'additional_context': 'This is for Q2 2025 planning'
        }
        
        headers = {
            'Authorization': f'Bearer {token}'
        }
        
        print("Sending request to autofill API...")
        start_time = time.time()
        
        response = requests.post(
            API_ENDPOINT,
            files=files,
            data=data,
            headers=headers
        )
    
    elapsed_time = time.time() - start_time
    print(f"Response received in {elapsed_time:.2f} seconds")
    
    if response.status_code == 200:
        print("✓ Autofill successful!")
        
        result = response.json()
        
        # Display extracted information
        print("\n" + "="*60)
        print("EXTRACTED INFORMATION:")
        print("="*60)
        
        print(f"\nProposal Number: {result.get('proposal_number')}")
        print(f"Project Name: {result.get('project_name')}")
        print(f"Description: {result.get('description', '')[:200]}...")
        print(f"Estimated Cost: ${result.get('estimated_cost', 0):,.2f}")
        print(f"Currency: {result.get('currency')}")
        print(f"Timeline: {result.get('timeline')}")
        print(f"Vendor: {result.get('vendor')}")
        
        # ROI Analysis
        roi = result.get('roi_analysis', {})
        if roi:
            print(f"\nROI Analysis:")
            print(f"  - ROI Percentage: {roi.get('percentage', 0)}%")
            print(f"  - Payback Period: {roi.get('payback_months', 0)} months")
        
        # Cost Breakdown
        costs = result.get('cost_breakdown', {})
        if costs:
            print(f"\nCost Breakdown:")
            for category, amount in costs.items():
                print(f"  - {category}: ${amount:,.2f}")
        
        # Confidence Scores
        confidence = result.get('confidence_scores', {})
        if confidence:
            print(f"\nConfidence Scores:")
            for field, score in confidence.items():
                bar = "█" * int(score * 10) + "░" * (10 - int(score * 10))
                print(f"  - {field}: {bar} {score:.2f}")
        
        print(f"\nOverall Confidence: {result.get('overall_confidence', 0):.2%}")
        print(f"Processing Time: {result.get('processing_time_ms', 0)}ms")
        print(f"Status: {result.get('status')}")
        
        # Save result to file
        output_file = "autofill_result.json"
        with open(output_file, 'w') as f:
            json.dump(result, f, indent=2)
        print(f"\n✓ Full result saved to: {output_file}")
        
    else:
        print(f"✗ Autofill failed: {response.status_code}")
        print(response.text)


def check_openai_key():
    """Check if OpenAI API key is set"""
    if not os.getenv("OPENAI_API_KEY"):
        print("ERROR: OPENAI_API_KEY environment variable not set!")
        print("\nTo set it:")
        print("  export OPENAI_API_KEY='your-api-key-here'")
        print("\nOr add it to your .env file:")
        print("  OPENAI_API_KEY=your-api-key-here")
        sys.exit(1)
    print("✓ OpenAI API key found")


def main():
    """Main test function"""
    print("CapEx Autofill API Test")
    print("========================\n")
    
    # Check prerequisites
    check_openai_key()
    
    # Create test document
    document_path = create_test_document()
    print(f"✓ Test document created: {document_path}")
    
    # Get auth token
    token = get_auth_token()
    
    # Test autofill
    test_autofill(token, document_path)
    
    # Cleanup
    Path(document_path).unlink(missing_ok=True)
    print("\n✓ Test completed successfully!")


if __name__ == "__main__":
    main()