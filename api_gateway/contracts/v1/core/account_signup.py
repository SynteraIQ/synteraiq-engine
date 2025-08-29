"""
Account Signup Contract Models

Clean contracts for account signup with integrated RBAC setup.
"""

from typing import Optional, List, Dict, Any
from uuid import UUID
from pydantic import BaseModel, Field, field_validator, EmailStr
from datetime import datetime


# ==================== Request Models ====================

class AccountSignupRequest(BaseModel):
    """Request model for account signup with RBAC"""
    
    # Company Information
    company_name: str = Field(
        ...,
        min_length=2,
        max_length=100,
        description="Legal company name",
        example="GMR Group"
    )
    
    company_slug: Optional[str] = Field(
        None,
        min_length=2,
        max_length=50,
        pattern="^[a-z0-9-]+$",
        description="URL-friendly identifier (auto-generated if not provided)",
        example="gmr-group"
    )
    
    industry: Optional[str] = Field(
        "general",
        max_length=50,
        description="Industry vertical",
        example="infrastructure"
    )
    
    # Admin User Information
    admin_email: EmailStr = Field(
        ...,
        description="Admin user email address",
        example="admin@gmrgroup.in"
    )
    
    admin_first_name: str = Field(
        ...,
        min_length=1,
        max_length=50,
        description="Admin user first name",
        example="Rajesh"
    )
    
    admin_last_name: str = Field(
        ...,
        min_length=1,
        max_length=50,
        description="Admin user last name",
        example="Kumar"
    )
    
    admin_password: str = Field(
        ...,
        min_length=8,
        max_length=128,
        description="Admin user password (must meet security requirements)",
        example="SecurePass@123"
    )
    
    # Workspace Configuration
    workspace_name: Optional[str] = Field(
        None,
        min_length=2,
        max_length=100,
        description="Initial workspace name (defaults to 'Main Workspace')",
        example="Hyderabad Airports"
    )
    
    # Subscription Configuration
    subscription_tier: str = Field(
        "trial",
        description="Subscription tier: trial, professional, enterprise",
        example="enterprise"
    )
    
    @field_validator('company_slug')
    @classmethod
    def validate_slug(cls, v: Optional[str]) -> Optional[str]:
        """Validate slug format if provided"""
        if v and not v.replace('-', '').replace('_', '').isalnum():
            raise ValueError("Slug must contain only letters, numbers, hyphens and underscores")
        return v
    
    @field_validator('admin_password')
    @classmethod
    def validate_password_strength(cls, v: str) -> str:
        """Validate password meets minimum security requirements"""
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters long")
        
        has_upper = any(c.isupper() for c in v)
        has_lower = any(c.islower() for c in v)
        has_digit = any(c.isdigit() for c in v)
        has_special = any(c in '!@#$%^&*()_+-=[]{}|;:,.<>?' for c in v)
        
        if not (has_upper and has_lower and has_digit):
            raise ValueError(
                "Password must contain at least one uppercase letter, "
                "one lowercase letter, and one digit"
            )
        
        return v
    
    @field_validator('subscription_tier')
    @classmethod
    def validate_subscription_tier(cls, v: str) -> str:
        """Validate subscription tier"""
        valid_tiers = ['trial', 'professional', 'enterprise']
        if v not in valid_tiers:
            raise ValueError(f"Subscription tier must be one of: {', '.join(valid_tiers)}")
        return v


# ==================== Response Models ====================

class AccountSignupResponse(BaseModel):
    """Response model for successful account signup"""
    
    success: bool = Field(True, description="Operation success status")
    message: str = Field(..., description="Success message")
    
    # Account Information
    account: Dict[str, Any] = Field(
        ...,
        description="Created account details",
        example={
            "id": "550e8400-e29b-41d4-a716-446655440000",
            "name": "GMR Group",
            "slug": "gmr-group",
            "status": "active",
            "subscription_tier": "enterprise"
        }
    )
    
    # Admin User Information
    admin_user: Dict[str, Any] = Field(
        ...,
        description="Created admin user details",
        example={
            "id": "550e8400-e29b-41d4-a716-446655440001",
            "email": "admin@gmrgroup.in",
            "first_name": "Rajesh",
            "last_name": "Kumar",
            "status": "active"
        }
    )
    
    # Workspace Information
    workspace: Dict[str, Any] = Field(
        ...,
        description="Created workspace details",
        example={
            "id": "550e8400-e29b-41d4-a716-446655440002",
            "name": "Hyderabad Airports",
            "slug": "hyderabad-airports"
        }
    )
    
    # RBAC Setup Summary
    rbac_setup: Dict[str, Any] = Field(
        ...,
        description="RBAC configuration summary",
        example={
            "roles_created": ["account_admin", "workspace_admin"],
            "permissions_count": 32,
            "user_roles_assigned": [
                {"role": "account_admin", "scope": "account"},
                {"role": "workspace_admin", "scope": "workspace"}
            ]
        }
    )
    
    # Next Steps
    next_steps: List[str] = Field(
        default_factory=list,
        description="Recommended next actions",
        example=[
            "Login with your admin credentials",
            "Complete company profile setup",
            "Create additional workspaces",
            "Invite team members",
            "Configure approval workflows"
        ]
    )
    
    # Authentication Tokens (optional, for auto-login)
    access_token: Optional[str] = Field(
        None,
        description="JWT access token for immediate login"
    )
    
    refresh_token: Optional[str] = Field(
        None,
        description="JWT refresh token for session management"
    )
    
    class Config:
        json_schema_extra = {
            "example": {
                "success": True,
                "message": "Account 'GMR Group' created successfully with complete RBAC setup",
                "account": {
                    "id": "550e8400-e29b-41d4-a716-446655440000",
                    "name": "GMR Group",
                    "slug": "gmr-group",
                    "status": "active"
                },
                "admin_user": {
                    "id": "550e8400-e29b-41d4-a716-446655440001",
                    "email": "admin@gmrgroup.in",
                    "first_name": "Rajesh",
                    "last_name": "Kumar"
                },
                "workspace": {
                    "id": "550e8400-e29b-41d4-a716-446655440002",
                    "name": "Hyderabad Airports",
                    "slug": "hyderabad-airports"
                },
                "rbac_setup": {
                    "roles_created": ["account_admin", "workspace_admin"],
                    "permissions_count": 32,
                    "user_roles_assigned": [
                        {"role": "account_admin", "scope": "account"},
                        {"role": "workspace_admin", "scope": "workspace"}
                    ]
                },
                "next_steps": [
                    "Login with your admin credentials",
                    "Complete company profile setup",
                    "Invite team members"
                ]
            }
        }


class AccountSignupErrorResponse(BaseModel):
    """Error response for account signup failures"""
    
    success: bool = Field(False, description="Operation failed")
    message: str = Field(..., description="Error message")
    code: str = Field(..., description="Error code for client handling")
    field: Optional[str] = Field(None, description="Field that caused the error")
    suggestions: Optional[List[str]] = Field(
        None,
        description="Suggested alternatives (e.g., for duplicate names)"
    )
    
    class Config:
        json_schema_extra = {
            "examples": {
                "duplicate_email": {
                    "value": {
                        "success": False,
                        "message": "Email already registered",
                        "code": "DUPLICATE_EMAIL",
                        "field": "admin_email",
                        "suggestions": ["Try using a different email address"]
                    }
                },
                "duplicate_company": {
                    "value": {
                        "success": False,
                        "message": "Company name already exists",
                        "code": "DUPLICATE_COMPANY",
                        "field": "company_name",
                        "suggestions": ["GMR Group 2", "GMR Group India", "GMR Infrastructure"]
                    }
                }
            }
        }