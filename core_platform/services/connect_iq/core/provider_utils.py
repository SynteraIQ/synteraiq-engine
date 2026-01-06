"""
Provider Utilities - Reusable functions for creating/ensuring integration providers exist.

These functions can be used from anywhere in the codebase (services, API routes, scripts).
"""

from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import update

from core_platform.entities.integrations.integration_provider import IntegrationProvider
from core_platform.repositories.integrations.integration_provider import IntegrationProviderRepository
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


async def ensure_highlevel_provider_exists(session: AsyncSession) -> IntegrationProvider:
    """
    Ensure HighLevel provider exists in the database.
    Creates it if it doesn't exist, returns existing one if it does.

    This is a reusable function that can be called from anywhere in the codebase,
    including during HighLevel app enablement.

    Args:
        session: Database session

    Returns:
        IntegrationProvider: The HighLevel provider
    """
    provider_repo = IntegrationProviderRepository(session)

    # Check if provider already exists
    existing_provider = await provider_repo.get_by_name("highlevel")

    if existing_provider:
        logger.debug(f"HighLevel provider already exists (ID: {existing_provider.id})")
        return existing_provider

    # Create new provider
    logger.info("Creating HighLevel provider for Connect IQ")

    provider = IntegrationProvider(
        name="highlevel",
        display_name="GoHighLevel",
        provider_type="api_key",  # HighLevel uses API keys (not OAuth2)
        status="active",
        capabilities=[
            "contacts",      # Contact management
            "appointments",  # Appointment scheduling
            "opportunities", # Pipeline/CRM opportunities
            "locations",     # Multi-location support
            "automations"    # Workflow automation
        ],
        config={
            "api_base": "https://services.leadconnectorhq.com",
            "agency_api_base": "https://services.leadconnectorhq.com",
            "auth_type": "api_key",
            "supports_agency_provisioning": True,
            "token_location": "header",  # API key in Authorization header
            "token_format": "Bearer {token}"
        }
    )

    session.add(provider)
    await session.commit()
    await session.refresh(provider)

    logger.info(f"✅ HighLevel provider created successfully (ID: {provider.id})")
    return provider


async def ensure_microsoft_provider_exists(session: AsyncSession) -> IntegrationProvider:
    """
    Ensure Microsoft 365 provider exists in the database.
    Creates it if it doesn't exist, returns existing one if it does.

    This is a reusable function that can be called from anywhere in the codebase,
    including during Azure SSO signup.

    Args:
        session: Database session

    Returns:
        IntegrationProvider: The Microsoft 365 provider
    """
    provider_repo = IntegrationProviderRepository(session)

    # Check if provider already exists
    existing_provider = await provider_repo.get_by_name("microsoft_365")

    if existing_provider:
        logger.debug(f"Microsoft 365 provider already exists (ID: {existing_provider.id})")

        # Update capabilities if needed (ensure 'authentication' is present)
        current_capabilities = existing_provider.capabilities or []
        if "authentication" not in current_capabilities:
            logger.info("Updating Microsoft 365 provider to include 'authentication' capability")

            # Use SQLAlchemy update statement to avoid type checker issues with Column assignment
            updated_capabilities = ["authentication"] + current_capabilities

            stmt = (
                update(IntegrationProvider)
                .where(IntegrationProvider.id == existing_provider.id)
                .values(capabilities=updated_capabilities)
            )
            await session.execute(stmt)
            await session.commit()
            await session.refresh(existing_provider)

        return existing_provider

    # Create new provider
    logger.info("Creating Microsoft 365 provider for Connect IQ")

    provider = IntegrationProvider(
        name="microsoft_365",
        display_name="Microsoft 365",
        provider_type="oauth2",
        status="active",
        capabilities=[
            "authentication",  # For Azure SSO authentication
            "outlook",         # Future: Email operations
            "onedrive",        # Future: File operations
            "teams",           # Future: Chat/Teams operations
            "calendar"         # Future: Calendar operations
        ],
        config={
            "authority": "https://login.microsoftonline.com",
            "graph_api_base": "https://graph.microsoft.com/v1.0",
            "supported_flows": ["delegated", "application"],
            "token_endpoint_suffix": "/oauth2/v2.0/token",
            "authorize_endpoint_suffix": "/oauth2/v2.0/authorize"
        }
    )

    session.add(provider)
    await session.commit()
    await session.refresh(provider)

    logger.info(f"✅ Microsoft 365 provider created successfully (ID: {provider.id})")
    return provider


async def ensure_google_provider_exists(session: AsyncSession) -> IntegrationProvider:
    """
    Ensure Google provider exists in the database.
    Creates it if it doesn't exist, returns existing one if it does.

    This is a reusable function that can be called from anywhere in the codebase,
    including during Google app enablement or OAuth integration.

    Args:
        session: Database session

    Returns:
        IntegrationProvider: The Google provider
    """
    provider_repo = IntegrationProviderRepository(session)

    # Check if provider already exists
    existing_provider = await provider_repo.get_by_name("google")

    if existing_provider:
        logger.debug(f"Google provider already exists (ID: {existing_provider.id})")

        # Update capabilities if needed (ensure all Google services are present)
        current_capabilities = existing_provider.capabilities or []
        required_capabilities = ["gmail", "calendar", "drive"]
        missing_capabilities = [cap for cap in required_capabilities if cap not in current_capabilities]

        if missing_capabilities:
            logger.info(f"Updating Google provider to include missing capabilities: {missing_capabilities}")
            updated_capabilities = current_capabilities + missing_capabilities

            stmt = (
                update(IntegrationProvider)
                .where(IntegrationProvider.id == existing_provider.id)
                .values(capabilities=updated_capabilities)
            )
            await session.execute(stmt)
            await session.commit()
            await session.refresh(existing_provider)

        return existing_provider

    # Create new provider
    logger.info("Creating Google provider for Connect IQ")

    provider = IntegrationProvider(
        name="google",
        display_name="Google",
        provider_type="oauth2",
        status="active",
        capabilities=[
            "gmail",      # Gmail operations
            "calendar",   # Google Calendar operations
            "drive"       # Google Drive operations
        ],
        config={
            "authorize_endpoint": "https://accounts.google.com/o/oauth2/v2/auth",
            "token_endpoint": "https://oauth2.googleapis.com/token",
            "userinfo_endpoint": "https://www.googleapis.com/oauth2/v2/userinfo",
            "api_base": "https://www.googleapis.com",
            "gmail_api_base": "https://gmail.googleapis.com/gmail/v1",
            "calendar_api_base": "https://www.googleapis.com/calendar/v3",
            "drive_api_base": "https://www.googleapis.com/drive/v3",
            "supported_flows": ["authorization_code"],
            "scopes": {
                "gmail": {
                    "read": ["https://www.googleapis.com/auth/gmail.readonly"],
                    "write": ["https://www.googleapis.com/auth/gmail.send", "https://www.googleapis.com/auth/gmail.modify"],
                    "full": ["https://www.googleapis.com/auth/gmail"]
                },
                "calendar": {
                    "read": ["https://www.googleapis.com/auth/calendar.readonly"],
                    "write": ["https://www.googleapis.com/auth/calendar"],
                    "full": ["https://www.googleapis.com/auth/calendar"]
                },
                "drive": {
                    "read": ["https://www.googleapis.com/auth/drive.readonly"],
                    "write": ["https://www.googleapis.com/auth/drive.file"],
                    "full": ["https://www.googleapis.com/auth/drive"]
                }
            }
        }
    )

    session.add(provider)
    await session.commit()
    await session.refresh(provider)

    logger.info(f"✅ Google provider created successfully (ID: {provider.id})")
    return provider

