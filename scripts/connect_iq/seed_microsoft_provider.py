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

from core_platform.db.async_session import AsyncSessionLocal
from core_platform.services.connect_iq.core.provider_utils import ensure_microsoft_provider_exists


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


