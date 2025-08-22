"""
Contract tests for API request/response validation.

Tests that the actual exposed endpoints conform to their contracts.
Currently testing:
- Health endpoints
- Account endpoints (public signup)
"""

import pytest
from pydantic import ValidationError
from typing import Dict, Any

from api_gateway.contracts.v1.health import (
    HealthCheckResponse,
    LivenessResponse,
    ReadinessResponse,
    MetricsResponse,
    ServiceInfoResponse
)
from api_gateway.contracts.v1.account import (
    PublicSignupRequest,
    AccountCreatedResponse,
    AccountRead
)


class TestHealthContracts:
    """Contract tests for health endpoints."""
    
    def test_health_check_response_contract(self):
        """Test HealthCheckResponse contract validation."""
        # Valid response
        valid_data = {
            "success": True,
            "message": "Service is healthy",
            "status": "healthy",
            "service": "SynteraIQ API Gateway",
            "version": "1.0.0",
            "uptime_seconds": 3600,
            "environment": "development"
        }
        
        response = HealthCheckResponse(**valid_data)
        assert response.success is True
        assert response.status == "healthy"
        
        # Invalid status value
        invalid_data = valid_data.copy()
        invalid_data["status"] = "invalid_status"
        
        with pytest.raises(ValidationError):
            HealthCheckResponse(**invalid_data)
    
    def test_liveness_response_contract(self):
        """Test LivenessResponse contract validation."""
        from datetime import datetime
        
        valid_data = {
            "alive": True,
            "timestamp": datetime.now()
        }
        
        response = LivenessResponse(**valid_data)
        assert response.alive is True
        assert response.timestamp
    
    def test_readiness_response_contract(self):
        """Test ReadinessResponse contract validation."""
        from datetime import datetime
        
        valid_data = {
            "ready": True,
            "components": {
                "database": {
                    "name": "database",
                    "status": "up",
                    "latency_ms": 2.5,
                    "message": "Connected"
                }
            },
            "timestamp": datetime.now()
        }
        
        response = ReadinessResponse(**valid_data)
        assert response.ready is True
        assert "database" in response.components
    
    def test_service_info_response_contract(self):
        """Test ServiceInfoResponse contract validation."""
        valid_data = {
            "success": True,
            "message": "Service information",
            "service": "SynteraIQ API Gateway",
            "version": "1.0.0",
            "environment": "development",
            "api_version": "v1",
            "docs_url": "/docs",
            "redoc_url": "/redoc",
            "openapi_url": "/openapi.json",
            "features": {
                "authentication": True,
                "multi_tenancy": True,
                "workflow_engine": True
            },
            "config": {
                "max_page_size": 100,
                "default_page_size": 20
            }
        }
        
        response = ServiceInfoResponse(**valid_data)
        assert response.api_version == "v1"
        assert response.features["authentication"] is True


class TestAccountContracts:
    """Contract tests for account endpoints."""
    
    def test_public_signup_request_contract(self):
        """Test PublicSignupRequest contract validation."""
        # Valid request
        valid_data = {
            "name": "Test Company",
            "admin_email": "admin@example.com",
            "admin_password": "SecurePass123!",
            "admin_first_name": "Admin",
            "admin_last_name": "User"
        }
        
        request = PublicSignupRequest(**valid_data)
        assert request.name == "Test Company"
        assert request.admin_email == "admin@example.com"
        
        # Optional fields
        with_optional = valid_data.copy()
        with_optional.update({
            "country": "IND",
            "currency": "INR",
            "timezone": "Asia/Kolkata",
            "language": "en-IN"
        })
        
        request = PublicSignupRequest(**with_optional)
        assert request.country == "IND"
        assert request.currency == "INR"
        
        # Missing required field
        invalid_data = valid_data.copy()
        del invalid_data["name"]
        
        with pytest.raises(ValidationError):
            PublicSignupRequest(**invalid_data)
    
    def test_account_created_response_contract(self):
        """Test AccountCreatedResponse contract validation."""
        from uuid import uuid4
        
        valid_data = {
            "success": True,
            "message": "Account created successfully",
            "account": {
                "id": str(uuid4()),
                "name": "Test Company",
                "slug": "test-company",
                "status": "ACTIVE",
                "type": "BUSINESS",
                "created_at": "2024-01-01T00:00:00",
                "updated_at": "2024-01-01T00:00:00"
            },
            "workspace_id": str(uuid4()),
            "admin_user_id": str(uuid4()),
            "next_steps": ["Login", "Complete profile"]
        }
        
        response = AccountCreatedResponse(**valid_data)
        assert response.success is True
        assert response.account.name == "Test Company"
        assert response.workspace_id
        assert len(response.next_steps) == 2
    
    def test_account_read_contract(self):
        """Test AccountRead contract validation."""
        from uuid import uuid4
        
        valid_data = {
            "id": str(uuid4()),
            "name": "Test Company",
            "slug": "test-company",
            "status": "ACTIVE",
            "type": "BUSINESS",
            "created_at": "2024-01-01T00:00:00",
            "updated_at": "2024-01-01T00:00:00"
        }
        
        account = AccountRead(**valid_data)
        assert account.name == "Test Company"
        assert account.status == "ACTIVE"
        
        # With optional fields
        with_optional = valid_data.copy()
        with_optional.update({
            "display_name": "Test Corporation",
            "description": "A test company",
            "metadata": {"key": "value"},
            "settings": {"timezone": "UTC"}
        })
        
        account = AccountRead(**with_optional)
        assert account.display_name == "Test Corporation"
        assert account.metadata["key"] == "value"


class TestContractConsistency:
    """Tests to ensure contract consistency."""
    
    def test_datetime_field_consistency(self):
        """Test that datetime fields are handled consistently."""
        from datetime import datetime
        from uuid import uuid4
        
        # Test with string datetime
        account_data = {
            "id": str(uuid4()),
            "name": "Test",
            "slug": "test",
            "status": "ACTIVE",
            "type": "BUSINESS",
            "created_at": "2024-01-01T00:00:00",
            "updated_at": "2024-01-01T00:00:00"
        }
        
        account = AccountRead(**account_data)
        assert account.created_at
        assert account.updated_at
        
        # Test with datetime object
        account_data["created_at"] = datetime.now().isoformat()
        account_data["updated_at"] = datetime.now().isoformat()
        
        account = AccountRead(**account_data)
        assert account.created_at
        assert account.updated_at
    
    def test_uuid_field_consistency(self):
        """Test that UUID fields are handled consistently."""
        from uuid import uuid4, UUID
        
        # Test with string UUID
        str_uuid = str(uuid4())
        account_data = {
            "id": str_uuid,
            "name": "Test",
            "slug": "test",
            "status": "ACTIVE",
            "type": "BUSINESS",
            "created_at": "2024-01-01T00:00:00",
            "updated_at": "2024-01-01T00:00:00"
        }
        
        account = AccountRead(**account_data)
        assert str(account.id) == str_uuid
        
        # Validate it's a proper UUID format
        UUID(str(account.id))  # Should not raise