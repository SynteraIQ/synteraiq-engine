#!/bin/bash
#
# Deployment script for Digital Ocean Droplet
# Run this on the droplet after initial setup
#

set -e  # Exit on error

echo "================================================"
echo "🚀 SynteraIQ Engine - Droplet Deployment"
echo "================================================"

# Configuration
APP_DIR="/opt/synteraiq"
REPO_URL="https://github.com/SynteraIQ/synteraiq-engine.git"
BRANCH="${1:-main}"  # Default to main, can pass staging/production as argument
SERVICE_NAME="synteraiq"
NGINX_SITE="/etc/nginx/sites-available/synteraiq"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Helper functions
log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# 1. Update system
log_info "Updating system packages..."
sudo apt-get update
sudo apt-get upgrade -y

# 2. Install dependencies
log_info "Installing system dependencies..."
sudo apt-get install -y \
    python3.11 \
    python3.11-venv \
    python3-pip \
    postgresql-client \
    nginx \
    supervisor \
    git \
    build-essential \
    libpq-dev

# 3. Clone or update repository
if [ -d "$APP_DIR" ]; then
    log_info "Updating existing repository..."
    cd $APP_DIR
    git fetch origin
    git checkout $BRANCH
    git pull origin $BRANCH
else
    log_info "Cloning repository..."
    sudo git clone -b $BRANCH $REPO_URL $APP_DIR
    cd $APP_DIR
fi

# 4. Set up Python virtual environment
log_info "Setting up Python virtual environment..."
if [ ! -d "venv" ]; then
    python3.11 -m venv venv
fi

# Activate virtual environment
source venv/bin/activate

# Upgrade pip
pip install --upgrade pip

# 5. Install Python dependencies
log_info "Installing Python dependencies..."
pip install -r requirements.txt

# 6. Set up environment variables
if [ ! -f ".env" ]; then
    log_warn ".env file not found. Creating from template..."
    cat > .env << EOF
# Environment
ENVIRONMENT=staging

# Database (update with your actual database URL)
DATABASE_URL=postgresql://synteraiq_user:password@localhost:5432/synteraiq_db

# Security
JWT_SECRET_KEY=$(openssl rand -hex 32)
SECRET_KEY=$(openssl rand -hex 32)

# API Configuration
API_HOST=0.0.0.0
API_PORT=8000

# CORS (update with your domain)
CORS_ORIGINS=https://your-domain.com,http://localhost:3000

# Logging
LOG_LEVEL=INFO
EOF
    log_warn "Please update .env file with your actual database credentials!"
    echo "Press Enter to continue after updating .env..."
    read
fi

# 7. Run database migrations
log_info "Running database migrations..."
source .env
alembic upgrade head

# The migration includes MVP test data, so no need for separate bootstrap!
log_info "MVP test data inserted via migration"

# 8. Set up Supervisor for process management
log_info "Configuring Supervisor..."
sudo tee /etc/supervisor/conf.d/synteraiq.conf > /dev/null << EOF
[program:synteraiq]
command=$APP_DIR/venv/bin/gunicorn api_gateway.main:app --workers 4 --worker-class uvicorn.workers.UvicornWorker --bind 127.0.0.1:8000
directory=$APP_DIR
user=www-data
autostart=true
autorestart=true
redirect_stderr=true
stdout_logfile=/var/log/synteraiq/app.log
stderr_logfile=/var/log/synteraiq/error.log
environment=PATH="$APP_DIR/venv/bin",HOME="/home/www-data",USER="www-data"
EOF

# Create log directory
sudo mkdir -p /var/log/synteraiq
sudo chown -R www-data:www-data /var/log/synteraiq

# 9. Set up Nginx as reverse proxy
log_info "Configuring Nginx..."
sudo tee $NGINX_SITE > /dev/null << 'EOF'
server {
    listen 80;
    server_name _;  # Replace with your domain

    # API Gateway
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_cache_bypass $http_upgrade;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        
        # Timeouts
        proxy_connect_timeout 60s;
        proxy_send_timeout 60s;
        proxy_read_timeout 60s;
    }

    # Health check endpoint
    location /health {
        proxy_pass http://127.0.0.1:8000/health;
        access_log off;
    }

    # Static files (if any)
    location /static {
        alias $APP_DIR/static;
        expires 30d;
        add_header Cache-Control "public, immutable";
    }

    # Security headers
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-XSS-Protection "1; mode=block" always;
}
EOF

# Enable the site
sudo ln -sf $NGINX_SITE /etc/nginx/sites-enabled/
sudo nginx -t

# 10. Set proper permissions
log_info "Setting permissions..."
sudo chown -R www-data:www-data $APP_DIR
sudo chmod -R 755 $APP_DIR

# 11. Restart services
log_info "Restarting services..."
sudo supervisorctl reread
sudo supervisorctl update
sudo supervisorctl restart synteraiq
sudo systemctl restart nginx

# 12. Set up UFW firewall
log_info "Configuring firewall..."
sudo ufw allow 22/tcp    # SSH
sudo ufw allow 80/tcp    # HTTP
sudo ufw allow 443/tcp   # HTTPS
sudo ufw --force enable

# 13. Test the deployment
log_info "Testing deployment..."
sleep 5  # Wait for services to start

# Test health endpoint
if curl -f http://localhost/health > /dev/null 2>&1; then
    log_info "✅ Health check passed!"
else
    log_error "❌ Health check failed!"
    log_error "Check logs: sudo tail -f /var/log/synteraiq/error.log"
fi

# 14. Show status
echo ""
echo "================================================"
echo "🎉 Deployment Complete!"
echo "================================================"
echo ""
echo "📝 Test Credentials (created via migration):"
echo "  - test@example.com / Test@123"
echo "  - admin@example.com / Admin@123"
echo ""
echo "🔗 Access Points:"
echo "  - API: http://your-droplet-ip/api/v1"
echo "  - Docs: http://your-droplet-ip/docs"
echo "  - Health: http://your-droplet-ip/health"
echo ""
echo "📊 Monitoring:"
echo "  - Logs: sudo tail -f /var/log/synteraiq/app.log"
echo "  - Status: sudo supervisorctl status synteraiq"
echo "  - Nginx: sudo tail -f /var/log/nginx/access.log"
echo ""
echo "🔒 Next Steps:"
echo "  1. Set up SSL with Let's Encrypt:"
echo "     sudo certbot --nginx -d your-domain.com"
echo "  2. Update CORS_ORIGINS in .env"
echo "  3. Configure monitoring (optional)"
echo "================================================"