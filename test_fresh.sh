#!/bin/bash
set -e

echo "🧪 Testing Fresh Setup..."
echo "========================"

# 1. Clean everything
echo "1️⃣ Cleaning up..."
docker compose down -v 2>/dev/null || true

# 2. Start services
echo "2️⃣ Starting PostgreSQL..."
docker compose up -d postgres
until docker compose exec -T postgres pg_isready -U postgres; do
  sleep 1
done

# 3. Create database
echo "3️⃣ Creating database..."
docker compose exec -T postgres createdb -U postgres synteraiq_engine

# 4. Run migrations
echo "4️⃣ Running migrations..."
./venv/bin/alembic upgrade head

# 5. Verify tables
echo "5️⃣ Verifying tables..."
TABLE_COUNT=$(docker compose exec -T postgres psql -U postgres -d synteraiq_engine -t -c "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = 'public' AND table_name != 'alembic_version';" | tr -d ' ')

if [ "$TABLE_COUNT" -eq "15" ]; then
  echo "✅ SUCCESS: All $TABLE_COUNT tables created!"
  docker compose exec -T postgres psql -U postgres -d synteraiq_engine -c "\dt" | grep -E "(accounts|users|workspaces|roles|permissions|workflow|capex|aop)"
else
  echo "❌ FAILED: Expected 15 tables, found $TABLE_COUNT"
  exit 1
fi

echo ""
echo "🎉 Fresh setup test PASSED!"
echo "You can now run: task dev"