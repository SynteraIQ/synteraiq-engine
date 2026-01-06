#!/usr/bin/env python3
"""
Seed HighLevel Provider for Connect IQ

Creates the HighLevel integration provider in the database.
This is required for HighLevel workspace app integrations.

Usage:
    python scripts/connect_iq/seed_highlevel_provider.py
"""

import asyncio
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from core_platform.db.async_session import AsyncSessionLocal
from core_platform.services.connect_iq.core.provider_utils import ensure_highlevel_provider_exists


async def seed_highlevel_provider():
    """
    Seed HighLevel provider in database.

    Creates or updates the provider with HighLevel-specific capabilities.
    This is a CLI wrapper around ensure_highlevel_provider_exists().
    """
    print("=" * 70)
    print("Connect IQ - Seed HighLevel Provider")
    print("=" * 70)
    print()

    async with AsyncSessionLocal() as session:
        # Use the reusable function
        provider = await ensure_highlevel_provider_exists(session)

        print("✅ HighLevel provider is ready:")
        print(f"   ID: {provider.id}")
        print(f"   Name: {provider.name}")
        print(f"   Display Name: {provider.display_name}")
        print(f"   Type: {provider.provider_type}")
        print(f"   Status: {provider.status}")
        print(f"   Capabilities: {provider.capabilities}")
        print()
        print("=" * 70)
        print("Provider is ready for HighLevel workspace app integrations!")
        print("=" * 70)
        print()
        print("Next steps:")
        print("1. Ensure CONNECT_IQ_ENABLED=true in .env")
        print("2. Set INTEGRATION_TOKEN_ENCRYPTION_KEY in .env")
        print("3. Optionally set GHL_AGENCY_TOKEN for agency provisioning")
        print("4. Enable HighLevel app in workspace")
        print()

        return provider


def main():
    """Main entry point"""
    try:
        asyncio.run(seed_highlevel_provider())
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

