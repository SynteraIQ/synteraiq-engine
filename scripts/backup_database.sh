#!/bin/bash

# Database Backup Script
# Creates a timestamped backup of the PostgreSQL database

# Configuration
DB_NAME="synteraiq_engine"
DB_USER="postgres"
DB_HOST="localhost"
DB_PORT="5432"
BACKUP_DIR="./backups"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BACKUP_FILE="${BACKUP_DIR}/synteraiq_engine_${TIMESTAMP}.sql"

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo "=========================================="
echo "📦 Database Backup Script"
echo "=========================================="
echo ""

# Create backup directory if it doesn't exist
if [ ! -d "$BACKUP_DIR" ]; then
    echo -e "${YELLOW}Creating backup directory...${NC}"
    mkdir -p "$BACKUP_DIR"
fi

# Run backup
echo -e "${YELLOW}Backing up database: ${DB_NAME}${NC}"
echo "Backup file: ${BACKUP_FILE}"
echo ""

# Use pg_dump to create backup
PGPASSWORD='postgres' pg_dump -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -F p -f "$BACKUP_FILE"

# Check if backup was successful
if [ $? -eq 0 ]; then
    # Get file size
    FILE_SIZE=$(du -h "$BACKUP_FILE" | cut -f1)

    echo ""
    echo -e "${GREEN}✅ Backup completed successfully!${NC}"
    echo "   File: ${BACKUP_FILE}"
    echo "   Size: ${FILE_SIZE}"
    echo ""
    echo "To restore this backup, run:"
    echo "   PGPASSWORD='postgres' psql -h localhost -U postgres -d synteraiq_engine < ${BACKUP_FILE}"
else
    echo ""
    echo -e "${RED}❌ Backup failed!${NC}"
    exit 1
fi

echo "=========================================="
