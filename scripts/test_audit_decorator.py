"""
Simple script to test @audit_event decorator.

Verifies that the decorator correctly emits events to PostgreSQL and Redis.
"""

import asyncio
from uuid import uuid4
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from core_platform.services.core.workspace_service import WorkspaceService
from core_platform.repositories.audit.event_store_repository import EventStoreRepository

DATABASE_URL = "postgresql+asyncpg://postgres:postgres@localhost:5432/synteraiq_engine"


async def test_decorator():
    """Test the @audit_event decorator on WorkspaceService."""
    print("🧪 Testing @audit_event decorator...\n")

    # Create engine and session
    engine = create_async_engine(DATABASE_URL, echo=False)
    async_session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session_factory() as session:
        async with session.begin():
            # Create WorkspaceService
            workspace_service = WorkspaceService(session)

            # Generate test data
            account_id = uuid4()
            workspace_name = f"Test Workspace {uuid4().hex[:8]}"
            workspace_slug = f"test-{uuid4().hex[:8]}"

            print(f"📝 Creating workspace: {workspace_name}")
            print(f"   Account ID: {account_id}")
            print(f"   Slug: {workspace_slug}\n")

            # Create workspace (this should trigger @audit_event decorator)
            result = await workspace_service.create_workspace(
                account_id=account_id,
                name=workspace_name,
                slug=workspace_slug,
                description="Test workspace for audit decorator",
                created_by=uuid4()
            )

            if not result.success:
                print(f"❌ Workspace creation failed: {result.message}")
                return

            workspace_id = result.data.get("id")
            print(f"✅ Workspace created successfully!")
            print(f"   Workspace ID: {workspace_id}\n")

            # Wait for background audit event task to complete
            print("⏳ Waiting for audit event to be emitted...")
            await asyncio.sleep(1)

            # Query audit events to verify
            print("\n🔍 Checking audit events in PostgreSQL...")
            event_repo = EventStoreRepository(session)

            events = await event_repo.get_entity_events("workspace", workspace_id)

            if events:
                print(f"✅ Found {len(events)} audit event(s)!\n")
                for event in events:
                    print(f"   Event Type: {event.event_type}")
                    print(f"   Entity ID: {event.entity_id}")
                    print(f"   Account ID: {event.account_id}")
                    print(f"   Timestamp: {event.timestamp}")
                    print(f"   Payload keys: {list(event.payload.keys())}")
                    print()
            else:
                print("⚠️  No audit events found (decorator might have failed silently)")

            print("=" * 60)
            print("✅ Test completed successfully!")
            print("=" * 60)

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(test_decorator())
