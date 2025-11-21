#!/bin/bash
# ============================================================================
# AOP Cleanup Script
# ============================================================================
# Purpose: Easy wrapper for AOP data cleanup SQL scripts
# Usage: ./scripts/cleanup_aop.sh [option]
# ============================================================================

set -e  # Exit on error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Database connection details
DB_HOST="${DB_HOST:-localhost}"
DB_PORT="${DB_PORT:-5432}"
DB_NAME="${DB_NAME:-synteraiq_engine}"
DB_USER="${DB_USER:-postgres}"
DB_PASSWORD="${DB_PASSWORD:-postgres}"

PGPASSWORD="$DB_PASSWORD"
export PGPASSWORD

# Function to print colored messages
print_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Function to run SQL script
run_sql() {
    local sql_file=$1
    print_info "Running: $sql_file"
    psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -f "$sql_file"
}

# Function to run SQL command
run_sql_command() {
    local sql_command=$1
    psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -c "$sql_command"
}

# Function to show current AOP stats
show_stats() {
    print_info "Current AOP Data Statistics:"
    run_sql_command "
        SELECT
            'AOP Projects' as item,
            COUNT(*) as total,
            SUM(CASE WHEN deleted_at IS NULL THEN 1 ELSE 0 END) as active,
            SUM(CASE WHEN deleted_at IS NOT NULL THEN 1 ELSE 0 END) as deleted
        FROM aop_projects
        UNION ALL
        SELECT
            'Project Years',
            COUNT(*),
            COUNT(*),
            0
        FROM aop_project_years
        UNION ALL
        SELECT
            'Budget Allocations',
            COUNT(*),
            SUM(CASE WHEN deleted_at IS NULL THEN 1 ELSE 0 END),
            SUM(CASE WHEN deleted_at IS NOT NULL THEN 1 ELSE 0 END)
        FROM budget_allocations
        WHERE aop_project_id IS NOT NULL
        UNION ALL
        SELECT
            'Proposals',
            COUNT(*),
            SUM(CASE WHEN deleted_at IS NULL THEN 1 ELSE 0 END),
            SUM(CASE WHEN deleted_at IS NOT NULL THEN 1 ELSE 0 END)
        FROM capex_proposals
        WHERE aop_project_id IS NOT NULL;
    "
}

# Function to backup database
backup_db() {
    local backup_file="backup_aop_$(date +%Y%m%d_%H%M%S).sql"
    print_info "Creating backup: $backup_file"
    pg_dump -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" \
            -t aop_projects \
            -t aop_project_years \
            -t budget_allocations \
            -t budget_reservations \
            -t capex_proposals \
            -t aop_upload_history \
            "$DB_NAME" > "backups/$backup_file"
    print_info "Backup saved to: backups/$backup_file"
}

# Main menu
show_menu() {
    echo ""
    echo "============================================================================"
    echo "AOP Data Cleanup Script"
    echo "============================================================================"
    echo "Environment: $DB_NAME@$DB_HOST:$DB_PORT"
    echo ""
    echo "Options:"
    echo "  1) Show current statistics"
    echo "  2) Soft delete all AOP data (recommended - can be recovered)"
    echo "  3) Hard delete all AOP data (PERMANENT - cannot be recovered)"
    echo "  4) Cleanup specific fiscal year"
    echo "  5) Cleanup specific department"
    echo "  6) Recover soft-deleted data"
    echo "  7) Create backup before cleanup"
    echo "  8) Dev quick cleanup (hard delete everything)"
    echo "  0) Exit"
    echo ""
}

# Soft delete option
soft_delete_all() {
    print_warning "This will SOFT DELETE all AOP data (can be recovered)"
    read -p "Are you sure? (yes/no): " confirm
    if [ "$confirm" = "yes" ]; then
        run_sql "scripts/sql/cleanup_aop_data.sql"
        print_info "Soft delete complete!"
        show_stats
    else
        print_info "Cancelled"
    fi
}

# Hard delete option
hard_delete_all() {
    print_error "⚠️  WARNING: This will PERMANENTLY DELETE all AOP data!"
    print_error "⚠️  This operation CANNOT be undone!"
    read -p "Type 'DELETE ALL' to confirm: " confirm
    if [ "$confirm" = "DELETE ALL" ]; then
        run_sql "scripts/sql/dev_cleanup_aop.sql"
        print_info "Hard delete complete!"
        show_stats
    else
        print_info "Cancelled"
    fi
}

# Cleanup by fiscal year
cleanup_fiscal_year() {
    read -p "Enter fiscal year to delete (e.g., 2025): " fy
    print_warning "This will delete all data for FY$fy"
    read -p "Are you sure? (yes/no): " confirm
    if [ "$confirm" = "yes" ]; then
        run_sql_command "
            BEGIN;
            UPDATE capex_proposals SET deleted_at = NOW()
            WHERE aop_project_id IN (SELECT id FROM aop_projects WHERE fiscal_year = $fy)
              AND deleted_at IS NULL;

            UPDATE budget_allocations SET deleted_at = NOW()
            WHERE aop_project_id IN (SELECT id FROM aop_projects WHERE fiscal_year = $fy)
              AND deleted_at IS NULL;

            UPDATE aop_projects SET deleted_at = NOW()
            WHERE fiscal_year = $fy AND deleted_at IS NULL;

            DELETE FROM aop_project_years WHERE fiscal_year = $fy;
            COMMIT;
        "
        print_info "FY$fy cleanup complete!"
        show_stats
    else
        print_info "Cancelled"
    fi
}

# Recover soft-deleted data
recover_data() {
    print_info "This will recover all soft-deleted AOP data"
    read -p "Are you sure? (yes/no): " confirm
    if [ "$confirm" = "yes" ]; then
        run_sql_command "
            BEGIN;
            UPDATE aop_projects SET deleted_at = NULL, deleted_by = NULL
            WHERE deleted_at IS NOT NULL;

            UPDATE budget_allocations SET deleted_at = NULL, deleted_by = NULL
            WHERE aop_project_id IS NOT NULL AND deleted_at IS NOT NULL;

            UPDATE capex_proposals SET deleted_at = NULL, deleted_by = NULL
            WHERE aop_project_id IS NOT NULL AND deleted_at IS NOT NULL;

            UPDATE budget_reservations SET deleted_at = NULL, status = 'active'
            WHERE budget_allocation_id IN (
                SELECT id FROM budget_allocations WHERE aop_project_id IS NOT NULL
            ) AND deleted_at IS NOT NULL;
            COMMIT;
        "
        print_info "Data recovery complete!"
        show_stats
    else
        print_info "Cancelled"
    fi
}

# Create backups directory if it doesn't exist
mkdir -p backups

# Main loop
while true; do
    show_menu
    read -p "Select option: " choice

    case $choice in
        1) show_stats ;;
        2) soft_delete_all ;;
        3) hard_delete_all ;;
        4) cleanup_fiscal_year ;;
        5) print_info "Department cleanup - use cleanup_aop_data.sql manually" ;;
        6) recover_data ;;
        7) backup_db ;;
        8) hard_delete_all ;;  # Same as option 3
        0) print_info "Exiting..."; exit 0 ;;
        *) print_error "Invalid option" ;;
    esac

    echo ""
    read -p "Press Enter to continue..."
done
