#!/bin/bash

# Script to drop all tables from local PostgreSQL database
# This will remove ALL data but keep the database itself

echo "🗑️  Drop All Tables from Local Database"
echo "========================================"
echo ""

# Database configuration
DB_NAME="synteraiq_engine"
DB_USER="postgres"
DB_HOST="localhost"
DB_PORT="5432"

echo "⚠️  WARNING: This will DROP ALL TABLES from the database!"
echo "   Database: $DB_NAME"
echo "   Host: $DB_HOST"
echo ""
read -p "Are you sure you want to continue? (yes/no): " -r
echo ""

if [[ ! $REPLY =~ ^[Yy]es$ ]]; then
    echo "❌ Aborted. No tables were dropped."
    exit 1
fi

echo "1️⃣  Connecting to database..."

# Check if we're using Docker or local PostgreSQL
if docker compose ps postgres 2>/dev/null | grep -q "Up"; then
    echo "   Using Docker PostgreSQL"
    
    # Drop all tables using CASCADE
    echo "2️⃣  Dropping all tables..."
    docker compose exec -T postgres psql -U postgres -d $DB_NAME -c "
        DO \$\$ 
        DECLARE
            r RECORD;
        BEGIN
            -- Drop all tables in public schema
            FOR r IN (SELECT tablename FROM pg_tables WHERE schemaname = 'public') 
            LOOP
                EXECUTE 'DROP TABLE IF EXISTS public.' || quote_ident(r.tablename) || ' CASCADE';
                RAISE NOTICE 'Dropped table: %', r.tablename;
            END LOOP;
        END \$\$;
    "
    
    # Drop all enum types
    echo "3️⃣  Dropping all enum types..."
    docker compose exec -T postgres psql -U postgres -d $DB_NAME -c "
        DO \$\$ 
        DECLARE
            r RECORD;
        BEGIN
            -- Drop all enum types
            FOR r IN (SELECT typname FROM pg_type WHERE typtype = 'e' AND typnamespace = (SELECT oid FROM pg_namespace WHERE nspname = 'public'))
            LOOP
                EXECUTE 'DROP TYPE IF EXISTS ' || quote_ident(r.typname) || ' CASCADE';
                RAISE NOTICE 'Dropped type: %', r.typname;
            END LOOP;
        END \$\$;
    "
    
    # Drop alembic_version table specifically if it exists
    echo "4️⃣  Dropping alembic version table..."
    docker compose exec -T postgres psql -U postgres -d $DB_NAME -c "DROP TABLE IF EXISTS alembic_version CASCADE;"
    
else
    echo "   Using local PostgreSQL"
    
    # Drop all tables using CASCADE
    echo "2️⃣  Dropping all tables..."
    psql -U $DB_USER -h $DB_HOST -p $DB_PORT -d $DB_NAME -c "
        DO \$\$ 
        DECLARE
            r RECORD;
        BEGIN
            -- Drop all tables in public schema
            FOR r IN (SELECT tablename FROM pg_tables WHERE schemaname = 'public') 
            LOOP
                EXECUTE 'DROP TABLE IF EXISTS public.' || quote_ident(r.tablename) || ' CASCADE';
                RAISE NOTICE 'Dropped table: %', r.tablename;
            END LOOP;
        END \$\$;
    "
    
    # Drop all enum types
    echo "3️⃣  Dropping all enum types..."
    psql -U $DB_USER -h $DB_HOST -p $DB_PORT -d $DB_NAME -c "
        DO \$\$ 
        DECLARE
            r RECORD;
        BEGIN
            -- Drop all enum types
            FOR r IN (SELECT typname FROM pg_type WHERE typtype = 'e' AND typnamespace = (SELECT oid FROM pg_namespace WHERE nspname = 'public'))
            LOOP
                EXECUTE 'DROP TYPE IF EXISTS ' || quote_ident(r.typname) || ' CASCADE';
                RAISE NOTICE 'Dropped type: %', r.typname;
            END LOOP;
        END \$\$;
    "
    
    # Drop alembic_version table specifically if it exists
    echo "4️⃣  Dropping alembic version table..."
    psql -U $DB_USER -h $DB_HOST -p $DB_PORT -d $DB_NAME -c "DROP TABLE IF EXISTS alembic_version CASCADE;"
fi

echo ""
echo "✅ All tables have been dropped!"
echo ""
echo "The database '$DB_NAME' is now empty."
echo ""
echo "Next steps:"
echo "  1. Run 'task db:init' to recreate tables with migrations"
echo "  2. OR run 'task dev' to start fresh (auto-creates tables)"
echo ""