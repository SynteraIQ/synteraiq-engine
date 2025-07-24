#!/bin/bash

# Synteraiq Engine - Test Data Initialization Script
# This script initializes the database with test data

set -e

# Change to project root directory
cd "$(dirname "$0")/.."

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

# Drop and recreate all tables for a clean slate
print_status "Dropping and recreating all tables..."
./venv/bin/python -c "
import sys
sys.path.append('.')
# Import models to register them
from apps.api.models.account import Account, AccountSignupRequest, AccountAdmin, AccountInvitation
from apps.api.models.organization import Organization
from apps.api.models.user import User, UserRole as UserRoleModel
from apps.api.models.capex import AOPProject, CapExProposal, CapExApproval
from apps.api.models.assistant import Assistant, AssistantType
from apps.api.models.approval_workflow import ApprovalWorkflow
from apps.api.models.user_group import UserGroup
from apps.api.models.conversation import Conversation
from apps.api.models.file_upload import FileUpload
from apps.api.models.enums import *
from apps.api.db.database import drop_tables, create_tables
drop_tables()
create_tables()
print('Database tables dropped and recreated successfully')
"

print_status "Inserting test data..."
./venv/bin/python -c "
import sys
sys.path.append('.')
from apps.api.db.database import SessionLocal
from apps.api.models.account import Account, AccountStatus
from apps.api.models.user import User, UserRole as UserRoleModel
from apps.api.models.organization import Organization
from apps.api.models.user_group import UserGroup
from apps.api.models.enums import UserRole as UserRoleEnum
import uuid

db = SessionLocal()

try:
    # Create test account
    test_account = Account(
        id=uuid.uuid4(),
        name='Test Account',
        slug='test-account',
        status=AccountStatus.ACTIVE,
        description='Test account for development',
        email='admin@test-account.com'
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
    from passlib.hash import bcrypt
    test_user = User(
        id=uuid.uuid4(),
        email='test@example.com',
        first_name='Test',
        last_name='User',
        account_id=test_account.id,
        organization_id=test_org.id,
        is_verified=True,
        is_active=True,
        password_hash=bcrypt.hash('testpassword123')
    )
    db.add(test_user)
    db.commit()
    db.refresh(test_user)
    print(f'Created test user: {test_user.email}')

    # Create user role
    user_role = UserRoleModel(
        user_id=test_user.id,
        account_id=test_account.id,
        role=UserRoleEnum.SUPER_ADMIN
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
