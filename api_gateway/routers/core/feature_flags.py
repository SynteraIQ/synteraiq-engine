"""
Feature Flags Router

Provides API endpoints to view current feature flag configuration.
"""

from typing import Dict, Any
from fastapi import APIRouter, Depends

from api_gateway.dependencies.feature_flags import (
    get_feature_flag_service,
    get_all_feature_flags
)
from core_platform.services.feature_flag_service import FeatureFlagService
from core_platform.configuration.feature_flags import FeatureFlagConfig

router = APIRouter(prefix="/feature-flags", tags=["Feature Flags"])


@router.get(
    "",
    summary="Get all feature flags",
    description="Returns the current state of all feature flags. Useful for debugging and frontend configuration.",
    response_model=Dict[str, bool]
)
async def get_feature_flags(
    service: FeatureFlagService = Depends(get_feature_flag_service)
) -> Dict[str, bool]:
    """
    Get all feature flags.
    
    Returns:
        Dictionary of feature flag names to boolean values
    
    Example response:
    ```json
    {
        "enable_email_notifications": true,
        "enable_rag_query": true,
        "enable_capex_iq": true,
        "enable_slack_notifications": false,
        ...
    }
    ```
    """
    return await service.get_all_flags()


@router.get(
    "/config",
    summary="Get feature flags configuration",
    description="Returns detailed feature flag configuration with descriptions.",
    response_model=Dict[str, Any]
)
async def get_feature_flags_config(
    flags: FeatureFlagConfig = Depends(get_all_feature_flags)
) -> Dict[str, Any]:
    """
    Get detailed feature flags configuration.
    
    Returns:
        Detailed configuration with values and metadata
    """
    return {
        "flags": flags.to_dict(),
        "metadata": {
            "source": "environment_variables",
            "prefix": "FEATURE_FLAG_",
            "example": "FEATURE_FLAG_ENABLE_EMAIL_NOTIFICATIONS=true"
        },
        "categories": {
            "notifications": [
                "enable_email_notifications",
                "enable_slack_notifications",
                "enable_sms_notifications"
            ],
            "ai_features": [
                "enable_rag_query",
                "enable_ai_autofill",
                "enable_ai_insights",
                "enable_vector_search"
            ],
            "iq_modules": [
                "enable_knowledge_iq",
                "enable_capex_iq",
                "enable_field_iq"
            ],
            "workflows": [
                "enable_multi_level_approvals",
                "enable_auto_approvals",
                "enable_workflow_templates"
            ],
            "security": [
                "enable_two_factor_auth",
                "enable_sso_integration",
                "enable_audit_logging"
            ],
            "advanced": [
                "enable_api_access",
                "enable_data_export",
                "enable_custom_workflows",
                "enable_advanced_analytics"
            ]
        }
    }


@router.get(
    "/check/{flag_name}",
    summary="Check a specific feature flag",
    description="Check if a specific feature flag is enabled.",
    response_model=Dict[str, Any]
)
async def check_feature_flag(
    flag_name: str,
    service: FeatureFlagService = Depends(get_feature_flag_service)
) -> Dict[str, Any]:
    """
    Check if a specific feature flag is enabled.
    
    Args:
        flag_name: Name of the feature flag to check
    
    Returns:
        Dictionary with flag status
    
    Example:
        GET /api/v1/feature-flags/check/enable_email_notifications
        
        Response:
        ```json
        {
            "flag_name": "enable_email_notifications",
            "enabled": true
        }
        ```
    """
    try:
        from core_platform.configuration.feature_flags import FeatureFlagName
        
        # Try to convert string to enum
        flag_enum = FeatureFlagName(flag_name)
        enabled = await service.is_enabled(flag_enum)
        
        return {
            "flag_name": flag_name,
            "enabled": enabled
        }
    except ValueError:
        return {
            "flag_name": flag_name,
            "enabled": False,
            "error": f"Unknown feature flag: {flag_name}"
        }

