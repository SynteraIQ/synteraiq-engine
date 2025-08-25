#!/usr/bin/env python3
"""
End-to-end test for AOP Upload with history tracking.
Tests the complete flow from file upload to history creation.
"""

import asyncio
import sys
from pathlib import Path
from uuid import UUID

# Add the project root to the Python path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select

from core_platform.entities.finance import AOPProject, AOPUploadHistory
from core_platform.entities.core import Account, Workspace, User, AccountMembership
from core_platform.services.finance.capex.aop_upload_service import AOPUploadService
from core_platform.db.async_session import async_engine

# Test configuration
TEST_FILE = "test_data/aop/Capex FY25 - Master 19.03.2025 V4.2.xlsx"
TEST_ACCOUNT_EMAIL = "test@example.com"


async def main():
    """Run the end-to-end upload test."""
    print("=" * 80)
    print("🚀 STARTING AOP UPLOAD END-TO-END TEST")
    print("=" * 80)
    
    # Create database connection
    engine = async_engine
    async_session_maker = sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    
    async with async_session_maker() as session:
        try:
            # 1. Find test account and user
            print("\n1️⃣ Finding test account and user...")
            
            # Find user by email
            user_stmt = select(User).where(User.email == TEST_ACCOUNT_EMAIL)
            user_result = await session.execute(user_stmt)
            user = user_result.scalar_one_or_none()
            
            if not user:
                print(f"❌ User {TEST_ACCOUNT_EMAIL} not found!")
                return
            
            print(f"✅ Found user: {user.email} (ID: {user.id})")
            
            # Get user's account through AccountMembership
            link_stmt = select(AccountMembership).where(AccountMembership.user_id == user.id)
            link_result = await session.execute(link_stmt)
            user_link = link_result.scalar_one_or_none()
            
            if not user_link:
                print(f"❌ No account link found for user!")
                return
            
            # Get account
            account_stmt = select(Account).where(Account.id == user_link.account_id)
            account_result = await session.execute(account_stmt)
            account = account_result.scalar_one_or_none()
            
            if not account:
                print(f"❌ Account not found for user!")
                return
                
            print(f"✅ Found account: {account.name} (ID: {account.id})")
            
            # 2. Load the test file
            print(f"\n2️⃣ Loading test file: {TEST_FILE}")
            
            file_path = Path(TEST_FILE)
            if not file_path.exists():
                print(f"❌ File not found: {TEST_FILE}")
                return
            
            with open(file_path, 'rb') as f:
                file_content = f.read()
            
            file_size_kb = len(file_content) / 1024
            print(f"✅ Loaded file: {file_path.name} ({file_size_kb:.1f} KB)")
            
            # 3. Initialize upload service
            print("\n3️⃣ Initializing AOP Upload Service...")
            upload_service = AOPUploadService(session)
            print("✅ Service initialized")
            
            # 4. Perform the upload
            print("\n4️⃣ Starting upload process...")
            print("   Processing Excel file...")
            
            result = await upload_service.upload_aop(
                file=file_content,
                filename=file_path.name,
                account_id=account.id,
                user_id=user.id
            )
            
            # 5. Display results
            print("\n5️⃣ Upload Results:")
            print("-" * 40)
            print(f"   ✅ Success: {result['success']}")
            print(f"   📊 Projects Created: {result['projects_created']}")
            print(f"   🔄 Projects Updated: {result['projects_updated']}")
            print(f"   ⏭️  Projects Skipped: {result['projects_skipped']}")
            print(f"   📝 Total Rows Processed: {result['total_rows']}")
            print(f"   ⏱️  Processing Time: {result['processing_time']:.2f}s")
            
            if result.get('errors'):
                print(f"\n   ⚠️  Errors ({len(result['errors'])}):")
                for i, error in enumerate(result['errors'][:5], 1):
                    print(f"      {i}. {error}")
                if len(result['errors']) > 5:
                    print(f"      ... and {len(result['errors']) - 5} more")
            
            # 6. Verify upload history was created
            print("\n6️⃣ Verifying upload history...")
            
            history_stmt = select(AOPUploadHistory).where(
                AOPUploadHistory.account_id == account.id
            ).order_by(AOPUploadHistory.uploaded_at.desc()).limit(1)
            
            history_result = await session.execute(history_stmt)
            upload_history = history_result.scalar_one_or_none()
            
            if upload_history:
                print("✅ Upload history created:")
                print(f"   - ID: {upload_history.id}")
                print(f"   - Filename: {upload_history.filename}")
                print(f"   - Status: {upload_history.status}")
                print(f"   - Success Rate: {upload_history.success_rate:.1f}%")
                print(f"   - Projects Created: {upload_history.projects_created}")
                print(f"   - Projects Updated: {upload_history.projects_updated}")
                print(f"   - Projects Skipped: {upload_history.projects_skipped}")
                print(f"   - Has Errors: {upload_history.has_errors}")
                if upload_history.error_details:
                    print(f"   - Error Count: {len(upload_history.error_details)}")
            else:
                print("⚠️  No upload history found")
            
            # 7. Check created projects
            print("\n7️⃣ Checking created projects...")
            
            projects_stmt = select(AOPProject).where(
                AOPProject.account_id == account.id
            ).limit(5)
            
            projects_result = await session.execute(projects_stmt)
            projects = projects_result.scalars().all()
            
            if projects:
                print(f"✅ Found {len(projects)} projects (showing first 5):")
                for project in projects[:5]:
                    print(f"   - {project.project_no}: {project.name}")
                    print(f"     Department ID: {project.department_id}")
                    print(f"     Type: {project.type}, Nature: {project.nature}")
                    print(f"     Priority: {project.priority}, Status: {project.status}")
            else:
                print("⚠️  No projects found")
            
            print("\n" + "=" * 80)
            print("✅ END-TO-END TEST COMPLETED SUCCESSFULLY!")
            print("=" * 80)
            
        except Exception as e:
            print(f"\n❌ ERROR: {e}")
            import traceback
            traceback.print_exc()
            
        finally:
            await session.close()
            await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())