#!/bin/bash

echo "🔍 Synteraiq Engine Status Check"
echo "=================================="

# Check Docker services
echo ""
echo "🐳 Docker Services:"
docker-compose ps

echo ""
echo "📊 Service Health Checks:"

# Check PostgreSQL
echo "  📦 PostgreSQL:"
if docker-compose exec -T postgres pg_isready -U postgres -d synteraiq_engine > /dev/null 2>&1; then
    echo "    ✅ Running and healthy"
else
    echo "    ❌ Not responding"
fi

# Check Redis
echo "  🔴 Redis:"
if docker-compose exec -T redis redis-cli ping > /dev/null 2>&1; then
    echo "    ✅ Running and healthy"
else
    echo "    ❌ Not responding"
fi

# Check Temporal Server
echo "  ⏰ Temporal Server:"
if curl -s http://localhost:7233 > /dev/null 2>&1; then
    echo "    ✅ Running on port 7233"
else
    echo "    ❌ Not responding on port 7233"
fi

# Check Temporal Web UI
echo "  🌐 Temporal Web UI:"
if curl -s http://localhost:8088 > /dev/null 2>&1; then
    echo "    ✅ Running on port 8088"
else
    echo "    ❌ Not responding on port 8088"
fi

# Check API Server
echo "  🚀 API Server:"
if curl -s http://localhost:5001/health > /dev/null 2>&1; then
    echo "    ✅ Running on port 5001"
else
    echo "    ❌ Not responding on port 5001"
fi

echo ""
echo "🔗 Quick Access:"
echo "  - Temporal Web UI: http://localhost:8088"
echo "  - API Health Check: http://localhost:5001/health"
echo "  - API Documentation: http://localhost:5001/docs" 