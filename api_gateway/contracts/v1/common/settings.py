"""
Common Settings Contract - Shared across Account and Workspace

Provides reusable settings models for consistent configuration management.
"""

from typing import Dict, List, Optional
from pydantic import BaseModel, Field, validator


class FeatureFlags(BaseModel):
    """Feature flags configuration"""
    advanced_analytics: bool = Field(default=True, description="Enable advanced analytics features")
    custom_workflows: bool = Field(default=True, description="Enable custom workflow creation")
    api_access: bool = Field(default=True, description="Enable API access")
    data_export: bool = Field(default=True, description="Enable data export functionality")
    ai_assistants: bool = Field(default=True, description="Enable AI assistant features")
    collaboration: bool = Field(default=True, description="Enable collaboration features")
    notifications: bool = Field(default=True, description="Enable notification system")
    audit_logging: bool = Field(default=True, description="Enable audit logging")
    two_factor_auth: bool = Field(default=False, description="Enable two-factor authentication")
    sso_integration: bool = Field(default=False, description="Enable SSO integration")


class Settings(BaseModel):
    """Common settings model for Account and Workspace"""
    
    # Environment configuration
    environment: str = Field(default="production", description="Environment (production, staging, development)")
    
    # User limits
    max_users: int = Field(default=50, description="Maximum number of users")
    max_workspaces: Optional[int] = Field(default=10, description="Maximum number of workspaces (for account level)")
    
    # Feature configuration
    features: FeatureFlags = Field(default_factory=FeatureFlags, description="Feature flags")
    
    # IQ Modules configuration
    iq_modules: List[str] = Field(default_factory=list, description="Enabled IQ modules")
    
    # Additional settings
    timezone: str = Field(default="UTC", description="Default timezone")
    locale: str = Field(default="en-US", description="Default locale")
    currency: str = Field(default="USD", description="Default currency")
    
    @validator('environment')
    def validate_environment(cls, v) -> str:
        """Validate environment value"""
        valid_environments = ['production', 'staging', 'development', 'test']
        if v.lower() not in valid_environments:
            raise ValueError(f"Environment must be one of: {', '.join(valid_environments)}")
        return v.lower()
    
    @validator('iq_modules')
    def validate_iq_modules(cls, v) -> List[str]:
        """Validate IQ modules with proper error handling"""
        available_modules = {
            'capex': 'Capital Expenditure IQ',
            'field': 'Field Operations IQ',
            'knowledge': 'Knowledge Management IQ',
            'safety': 'Safety Management IQ',
            'workflow': 'Workflow Automation IQ',
            'audit': 'Audit & Compliance IQ',
            'resource': 'Resource Management IQ',
            'finops': 'Financial Operations IQ',
            'compliance': 'Compliance Management IQ'
        }
        
        coming_soon_modules = {
            'opex': 'Operational Expenditure IQ'
        }
        
        invalid_modules = []
        coming_soon = []
        
        for module in v:
            module_lower = module.lower().strip()
            
            if module_lower in coming_soon_modules:
                coming_soon.append(f"{coming_soon_modules[module_lower]} ({module})")
            elif module_lower not in available_modules:
                invalid_modules.append(module)
        
        # Build detailed error messages
        if coming_soon:
            raise ValueError(f"The following modules are coming soon: {', '.join(coming_soon)}")
        
        if invalid_modules:
            available_list = ', '.join(sorted(available_modules.keys()))
            raise ValueError(
                f"Invalid IQ module(s): {', '.join(invalid_modules)}. "
                f"Available modules: {available_list}"
            )
        
        # Return normalized module names
        return [module.lower().strip() for module in v]
    
    @validator('timezone')
    def validate_timezone(cls, v) -> str:
        """Validate timezone format"""
        # Basic validation - in production, you might want to use pytz
        if not v:
            raise ValueError("Timezone cannot be empty")
        return v
    
    @validator('max_users')
    def validate_max_users(cls, v) -> int:
        """Validate max users limit"""
        if v < 1:
            raise ValueError("Maximum users must be at least 1")
        if v > 10000:
            raise ValueError("Maximum users cannot exceed 10000")
        return v
    
    @validator('max_workspaces')
    def validate_max_workspaces(cls, v) -> Optional[int]:
        """Validate max workspaces limit"""
        if v is not None:
            if v < 1:
                raise ValueError("Maximum workspaces must be at least 1")
            if v > 1000:
                raise ValueError("Maximum workspaces cannot exceed 1000")
        return v


class AccountSettings(Settings):
    """Account-specific settings extending common Settings"""
    
    # Account-specific fields
    billing_email: Optional[str] = Field(None, description="Billing contact email")
    company_size: Optional[str] = Field(None, description="Company size category")
    industry: Optional[str] = Field(None, description="Industry vertical")
    
    # Override default for workspaces limit
    max_workspaces: int = Field(default=10, description="Maximum number of workspaces")
    
    @validator('company_size')
    def validate_company_size(cls, v) -> Optional[str]:
        """Validate company size category"""
        if v:
            valid_sizes = ['startup', 'small', 'medium', 'large', 'enterprise']
            if v.lower() not in valid_sizes:
                raise ValueError(f"Company size must be one of: {', '.join(valid_sizes)}")
            return v.lower()
        return v


class WorkspaceSettings(Settings):
    """Workspace-specific settings extending common Settings"""
    
    # Workspace-specific fields
    department: Optional[str] = Field(None, description="Department or team name")
    project_code: Optional[str] = Field(None, description="Project or cost center code")
    
    # Override to None for workspace level (not applicable)
    max_workspaces: None = None