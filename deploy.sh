#!/bin/bash
# Deployment script for SynteraIQ with Docker Compose

echo "🚀 Deploying SynteraIQ with Docker Compose..."

# Check if .env exists, if not copy from .env.docker
if [ ! -f .env ]; then
    echo "📝 Creating .env from .env.docker..."
    cp .env.docker .env
    echo "⚠️  Please update JWT_SECRET_KEY in .env before running in production!"
fi

# Build and start services
echo "🔨 Building Docker images..."
docker-compose -f docker-compose.production.yml build

echo "🔄 Starting services..."
docker-compose -f docker-compose.production.yml up -d

# Wait for services to be healthy
echo "⏳ Waiting for services to be ready..."
sleep 10

# Check service status
echo "✅ Checking service status..."
docker-compose -f docker-compose.production.yml ps

# Show logs
echo "📋 Recent logs:"
docker-compose -f docker-compose.production.yml logs --tail=50

echo "✨ Deployment complete!"
echo "📍 API available at: http://localhost"
echo "📍 API docs at: http://localhost/docs"
echo ""
echo "Useful commands:"
echo "  View logs:    docker-compose -f docker-compose.production.yml logs -f"
echo "  Stop:         docker-compose -f docker-compose.production.yml down"
echo "  Restart:      docker-compose -f docker-compose.production.yml restart"
echo "  Shell:        docker-compose -f docker-compose.production.yml exec api bash"