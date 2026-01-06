#!/usr/bin/env python3
"""
Seed Google Provider for Connect IQ

Creates the Google integration provider in the database.
This is required for Google workspace app integrations (Gmail, Calendar, Drive).

Usage:
    python scripts/connect_iq/seed_google_provider.py
"""

import asyncio
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from core_platform.db.async_session import AsyncSessionLocal
from core_platform.services.connect_iq.core.provider_utils import ensure_google_provider_exists


async def seed_google_provider():
    """
    Seed Google provider in database.

    Creates or updates the provider with Google-specific capabilities.
    This is a CLI wrapper around ensure_google_provider_exists().
    """
    print("=" * 70)
    print("Connect IQ - Seed Google Provider")
    print("=" * 70)
    print()

    async with AsyncSessionLocal() as session:
        # Use the reusable function
        provider = await ensure_google_provider_exists(session)

        print("✅ Google provider is ready:")
        print(f"   ID: {provider.id}")
        print(f"   Name: {provider.name}")
        print(f"   Display Name: {provider.display_name}")
        print(f"   Type: {provider.provider_type}")
        print(f"   Status: {provider.status}")
        print(f"   Capabilities: {provider.capabilities}")
        print()
        print("=" * 70)
        print("Provider is ready for Google workspace app integrations!")
        print("=" * 70)
        print()
        print("Supported Services:")
        print("  - Gmail: Email operations")
        print("  - Google Calendar: Calendar and event management")
        print("  - Google Drive: File and document management")
        print()
        print("Next steps:")
        print("1. Ensure CONNECT_IQ_ENABLED=true in .env")
        print("2. Set INTEGRATION_TOKEN_ENCRYPTION_KEY in .env")
        print("3. Configure Google OAuth:")
        print("   - Set GOOGLE_CLIENT_ID in .env")
        print("   - Set GOOGLE_CLIENT_SECRET in .env")
        print("   - Set GOOGLE_REDIRECT_URI in .env")
        print("4. Enable Google apps (gmail, google-calendar, google-drive) in workspace")
        print()


def main():
    """Main entry point"""
    try:
        asyncio.run(seed_google_provider())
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

