#!/bin/bash

# Non-interactive database reset for MVP
# Use with caution - this will drop and recreate the database!

echo "🗄️  MVP Database Reset"
echo "====================="
echo ""

# Stop all services first
echo "1️⃣  Stopping services..."
task down 2>/dev/null || true

# Start PostgreSQL
echo "2️⃣  Starting PostgreSQL..."
docker compose up -d postgres

# Wait for PostgreSQL
echo "   Waiting for PostgreSQL to be ready..."
sleep 3

# Drop and recreate database
echo "3️⃣  Dropping existing database..."
docker compose exec -T postgres psql -U postgres -d postgres -c "DROP DATABASE IF EXISTS synteraiq_engine;" 2>/dev/null || true

echo "4️⃣  Creating fresh database..."
docker compose exec -T postgres psql -U postgres -d postgres -c "CREATE DATABASE synteraiq_engine;"

# Run the single MVP migration
echo "5️⃣  Running MVP migration..."
export DATABASE_URL="postgresql://postgres:postgres@localhost:5432/synteraiq_engine"
./venv/bin/alembic upgrade head

echo ""
echo "✅ MVP database setup complete!"
echo ""
echo "Database: synteraiq_engine"
echo "Test credentials:"
echo "  Email: test@example.com"
echo "  Password: Test@123"
echo ""
echo "Run 'task dev' to start the application"