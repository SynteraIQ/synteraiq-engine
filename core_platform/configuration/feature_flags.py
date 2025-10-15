"""
Feature Flags Configuration

Provides application-wide feature flag management with environment variable support.
Supports both global flags and per-workspace overrides.
"""

import os
from typing import Dict, Any, Optional
from enum import Enum
from pydantic import BaseModel, Field


class FeatureFlagName(str, Enum):
    """
    Enum of all available feature flags.
    
    Add new flags here to maintain a central registry.
    """
    # Email & Notifications
    ENABLE_EMAIL_NOTIFICATIONS = "enable_email_notifications"
    ENABLE_SLACK_NOTIFICATIONS = "enable_slack_notifications"
    ENABLE_SMS_NOTIFICATIONS = "enable_sms_notifications"
    
    # AI & LLM Features
    ENABLE_RAG_QUERY = "enable_rag_query"
    ENABLE_AI_AUTOFILL = "enable_ai_autofill"
    ENABLE_AI_INSIGHTS = "enable_ai_insights"
    ENABLE_VECTOR_SEARCH = "enable_vector_search"
    
    # IQ Modules
    ENABLE_KNOWLEDGE_IQ = "enable_knowledge_iq"
    ENABLE_CAPEX_IQ = "enable_capex_iq"
    ENABLE_FIELD_IQ = "enable_field_iq"
    
    # Workflow Features
    ENABLE_MULTI_LEVEL_APPROVALS = "enable_multi_level_approvals"
    ENABLE_AUTO_APPROVALS = "enable_auto_approvals"
    ENABLE_WORKFLOW_TEMPLATES = "enable_workflow_templates"
    
    # Security & Auth
    ENABLE_TWO_FACTOR_AUTH = "enable_two_factor_auth"
    ENABLE_SSO_INTEGRATION = "enable_sso_integration"
    ENABLE_AUDIT_LOGGING = "enable_audit_logging"
    
    # Advanced Features
    ENABLE_API_ACCESS = "enable_api_access"
    ENABLE_DATA_EXPORT = "enable_data_export"
    ENABLE_CUSTOM_WORKFLOWS = "enable_custom_workflows"
    ENABLE_ADVANCED_ANALYTICS = "enable_advanced_analytics"


class FeatureFlagConfig(BaseModel):
    """
    Feature flag configuration with default values.
    
    Each flag can be overridden via environment variables:
    - Set to "true" or "1" to enable
    - Set to "false" or "0" to disable
    """
    
    # Email & Notifications (enabled by default)
    enable_email_notifications: bool = Field(
        default=True,
        description="Enable email notifications (OTP, welcome emails, etc.)"
    )
    enable_slack_notifications: bool = Field(
        default=False,
        description="Enable Slack notifications"
    )
    enable_sms_notifications: bool = Field(
        default=False,
        description="Enable SMS notifications"
    )
    
    # AI & LLM Features (enabled by default)
    enable_rag_query: bool = Field(
        default=True,
        description="Enable RAG-based query answering"
    )
    enable_ai_autofill: bool = Field(
        default=True,
        description="Enable AI-powered document autofill"
    )
    enable_ai_insights: bool = Field(
        default=True,
        description="Enable AI insights and recommendations"
    )
    enable_vector_search: bool = Field(
        default=True,
        description="Enable vector similarity search"
    )
    
    # IQ Modules (enabled by default)
    enable_knowledge_iq: bool = Field(
        default=True,
        description="Enable KnowledgeIQ module"
    )
    enable_capex_iq: bool = Field(
        default=True,
        description="Enable CapExIQ module"
    )
    enable_field_iq: bool = Field(
        default=True,
        description="Enable FieldIQ module"
    )
    
    # Workflow Features (enabled by default)
    enable_multi_level_approvals: bool = Field(
        default=True,
        description="Enable multi-level approval workflows"
    )
    enable_auto_approvals: bool = Field(
        default=False,
        description="Enable automatic approvals based on rules"
    )
    enable_workflow_templates: bool = Field(
        default=True,
        description="Enable workflow templates"
    )
    
    # Security & Auth (configurable)
    enable_two_factor_auth: bool = Field(
        default=False,
        description="Enable two-factor authentication"
    )
    enable_sso_integration: bool = Field(
        default=False,
        description="Enable SSO integration"
    )
    enable_audit_logging: bool = Field(
        default=True,
        description="Enable audit logging"
    )
    
    # Advanced Features (enabled by default)
    enable_api_access: bool = Field(
        default=True,
        description="Enable API access"
    )
    enable_data_export: bool = Field(
        default=True,
        description="Enable data export functionality"
    )
    enable_custom_workflows: bool = Field(
        default=True,
        description="Enable custom workflow creation"
    )
    enable_advanced_analytics: bool = Field(
        default=True,
        description="Enable advanced analytics features"
    )
    
    class Config:
        use_enum_values = True
    
    def to_dict(self) -> Dict[str, bool]:
        """Convert to dictionary for API responses."""
        return self.dict()
    
    def get_flag(self, flag_name: str) -> bool:
        """Get a specific feature flag value."""
        return getattr(self, flag_name, False)


def _parse_bool_env(value: str) -> bool:
    """Parse boolean from environment variable string."""
    if not value:
        return False
    return value.lower() in ('true', '1', 'yes', 'on', 'enabled')


def load_feature_flags_from_env() -> FeatureFlagConfig:
    """
    Load feature flags from environment variables.
    
    Environment variables should be prefixed with FEATURE_FLAG_
    For example: FEATURE_FLAG_ENABLE_EMAIL_NOTIFICATIONS=false
    
    Returns:
        FeatureFlagConfig with values from environment or defaults
    """
    config_dict = {}
    
    # Iterate through all feature flags
    for flag in FeatureFlagName:
        # Convert enum value to environment variable name
        # e.g., "enable_email_notifications" -> "FEATURE_FLAG_ENABLE_EMAIL_NOTIFICATIONS"
        env_var_name = f"FEATURE_FLAG_{flag.value.upper()}"
        
        # Check if environment variable exists
        env_value = os.getenv(env_var_name)
        
        if env_value is not None:
            # Parse boolean value from environment
            config_dict[flag.value] = _parse_bool_env(env_value)
    
    # Create config with environment overrides
    return FeatureFlagConfig(**config_dict)


# Global feature flags instance (loaded at startup)
feature_flags = load_feature_flags_from_env()


def get_feature_flags() -> FeatureFlagConfig:
    """
    Get the global feature flags configuration.
    
    Returns:
        Current feature flags configuration
    """
    return feature_flags


def is_feature_enabled(flag_name: FeatureFlagName) -> bool:
    """
    Check if a specific feature flag is enabled.
    
    Args:
        flag_name: Feature flag to check (use FeatureFlagName enum)
    
    Returns:
        True if feature is enabled, False otherwise
    
    Example:
        >>> if is_feature_enabled(FeatureFlagName.ENABLE_EMAIL_NOTIFICATIONS):
        >>>     send_email()
    """
    return feature_flags.get_flag(flag_name.value)


def reload_feature_flags():
    """
    Reload feature flags from environment variables.
    
    Useful for testing or runtime configuration changes.
    """
    global feature_flags
    feature_flags = load_feature_flags_from_env()

