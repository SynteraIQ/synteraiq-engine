#!/bin/bash

echo "🏗️ Starting Synteraiq Infrastructure Services..."
echo "================================================"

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

# Stop any existing services
echo "🛑 Stopping any existing services..."
docker-compose down 2>/dev/null || true
echo "✅ Existing services stopped"
echo ""

# Start infrastructure services
echo "🚀 Starting infrastructure services..."
echo ""

# Start PostgreSQL, Redis, and Temporal
docker-compose up -d postgres redis temporal temporal-web

# Wait for services to be ready
echo "⏳ Waiting for services to be ready..."
sleep 10

# Check service status
echo ""
echo "📊 Service Status:"
echo "=================="

# Check PostgreSQL
if docker-compose ps postgres | grep -q "Up"; then
    echo "✅ PostgreSQL: Running on localhost:5432"
else
    echo "❌ PostgreSQL: Not running"
fi

# Check Redis
if docker-compose ps redis | grep -q "Up"; then
    echo "✅ Redis: Running on localhost:6379"
else
    echo "❌ Redis: Not running"
fi

# Check Temporal
if docker-compose ps temporal | grep -q "Up"; then
    echo "✅ Temporal Server: Running on localhost:7233"
else
    echo "❌ Temporal Server: Not running"
fi

# Check Temporal Web UI
if docker-compose ps temporal-web | grep -q "Up"; then
    echo "✅ Temporal Web UI: Running on http://localhost:8088"
else
    echo "❌ Temporal Web UI: Not running"
fi

echo ""
echo "🌐 Service URLs:"
echo "=================="
echo "  📊 PostgreSQL: localhost:5432"
echo "  🔴 Redis: localhost:6379"
echo "  ⚡ Temporal Server: localhost:7233"
echo "  🌐 Temporal Web UI: http://localhost:8088"
echo ""
echo "🔍 Useful Commands:"
echo "==================="
echo "  View all services: docker-compose ps"
echo "  View logs: docker-compose logs -f [service_name]"
echo "  Stop services: docker-compose down"
echo "  Restart services: docker-compose restart"
echo ""
echo "🎉 Infrastructure services are ready!" 