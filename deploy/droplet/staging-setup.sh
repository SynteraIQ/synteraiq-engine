#!/bin/bash
#
# Quick staging setup for Digital Ocean Droplet
#

set -e

echo "🚀 SynteraIQ Staging Setup"
echo "=========================="

# Set staging environment
export ENVIRONMENT=staging
export APP_DIR=/opt/synteraiq

# Create .env file for staging
cat > $APP_DIR/.env << EOF
# Environment
ENVIRONMENT=staging

# Database
DATABASE_URL=${DATABASE_URL:-postgresql://synteraiq:password@localhost:5432/synteraiq_staging}

# Security
JWT_SECRET_KEY=$(openssl rand -hex 32)
STAGING_TEST_PASSWORD=${STAGING_TEST_PASSWORD:-Staging@2024!}

# API
API_HOST=0.0.0.0
API_PORT=8000

# CORS
CORS_ORIGINS=https://staging.synteraiq.com
EOF

echo "✅ Environment configured for staging"

# Run migrations (creates staging-specific data)
cd $APP_DIR
source venv/bin/activate

echo "🔄 Running migrations..."
alembic upgrade head

echo ""
echo "✅ Staging setup complete!"
echo ""
echo "📝 Staging Credentials:"
echo "  - Test: staging@synteraiq.com / ${STAGING_TEST_PASSWORD:-Staging@2024!}"
echo "  - Admin: admin@staging-corp.com / ${STAGING_TEST_PASSWORD:-Staging@2024!}"
echo ""
echo "🔗 Access:"
echo "  - API: https://staging.synteraiq.com/api/v1"
echo "  - Docs: https://staging.synteraiq.com/docs"
echo ""

# Start the application
supervisorctl restart synteraiq