#!/usr/bin/env python
"""
Initialize test data with specific IDs that match the mock token
This ensures that AOP uploads will work correctly with mock authentication
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from api.db.database import SessionLocal
from api.entities.account import Account, AccountStatus
from api.entities.user import User, UserRole as UserRoleModel
from api.entities.organization import Organization
from api.entities.user_group import UserGroup
from api.entities.enums import UserRole as UserRoleEnum
from passlib.hash import bcrypt
import uuid

def init_mock_test_data():
    """Initialize test data with specific IDs matching mock token"""
    db = SessionLocal()
    
    try:
        # Use the exact IDs from the mock token (now valid UUIDs)
        MOCK_ACCOUNT_ID = '00000000-0000-0000-0000-000000000001'
        MOCK_ORG_ID = '00000000-0000-0000-0000-000000000002'
        
        # Check if account already exists
        existing_account = db.query(Account).filter(Account.id == MOCK_ACCOUNT_ID).first()
        if existing_account:
            print(f"Account {MOCK_ACCOUNT_ID} already exists, skipping...")
        else:
            # Create test account with specific ID
            test_account = Account(
                id=MOCK_ACCOUNT_ID,
                name='Test Account',
                slug='test-account',
                status=AccountStatus.ACTIVE,
                description='Test account for development (mock token)',
                email='admin@test-account.com'
            )
            db.add(test_account)
            db.commit()
            print(f'Created test account: {test_account.name} with ID: {MOCK_ACCOUNT_ID}')
        
        # Check if organization already exists
        existing_org = db.query(Organization).filter(Organization.id == MOCK_ORG_ID).first()
        if existing_org:
            print(f"Organization {MOCK_ORG_ID} already exists, skipping...")
        else:
            # Create test organization with specific ID
            test_org = Organization(
                id=MOCK_ORG_ID,
                name='Test Organization',
                slug='test-org',
                account_id=MOCK_ACCOUNT_ID,
                description='Test organization for development (mock token)'
            )
            db.add(test_org)
            db.commit()
            print(f'Created test organization: {test_org.name} with ID: {MOCK_ORG_ID}')
        
        # Check if test user already exists
        existing_user = db.query(User).filter(User.email == 'test@example.com').first()
        if existing_user:
            print("Test user already exists, updating account/org IDs...")
            existing_user.account_id = MOCK_ACCOUNT_ID
            existing_user.organization_id = MOCK_ORG_ID
            db.commit()
            print(f'Updated test user: {existing_user.email}')
        else:
            # Create test user
            test_user = User(
                id=uuid.uuid4(),
                email='test@example.com',
                first_name='Test',
                last_name='User',
                account_id=MOCK_ACCOUNT_ID,
                organization_id=MOCK_ORG_ID,
                is_verified=True,
                is_active=True,
                password_hash=bcrypt.hash('testpassword123')
            )
            db.add(test_user)
            db.commit()
            print(f'Created test user: {test_user.email}')
            
            # Create user role
            user_role = UserRoleModel(
                user_id=test_user.id,
                account_id=MOCK_ACCOUNT_ID,
                role=UserRoleEnum.SUPER_ADMIN
            )
            db.add(user_role)
            db.commit()
            print(f'Created user role: {user_role.role.value}')
        
        print('\n✅ Mock test data initialized successfully!')
        print('\nTest Account Details:')
        print(f'  - Account ID: {MOCK_ACCOUNT_ID}')
        print(f'  - Organization ID: {MOCK_ORG_ID}')
        print(f'  - Email: test@example.com')
        print(f'  - Password: testpassword123')
        print('\nThese IDs match the mock token used in the frontend.')
        
    except Exception as e:
        print(f'❌ Error initializing mock test data: {e}')
        db.rollback()
        raise
    finally:
        db.close()

if __name__ == '__main__':
    init_mock_test_data()