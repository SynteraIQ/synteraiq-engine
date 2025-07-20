#!/bin/bash

echo "🔴 Starting Redis Cache..."
echo "=========================="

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

# Stop existing Redis if running
echo "🛑 Stopping existing Redis..."
docker-compose stop redis 2>/dev/null || true
echo "✅ Existing Redis stopped"
echo ""

# Start Redis
echo "🚀 Starting Redis..."
docker-compose up -d redis

# Wait for Redis to be ready
echo "⏳ Waiting for Redis to be ready..."
sleep 3

# Check Redis status
echo ""
echo "📊 Redis Status:"
echo "================"

if docker-compose ps redis | grep -q "Up"; then
    echo "✅ Redis: Running on localhost:6379"
    echo "   Persistence: Enabled (AOF)"
    echo "   Memory: Optimized for caching"
else
    echo "❌ Redis: Not running"
    echo "   Check logs with: docker-compose logs redis"
fi

echo ""
echo "🔍 Useful Commands:"
echo "==================="
echo "  Connect to Redis: redis-cli -h localhost -p 6379"
echo "  View logs: docker-compose logs -f redis"
echo "  Stop Redis: docker-compose stop redis"
echo "  Restart Redis: docker-compose restart redis"
echo "  Monitor Redis: redis-cli -h localhost -p 6379 monitor"
echo ""
echo "�� Redis is ready!" 