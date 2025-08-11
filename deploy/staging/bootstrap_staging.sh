#!/bin/bash
#
# Bootstrap script for staging environment on Digital Ocean
# This script runs after the database is initialized
#

set -e  # Exit on error

echo "================================================"
echo "🚀 Starting Staging Bootstrap"
echo "================================================"

# Load environment variables
if [ -f /app/.env ]; then
    export $(grep -v '^#' /app/.env | xargs)
fi

# Default to staging database URL if not set
if [ -z "$DATABASE_URL" ]; then
    # For Digital Ocean managed database, this would be something like:
    # DATABASE_URL="postgresql://doadmin:password@db-postgresql-nyc3-12345.b.db.ondigitalocean.com:25060/synteraiq_staging?sslmode=require"
    echo "❌ DATABASE_URL not set. Please configure in App Platform environment variables."
    exit 1
fi

# Convert to async URL for the Python script
export ASYNC_DATABASE_URL="${DATABASE_URL/postgresql:/postgresql+asyncpg:}"

# Run the bootstrap Python script
python3 -c "
import asyncio
import os
from uuid import uuid4
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select

# Import entities
from core_platform.entities.core import (
    Account, AccountType, AccountStatus,
    User, UserStatus,
    Role, UserRole,
    Workspace, WorkspaceType
)
from core_platform.auth import hash_password

async def bootstrap_staging():
    # Use environment variable for database URL
    DATABASE_URL = os.getenv('ASYNC_DATABASE_URL')
    if not DATABASE_URL:
        raise Exception('ASYNC_DATABASE_URL not configured')
    
    # For Digital Ocean, we need SSL but asyncpg handles it differently
    # Remove sslmode parameter if it exists as asyncpg doesn't support it
    import urllib.parse
    parsed_url = urllib.parse.urlparse(DATABASE_URL)
    query_params = urllib.parse.parse_qs(parsed_url.query)
    
    # Remove sslmode if present since asyncpg handles SSL differently
    if 'sslmode' in query_params:
        del query_params['sslmode']
    
    # Rebuild URL without sslmode
    new_query = urllib.parse.urlencode(query_params, doseq=True)
    DATABASE_URL = urllib.parse.urlunparse((
        parsed_url.scheme,
        parsed_url.netloc,
        parsed_url.path,
        parsed_url.params,
        new_query,
        parsed_url.fragment
    ))
    
    engine = create_async_engine(DATABASE_URL, echo=True)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    async with async_session() as session:
        print('Checking for existing staging data...')
        
        # Check if staging account exists
        stmt = select(Account).where(Account.slug == 'staging-corp')
        result = await session.execute(stmt)
        account = result.scalar_one_or_none()
        
        if account:
            print('✅ Staging account already exists')
            account_id = account.id
        else:
            # Create staging account
            print('Creating staging account...')
            account = Account(
                id=uuid4(),
                name='Staging Corporation',
                slug='staging-corp',
                display_name='Staging Corp',
                type=AccountType.BUSINESS,
                status=AccountStatus.ACTIVE,
                country='USA',
                timezone='UTC',
                currency='USD',
                primary_email='staging@synteraiq.com',
                settings={
                    'timezone': 'UTC',
                    'language': 'en',
                    'currency': 'USD',
                    'environment': 'staging'
                },
                metadata={
                    'environment': 'staging',
                    'created_by': 'bootstrap_script'
                }
            )
            session.add(account)
            await session.flush()
            account_id = account.id
            print(f'✅ Created staging account: {account_id}')
        
        # Create staging test user
        stmt = select(User).where(User.email == 'staging@synteraiq.com')
        result = await session.execute(stmt)
        user = result.scalar_one_or_none()
        
        if not user:
            print('Creating staging test user...')
            # Use environment variable for password or generate secure one
            staging_password = os.getenv('STAGING_TEST_PASSWORD', 'Staging@2024!')
            
            user = User(
                id=uuid4(),
                email='staging@synteraiq.com',
                username='staginguser',
                first_name='Staging',
                last_name='User',
                display_name='Staging Test User',
                password_hash=hash_password(staging_password),
                status=UserStatus.ACTIVE,
                email_verified=True,
                account_id=account_id
            )
            session.add(user)
            await session.flush()
            
            # Create role
            role = Role(
                id=uuid4(),
                name='Staging Admin',
                display_name='Staging Administrator',
                account_id=account_id,
                permissions=['*'],
                is_active=True
            )
            session.add(role)
            await session.flush()
            
            # Link user to role
            user_role = UserRole(
                id=uuid4(),
                user_id=user.id,
                role_id=role.id,
                account_id=account_id,
                scope='account',
                is_active=True
            )
            session.add(user_role)
            print(f'✅ Created staging user: {user.email}')
        
        # Create default workspace
        stmt = select(Workspace).where(
            Workspace.account_id == account_id,
            Workspace.slug == 'staging-default'
        )
        result = await session.execute(stmt)
        workspace = result.scalar_one_or_none()
        
        if not workspace:
            print('Creating staging workspace...')
            workspace = Workspace(
                id=uuid4(),
                account_id=account_id,
                name='Staging Workspace',
                slug='staging-default',
                type=WorkspaceType.DEPARTMENT,
                description='Default workspace for staging environment'
            )
            session.add(workspace)
            print('✅ Created staging workspace')
        
        await session.commit()
        print('✅ Staging bootstrap completed!')
    
    await engine.dispose()

# Run the bootstrap
asyncio.run(bootstrap_staging())
"

echo "================================================"
echo "✅ Staging Bootstrap Complete"
echo "================================================"