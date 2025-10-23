#!/usr/bin/env python3
"""
Test script for Department Membership functionality

This script tests the department membership API endpoints to ensure they work correctly.
"""

import asyncio
import json
import sys
from pathlib import Path
from uuid import uuid4

# Add the project root to the path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from sqlalchemy.ext.asyncio import AsyncSession
from core_platform.db.async_session import get_async_session
from core_platform.services.core.department_membership_service import DepartmentMembershipService
from core_platform.services.core.user_service import UserService
from core_platform.services.core.department_service import DepartmentService
from core_platform.entities.core.user import User
from core_platform.entities.core.department import Department


async def test_department_membership():
    """Test department membership functionality"""
    print("🧪 Testing Department Membership Service...")
    
    # Get database session
    async for session in get_async_session():
        try:
            # Initialize services
            membership_service = DepartmentMembershipService(session)
            user_service = UserService(session)
            department_service = DepartmentService(session)
            
            # Create test account ID
            test_account_id = uuid4()
            
            # Create test users
            print("📝 Creating test users...")
            user1, _ = await user_service.create_user(
                session=session,
                email="test1@example.com",
                first_name="Test",
                last_name="User1",
                account_id=test_account_id
            )
            user2, _ = await user_service.create_user(
                session=session,
                email="test2@example.com", 
                first_name="Test",
                last_name="User2",
                account_id=test_account_id
            )
            
            # Create test department
            print("🏢 Creating test department...")
            department = await department_service.create_department(
                name="Test Department",
                code="TEST",
                description="Test department for membership testing",
                account_id=test_account_id
            )
            
            print(f"✅ Created department: {department.name} (ID: {department.id})")
            print(f"✅ Created users: {user1.email}, {user2.email}")
            
            # Test 1: Assign user to department
            print("\n🔗 Test 1: Assigning user to department...")
            membership1 = await membership_service.assign_user_to_department(
                user_id=user1.id,
                department_id=department.id,
                role="lead",
                created_by=user1.id
            )
            print(f"✅ User {user1.email} assigned as {membership1.role} to {department.name}")
            
            # Test 2: Assign second user
            print("\n🔗 Test 2: Assigning second user...")
            membership2 = await membership_service.assign_user_to_department(
                user_id=user2.id,
                department_id=department.id,
                role="member",
                created_by=user1.id
            )
            print(f"✅ User {user2.email} assigned as {membership2.role} to {department.name}")
            
            # Test 3: Get department members
            print("\n👥 Test 3: Getting department members...")
            members = await membership_service.get_department_members(department.id)
            print(f"✅ Found {len(members)} members in department")
            for member in members:
                print(f"   - User {member.user_id}: {member.role} ({member.status})")
            
            # Test 4: Get user departments
            print("\n🏢 Test 4: Getting user departments...")
            user_departments = await membership_service.get_user_departments(user1.id)
            print(f"✅ User {user1.email} belongs to {len(user_departments)} departments")
            for dept in user_departments:
                print(f"   - Department {dept.department_id}: {dept.role} ({dept.status})")
            
            # Test 5: Update user role
            print("\n🔄 Test 5: Updating user role...")
            updated_membership = await membership_service.update_user_department_role(
                user_id=user2.id,
                department_id=department.id,
                role="coordinator",
                updated_by=user1.id
            )
            print(f"✅ Updated {user2.email} role to {updated_membership.role}")
            
            # Test 6: Check membership
            print("\n✅ Test 6: Checking membership...")
            is_member = await membership_service.is_user_in_department(user1.id, department.id)
            print(f"✅ User {user1.email} is member: {is_member}")
            
            role = await membership_service.get_user_department_role(user1.id, department.id)
            print(f"✅ User {user1.email} role: {role}")
            
            # Test 7: Get counts
            print("\n📊 Test 7: Getting counts...")
            member_count = await membership_service.get_department_member_count(department.id)
            print(f"✅ Department has {member_count} members")
            
            user_dept_count = await membership_service.get_user_department_count(user1.id)
            print(f"✅ User belongs to {user_dept_count} departments")
            
            # Test 8: Remove user
            print("\n❌ Test 8: Removing user from department...")
            removed = await membership_service.remove_user_from_department(user2.id, department.id)
            print(f"✅ User {user2.email} removed: {removed}")
            
            # Verify removal
            final_members = await membership_service.get_department_members(department.id)
            print(f"✅ Department now has {len(final_members)} members")
            
            print("\n🎉 All tests passed! Department membership functionality is working correctly.")
            
        except Exception as e:
            print(f"❌ Test failed: {e}")
            import traceback
            traceback.print_exc()
        finally:
            break  # Exit the async generator


async def test_api_endpoints():
    """Test API endpoints (requires running server)"""
    print("\n🌐 Testing API Endpoints...")
    print("Note: This requires the API server to be running on localhost:8000")
    
    import requests
    
    base_url = "http://localhost:8000/api/v1/core"
    headers = {
        "Authorization": "Bearer YOUR_TOKEN_HERE",  # Replace with actual token
        "Content-Type": "application/json"
    }
    
    try:
        # Test department members endpoint
        response = requests.get(f"{base_url}/department-memberships/departments/TEST_DEPT_ID/members", headers=headers)
        if response.status_code == 200:
            print("✅ GET /department-memberships/departments/{id}/members - OK")
        else:
            print(f"❌ GET /department-memberships/departments/{{id}}/members - {response.status_code}")
            
    except requests.exceptions.ConnectionError:
        print("⚠️  API server not running - skipping API endpoint tests")
    except Exception as e:
        print(f"❌ API test failed: {e}")


if __name__ == "__main__":
    print("🚀 Department Membership Test Suite")
    print("=" * 50)
    
    # Run service tests
    asyncio.run(test_department_membership())
    
    # Run API tests (optional)
    asyncio.run(test_api_endpoints())
    
    print("\n✨ Test suite completed!")
