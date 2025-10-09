"""
OTP (One-Time Password) Contracts - API request/response models

Defines Pydantic models for OTP-related API operations including
email verification, 2FA, and Azure SSO signup verification.
"""

from typing import Optional, Dict, Any
import re
from pydantic import BaseModel, Field, field_validator

from ..base import BaseRequest, BaseResponse


class SendOTPRequest(BaseRequest):
    """Request model for sending OTP via email."""
    
    email: str = Field(
        description="Email address to send OTP to",
        example="user@company.com"
    )
    
    user_name: str = Field(
        min_length=1,
        max_length=100,
        description="User's display name for email personalization",
        example="John Doe"
    )
    
    otp_type: str = Field(
        default="email_verification",
        description="Type of OTP: email_verification, password_reset, azure_sso_signup, 2fa",
        example="azure_sso_signup"
    )
    
    context: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Additional context for OTP generation (e.g., Azure token info)",
        example={"azure_verified": True, "tenant_id": "12345"}
    )
    
    @field_validator('email')
    @classmethod
    def validate_email(cls, v: str) -> str:
        """Validate email format."""
        email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_regex, v):
            raise ValueError('Invalid email format')
        return v.lower()
    
    @field_validator('otp_type')
    @classmethod
    def validate_otp_type(cls, v: str) -> str:
        """Validate OTP type."""
        valid_types = ["email_verification", "password_reset", "azure_sso_signup", "2fa"]
        if v not in valid_types:
            raise ValueError(f"Invalid OTP type. Must be one of: {', '.join(valid_types)}")
        return v


class SendOTPResponse(BaseResponse):
    """Response model for OTP send request."""
    
    message: str = Field(
        description="Success or error message",
        example="OTP sent to user@company.com"
    )
    
    expires_in_minutes: int = Field(
        description="OTP expiration time in minutes",
        example=10
    )
    
    otp_type: str = Field(
        description="Type of OTP that was sent",
        example="azure_sso_signup"
    )


class VerifyOTPRequest(BaseRequest):
    """Request model for OTP verification."""
    
    email: str = Field(
        description="Email address used to generate OTP",
        example="user@company.com"
    )
    
    otp_code: str = Field(
        min_length=6,
        max_length=6,
        pattern="^[0-9]{6}$",
        description="6-digit OTP code",
        example="123456"
    )
    
    otp_type: str = Field(
        default="email_verification",
        description="Type of OTP to verify",
        example="azure_sso_signup"
    )
    
    @field_validator('email')
    @classmethod
    def validate_email(cls, v: str) -> str:
        """Validate email format."""
        email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_regex, v):
            raise ValueError('Invalid email format')
        return v.lower()
    
    @field_validator('otp_code')
    @classmethod
    def validate_otp_code(cls, v: str) -> str:
        """Validate OTP code format."""
        if not v.isdigit() or len(v) != 6:
            raise ValueError('OTP code must be exactly 6 digits')
        return v
    
    @field_validator('otp_type')
    @classmethod
    def validate_otp_type(cls, v: str) -> str:
        """Validate OTP type."""
        valid_types = ["email_verification", "password_reset", "azure_sso_signup", "2fa"]
        if v not in valid_types:
            raise ValueError(f"Invalid OTP type. Must be one of: {', '.join(valid_types)}")
        return v


class VerifyOTPResponse(BaseResponse):
    """Response model for OTP verification."""
    
    message: str = Field(
        description="Verification result message",
        example="OTP verified successfully"
    )
    
    otp_type: str = Field(
        description="Type of OTP that was verified",
        example="azure_sso_signup"
    )
    
    context: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Additional context from OTP generation",
        example={"azure_verified": True, "tenant_id": "12345"}
    )
    
    remaining_attempts: Optional[int] = Field(
        default=None,
        description="Remaining verification attempts (only present on failure)",
        example=2
    )
    
    error_code: Optional[str] = Field(
        default=None,
        description="Error code for failed verification",
        example="INVALID_OTP"
    )


# Enhanced signup request with OTP verification
class SignupWithOTPRequest(BaseRequest):
    """Enhanced signup request with OTP verification for Azure SSO users."""
    
    # User details (required)
    email: str = Field(description="Admin email", example="user@company.com")
    password: Optional[str] = Field(
        default=None, 
        min_length=8, 
        description="Password (not required for Azure SSO users)", 
        example="MyPassword123"
    )
    
    # OTP verification (required for Azure SSO)
    otp_code: str = Field(
        min_length=6,
        max_length=6,
        pattern="^[0-9]{6}$",
        description="6-digit OTP code for email verification",
        example="123456"
    )
    
    # Azure SSO fields (optional)
    azure_token: Optional[str] = Field(default=None, description="Azure JWT token for SSO users")
    azure_id: Optional[str] = Field(default=None, description="Azure user ID (oid)")
    tenant_id: Optional[str] = Field(default=None, description="Azure tenant ID")
    first_name: Optional[str] = Field(default=None, description="First name", example="John")
    last_name: Optional[str] = Field(default=None, description="Last name", example="Doe")

    # Company details (optional - auto-generated if not provided)
    company_name: Optional[str] = Field(
        default=None,
        min_length=2,
        max_length=100,
        description="Company name (auto-generated from email if not provided)",
        example="Acme Corp"
    )
    slug: Optional[str] = Field(
        default=None,
        min_length=2,
        max_length=100,
        pattern="^[a-z0-9-]+$",
        description="URL slug (auto-generated from company name if not provided)",
        example="acme-corp"
    )

    # Regional settings (optional - auto-detected from email domain)
    country: Optional[str] = Field(
        default=None,
        description="Country code (ISO 3166-1 alpha-3). Auto-detected: .in->IND, others->USA",
        example="USA"
    )
    currency: Optional[str] = Field(
        default=None,
        description="Currency code (ISO 4217). Auto-detected: .in->INR, others->USD",
        example="USD"
    )
    timezone: Optional[str] = Field(
        default=None,
        description="Timezone. Auto-detected: .in->Asia/Kolkata, others->America/New_York",
        example="America/New_York"
    )
    language: Optional[str] = Field(
        default=None,
        description="Language code. Auto-detected: .in->en-IN, others->en-US",
        example="en-US"
    )

    @field_validator('email')
    @classmethod
    def validate_email(cls, v: str) -> str:
        """Validate email format."""
        email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_regex, v):
            raise ValueError('Invalid email format')
        return v.lower()
    
    @field_validator('otp_code')
    @classmethod
    def validate_otp_code(cls, v: str) -> str:
        """Validate OTP code format."""
        if not v.isdigit() or len(v) != 6:
            raise ValueError('OTP code must be exactly 6 digits')
        return v
    
    @field_validator('password')
    @classmethod
    def validate_password_or_azure(cls, v: Optional[str], info) -> Optional[str]:
        """Validate that either password or Azure SSO fields are provided."""
        if v is None:
            # If no password, check if Azure SSO fields are provided
            azure_token = info.data.get('azure_token')
            if not azure_token:
                raise ValueError('Either password or Azure SSO token is required')
        return v
