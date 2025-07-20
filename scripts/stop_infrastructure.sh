#!/bin/bash

echo "🛑 Stopping Synteraiq Infrastructure Services..."
echo "================================================"

# Change to project root directory
cd "$(dirname "$0")/.."

# Check if Docker is installed and running
if ! command -v docker &> /dev/null; then
    echo "❌ Docker is not installed."
    exit 1
fi

# Check if Docker Compose is available
if ! command -v docker-compose &> /dev/null; then
    echo "❌ Docker Compose is not installed."
    exit 1
fi

# Check if we're in the right directory
if [ ! -f "docker-compose.yml" ]; then
    echo "❌ docker-compose.yml not found. Please run this script from the synteraiq-engine directory."
    exit 1
fi

echo "✅ Docker and Docker Compose are available"
echo ""

# Check current status
echo "📊 Current Service Status:"
echo "=========================="
docker-compose ps

echo ""
echo "🛑 Stopping all infrastructure services..."

# Stop all services
docker-compose down

echo ""
echo "📊 Final Service Status:"
echo "========================"
docker-compose ps

echo ""
echo "🎉 All infrastructure services have been stopped!"
echo ""
echo "💡 To start services again:"
echo "  ./scripts/start_infrastructure.sh  # Start all services"
echo "  ./scripts/start_postgres.sh        # Start PostgreSQL only"
echo "  ./scripts/start_redis.sh           # Start Redis only"
echo "  ./scripts/start_temporal.sh        # Start Temporal only" 