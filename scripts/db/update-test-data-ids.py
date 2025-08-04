#!/usr/bin/env python
"""
Update existing test data to use specific IDs that match the mock token
This ensures that AOP uploads will work correctly with mock authentication
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from api.db.database import SessionLocal
from api.entities.account import Account
from api.entities.organization import Organization
from api.entities.user import User
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def update_test_data_ids():
    """Update existing test data to use specific IDs matching mock token"""
    db = SessionLocal()
    
    try:
        # Use the exact IDs from the mock token (now valid UUIDs)
        MOCK_ACCOUNT_ID = '00000000-0000-0000-0000-000000000001'
        MOCK_ORG_ID = '00000000-0000-0000-0000-000000000002'
        
        # Find the existing test account by slug
        test_account = db.query(Account).filter(Account.slug == 'test-account').first()
        if test_account:
            old_account_id = test_account.id
            logger.info(f"Found existing test account with ID: {old_account_id}")
            
            # Update the account ID
            test_account.id = MOCK_ACCOUNT_ID
            db.add(test_account)
            logger.info(f"Updated account ID to: {MOCK_ACCOUNT_ID}")
            
            # Update all related organizations
            orgs = db.query(Organization).filter(Organization.account_id == old_account_id).all()
            for org in orgs:
                org.account_id = MOCK_ACCOUNT_ID
                if org.slug == 'test-org':
                    old_org_id = org.id
                    org.id = MOCK_ORG_ID
                    logger.info(f"Updated organization ID from {old_org_id} to {MOCK_ORG_ID}")
                    
                    # Update all users in this organization
                    users = db.query(User).filter(User.organization_id == old_org_id).all()
                    for user in users:
                        user.organization_id = MOCK_ORG_ID
                        user.account_id = MOCK_ACCOUNT_ID
                        logger.info(f"Updated user {user.email} to use new IDs")
            
            # Update any users that might have the old account ID
            users = db.query(User).filter(User.account_id == old_account_id).all()
            for user in users:
                user.account_id = MOCK_ACCOUNT_ID
                logger.info(f"Updated user {user.email} account_id")
            
            db.commit()
            logger.info("✅ Successfully updated test data IDs!")
        else:
            logger.error("❌ Test account not found. Please run init-test-data.sh first.")
            return False
            
        print('\n✅ Test data IDs updated successfully!')
        print('\nUpdated Account Details:')
        print(f'  - Account ID: {MOCK_ACCOUNT_ID}')
        print(f'  - Organization ID: {MOCK_ORG_ID}')
        print(f'  - Email: test@example.com')
        print('\nThese IDs now match the mock token used in the frontend.')
        return True
        
    except Exception as e:
        logger.error(f'❌ Error updating test data IDs: {e}')
        db.rollback()
        return False
    finally:
        db.close()

if __name__ == '__main__':
    success = update_test_data_ids()
    sys.exit(0 if success else 1)