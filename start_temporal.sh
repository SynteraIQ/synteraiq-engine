#!/bin/bash

echo "🚀 Starting Synteraiq Engine with Temporal and Redis..."

# Start the services
docker-compose up -d postgres redis temporal temporal-web temporal-worker

echo "✅ Services started successfully!"
echo ""
echo "📊 Service Status:"
echo "  - PostgreSQL: localhost:5432"
echo "  - Redis: localhost:6379"
echo "  - Temporal Server: localhost:7233"
echo "  - Temporal Web UI: http://localhost:8088"
echo ""
echo "🔍 Check service status with: docker-compose ps"
echo "📋 View logs with: docker-compose logs -f [service_name]" 