#!/bin/bash

# Synteraiq Engine - Quick Test User Initialization Script
# This script adds a quick test user for development

set -e

# Change to project root directory
cd "$(dirname "$0")/../.."

echo "🧪 Adding Quick Test User..."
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

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

print_status "Adding quick test user to existing database..."

./venv/bin/python -c "
import sys
sys.path.append('.')
from sqlalchemy.orm import Session
from api.db.database import SessionLocal
from api.entities.core.account import Account
from api.entities.core.user import User, UserRoleAssignment
from api.entities.core.organization import Organization
from api.entities.core.enums import UserRole
from api.framework.auth.auth import get_password_hash
import uuid

db = SessionLocal()

try:
    # Find existing account and organization
    account = db.query(Account).first()
    if not account:
        print('❌ No account found. Please run init_db_demo.py first.')
        sys.exit(1)
    
    organization = db.query(Organization).filter_by(account_id=account.id).first()
    if not organization:
        print('❌ No organization found. Please run init_db_demo.py first.')
        sys.exit(1)
    
    # Check if test user already exists
    existing_user = db.query(User).filter_by(email='test@example.com').first()
    if existing_user:
        print('⚠️  Test user already exists, updating...')
        existing_user.password_hash = get_password_hash('test123')
        existing_user.first_name = 'Test'
        existing_user.last_name = 'User'
        existing_user.is_active = True
        existing_user.is_verified = True
        db.commit()
        print('✅ Test user updated successfully')
    else:
        # Create quick test user
        test_user = User(
            id=uuid.uuid4(),
            email='test@example.com',
            first_name='Test',
            last_name='User',
            account_id=account.id,
            organization_id=organization.id,
            is_verified=True,
            is_active=True,
            password_hash=get_password_hash('test123')
        )
        db.add(test_user)
        db.flush()
        
        # Create user role
        user_role = UserRoleAssignment(
            id=uuid.uuid4(),
            user_id=test_user.id,
            account_id=account.id,
            organization_id=organization.id,
            role=UserRole.USER
        )
        db.add(user_role)
        db.commit()
        print('✅ Test user created successfully')
    
    print(f'')
    print(f'Quick Test User Details:')
    print(f'  - Email: test@example.com')
    print(f'  - Password: test123')
    print(f'  - Account: {account.name}')
    print(f'  - Organization: {organization.name}')
    print(f'  - Role: User')

except Exception as e:
    print(f'❌ Error adding test user: {e}')
    db.rollback()
    raise
finally:
    db.close()
"

if [ $? -eq 0 ]; then
    print_success "Quick test user added successfully!"
    echo ""
    echo "You can now login with:"
    echo "  - Email: test@example.com"
    echo "  - Password: test123"
else
    print_error "Failed to add quick test user"
    exit 1
fi