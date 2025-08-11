#!/bin/bash

# Script to completely recreate the database for MVP
# This is the simplest approach for a fresh staging environment

echo "🗄️  Fresh Database Setup for MVP"
echo "================================"

# Database configuration
DB_NAME="synteraiq_engine"
DB_USER="postgres"
DB_HOST="localhost"

echo ""
echo "⚠️  WARNING: This will completely DROP and RECREATE the database!"
echo "   Database: $DB_NAME"
echo ""
read -p "Are you sure you want to continue? (yes/no): " -r
echo ""

if [[ ! $REPLY =~ ^[Yy]es$ ]]; then
    echo "❌ Aborted. Database was not modified."
    exit 1
fi

echo "1️⃣  Terminating existing connections..."
psql -U $DB_USER -h $DB_HOST -d postgres -c "
    SELECT pg_terminate_backend(pid) 
    FROM pg_stat_activity 
    WHERE datname = '$DB_NAME' AND pid <> pg_backend_pid();
" 2>/dev/null || true

echo "2️⃣  Dropping existing database..."
psql -U $DB_USER -h $DB_HOST -d postgres -c "DROP DATABASE IF EXISTS $DB_NAME;" || {
    echo "❌ Failed to drop database. It might be in use."
    echo "   Try stopping all services first: task down"
    exit 1
}

echo "3️⃣  Creating fresh database..."
psql -U $DB_USER -h $DB_HOST -d postgres -c "CREATE DATABASE $DB_NAME;" || {
    echo "❌ Failed to create database"
    exit 1
}

echo "4️⃣  Running Alembic migrations..."
cd /Users/sudha/GMR/CapEX/synteraiq-engine
./venv/bin/alembic upgrade head || {
    echo "❌ Migration failed"
    exit 1
}

echo ""
echo "✅ Fresh database setup complete!"
echo ""
echo "Next steps:"
echo "  1. Start the services: task dev"
echo "  2. The MVP test data will be automatically inserted"
echo ""
echo "Test account credentials:"
echo "  Email: test@example.com"
echo "  Password: Test@123"