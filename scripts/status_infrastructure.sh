#!/bin/bash

echo "📊 Synteraiq Infrastructure Status..."
echo "===================================="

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

# Get service status
echo "📊 Service Status:"
echo "=================="
docker-compose ps

echo ""
echo "🌐 Service URLs:"
echo "================"
echo "  📊 PostgreSQL: localhost:5432"
echo "  🔴 Redis: localhost:6379"
echo "  ⚡ Temporal Server: localhost:7233"
echo "  🌐 Temporal Web UI: http://localhost:8088"
echo ""

# Check individual service health
echo "🔍 Service Health Check:"
echo "========================"

# Check PostgreSQL
if docker-compose ps postgres | grep -q "Up"; then
    echo "✅ PostgreSQL: Running"
    # Test connection
    if command -v psql &> /dev/null; then
        if PGPASSWORD=password psql -h localhost -p 5432 -U postgres -d synteraiq_engine -c "SELECT 1;" &> /dev/null; then
            echo "   🔗 Connection: OK"
        else
            echo "   ⚠️  Connection: Failed"
        fi
    fi
else
    echo "❌ PostgreSQL: Not running"
fi

# Check Redis
if docker-compose ps redis | grep -q "Up"; then
    echo "✅ Redis: Running"
    # Test connection
    if command -v redis-cli &> /dev/null; then
        if redis-cli -h localhost -p 6379 ping &> /dev/null; then
            echo "   🔗 Connection: OK"
        else
            echo "   ⚠️  Connection: Failed"
        fi
    fi
else
    echo "❌ Redis: Not running"
fi

# Check Temporal
if docker-compose ps temporal | grep -q "Up"; then
    echo "✅ Temporal Server: Running"
else
    echo "❌ Temporal Server: Not running"
fi

# Check Temporal Web UI
if docker-compose ps temporal-web | grep -q "Up"; then
    echo "✅ Temporal Web UI: Running"
else
    echo "❌ Temporal Web UI: Not running"
fi

echo ""
echo "🔍 Useful Commands:"
echo "==================="
echo "  Start all services: ./scripts/start_infrastructure.sh"
echo "  Stop all services: ./scripts/stop_infrastructure.sh"
echo "  View logs: docker-compose logs -f [service_name]"
echo "  Restart services: docker-compose restart [service_name]"
echo ""
echo "📋 Individual Service Scripts:"
echo "=============================="
echo "  ./scripts/start_postgres.sh     # Start PostgreSQL only"
echo "  ./scripts/start_redis.sh        # Start Redis only"
echo "  ./scripts/start_temporal.sh     # Start Temporal only" 