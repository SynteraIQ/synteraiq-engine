#!/usr/bin/env python3
"""
Migration script to create Region and Workspace tables
This script adds the new hierarchy: Organization -> Region -> Assistant -> Workspace
"""

import asyncio
import sys
import os
from pathlib import Path

# Add the project root to the Python path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from apps.api.db.database import DATABASE_URL
from apps.api.models import Base


async def create_region_workspace_tables():
    """Create the new region and workspace tables"""
    
    # Get database URL
    database_url = DATABASE_URL
    engine = create_engine(database_url)
    
    print("🔧 Creating Region and Workspace tables...")
    
    # SQL statements to create the new tables
    create_tables_sql = """
    -- Create regions table
    CREATE TABLE IF NOT EXISTS regions (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        account_id UUID NOT NULL,
        organization_id UUID NOT NULL,
        name VARCHAR(255) NOT NULL,
        code VARCHAR(50) NOT NULL UNIQUE,
        description TEXT,
        region_type VARCHAR(50) NOT NULL DEFAULT 'geographic',
        status VARCHAR(50) NOT NULL DEFAULT 'active',
        country VARCHAR(100),
        state_province VARCHAR(100),
        city VARCHAR(100),
        timezone VARCHAR(50) DEFAULT 'UTC',
        department_name VARCHAR(100),
        business_unit VARCHAR(100),
        is_default BOOLEAN DEFAULT FALSE,
        max_assistants INTEGER,
        max_users INTEGER,
        max_storage_gb INTEGER,
        settings JSONB,
        metadata JSONB,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    -- Create region_members table
    CREATE TABLE IF NOT EXISTS region_members (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        account_id UUID NOT NULL,
        organization_id UUID NOT NULL,
        region_id UUID NOT NULL REFERENCES regions(id) ON DELETE CASCADE,
        user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        role VARCHAR(50) NOT NULL DEFAULT 'member',
        permissions JSONB,
        is_active BOOLEAN DEFAULT TRUE,
        joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(region_id, user_id)
    );

    -- Create workspaces table
    CREATE TABLE IF NOT EXISTS workspaces (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        account_id UUID NOT NULL,
        organization_id UUID NOT NULL,
        name VARCHAR(255) NOT NULL,
        description TEXT,
        slug VARCHAR(100) NOT NULL UNIQUE,
        workspace_type VARCHAR(50) NOT NULL DEFAULT 'personal',
        tier VARCHAR(50) NOT NULL DEFAULT 'free',
        status VARCHAR(50) NOT NULL DEFAULT 'active',
        region_id UUID NOT NULL REFERENCES regions(id) ON DELETE CASCADE,
        owner_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        is_default BOOLEAN DEFAULT FALSE,
        is_public BOOLEAN DEFAULT FALSE,
        max_members INTEGER,
        max_projects INTEGER,
        max_storage_gb INTEGER,
        max_uploads_per_month INTEGER,
        current_storage_gb DECIMAL(10,2) DEFAULT 0.0,
        current_projects_count INTEGER DEFAULT 0,
        current_members_count INTEGER DEFAULT 1,
        uploads_this_month INTEGER DEFAULT 0,
        settings JSONB,
        metadata JSONB,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    -- Create workspace_members table
    CREATE TABLE IF NOT EXISTS workspace_members (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        account_id UUID NOT NULL,
        organization_id UUID NOT NULL,
        workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
        user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        role VARCHAR(50) NOT NULL DEFAULT 'member',
        permissions JSONB,
        is_active BOOLEAN DEFAULT TRUE,
        is_default BOOLEAN DEFAULT FALSE,
        joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(workspace_id, user_id)
    );
    """
    
    # Add foreign key columns to existing tables
    alter_tables_sql = """
    -- Add region_id to assistants table
    ALTER TABLE assistants ADD COLUMN IF NOT EXISTS region_id UUID REFERENCES regions(id);
    
    -- Add default_region_id and default_workspace_id to users table
    ALTER TABLE users ADD COLUMN IF NOT EXISTS default_region_id UUID REFERENCES regions(id);
    ALTER TABLE users ADD COLUMN IF NOT EXISTS default_workspace_id UUID REFERENCES workspaces(id);
    
    -- Add workspace_id to file_uploads table
    ALTER TABLE file_uploads ADD COLUMN IF NOT EXISTS workspace_id UUID REFERENCES workspaces(id);
    """
    
    # Create indexes
    create_indexes_sql = """
    -- Indexes for regions table
    CREATE INDEX IF NOT EXISTS idx_regions_account_id ON regions(account_id);
    CREATE INDEX IF NOT EXISTS idx_regions_organization_id ON regions(organization_id);
    CREATE INDEX IF NOT EXISTS idx_regions_type ON regions(region_type);
    CREATE INDEX IF NOT EXISTS idx_regions_status ON regions(status);
    CREATE INDEX IF NOT EXISTS idx_regions_code ON regions(code);
    CREATE INDEX IF NOT EXISTS idx_regions_created_at ON regions(created_at);
    
    -- Indexes for region_members table
    CREATE INDEX IF NOT EXISTS idx_region_members_region_id ON region_members(region_id);
    CREATE INDEX IF NOT EXISTS idx_region_members_user_id ON region_members(user_id);
    CREATE INDEX IF NOT EXISTS idx_region_members_role ON region_members(role);
    CREATE INDEX IF NOT EXISTS idx_region_members_active ON region_members(is_active);
    
    -- Indexes for workspaces table
    CREATE INDEX IF NOT EXISTS idx_workspaces_account_id ON workspaces(account_id);
    CREATE INDEX IF NOT EXISTS idx_workspaces_organization_id ON workspaces(organization_id);
    CREATE INDEX IF NOT EXISTS idx_workspaces_region_id ON workspaces(region_id);
    CREATE INDEX IF NOT EXISTS idx_workspaces_owner_id ON workspaces(owner_id);
    CREATE INDEX IF NOT EXISTS idx_workspaces_type ON workspaces(workspace_type);
    CREATE INDEX IF NOT EXISTS idx_workspaces_tier ON workspaces(tier);
    CREATE INDEX IF NOT EXISTS idx_workspaces_status ON workspaces(status);
    CREATE INDEX IF NOT EXISTS idx_workspaces_slug ON workspaces(slug);
    CREATE INDEX IF NOT EXISTS idx_workspaces_created_at ON workspaces(created_at);
    
    -- Indexes for workspace_members table
    CREATE INDEX IF NOT EXISTS idx_workspace_members_workspace_id ON workspace_members(workspace_id);
    CREATE INDEX IF NOT EXISTS idx_workspace_members_user_id ON workspace_members(user_id);
    CREATE INDEX IF NOT EXISTS idx_workspace_members_role ON workspace_members(role);
    CREATE INDEX IF NOT EXISTS idx_workspace_members_active ON workspace_members(is_active);
    
    -- Indexes for existing tables with new foreign keys
    CREATE INDEX IF NOT EXISTS idx_assistants_region_id ON assistants(region_id);
    CREATE INDEX IF NOT EXISTS idx_users_default_region_id ON users(default_region_id);
    CREATE INDEX IF NOT EXISTS idx_users_default_workspace_id ON users(default_workspace_id);
    CREATE INDEX IF NOT EXISTS idx_file_uploads_workspace_id ON file_uploads(workspace_id);
    """
    
    try:
        with engine.connect() as conn:
            # Create tables
            print("📋 Creating tables...")
            conn.execute(text(create_tables_sql))
            conn.commit()
            
            # Alter existing tables
            print("🔧 Adding foreign key columns to existing tables...")
            conn.execute(text(alter_tables_sql))
            conn.commit()
            
            # Create indexes
            print("📊 Creating indexes...")
            conn.execute(text(create_indexes_sql))
            conn.commit()
            
        print("✅ Region and Workspace tables created successfully!")
        
        # Create default data
        await create_default_data(engine)
        
    except Exception as e:
        print(f"❌ Error creating tables: {e}")
        raise


async def create_default_data(engine):
    """Create default regions and workspaces for existing organizations"""
    
    print("🌱 Creating default data...")
    
    # SQL to create default data
    default_data_sql = """
    -- Create default regions for existing organizations
    INSERT INTO regions (account_id, organization_id, name, code, description, region_type, is_default)
    SELECT DISTINCT 
        account_id, 
        organization_id, 
        'Default Region' as name,
        'DEFAULT' as code,
        'Default region for the organization' as description,
        'geographic' as region_type,
        TRUE as is_default
    FROM users 
    WHERE account_id IS NOT NULL AND organization_id IS NOT NULL
    ON CONFLICT (code) DO NOTHING;
    
    -- Create default workspaces for existing users
    INSERT INTO workspaces (account_id, organization_id, name, description, slug, workspace_type, tier, region_id, owner_id, is_default)
    SELECT DISTINCT 
        u.account_id,
        u.organization_id,
        'My Workspace' as name,
        'Default personal workspace' as description,
        'workspace-' || u.id::text as slug,
        'personal' as workspace_type,
        'free' as tier,
        r.id as region_id,
        u.id as owner_id,
        TRUE as is_default
    FROM users u
    JOIN regions r ON r.account_id = u.account_id AND r.organization_id = u.organization_id AND r.is_default = TRUE
    WHERE u.account_id IS NOT NULL AND u.organization_id IS NOT NULL
    ON CONFLICT (slug) DO NOTHING;
    
    -- Add users to their default workspaces
    INSERT INTO workspace_members (account_id, organization_id, workspace_id, user_id, role, is_active, is_default)
    SELECT 
        u.account_id,
        u.organization_id,
        w.id as workspace_id,
        u.id as user_id,
        'owner' as role,
        TRUE as is_active,
        TRUE as is_default
    FROM users u
    JOIN workspaces w ON w.owner_id = u.id
    WHERE u.account_id IS NOT NULL AND u.organization_id IS NOT NULL
    ON CONFLICT (workspace_id, user_id) DO NOTHING;
    
    -- Update users with default region and workspace
    UPDATE users 
    SET default_region_id = r.id,
        default_workspace_id = w.id
    FROM regions r, workspaces w
    WHERE users.account_id = r.account_id 
      AND users.organization_id = r.organization_id
      AND r.is_default = TRUE
      AND w.owner_id = users.id
      AND w.is_default = TRUE;
    """
    
    try:
        with engine.connect() as conn:
            conn.execute(text(default_data_sql))
            conn.commit()
        print("✅ Default data created successfully!")
        
    except Exception as e:
        print(f"⚠️  Warning: Error creating default data: {e}")
        print("   This is normal if no existing data is found.")


if __name__ == "__main__":
    print("🚀 Starting Region and Workspace migration...")
    asyncio.run(create_region_workspace_tables())
    print("🎉 Migration completed!") 