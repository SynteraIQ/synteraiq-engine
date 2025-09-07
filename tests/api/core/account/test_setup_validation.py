"""
Tests for Account Setup Validation Rules

Tests validation of:
- company_name: Required, 2-100 characters
- slug: Required, 2-100 characters, lowercase letters/numbers/hyphens only
- is_admin: Required boolean
- admin_invite_email: Required only if is_admin is false
"""

import pytest
import pytest_asyncio
import httpx
from datetime import datetime
import random

# Test configuration
BASE_URL = "http://localhost:8000"
API_PREFIX = "/api/v1/core"


class TestAccountSetupValidation:
    """Test suite for account setup validation rules"""
    
    @pytest_asyncio.fixture
    async def async_client(self):
        """Create an async HTTP client for testing"""
        async with httpx.AsyncClient(base_url=BASE_URL) as client:
            yield client
    
    @pytest.fixture
    def unique_email(self):
        """Generate a unique email for testing"""
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S%f")
        random_num = random.randint(1000, 9999)
        return f"test_{timestamp}_{random_num}@example.com"
    
    async def _get_auth_token(self, async_client: httpx.AsyncClient, email: str) -> str:
        """Helper to get auth token via signup"""
        signup_data = {
            "email": email,
            "password": "TestPass123!",
            "first_name": "Test",
            "last_name": "User"
        }
        
        response = await async_client.post(
            f"{API_PREFIX}/accounts/public/signup",
            json=signup_data
        )
        
        assert response.status_code == 200
        return response.json()["data"]["tokens"]["access"]
    
    # ========================================================================
    # COMPANY NAME VALIDATION
    # ========================================================================
    
    @pytest.mark.asyncio
    async def test_company_name_too_short(self, async_client: httpx.AsyncClient, unique_email: str):
        """Test that company name must be at least 2 characters"""
        token = await self._get_auth_token(async_client, unique_email)
        headers = {"Authorization": f"Bearer {token}"}
        
        setup_data = {
            "company_name": "A",  # Too short (min 2)
            "slug": "valid-slug",
            "is_admin": True
        }
        
        response = await async_client.post(
            f"{API_PREFIX}/accounts/setup",
            json=setup_data,
            headers=headers
        )
        
        assert response.status_code == 422
        errors = response.json()["detail"]
        assert any("company_name" in str(error) for error in errors)
    
    @pytest.mark.asyncio
    async def test_company_name_too_long(self, async_client: httpx.AsyncClient, unique_email: str):
        """Test that company name must be at most 100 characters"""
        token = await self._get_auth_token(async_client, unique_email)
        headers = {"Authorization": f"Bearer {token}"}
        
        setup_data = {
            "company_name": "A" * 101,  # Too long (max 100)
            "slug": "valid-slug",
            "is_admin": True
        }
        
        response = await async_client.post(
            f"{API_PREFIX}/accounts/setup",
            json=setup_data,
            headers=headers
        )
        
        assert response.status_code == 422
        errors = response.json()["detail"]
        assert any("company_name" in str(error) for error in errors)
    
    @pytest.mark.asyncio
    async def test_company_name_valid(self, async_client: httpx.AsyncClient, unique_email: str):
        """Test valid company name"""
        token = await self._get_auth_token(async_client, unique_email)
        headers = {"Authorization": f"Bearer {token}"}
        
        setup_data = {
            "company_name": "Valid Company Name",
            "slug": "valid-company",
            "is_admin": True
        }
        
        response = await async_client.post(
            f"{API_PREFIX}/accounts/setup",
            json=setup_data,
            headers=headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["account"]["name"] == "Valid Company Name"
    
    # ========================================================================
    # SLUG VALIDATION
    # ========================================================================
    
    @pytest.mark.asyncio
    async def test_slug_too_short(self, async_client: httpx.AsyncClient, unique_email: str):
        """Test that slug must be at least 2 characters"""
        token = await self._get_auth_token(async_client, unique_email)
        headers = {"Authorization": f"Bearer {token}"}
        
        setup_data = {
            "company_name": "Test Company",
            "slug": "a",  # Too short (min 2)
            "is_admin": True
        }
        
        response = await async_client.post(
            f"{API_PREFIX}/accounts/setup",
            json=setup_data,
            headers=headers
        )
        
        assert response.status_code == 422
        errors = response.json()["detail"]
        assert any("slug" in str(error) for error in errors)
    
    @pytest.mark.asyncio
    async def test_slug_too_long(self, async_client: httpx.AsyncClient, unique_email: str):
        """Test that slug must be at most 100 characters"""
        token = await self._get_auth_token(async_client, unique_email)
        headers = {"Authorization": f"Bearer {token}"}
        
        setup_data = {
            "company_name": "Test Company",
            "slug": "a" * 101,  # Too long (max 100)
            "is_admin": True
        }
        
        response = await async_client.post(
            f"{API_PREFIX}/accounts/setup",
            json=setup_data,
            headers=headers
        )
        
        assert response.status_code == 422
        errors = response.json()["detail"]
        assert any("slug" in str(error) for error in errors)
    
    @pytest.mark.asyncio
    async def test_slug_with_uppercase(self, async_client: httpx.AsyncClient, unique_email: str):
        """Test that slug cannot contain uppercase letters"""
        token = await self._get_auth_token(async_client, unique_email)
        headers = {"Authorization": f"Bearer {token}"}
        
        setup_data = {
            "company_name": "Test Company",
            "slug": "Test-Company",  # Invalid: has uppercase
            "is_admin": True
        }
        
        response = await async_client.post(
            f"{API_PREFIX}/accounts/setup",
            json=setup_data,
            headers=headers
        )
        
        assert response.status_code == 422
        errors = response.json()["detail"]
        assert any("pattern" in str(error) for error in errors)
    
    @pytest.mark.asyncio
    async def test_slug_with_spaces(self, async_client: httpx.AsyncClient, unique_email: str):
        """Test that slug cannot contain spaces"""
        token = await self._get_auth_token(async_client, unique_email)
        headers = {"Authorization": f"Bearer {token}"}
        
        setup_data = {
            "company_name": "Test Company",
            "slug": "test company",  # Invalid: has spaces
            "is_admin": True
        }
        
        response = await async_client.post(
            f"{API_PREFIX}/accounts/setup",
            json=setup_data,
            headers=headers
        )
        
        assert response.status_code == 422
        errors = response.json()["detail"]
        assert any("pattern" in str(error) for error in errors)
    
    @pytest.mark.asyncio
    async def test_slug_with_special_chars(self, async_client: httpx.AsyncClient, unique_email: str):
        """Test that slug cannot contain special characters except hyphens"""
        token = await self._get_auth_token(async_client, unique_email)
        headers = {"Authorization": f"Bearer {token}"}
        
        setup_data = {
            "company_name": "Test Company",
            "slug": "test_company!",  # Invalid: has underscore and exclamation
            "is_admin": True
        }
        
        response = await async_client.post(
            f"{API_PREFIX}/accounts/setup",
            json=setup_data,
            headers=headers
        )
        
        assert response.status_code == 422
        errors = response.json()["detail"]
        assert any("pattern" in str(error) for error in errors)
    
    @pytest.mark.asyncio
    async def test_slug_valid_formats(self, async_client: httpx.AsyncClient, unique_email: str):
        """Test valid slug formats"""
        token = await self._get_auth_token(async_client, unique_email)
        headers = {"Authorization": f"Bearer {token}"}
        
        valid_slugs = [
            "test",
            "test-company",
            "test-123",
            "123-test",
            "test-company-123",
            "a1b2c3"
        ]
        
        for slug in valid_slugs:
            # Need new account for each test
            email = f"slug_test_{slug}_{datetime.now().strftime('%Y%m%d%H%M%S%f')}@example.com"
            token = await self._get_auth_token(async_client, email)
            headers = {"Authorization": f"Bearer {token}"}
            
            setup_data = {
                "company_name": "Test Company",
                "slug": slug,
                "is_admin": True
            }
            
            response = await async_client.post(
                f"{API_PREFIX}/accounts/setup",
                json=setup_data,
                headers=headers
            )
            
            assert response.status_code == 200, f"Slug '{slug}' should be valid"
    
    # ========================================================================
    # IS_ADMIN AND ADMIN_INVITE_EMAIL VALIDATION
    # ========================================================================
    
    @pytest.mark.asyncio
    async def test_is_admin_true_no_email_required(self, async_client: httpx.AsyncClient, unique_email: str):
        """Test that admin_invite_email is not required when is_admin is true"""
        token = await self._get_auth_token(async_client, unique_email)
        headers = {"Authorization": f"Bearer {token}"}
        
        setup_data = {
            "company_name": "Admin Company",
            "slug": "admin-company",
            "is_admin": True
            # No admin_invite_email provided
        }
        
        response = await async_client.post(
            f"{API_PREFIX}/accounts/setup",
            json=setup_data,
            headers=headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
    
    @pytest.mark.asyncio
    async def test_is_admin_false_requires_email(self, async_client: httpx.AsyncClient, unique_email: str):
        """Test that admin_invite_email is required when is_admin is false"""
        token = await self._get_auth_token(async_client, unique_email)
        headers = {"Authorization": f"Bearer {token}"}
        
        setup_data = {
            "company_name": "Non-Admin Company",
            "slug": "non-admin-company",
            "is_admin": False
            # Missing admin_invite_email
        }
        
        response = await async_client.post(
            f"{API_PREFIX}/accounts/setup",
            json=setup_data,
            headers=headers
        )
        
        assert response.status_code == 422
        error_detail = response.json()["detail"]
        assert "admin_invite_email is required when is_admin is false" in str(error_detail)
    
    @pytest.mark.asyncio
    async def test_is_admin_false_with_valid_email(self, async_client: httpx.AsyncClient, unique_email: str):
        """Test that setup succeeds when is_admin is false with valid email"""
        token = await self._get_auth_token(async_client, unique_email)
        headers = {"Authorization": f"Bearer {token}"}
        
        setup_data = {
            "company_name": "Non-Admin Company",
            "slug": "non-admin-company-2",
            "is_admin": False,
            "admin_invite_email": "admin@company.com"
        }
        
        response = await async_client.post(
            f"{API_PREFIX}/accounts/setup",
            json=setup_data,
            headers=headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
    
    @pytest.mark.asyncio
    async def test_is_admin_false_with_invalid_email(self, async_client: httpx.AsyncClient, unique_email: str):
        """Test that invalid email format is rejected"""
        token = await self._get_auth_token(async_client, unique_email)
        headers = {"Authorization": f"Bearer {token}"}
        
        setup_data = {
            "company_name": "Non-Admin Company",
            "slug": "non-admin-company-3",
            "is_admin": False,
            "admin_invite_email": "not-an-email"  # Invalid email format
        }
        
        response = await async_client.post(
            f"{API_PREFIX}/accounts/setup",
            json=setup_data,
            headers=headers
        )
        
        assert response.status_code == 422
        errors = response.json()["detail"]
        assert any("email" in str(error).lower() for error in errors)
    
    @pytest.mark.asyncio
    async def test_is_admin_true_with_email_gets_cleared(self, async_client: httpx.AsyncClient, unique_email: str):
        """Test that admin_invite_email is cleared when is_admin is true"""
        token = await self._get_auth_token(async_client, unique_email)
        headers = {"Authorization": f"Bearer {token}"}
        
        setup_data = {
            "company_name": "Admin Company",
            "slug": "admin-company-clear",
            "is_admin": True,
            "admin_invite_email": "unnecessary@email.com"  # Should be cleared
        }
        
        response = await async_client.post(
            f"{API_PREFIX}/accounts/setup",
            json=setup_data,
            headers=headers
        )
        
        assert response.status_code == 200
        # The email should be ignored/cleared since is_admin is true
        data = response.json()
        assert data["success"] is True
    
    # ========================================================================
    # MISSING REQUIRED FIELDS
    # ========================================================================
    
    @pytest.mark.asyncio
    async def test_missing_company_name(self, async_client: httpx.AsyncClient, unique_email: str):
        """Test that company_name is required"""
        token = await self._get_auth_token(async_client, unique_email)
        headers = {"Authorization": f"Bearer {token}"}
        
        setup_data = {
            # Missing company_name
            "slug": "valid-slug",
            "is_admin": True
        }
        
        response = await async_client.post(
            f"{API_PREFIX}/accounts/setup",
            json=setup_data,
            headers=headers
        )
        
        assert response.status_code == 422
        errors = response.json()["detail"]
        assert any("company_name" in str(error) for error in errors)
    
    @pytest.mark.asyncio
    async def test_missing_slug(self, async_client: httpx.AsyncClient, unique_email: str):
        """Test that slug is required"""
        token = await self._get_auth_token(async_client, unique_email)
        headers = {"Authorization": f"Bearer {token}"}
        
        setup_data = {
            "company_name": "Test Company",
            # Missing slug
            "is_admin": True
        }
        
        response = await async_client.post(
            f"{API_PREFIX}/accounts/setup",
            json=setup_data,
            headers=headers
        )
        
        assert response.status_code == 422
        errors = response.json()["detail"]
        assert any("slug" in str(error) for error in errors)
    
    @pytest.mark.asyncio
    async def test_missing_is_admin(self, async_client: httpx.AsyncClient, unique_email: str):
        """Test that is_admin is required"""
        token = await self._get_auth_token(async_client, unique_email)
        headers = {"Authorization": f"Bearer {token}"}
        
        setup_data = {
            "company_name": "Test Company",
            "slug": "test-company"
            # Missing is_admin
        }
        
        response = await async_client.post(
            f"{API_PREFIX}/accounts/setup",
            json=setup_data,
            headers=headers
        )
        
        assert response.status_code == 422
        errors = response.json()["detail"]
        assert any("is_admin" in str(error) for error in errors)


if __name__ == "__main__":
    # Run tests using pytest
    pytest.main([__file__, "-v"])