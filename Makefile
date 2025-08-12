.PHONY: validate check-migrations test-migrations fresh-test help

help:
	@echo "Migration Validation Commands:"
	@echo "  make validate        - Validate entity-migration alignment"
	@echo "  make check-migrations - Check migration chain integrity"
	@echo "  make test-migrations - Test migrations (up and down)"
	@echo "  make fresh-test      - Full fresh setup and validation"

validate:
	@echo "🔍 Checking for entity-database drift..."
	@./venv/bin/python scripts/db/check_alembic_drift.py

check-migrations:
	@echo "🔗 Checking migration chain..."
	@./venv/bin/alembic history
	@echo ""
	@echo "📍 Current version:"
	@./venv/bin/alembic current
	@echo ""
	@echo "🎯 Target (head):"
	@./venv/bin/alembic heads

test-migrations:
	@echo "🧪 Testing migrations..."
	@echo "1. Dropping database..."
	@docker compose exec -T postgres dropdb -U postgres --if-exists test_migrations
	@docker compose exec -T postgres createdb -U postgres test_migrations
	@echo "2. Running migrations up..."
	@DATABASE_URL=postgresql://postgres:postgres@localhost:5432/test_migrations ./venv/bin/alembic upgrade head
	@echo "3. Running migrations down..."
	@DATABASE_URL=postgresql://postgres:postgres@localhost:5432/test_migrations ./venv/bin/alembic downgrade base
	@echo "4. Cleaning up..."
	@docker compose exec -T postgres dropdb -U postgres test_migrations
	@echo "✅ Migration tests passed!"

fresh-test:
	@echo "🚀 Running fresh setup test..."
	@./test_fresh.sh
	@echo ""
	@echo "🔍 Checking for drift..."
	@./venv/bin/python scripts/db/check_alembic_drift.py
	@echo "✅ Fresh test complete!"

check-drift:
	@echo "🔍 Checking entity-database drift..."
	@./venv/bin/python scripts/db/check_alembic_drift.py --strict