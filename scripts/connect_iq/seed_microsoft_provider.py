#!/usr/bin/env python3
"""
Seed Microsoft 365 Provider for Connect IQ

Creates the Microsoft 365 integration provider in the database.
This is required for Azure SSO authentication with Connect IQ.

Usage:
    python scripts/connect_iq/seed_microsoft_provider.py
"""

import asyncio
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import AsyncSessionLocal
from core_platform.entities.integrations.integration_provider import IntegrationProvider
from core_platform.repositories.integrations.integration_provider import IntegrationProviderRepository
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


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
            from sqlalchemy import update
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


async def seed_microsoft_provider():
    """
    Seed Microsoft 365 provider in database.
    
    Creates or updates the provider with authentication-focused capabilities.
    This is a CLI wrapper around ensure_microsoft_provider_exists().
    """
    print("=" * 70)
    print("Connect IQ - Seed Microsoft 365 Provider")
    print("=" * 70)
    print()
    
    async with AsyncSessionLocal() as session:
        # Use the reusable function
        provider = await ensure_microsoft_provider_exists(session)
        
        print("✅ Microsoft 365 provider is ready:")
        print(f"   ID: {provider.id}")
        print(f"   Name: {provider.name}")
        print(f"   Display Name: {provider.display_name}")
        print(f"   Type: {provider.provider_type}")
        print(f"   Status: {provider.status}")
        print(f"   Capabilities: {provider.capabilities}")
        print()
        print("=" * 70)
        print("Provider is ready for Azure SSO authentication!")
        print("=" * 70)
        print()
        print("Next steps:")
        print("1. Ensure CONNECT_IQ_ENABLED=true in .env")
        print("2. Set INTEGRATION_TOKEN_ENCRYPTION_KEY in .env")
        print("3. Test authentication with Azure SSO")
        print()
        
        return provider


def main():
    """Main entry point"""
    try:
        asyncio.run(seed_microsoft_provider())
    except KeyboardInterrupt:
        print("\n\nAborted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Error: {str(e)}")
        import traceback
        print("\nTraceback:")
        print(traceback.format_exc())
        sys.exit(1)


if __name__ == "__main__":
    main()


