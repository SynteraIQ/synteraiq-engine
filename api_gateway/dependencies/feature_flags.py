"""
Feature Flag Dependencies

Provides FastAPI dependencies for accessing feature flags in route handlers.
"""

from typing import Optional
from uuid import UUID
from fastapi import Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.feature_flag_service import FeatureFlagService
from core_platform.configuration.feature_flags import FeatureFlagName, FeatureFlagConfig
from core_platform.db.async_session import get_async_session


def get_feature_flag_service(
    session: AsyncSession = Depends(get_async_session)
) -> FeatureFlagService:
    """
    Dependency to get feature flag service instance.
    
    Returns:
        FeatureFlagService instance with database session
    
    Example:
        @router.get("/items")
        async def get_items(
            ff_service: FeatureFlagService = Depends(get_feature_flag_service)
        ):
            if await ff_service.is_enabled(FeatureFlagName.ENABLE_ADVANCED_ANALYTICS):
                # Advanced analytics logic
                pass
    """
    return FeatureFlagService(session=session)


def get_all_feature_flags(
    service: FeatureFlagService = Depends(get_feature_flag_service)
) -> FeatureFlagConfig:
    """
    Dependency to get all feature flags.
    
    Returns:
        FeatureFlagConfig with all flags
    """
    return service.get_global_flags()


class RequireFeatureFlag:
    """
    Dependency class to require a specific feature flag to be enabled.
    
    Raises 403 Forbidden if the feature is disabled.
    
    Example:
        @router.post("/query")
        async def query_knowledge(
            _: bool = Depends(RequireFeatureFlag(FeatureFlagName.ENABLE_RAG_QUERY))
        ):
            # This endpoint only runs if RAG query is enabled
            pass
    """
    
    def __init__(
        self,
        flag_name: FeatureFlagName,
        error_message: Optional[str] = None
    ):
        """
        Initialize the dependency.
        
        Args:
            flag_name: Feature flag that must be enabled
            error_message: Custom error message (optional)
        """
        self.flag_name = flag_name
        self.error_message = error_message or f"Feature '{flag_name.value}' is not enabled"
    
    def __call__(
        self,
        service: FeatureFlagService = Depends(get_feature_flag_service)
    ) -> bool:
        """
        Check if the feature flag is enabled.
        
        Args:
            service: Feature flag service instance
        
        Returns:
            True if enabled
        
        Raises:
            HTTPException: 403 if feature is disabled
        """
        if not service.is_enabled(self.flag_name):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": self.error_message,
                    "code": "FEATURE_DISABLED",
                    "feature": self.flag_name.value
                }
            )
        return True


class FeatureFlagChecker:
    """
    Helper class to check feature flags within route handlers.
    
    Example:
        @router.get("/items")
        async def get_items(
            ff_checker: FeatureFlagChecker = Depends()
        ):
            if ff_checker.is_enabled(FeatureFlagName.ENABLE_ADVANCED_ANALYTICS):
                # Advanced analytics
                pass
            else:
                # Basic analytics
                pass
    """
    
    def __init__(self, service: FeatureFlagService = Depends(get_feature_flag_service)):
        """
        Initialize with feature flag service.
        
        Args:
            service: Feature flag service instance
        """
        self.service = service
    
    def is_enabled(
        self,
        flag_name: FeatureFlagName,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None
    ) -> bool:
        """
        Check if a feature flag is enabled.
        
        Args:
            flag_name: Feature flag to check
            workspace_id: Optional workspace ID
            account_id: Optional account ID
        
        Returns:
            True if enabled, False otherwise
        """
        return self.service.is_enabled(flag_name, workspace_id, account_id)
    
    def require(self, flag_name: FeatureFlagName, error_message: Optional[str] = None):
        """
        Require a feature flag to be enabled, raise exception if not.
        
        Args:
            flag_name: Feature flag that must be enabled
            error_message: Custom error message
        
        Raises:
            HTTPException: 403 if feature is disabled
        """
        if not self.is_enabled(flag_name):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": error_message or f"Feature '{flag_name.value}' is not enabled",
                    "code": "FEATURE_DISABLED",
                    "feature": flag_name.value
                }
            )

