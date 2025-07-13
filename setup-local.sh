#!/bin/bash

# Synteraiq Engine Local Setup Script
echo "Setting up Synteraiq Engine for local development..."

# Check if PostgreSQL is installed
if ! command -v psql &> /dev/null; then
    echo "PostgreSQL is not installed. Please install PostgreSQL first."
    echo "On macOS: brew install postgresql"
    echo "On Ubuntu: sudo apt-get install postgresql postgresql-contrib"
    exit 1
fi

# Check if PostgreSQL service is running
if ! pg_isready -q; then
    echo "PostgreSQL service is not running. Starting PostgreSQL..."
    if [[ "$OSTYPE" == "darwin"* ]]; then
        # macOS
        brew services start postgresql
    else
        # Linux
        sudo systemctl start postgresql
    fi
fi

# Create database
echo "Creating database..."
psql -U postgres -c "CREATE DATABASE synteraiq_engine;" 2>/dev/null || echo "Database already exists"

# Create .env file if it doesn't exist
if [ ! -f .env ]; then
    echo "Creating .env file from template..."
    cp env.example .env
    echo "Please update .env with your actual database credentials"
else
    echo ".env file already exists"
fi

# Install Python dependencies
echo "Installing Python dependencies..."
pip install -r requirements.txt

# Initialize database
echo "Initializing database..."
python -m apps.api.db.init_db

echo "Setup complete! You can now run:"
echo "uvicorn apps.api.main:app --reload --host 0.0.0.0 --port 5001" 