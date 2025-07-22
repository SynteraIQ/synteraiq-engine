#!/bin/bash

# Synteraiq Engine - Test Data Initialization Script
# This script initializes the database with test data

set -e

echo "🧪 Initializing Test Data..."
echo "============================"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

print_status() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Activate virtual environment
source venv/bin/activate

# Initialize database with test data
print_status "Creating database tables..."
./venv/bin/python -c "
import sys
sys.path.append('.')
from apps.api.db.init_db import init_db
init_db()
print('Database tables created successfully')
"

print_status "Inserting test data..."
./venv/bin/python -c "
import sys
sys.path.append('.')
from apps.api.db.database import SessionLocal
from apps.api.models.account import Account, AccountStatus
from apps.api.models.user import User
from apps.api.models.organization import Organization
from apps.api.models.user_group import UserGroup
from apps.api.models.enums import UserRole
import uuid

db = SessionLocal()

try:
    # Create test account
    test_account = Account(
        id=uuid.uuid4(),
        name='Test Account',
        slug='test-account',
        status=AccountStatus.ACTIVE,
        description='Test account for development'
    )
    db.add(test_account)
    db.commit()
    db.refresh(test_account)
    print(f'Created test account: {test_account.name}')

    # Create test organization
    test_org = Organization(
        id=uuid.uuid4(),
        name='Test Organization',
        slug='test-org',
        account_id=test_account.id,
        description='Test organization for development'
    )
    db.add(test_org)
    db.commit()
    db.refresh(test_org)
    print(f'Created test organization: {test_org.name}')

    # Create test user
    test_user = User(
        id=uuid.uuid4(),
        email='test@example.com',
        first_name='Test',
        last_name='User',
        account_id=test_account.id,
        organization_id=test_org.id,
        is_verified=True,
        is_active=True
    )
    db.add(test_user)
    db.commit()
    db.refresh(test_user)
    print(f'Created test user: {test_user.email}')

    # Create user role
    from apps.api.models.user import UserRole
    user_role = UserRole(
        user_id=test_user.id,
        account_id=test_account.id,
        role=UserRole.SUPER_ADMIN
    )
    db.add(user_role)
    db.commit()
    print(f'Created user role: {user_role.role.value}')

    print('Test data inserted successfully')

except Exception as e:
    print(f'Error inserting test data: {e}')
    db.rollback()
    raise
finally:
    db.close()
"

print_success "Test data initialization completed!"
echo ""
echo "Test Account Details:"
echo "  - Email: test@example.com"
echo "  - Account: Test Account"
echo "  - Organization: Test Organization"
echo "  - Role: Super Admin"
echo ""
echo "You can now start the backend server with: ./scripts/start_backend.sh"
