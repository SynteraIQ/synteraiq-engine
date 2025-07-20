#!/bin/bash

echo "📊 Starting PostgreSQL Database..."
echo "=================================="

# Change to project root directory
cd "$(dirname "$0")/.."

# Check if Docker is installed and running
if ! command -v docker &> /dev/null; then
    echo "❌ Docker is not installed. Please install Docker first."
    exit 1
fi

if ! docker info &> /dev/null; then
    echo "❌ Docker is not running. Please start Docker first."
    exit 1
fi

# Check if Docker Compose is available
if ! command -v docker-compose &> /dev/null; then
    echo "❌ Docker Compose is not installed. Please install Docker Compose first."
    exit 1
fi

# Check if we're in the right directory
if [ ! -f "docker-compose.yml" ]; then
    echo "❌ docker-compose.yml not found. Please run this script from the synteraiq-engine directory."
    exit 1
fi

echo "✅ Docker and Docker Compose are available"
echo ""

# Stop existing PostgreSQL if running
echo "🛑 Stopping existing PostgreSQL..."
docker-compose stop postgres 2>/dev/null || true
echo "✅ Existing PostgreSQL stopped"
echo ""

# Start PostgreSQL
echo "🚀 Starting PostgreSQL..."
docker-compose up -d postgres

# Wait for PostgreSQL to be ready
echo "⏳ Waiting for PostgreSQL to be ready..."
sleep 5

# Check PostgreSQL status
echo ""
echo "📊 PostgreSQL Status:"
echo "===================="

if docker-compose ps postgres | grep -q "Up"; then
    echo "✅ PostgreSQL: Running on localhost:5432"
    echo "   Database: synteraiq_engine"
    echo "   User: postgres"
    echo "   Password: password"
else
    echo "❌ PostgreSQL: Not running"
    echo "   Check logs with: docker-compose logs postgres"
fi

echo ""
echo "🔍 Useful Commands:"
echo "==================="
echo "  Connect to database: psql -h localhost -p 5432 -U postgres -d synteraiq_engine"
echo "  View logs: docker-compose logs -f postgres"
echo "  Stop PostgreSQL: docker-compose stop postgres"
echo "  Restart PostgreSQL: docker-compose restart postgres"
echo ""
echo "🎉 PostgreSQL is ready!" 