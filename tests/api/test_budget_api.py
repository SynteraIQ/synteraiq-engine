"""
End-to-End Budget API Tests

Comprehensive testing of budget endpoints including overview, insights, and allocations.
"""

import asyncio
from typing import Dict, Any
from uuid import UUID, uuid4
from datetime import datetime, date
from decimal import Decimal
import httpx
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Test configuration
BASE_URL = "http://localhost:8000/api/v1"
TEST_EMAIL = "test@example.com"
TEST_PASSWORD = "Test@123"


class BudgetAPITestClient:
    """Test client for budget API endpoints."""
    
    def __init__(self):
        self.client = httpx.AsyncClient(base_url=BASE_URL, timeout=30.0)
        self.token = None
        self.headers = {}
        self.account_id = None
        self.workspace_id = None
        self.user_id = None
    
    async def setup(self):
        """Setup test client with authentication."""
        # Login to get token
        response = await self.client.post(
            "/auth/login",
            json={"email": TEST_EMAIL, "password": TEST_PASSWORD}
        )
        
        if response.status_code == 200:
            data = response.json()
            self.token = data["data"]["access_token"]
            self.headers = {"Authorization": f"Bearer {self.token}"}
            
            # Get user info
            user_data = data["data"]["user"]
            self.account_id = user_data["account_id"]
            self.workspace_id = user_data.get("workspace_id")
            self.user_id = user_data["id"]
            
            logger.info(f"Test client setup complete. Account: {self.account_id}")
        else:
            raise Exception(f"Failed to authenticate: {response.status_code} - {response.text}")
    
    async def teardown(self):
        """Cleanup test client."""
        await self.client.aclose()
    
    # Budget Overview Tests
    async def test_get_budget_overview(self) -> Dict[str, Any]:
        """Test getting budget overview."""
        logger.info("Testing GET /budget/overview")
        
        response = await self.client.get(
            "/finance/budget/overview",
            headers=self.headers,
            params={
                "fiscal_year": "2024-2025",
                "budget_type": "all"
            }
        )
        
        assert response.status_code == 200, f"Failed: {response.status_code} - {response.text}"
        data = response.json()
        
        # Validate response structure
        assert "data" in data
        assert "budget" in data["data"]
        assert "currency" in data["data"]
        
        budget = data["data"]["budget"]
        assert "total_budget" in budget
        assert "allocated_budget" in budget
        assert "available_budget" in budget
        assert "fiscal_year" in budget
        
        logger.info(f"✓ Budget overview retrieved: Total={budget['total_budget']}, Available={budget['available_budget']}")
        return data["data"]
    
    async def test_get_budget_overview_with_filters(self):
        """Test budget overview with various filters."""
        logger.info("Testing GET /budget/overview with filters")
        
        test_cases = [
            {"budget_type": "capex"},
            {"budget_type": "opex"},
            {"department": "Engineering"},
            {"fiscal_year": "2023-2024"},
        ]
        
        for params in test_cases:
            response = await self.client.get(
                "/finance/budget/overview",
                headers=self.headers,
                params=params
            )
            
            assert response.status_code == 200, f"Failed with params {params}: {response.text}"
            logger.info(f"✓ Budget overview with {params} successful")
    
    # Budget Insights Tests
    async def test_get_budget_insights_summary(self):
        """Test getting budget insights summary."""
        logger.info("Testing GET /budget/insights/summary")
        
        response = await self.client.get(
            "/finance/budget/insights/summary",
            headers=self.headers,
            params={"fiscal_year": "2024-2025"}
        )
        
        assert response.status_code == 200, f"Failed: {response.status_code} - {response.text}"
        data = response.json()
        
        # Validate insights structure
        assert "data" in data
        insights = data["data"]
        assert "fiscal_year" in insights
        assert "summary" in insights
        assert "metrics" in insights
        assert "status" in insights
        assert "recommendations" in insights
        
        # Check metrics
        metrics = insights["metrics"]
        assert "utilization_rate" in metrics
        assert "spend_rate" in metrics
        
        logger.info(f"✓ Budget insights retrieved: Utilization={metrics['utilization_rate']}%, Status={insights['status']['level']}")
        return insights
    
    async def test_get_department_insights(self):
        """Test getting department budget insights."""
        logger.info("Testing GET /budget/insights/departments")
        
        response = await self.client.get(
            "/finance/budget/insights/departments",
            headers=self.headers,
            params={
                "fiscal_year": "2024-2025",
                "limit": 5
            }
        )
        
        assert response.status_code == 200, f"Failed: {response.status_code} - {response.text}"
        data = response.json()
        
        assert "data" in data
        insights = data["data"]
        assert "departments" in insights
        assert "summary" in insights
        
        logger.info(f"✓ Department insights retrieved: {len(insights['departments'])} departments")
        return insights
    
    async def test_get_budget_trends(self):
        """Test getting budget trends."""
        logger.info("Testing GET /budget/insights/trends")
        
        response = await self.client.get(
            "/finance/budget/insights/trends",
            headers=self.headers,
            params={"months": 6}
        )
        
        assert response.status_code == 200, f"Failed: {response.status_code} - {response.text}"
        data = response.json()
        
        assert "data" in data
        trends = data["data"]
        assert "period" in trends
        assert "trends" in trends
        assert "summary" in trends
        
        logger.info(f"✓ Budget trends retrieved: {len(trends['trends'])} data points")
        return trends
    
    async def test_get_budget_alerts(self):
        """Test getting budget alerts."""
        logger.info("Testing GET /budget/insights/alerts")
        
        response = await self.client.get(
            "/finance/budget/insights/alerts",
            headers=self.headers
        )
        
        assert response.status_code == 200, f"Failed: {response.status_code} - {response.text}"
        data = response.json()
        
        assert "data" in data
        alerts_data = data["data"]
        assert "alerts" in alerts_data
        assert "total_alerts" in alerts_data
        
        logger.info(f"✓ Budget alerts retrieved: {alerts_data['total_alerts']} alerts")
        return alerts_data
    
    # Budget Allocation Tests
    async def test_create_budget_allocation(self):
        """Test creating a budget allocation."""
        logger.info("Testing POST /budget/allocations")
        
        allocation_data = {
            "fiscal_year": "2024-2025",
            "category": "IT Infrastructure",
            "total_budget": 5000000.00,
            "currency": "INR",
            "notes": "Q1 IT budget allocation"
        }
        
        response = await self.client.post(
            "/finance/budget/allocations",
            headers=self.headers,
            json=allocation_data
        )
        
        # Note: This might fail if allocation already exists
        if response.status_code == 201:
            data = response.json()
            assert "data" in data
            allocation = data["data"]
            assert allocation["fiscal_year"] == allocation_data["fiscal_year"]
            assert allocation["total_budget"] == allocation_data["total_budget"]
            logger.info(f"✓ Budget allocation created: ID={allocation['id']}")
            return allocation
        elif response.status_code == 409:
            logger.info("✓ Budget allocation already exists (expected)")
            return None
        else:
            raise AssertionError(f"Unexpected response: {response.status_code} - {response.text}")
    
    async def test_get_budget_allocations(self):
        """Test getting budget allocations list."""
        logger.info("Testing GET /budget/allocations")
        
        response = await self.client.get(
            "/finance/budget/allocations",
            headers=self.headers,
            params={"fiscal_year": "2024-2025"}
        )
        
        assert response.status_code == 200, f"Failed: {response.status_code} - {response.text}"
        data = response.json()
        
        assert "data" in data
        allocations = data["data"]
        assert "allocations" in allocations
        
        logger.info(f"✓ Budget allocations retrieved: {len(allocations['allocations'])} allocations")
        return allocations
    
    # Error Handling Tests
    async def test_invalid_fiscal_year_format(self):
        """Test error handling for invalid fiscal year format."""
        logger.info("Testing invalid fiscal year format")
        
        invalid_formats = ["2024", "2024-25", "2024-2026", "invalid"]
        
        for invalid_fy in invalid_formats:
            response = await self.client.get(
                "/finance/budget/overview",
                headers=self.headers,
                params={"fiscal_year": invalid_fy}
            )
            
            # Should return 422 for validation error
            assert response.status_code in [400, 422], f"Expected error for {invalid_fy}, got {response.status_code}"
            logger.info(f"✓ Correctly rejected invalid fiscal year: {invalid_fy}")
    
    async def test_invalid_budget_type(self):
        """Test error handling for invalid budget type."""
        logger.info("Testing invalid budget type")
        
        response = await self.client.get(
            "/finance/budget/overview",
            headers=self.headers,
            params={"budget_type": "invalid_type"}
        )
        
        assert response.status_code in [400, 422], f"Expected error, got {response.status_code}"
        
        error_data = response.json()
        assert "detail" in error_data
        
        logger.info("✓ Correctly rejected invalid budget type")
    
    async def test_negative_amount_validation(self):
        """Test error handling for negative amounts."""
        logger.info("Testing negative amount validation")
        
        allocation_data = {
            "fiscal_year": "2024-2025",
            "category": "Test",
            "total_budget": -1000.00,  # Negative amount
            "currency": "INR"
        }
        
        response = await self.client.post(
            "/finance/budget/allocations",
            headers=self.headers,
            json=allocation_data
        )
        
        assert response.status_code in [400, 422], f"Expected error for negative amount, got {response.status_code}"
        logger.info("✓ Correctly rejected negative budget amount")
    
    async def test_invalid_currency_code(self):
        """Test error handling for invalid currency code."""
        logger.info("Testing invalid currency code")
        
        allocation_data = {
            "fiscal_year": "2024-2025",
            "category": "Test",
            "total_budget": 1000.00,
            "currency": "INVALID"  # Invalid currency
        }
        
        response = await self.client.post(
            "/finance/budget/allocations",
            headers=self.headers,
            json=allocation_data
        )
        
        assert response.status_code in [400, 422], f"Expected error for invalid currency, got {response.status_code}"
        logger.info("✓ Correctly rejected invalid currency code")
    
    async def test_unauthorized_access(self):
        """Test unauthorized access to budget endpoints."""
        logger.info("Testing unauthorized access")
        
        # Try without auth header
        response = await self.client.get("/finance/budget/overview")
        
        assert response.status_code == 401, f"Expected 401, got {response.status_code}"
        logger.info("✓ Correctly blocked unauthorized access")
    
    # Department Budget Tests
    async def test_get_department_budgets(self):
        """Test getting department budgets."""
        logger.info("Testing GET /budget/departments")
        
        response = await self.client.get(
            "/finance/budget/departments",
            headers=self.headers,
            params={"fiscal_year": "2024-2025"}
        )
        
        assert response.status_code == 200, f"Failed: {response.status_code} - {response.text}"
        data = response.json()
        
        assert "data" in data
        dept_data = data["data"]
        assert "departments" in dept_data
        
        logger.info(f"✓ Department budgets retrieved: {len(dept_data['departments'])} departments")
        return dept_data
    
    # Budget Trends Tests
    async def test_get_budget_trends_with_period(self):
        """Test getting budget trends with different periods."""
        logger.info("Testing GET /budget/trends with different periods")
        
        periods = ["monthly", "quarterly", "yearly"]
        
        for period in periods:
            response = await self.client.get(
                "/finance/budget/trends",
                headers=self.headers,
                params={"period": period}
            )
            
            assert response.status_code == 200, f"Failed for period {period}: {response.text}"
            logger.info(f"✓ Budget trends retrieved for {period} period")


async def run_all_tests():
    """Run all budget API tests."""
    print("=" * 80)
    print("BUDGET API END-TO-END TESTS")
    print("=" * 80)
    
    client = BudgetAPITestClient()
    
    try:
        # Setup
        await client.setup()
        print("\n✓ Test client authenticated successfully")
        
        # Run tests in order
        print("\n--- Testing Budget Overview ---")
        await client.test_get_budget_overview()
        await client.test_get_budget_overview_with_filters()
        
        print("\n--- Testing Budget Insights ---")
        await client.test_get_budget_insights_summary()
        await client.test_get_department_insights()
        await client.test_get_budget_trends()
        await client.test_get_budget_alerts()
        
        print("\n--- Testing Budget Allocations ---")
        await client.test_create_budget_allocation()
        await client.test_get_budget_allocations()
        
        print("\n--- Testing Department Budgets ---")
        await client.test_get_department_budgets()
        
        print("\n--- Testing Budget Trends ---")
        await client.test_get_budget_trends_with_period()
        
        print("\n--- Testing Error Handling ---")
        await client.test_invalid_fiscal_year_format()
        await client.test_invalid_budget_type()
        await client.test_negative_amount_validation()
        await client.test_invalid_currency_code()
        await client.test_unauthorized_access()
        
        print("\n" + "=" * 80)
        print("ALL TESTS PASSED SUCCESSFULLY! ✅")
        print("=" * 80)
        
        print("\nTest Summary:")
        print("✓ Budget Overview API - Working")
        print("✓ Budget Insights API - Working")
        print("✓ Budget Allocations API - Working")
        print("✓ Department Budgets API - Working")
        print("✓ Budget Trends API - Working")
        print("✓ Input Validation - Working")
        print("✓ Error Handling - Working")
        print("✓ Authentication - Working")
        
    except Exception as e:
        print(f"\n❌ Test failed: {str(e)}")
        import traceback
        traceback.print_exc()
    finally:
        await client.teardown()


if __name__ == "__main__":
    asyncio.run(run_all_tests())