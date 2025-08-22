#!/bin/bash

# Setup script for test database
# This creates a separate database for running tests

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}=== SynteraIQ Test Database Setup ===${NC}"
echo ""

# Database configuration
DB_HOST=${DB_HOST:-localhost}
DB_PORT=${DB_PORT:-5432}
DB_USER=${DB_USER:-postgres}
DB_PASSWORD=${DB_PASSWORD:-postgres}
TEST_DB_NAME=${TEST_DB_NAME:-synteraiq_test}

echo "Database configuration:"
echo "  Host: $DB_HOST"
echo "  Port: $DB_PORT"
echo "  User: $DB_USER"
echo "  Database: $TEST_DB_NAME"
echo ""

# Check if PostgreSQL is running
echo -e "${YELLOW}Checking PostgreSQL connection...${NC}"
if ! PGPASSWORD=$DB_PASSWORD psql -h $DB_HOST -p $DB_PORT -U $DB_USER -c '\q' 2>/dev/null; then
    echo -e "${RED}Error: Cannot connect to PostgreSQL${NC}"
    echo "Please ensure PostgreSQL is running and accessible"
    echo ""
    echo "To start PostgreSQL:"
    echo "  macOS: brew services start postgresql@15"
    echo "  Linux: sudo systemctl start postgresql"
    exit 1
fi
echo -e "${GREEN}✓ PostgreSQL is running${NC}"

# Check if test database exists
echo -e "${YELLOW}Checking if test database exists...${NC}"
if PGPASSWORD=$DB_PASSWORD psql -h $DB_HOST -p $DB_PORT -U $DB_USER -lqt | cut -d \| -f 1 | grep -qw $TEST_DB_NAME; then
    echo -e "${YELLOW}Test database '$TEST_DB_NAME' already exists${NC}"
    
    # Ask if user wants to recreate it
    read -p "Do you want to drop and recreate it? (y/N) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        echo -e "${YELLOW}Dropping existing database...${NC}"
        PGPASSWORD=$DB_PASSWORD psql -h $DB_HOST -p $DB_PORT -U $DB_USER -c "DROP DATABASE $TEST_DB_NAME;"
        echo -e "${GREEN}✓ Database dropped${NC}"
        
        echo -e "${YELLOW}Creating new test database...${NC}"
        PGPASSWORD=$DB_PASSWORD psql -h $DB_HOST -p $DB_PORT -U $DB_USER -c "CREATE DATABASE $TEST_DB_NAME;"
        echo -e "${GREEN}✓ Database created${NC}"
    fi
else
    echo -e "${YELLOW}Creating test database...${NC}"
    PGPASSWORD=$DB_PASSWORD psql -h $DB_HOST -p $DB_PORT -U $DB_USER -c "CREATE DATABASE $TEST_DB_NAME;"
    echo -e "${GREEN}✓ Test database created${NC}"
fi

# Run migrations on test database
echo -e "${YELLOW}Running database migrations...${NC}"
export DATABASE_URL="postgresql://$DB_USER:$DB_PASSWORD@$DB_HOST:$DB_PORT/$TEST_DB_NAME"

if [ -f "alembic.ini" ]; then
    alembic upgrade head
    echo -e "${GREEN}✓ Migrations completed${NC}"
else
    echo -e "${YELLOW}Warning: alembic.ini not found, skipping migrations${NC}"
fi

echo ""
echo -e "${GREEN}=== Test Database Setup Complete ===${NC}"
echo ""
echo "You can now run tests with:"
echo "  pytest tests/"
echo ""
echo "Test database connection string:"
echo "  postgresql://$DB_USER:$DB_PASSWORD@$DB_HOST:$DB_PORT/$TEST_DB_NAME"
echo ""
echo -e "${YELLOW}IMPORTANT: This is a TEST database. Never use production credentials!${NC}"