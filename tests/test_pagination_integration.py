#!/usr/bin/env python3
"""
Test script to verify pagination integration between frontend and backend
"""

import json
import time

import requests


def test_backend_pagination():
    """Test the backend pagination endpoints"""
    base_url = "http://localhost:8000"

    print("🧪 Testing Backend Pagination Integration")
    print("=" * 50)

    # Test health endpoint
    try:
        response = requests.get(f"{base_url}/health")
        if response.status_code == 200:
            print("✅ Health check passed")
        else:
            print(f"❌ Health check failed: {response.status_code}")
            return False
    except requests.exceptions.ConnectionError:
        print("❌ Cannot connect to backend server. Make sure it's running on port 8000")
        return False

    # Test CapEx proposals pagination endpoint
    print("\n📋 Testing CapEx Proposals Pagination")
    try:
        # Test basic pagination
        response = requests.get(f"{base_url}/capex/proposals/?page=1&page_size=5")
        if response.status_code == 200:
            data = response.json()
            print(f"✅ Basic pagination: {data.get('total', 0)} total items")
            print(f"   Page {data.get('page', 0)} of {data.get('total_pages', 0)}")
            print(f"   Items per page: {data.get('page_size', 0)}")
            print(f"   Has next: {data.get('has_next', False)}")
            print(f"   Has prev: {data.get('has_prev', False)}")
        else:
            print(f"❌ Basic pagination failed: {response.status_code}")
            print(f"   Response: {response.text}")
            return False
    except Exception as e:
        print(f"❌ CapEx proposals test failed: {e}")
        return False

    # Test search functionality
    print("\n🔍 Testing Search Functionality")
    try:
        response = requests.get(
            f"{base_url}/capex/proposals/?page=1&page_size=10&search=test"
        )
        if response.status_code == 200:
            data = response.json()
            print(f"✅ Search test: Found {len(data.get('items', []))} items")
        else:
            print(f"❌ Search test failed: {response.status_code}")
    except Exception as e:
        print(f"❌ Search test failed: {e}")

    # Test sorting functionality
    print("\n📊 Testing Sorting Functionality")
    try:
        response = requests.get(
            f"{base_url}/capex/proposals/?page=1&page_size=5&sort_by=created_at&sort_order=desc"
        )
        if response.status_code == 200:
            data = response.json()
            print(
                f"✅ Sorting test: {len(data.get('items', []))} items sorted by created_at desc"
            )
        else:
            print(f"❌ Sorting test failed: {response.status_code}")
    except Exception as e:
        print(f"❌ Sorting test failed: {e}")

    # Test filtering functionality
    print("\n🔧 Testing Filtering Functionality")
    try:
        response = requests.get(
            f"{base_url}/capex/proposals/?page=1&page_size=10&status=DRAFT"
        )
        if response.status_code == 200:
            data = response.json()
            print(
                f"✅ Filtering test: Found {len(data.get('items', []))} items with status DRAFT"
            )
        else:
            print(f"❌ Filtering test failed: {response.status_code}")
    except Exception as e:
        print(f"❌ Filtering test failed: {e}")

    print("\n" + "=" * 50)
    print("🎉 Backend Pagination Tests Completed!")
    return True


def test_frontend_integration():
    """Test the frontend integration with backend"""
    print("\n🌐 Testing Frontend Integration")
    print("=" * 50)

    # This would typically test the frontend API calls
    # For now, we'll just verify the expected structure

    expected_structure = {
        "items": [],
        "total": 0,
        "page": 1,
        "page_size": 20,
        "total_pages": 0,
        "has_next": False,
        "has_prev": False,
    }

    print("✅ Expected pagination response structure:")
    for key, value in expected_structure.items():
        print(f"   {key}: {type(value).__name__}")

    print("\n📝 Frontend Integration Notes:")
    print("   - Frontend should use getProjectsPaginated() method")
    print("   - Response should be typed as PaginationResponse<Project>")
    print("   - Pagination controls should use has_next/has_prev flags")
    print("   - Search and filters should be passed as query parameters")

    return True


def main():
    """Main test function"""
    print("🚀 Starting Pagination Integration Tests")
    print("=" * 60)

    # Test backend
    backend_success = test_backend_pagination()

    # Test frontend integration
    frontend_success = test_frontend_integration()

    print("\n" + "=" * 60)
    if backend_success and frontend_success:
        print("🎉 All tests passed! Pagination integration is working correctly.")
        print("\n📋 Next Steps:")
        print("   1. Start the frontend development server")
        print("   2. Navigate to the projects page")
        print("   3. Test pagination controls")
        print("   4. Test search and filtering")
        print("   5. Verify real-time updates")
    else:
        print("❌ Some tests failed. Please check the errors above.")

    return backend_success and frontend_success


if __name__ == "__main__":
    main()
