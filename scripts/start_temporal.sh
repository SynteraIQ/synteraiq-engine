#!/bin/bash

echo "⚡ Starting Temporal Workflow Engine..."
echo "======================================"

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

# Stop existing Temporal services if running
echo "🛑 Stopping existing Temporal services..."
docker-compose stop temporal temporal-web 2>/dev/null || true
echo "✅ Existing Temporal services stopped"
echo ""

# Start Temporal services
echo "🚀 Starting Temporal services..."
docker-compose up -d temporal temporal-web

# Wait for Temporal to be ready
echo "⏳ Waiting for Temporal to be ready..."
sleep 10

# Check Temporal status
echo ""
echo "📊 Temporal Status:"
echo "==================="

if docker-compose ps temporal | grep -q "Up"; then
    echo "✅ Temporal Server: Running on localhost:7233"
    echo "   Development mode: Enabled"
    echo "   Auto-setup: Enabled"
else
    echo "❌ Temporal Server: Not running"
    echo "   Check logs with: docker-compose logs temporal"
fi

if docker-compose ps temporal-web | grep -q "Up"; then
    echo "✅ Temporal Web UI: Running on http://localhost:8088"
    echo "   Write API: Enabled"
else
    echo "❌ Temporal Web UI: Not running"
    echo "   Check logs with: docker-compose logs temporal-web"
fi

echo ""
echo "🌐 Temporal Web UI: http://localhost:8088"
echo "   - View workflows and executions"
echo "   - Monitor task queues"
echo "   - Debug workflow issues"
echo ""
echo "🔍 Useful Commands:"
echo "==================="
echo "  View logs: docker-compose logs -f temporal"
echo "  Stop Temporal: docker-compose stop temporal temporal-web"
echo "  Restart Temporal: docker-compose restart temporal temporal-web"
echo "  Temporal CLI: docker-compose exec temporal tctl"
echo ""
echo "🎉 Temporal is ready!" 