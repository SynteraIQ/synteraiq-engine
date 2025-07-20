#!/bin/bash

# 🚀 Synteraiq Engine - Quick Setup Script
# ========================================
# For existing developers who need to quickly set up the backend environment

set -e

# Colors for output
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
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

echo "🚀 Synteraiq Engine - Quick Setup"
echo "This script will quickly set up the backend development environment"
echo ""

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    print_status "Creating Python virtual environment..."
    python3.11 -m venv venv
fi

# Activate virtual environment
print_status "Activating virtual environment..."
source venv/bin/activate

# Install Python dependencies
print_status "Installing Python dependencies..."
pip install -r requirements.txt

# Start PostgreSQL if not running
print_status "Starting PostgreSQL..."
brew services start postgresql@15

# Wait for PostgreSQL
sleep 3

# Create database if it doesn't exist
print_status "Setting up database..."
createdb synteraiq_engine 2>/dev/null || print_warning "Database might already exist"

# Initialize database schema
print_status "Initializing database schema..."
python init-db.sql

print_success "Quick setup completed!"
echo ""
echo "Next steps:"
echo "1. Start all backend services: ./start-all.sh"
echo "2. Or start individually:"
echo "   - ./start-temporal.sh"
echo "   - ./start-worker.sh"
echo "   - ./start-dev.sh"
echo ""
echo "Access URLs:"
echo "• Backend API: http://localhost:5001"
echo "• API Documentation: http://localhost:5001/docs"
echo "• Temporal UI: http://localhost:8233" 