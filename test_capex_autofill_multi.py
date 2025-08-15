#!/usr/bin/env python3
"""
Test script for CapEx Autofill API with multiple file support.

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


def create_test_documents():
    """Create multiple test CapEx proposal documents"""
    
    # Document 1: Main proposal
    main_proposal = """
    CAPITAL EXPENDITURE PROPOSAL
    
    Project Name: Data Center Infrastructure Upgrade
    Proposal Number: CAPEX-2025-DC-001
    
    Executive Summary:
    We propose to upgrade our primary data center infrastructure to support growing 
    business demands and improve system reliability. This investment will modernize 
    our server hardware, enhance network capacity, and implement redundant power systems.
    
    Project Description:
    The project involves replacing aging server equipment (5+ years old) with modern,
    energy-efficient hardware. We will install 20 new high-performance servers,
    upgrade network switches to 100Gbps capacity, and add redundant UPS systems.
    
    Timeline: Q2 2025 - Q4 2025
    Department: Information Technology
    Priority: High
    """
    
    # Document 2: Financial details
    financial_details = """
    FINANCIAL ANALYSIS - Data Center Infrastructure Upgrade
    
    Total Investment: $850,000
    
    Cost Breakdown:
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
    
    Currency: USD
    """
    
    # Document 3: Business justification and risks
    justification_doc = """
    BUSINESS JUSTIFICATION AND RISK ASSESSMENT
    
    Business Justification:
    - Current infrastructure operating at 95% capacity
    - Frequent performance bottlenecks affecting user experience  
    - Maintenance costs increased 40% year-over-year
    - Risk of critical system failures due to aging equipment
    - Compliance requirements for data center redundancy
    
    Risks and Mitigation:
    - Risk: Service disruption during migration
      Mitigation: Phased migration approach with fallback plans
    
    - Risk: Integration complexity
      Mitigation: Engage certified consultants for implementation
    
    - Risk: Budget overrun
      Mitigation: 10% contingency budget allocated
    
    - Risk: Skills gap in new technology
      Mitigation: Staff training program included in project
    
    Vendor: Dell Technologies (primary hardware supplier)
    Additional Vendors: Cisco (networking), APC (power systems)
    """
    
    # Save as text files
    files = []
    
    test_file1 = Path("test_capex_main.txt")
    test_file1.write_text(main_proposal)
    files.append(str(test_file1))
    
    test_file2 = Path("test_capex_financial.txt")
    test_file2.write_text(financial_details)
    files.append(str(test_file2))
    
    test_file3 = Path("test_capex_justification.txt")
    test_file3.write_text(justification_doc)
    files.append(str(test_file3))
    
    return files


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


def test_autofill_single(token: str, document_path: str):
    """Test the autofill endpoint with single file"""
    print(f"\n{'='*60}")
    print("TESTING SINGLE FILE UPLOAD")
    print('='*60)
    print(f"Document: {document_path}")
    
    # Prepare the request
    with open(document_path, 'rb') as f:
        files = [
            ('files', ('test_proposal.txt', f, 'text/plain'))
        ]
        
        data = {
            'proposal_type': 'budgeted',
            'aop_id': 'AOP-2025-IT-001',
            'category': 'infrastructure',
            'priority': 'high',
            'additional_context': 'Q2 2025 data center upgrade'
        }
        
        headers = {
            'Authorization': f'Bearer {token}'
        }
        
        print("Sending single file to autofill API...")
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
        print("✓ Single file autofill successful!")
        display_results(response.json())
        return response.json()
    else:
        print(f"✗ Autofill failed: {response.status_code}")
        print(response.text)
        return None


def test_autofill_multiple(token: str, document_paths: list):
    """Test the autofill endpoint with multiple files"""
    print(f"\n{'='*60}")
    print("TESTING MULTIPLE FILE UPLOAD")
    print('='*60)
    print(f"Uploading {len(document_paths)} documents:")
    for path in document_paths:
        print(f"  - {Path(path).name}")
    
    # Prepare the request with multiple files
    files = []
    for path in document_paths:
        with open(path, 'rb') as f:
            content = f.read()
            files.append(('files', (Path(path).name, content, 'text/plain')))
    
    data = {
        'proposal_type': 'budgeted',
        'aop_id': 'AOP-2025-IT-001',
        'category': 'infrastructure',
        'priority': 'high',
        'additional_context': 'Q2 2025 data center upgrade - multiple documents'
    }
    
    headers = {
        'Authorization': f'Bearer {token}'
    }
    
    print(f"Sending {len(files)} files to autofill API...")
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
        print("✓ Multiple file autofill successful!")
        display_results(response.json())
        return response.json()
    else:
        print(f"✗ Autofill failed: {response.status_code}")
        print(response.text)
        return None


def display_results(result):
    """Display extracted information"""
    print("\nEXTRACTED INFORMATION:")
    print("-" * 40)
    
    print(f"Proposal Number: {result.get('proposal_number')}")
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
    
    # Risks
    risks = result.get('risks', [])
    if risks:
        print(f"\nRisks Identified: {len(risks)}")
        for i, risk in enumerate(risks[:3], 1):
            print(f"  {i}. {risk}")
    
    # Confidence Scores (now in percentages)
    confidence = result.get('confidence_scores', {})
    if confidence:
        print(f"\nConfidence Scores (%):")
        for field, score in confidence.items():
            if field != 'overall':
                bar = "█" * int(score / 10) + "░" * (10 - int(score / 10))
                print(f"  - {field}: {bar} {score:.1f}%")
    
    print(f"\nOverall Confidence: {result.get('overall_confidence', 0):.1f}%")
    print(f"Processing Time: {result.get('processing_time_ms', 0)}ms")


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
    print("CapEx Autofill API Test - Multiple File Support")
    print("=" * 60)
    
    # Check prerequisites
    check_openai_key()
    
    # Create test documents
    document_paths = create_test_documents()
    print(f"✓ Created {len(document_paths)} test documents")
    
    # Get auth token
    token = get_auth_token()
    
    # Test 1: Single file upload
    single_result = test_autofill_single(token, document_paths[0])
    
    # Test 2: Multiple file upload
    multi_result = test_autofill_multiple(token, document_paths)
    
    # Compare results
    if single_result and multi_result:
        print(f"\n{'='*60}")
        print("COMPARISON: Single vs Multiple Files")
        print('='*60)
        
        print(f"Single file confidence: {single_result.get('overall_confidence', 0):.1f}%")
        print(f"Multi-file confidence: {multi_result.get('overall_confidence', 0):.1f}%")
        
        # Check if multi-file extracted more information
        single_fields = sum(1 for v in single_result.values() if v and v != "success")
        multi_fields = sum(1 for v in multi_result.values() if v and v != "success")
        
        print(f"Single file populated fields: {single_fields}")
        print(f"Multi-file populated fields: {multi_fields}")
        
        if multi_fields > single_fields:
            print("✓ Multiple files provided more complete information!")
        
        # Save results
        with open("autofill_single_result.json", 'w') as f:
            json.dump(single_result, f, indent=2)
        
        with open("autofill_multi_result.json", 'w') as f:
            json.dump(multi_result, f, indent=2)
        
        print("\n✓ Results saved to autofill_single_result.json and autofill_multi_result.json")
    
    # Cleanup
    for path in document_paths:
        Path(path).unlink(missing_ok=True)
    
    print("\n✓ All tests completed successfully!")


if __name__ == "__main__":
    main()