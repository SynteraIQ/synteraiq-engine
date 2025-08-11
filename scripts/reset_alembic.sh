#!/bin/bash

# Script to reset Alembic migrations for a fresh database

echo "🔄 Resetting Alembic migrations..."

# Drop all enum types that might exist
echo "📦 Dropping any existing enum types..."
psql -U postgres -d synteraiq_engine -c "
DROP TYPE IF EXISTS proposalstatus CASCADE;
DROP TYPE IF EXISTS proposalcategory CASCADE;
DROP TYPE IF EXISTS projectstatus CASCADE;
DROP TYPE IF EXISTS projectpriority CASCADE;
DROP TYPE IF EXISTS projectnature CASCADE;
DROP TYPE IF EXISTS projecttype CASCADE;
DROP TYPE IF EXISTS workspacetype CASCADE;
DROP TYPE IF EXISTS accountstatus CASCADE;
DROP TYPE IF EXISTS accounttype CASCADE;
" 2>/dev/null || true

# Clear alembic version table
echo "🗑️ Clearing alembic version history..."
psql -U postgres -d synteraiq_engine -c "TRUNCATE TABLE alembic_version;" 2>/dev/null || true

# Or if alembic_version doesn't exist yet
psql -U postgres -d synteraiq_engine -c "
CREATE TABLE IF NOT EXISTS alembic_version (
    version_num VARCHAR(32) NOT NULL, 
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);" 2>/dev/null || true

echo "✅ Alembic reset complete!"
echo ""
echo "You can now run migrations with:"
echo "  ./venv/bin/alembic upgrade head"
echo "  OR"
echo "  task db:init"