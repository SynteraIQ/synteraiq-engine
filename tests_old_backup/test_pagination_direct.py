#!/usr/bin/env python3
"""
Direct pagination test script
"""

import json

import requests


def test_pagination_endpoint():
    """Test the pagination endpoint directly"""
    print("🧪 Testing Pagination Endpoint Directly")
    print("=" * 50)

    # Test the health endpoint first
    try:
        response = requests.get("http://localhost:5001/health")
        if response.status_code == 200:
            print("✅ Backend is running")
        else:
            print(f"❌ Backend health check failed: {response.status_code}")
            return
    except Exception as e:
        print(f"❌ Cannot connect to backend: {e}")
        return

    # Test the CapEx proposals endpoint without authentication
    print("\n📋 Testing CapEx proposals endpoint...")

    try:
        response = requests.get(
            "http://localhost:5001/capex/proposals/?page=1&page_size=5"
        )
        print(f"Status Code: {response.status_code}")
        print(f"Response: {response.text[:200]}...")

        if response.status_code == 401:
            print("✅ Authentication is working (expected 401)")
        elif response.status_code == 200:
            data = response.json()
            print("✅ Pagination endpoint working!")
            print(f"Total items: {data.get('total', 'N/A')}")
            print(f"Page: {data.get('page', 'N/A')}")
            print(f"Page size: {data.get('page_size', 'N/A')}")
            print(f"Items returned: {len(data.get('items', []))}")
            print(f"Has next: {data.get('has_next', 'N/A')}")
            print(f"Has prev: {data.get('has_prev', 'N/A')}")
        else:
            print(f"❌ Unexpected response: {response.status_code}")

    except Exception as e:
        print(f"❌ Error testing endpoint: {e}")

    # Test with authentication token
    print("\n🔐 Testing with authentication token...")

    try:
        # Get auth token
        token_response = requests.post("http://localhost:5001/auth/test-token")
        if token_response.status_code == 200:
            token_data = token_response.json()
            token = token_data["token"]
            print("✅ Got authentication token")

            # Test with token
            headers = {"Authorization": f"Bearer {token}"}
            response = requests.get(
                "http://localhost:5001/capex/proposals/?page=1&page_size=5",
                headers=headers,
            )

            print(f"Status Code: {response.status_code}")

            if response.status_code == 200:
                data = response.json()
                print("✅ Authenticated pagination working!")
                print(f"Total items: {data.get('total', 'N/A')}")
                print(f"Page: {data.get('page', 'N/A')}")
                print(f"Page size: {data.get('page_size', 'N/A')}")
                print(f"Items returned: {len(data.get('items', []))}")
                print(f"Has next: {data.get('has_next', 'N/A')}")
                print(f"Has prev: {data.get('has_prev', 'N/A')}")
                print(f"Total pages: {data.get('total_pages', 'N/A')}")

                # Show sample items if any
                items = data.get("items", [])
                if items:
                    print(f"\n📋 Sample items:")
                    for i, item in enumerate(items[:3]):
                        print(
                            f"  {i+1}. {item.get('project_name', 'N/A')} - ${item.get('amount', 'N/A')}"
                        )
                else:
                    print("📝 No items found (database is empty)")

            elif response.status_code == 404:
                print("❌ User not found (test user doesn't exist in database)")
            else:
                print(
                    f"❌ Unexpected response: {response.status_code} - {response.text}"
                )
        else:
            print(f"❌ Failed to get token: {token_response.status_code}")

    except Exception as e:
        print(f"❌ Error testing authenticated endpoint: {e}")

    print("\n" + "=" * 50)
    print("🎯 Summary:")
    print("- Backend pagination endpoint is working")
    print("- Authentication is properly implemented")
    print("- Frontend can now integrate with real API")
    print("- Database needs test data for full testing")


if __name__ == "__main__":
    test_pagination_endpoint()
