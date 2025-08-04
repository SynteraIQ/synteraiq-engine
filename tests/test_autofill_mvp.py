#!/usr/bin/env python3
"""
Test script for CapEx Autofill MVP
"""

import requests
import json
import sys

API_URL = "http://localhost:5002"

def get_test_token():
    """Get test authentication token"""
    response = requests.post(f"{API_URL}/auth/test-token?email=test@example.com")
    return response.json()["token"]

def test_aop_projects(token):
    """Test AOP projects endpoint"""
    print("\n1. Testing AOP Projects Endpoint")
    print("-" * 50)
    
    headers = {"Authorization": f"Bearer {token}"}
    response = requests.get(f"{API_URL}/capex/aop/projects-for-proposals", headers=headers)
    
    if response.status_code == 200:
        data = response.json()
        print(f"✅ Found {data['total']} AOP projects")
        for project in data['projects'][:3]:  # Show first 3
            print(f"  - {project['project_name']} ({project['department']}) - ${project['budget_amount']:,.0f}")
    else:
        print(f"❌ Failed: {response.status_code} - {response.text}")
    
    return response.status_code == 200

def test_autofill_without_file(token):
    """Test autofill without file upload"""
    print("\n2. Testing Autofill Without File")
    print("-" * 50)
    
    headers = {"Authorization": f"Bearer {token}"}
    data = {
        "user_context": "I need to purchase new server infrastructure for our data center expansion. The estimated cost is around $150,000 and we expect 25% ROI over 3 years."
    }
    
    response = requests.post(
        f"{API_URL}/api/v2/capex/auto-fill",
        headers=headers,
        json=data
    )
    
    if response.status_code == 200:
        result = response.json()
        if result.get("success"):
            form = result.get("capex_form", {})
            print("✅ Autofill successful!")
            print(f"  - Proposal Number: {form.get('proposal_number', 'N/A')}")
            print(f"  - Project Name: {form.get('project_name', 'N/A')[:60]}...")
            print(f"  - Estimated Cost: ${form.get('estimated_cost', 0):,.0f}")
            print(f"  - ROI: {form.get('expected_roi', 'N/A')}%")
            print(f"  - Department: {form.get('department', 'N/A')}")
            print(f"  - Priority: {form.get('priority', 'N/A')}")
            print(f"  - Confidence: {result.get('overall_confidence', 0) * 100:.1f}%")
        else:
            print("❌ Autofill returned success=false")
    else:
        print(f"❌ Failed: {response.status_code} - {response.text}")
    
    return response.status_code == 200

def test_autofill_with_file(token):
    """Test autofill with file upload"""
    print("\n3. Testing Autofill With File Upload")
    print("-" * 50)
    
    headers = {"Authorization": f"Bearer {token}"}
    
    # Create test content
    file_content = """Subject: New Server Infrastructure for Data Center Expansion

We need to purchase new server infrastructure to support our growing data center operations. 

Project Details:
- Purchase of 10 high-performance servers
- Each server costs approximately $15,000
- Total estimated cost: $150,000
- Expected completion: Q4 2024
- Department: IT Infrastructure

Business Justification:
This investment will increase our data processing capacity by 40% and support the anticipated growth in customer demand. The new servers will replace aging infrastructure that is approaching end-of-life.

Expected ROI: 25% over 3 years through improved efficiency and reduced maintenance costs.

Budget Category: Budgeted - This project was included in the 2024 AOP under the IT Infrastructure expansion initiative."""
    
    files = {
        'files': ('capex_request.txt', file_content, 'text/plain')
    }
    data = {
        'user_context': 'I need to create a CapEx proposal for new server infrastructure'
    }
    
    response = requests.post(
        f"{API_URL}/api/v2/capex/auto-fill-with-files",
        headers=headers,
        files=files,
        data=data
    )
    
    if response.status_code == 200:
        result = response.json()
        if result.get("success"):
            form = result.get("capex_form", {})
            print("✅ Autofill with file successful!")
            print(f"  - Proposal Number: {form.get('proposal_number', 'N/A')}")
            print(f"  - Project Name: {form.get('project_name', 'N/A')[:60]}...")
            print(f"  - Description: {form.get('description', 'N/A')[:100]}...")
            print(f"  - Estimated Cost: ${form.get('estimated_cost', 0):,.0f}")
            print(f"  - Cost Breakdown: {json.dumps(form.get('cost_breakdown', {}), indent=4)}")
            print(f"  - ROI: {form.get('expected_roi', 'N/A')}%")
            print(f"  - Department: {form.get('department', 'N/A')}")
            print(f"  - Priority: {form.get('priority', 'N/A')}")
            print(f"  - Business Case: {form.get('business_case', 'N/A')[:100]}...")
            print(f"  - Confidence: {result.get('overall_confidence', 0) * 100:.1f}%")
            print(f"  - Processing Time: {result.get('processing_time', 0):.3f}s")
            print(f"  - Completed Steps: {', '.join(result.get('completed_steps', []))}")
        else:
            print("❌ Autofill returned success=false")
    else:
        print(f"❌ Failed: {response.status_code} - {response.text}")
    
    return response.status_code == 200

def main():
    """Run all tests"""
    print("=" * 60)
    print("CapEx Autofill MVP Test Suite")
    print("=" * 60)
    
    # Get auth token
    try:
        token = get_test_token()
        print(f"✅ Got authentication token")
    except Exception as e:
        print(f"❌ Failed to get auth token: {e}")
        sys.exit(1)
    
    # Run tests
    tests = [
        test_aop_projects,
        test_autofill_without_file,
        test_autofill_with_file
    ]
    
    results = []
    for test in tests:
        try:
            success = test(token)
            results.append(success)
        except Exception as e:
            print(f"❌ Test failed with error: {e}")
            results.append(False)
    
    # Summary
    print("\n" + "=" * 60)
    print("Test Summary")
    print("=" * 60)
    passed = sum(results)
    total = len(results)
    print(f"Tests passed: {passed}/{total}")
    
    if passed == total:
        print("✅ All tests passed!")
        return 0
    else:
        print("❌ Some tests failed")
        return 1

if __name__ == "__main__":
    sys.exit(main())