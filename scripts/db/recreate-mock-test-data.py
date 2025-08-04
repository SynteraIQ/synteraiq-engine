#!/usr/bin/env python
"""
Recreate test data with specific IDs that match the mock token
This ensures that AOP uploads will work correctly with mock authentication
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from api.db.database import SessionLocal
from api.entities.account import Account, AccountStatus
from api.entities.user import User, UserRole as UserRoleModel
from api.entities.organization import Organization
from api.entities.capex import AOPProject
from api.entities.enums import UserRole as UserRoleEnum
from passlib.hash import bcrypt
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def recreate_mock_test_data():
    """Recreate test data with specific IDs matching mock token"""
    db = SessionLocal()
    
    try:
        # Use the exact IDs from the mock token (now valid UUIDs)
        MOCK_ACCOUNT_ID = '00000000-0000-0000-0000-000000000001'
        MOCK_ORG_ID = '00000000-0000-0000-0000-000000000002'
        
        # First, delete any existing AOP projects for the test account
        logger.info("Cleaning up existing test data...")
        
        # Find and delete test organization's projects
        test_org = db.query(Organization).filter(Organization.slug == 'test-org').first()
        if test_org:
            db.query(AOPProject).filter(AOPProject.organization_id == test_org.id).delete()
            logger.info(f"Deleted AOP projects for organization {test_org.id}")
        
        # Delete user roles first (foreign key constraint)
        test_user = db.query(User).filter(User.email == 'test@example.com').first()
        if test_user:
            db.query(UserRoleModel).filter(UserRoleModel.user_id == test_user.id).delete()
            logger.info(f"Deleted user roles for user {test_user.id}")
        
        # Delete test users
        db.query(User).filter(User.email == 'test@example.com').delete()
        
        # Delete test organization
        db.query(Organization).filter(Organization.slug == 'test-org').delete()
        
        # Delete test account
        db.query(Account).filter(Account.slug == 'test-account').delete()
        
        db.commit()
        logger.info("Cleaned up existing test data")
        
        # Create new test account with specific ID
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
        logger.info(f'Created test account: {test_account.name} with ID: {MOCK_ACCOUNT_ID}')
        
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
        logger.info(f'Created test organization: {test_org.name} with ID: {MOCK_ORG_ID}')
        
        # Create test user
        test_user = User(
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
        logger.info(f'Created test user: {test_user.email}')
        
        # Create user role
        user_role = UserRoleModel(
            user_id=test_user.id,
            account_id=MOCK_ACCOUNT_ID,
            role=UserRoleEnum.SUPER_ADMIN
        )
        db.add(user_role)
        db.commit()
        logger.info(f'Created user role: {user_role.role.value}')
        
        print('\n✅ Mock test data recreated successfully!')
        print('\nTest Account Details:')
        print(f'  - Account ID: {MOCK_ACCOUNT_ID}')
        print(f'  - Organization ID: {MOCK_ORG_ID}')
        print(f'  - Email: test@example.com')
        print(f'  - Password: testpassword123')
        print('\nThese IDs match the mock token used in the frontend.')
        print('\nYou can now:')
        print('1. Reload the frontend')
        print('2. Upload an AOP file')
        print('3. The projects should be created successfully!')
        
        return True
        
    except Exception as e:
        logger.error(f'❌ Error recreating mock test data: {e}')
        db.rollback()
        return False
    finally:
        db.close()

if __name__ == '__main__':
    success = recreate_mock_test_data()
    sys.exit(0 if success else 1)