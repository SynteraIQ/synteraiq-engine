#!/bin/bash
set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

print_status() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Run database migrations with Alembic
run_migrations() {
    print_status "Running Alembic database migrations..."
    
    # Wait for database to be ready
    print_status "Waiting for database to be ready..."
    while ! pg_isready -h "${DB_HOST:-localhost}" -p "${DB_PORT:-5432}" -U "${DB_USER:-postgres}" 2>/dev/null; do
        print_status "Database not ready, waiting..."
        sleep 2
    done
    print_success "Database is ready"
    
    # Run migrations
    alembic upgrade heads || {
        print_error "Database migrations failed"
        exit 1
    }
    print_success "Database migrations completed successfully"
}

# Initialize test data
init_test_data() {
    if [ "$INIT_TEST_DATA" = "true" ]; then
        print_status "Initializing test data..."
        print_status "Current directory: $(pwd)"
        print_status "Directory contents:"

        if [ -f "scripts/init-test-data.sh" ]; then
            # Make script executable and run it
            chmod +x scripts/init-test-data.sh
            bash scripts/init-test-data.sh || {
                print_warning "Test data initialization failed or not needed"
            }
        else
            print_warning "Test data script not found, skipping..."
        fi
        print_success "Test data initialization completed"
    fi
}

# Main execution
main() {
    print_status "Starting SynteraIQ Engine container..."

    # Always run migrations in production
    run_migrations
    
    # Initialize test data only if requested
    init_test_data

    print_success "Container initialization completed"
    print_status "Starting application: $@"

    # Execute the main command
    exec "$@"
}

# Run main function
main "$@"