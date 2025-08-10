# Digital Ocean Droplet Deployment Guide

## Overview

This guide covers deploying SynteraIQ Engine to a Digital Ocean Droplet using:
- **Alembic migrations** to insert MVP test data (no separate bootstrap needed!)
- **Supervisor** for process management
- **Nginx** as reverse proxy
- **PostgreSQL** database

## Prerequisites

1. **Digital Ocean Droplet**:
   - Ubuntu 22.04 LTS
   - Minimum 2GB RAM (4GB recommended)
   - 2 vCPUs

2. **PostgreSQL Database**:
   - Option A: Digital Ocean Managed Database (recommended)
   - Option B: PostgreSQL installed on the same droplet

## Quick Start

### 1. Initial Droplet Setup

```bash
# SSH into your droplet
ssh root@your-droplet-ip

# Create a deployment user (optional but recommended)
adduser deploy
usermod -aG sudo deploy
su - deploy
```

### 2. Install PostgreSQL (if not using managed DB)

```bash
# Install PostgreSQL
sudo apt update
sudo apt install postgresql postgresql-contrib

# Create database and user
sudo -u postgres psql
CREATE DATABASE synteraiq_db;
CREATE USER synteraiq_user WITH PASSWORD 'your-secure-password';
GRANT ALL PRIVILEGES ON DATABASE synteraiq_db TO synteraiq_user;
\q
```

### 3. Run Deployment Script

```bash
# Download and run the deployment script
wget https://raw.githubusercontent.com/SynteraIQ/synteraiq-engine/main/deploy/droplet/deploy.sh
chmod +x deploy.sh

# Deploy main branch (production)
sudo ./deploy.sh main

# Or deploy staging branch
sudo ./deploy.sh staging
```

### 4. Configure Environment

Edit `/opt/synteraiq/.env` with your actual values:

```bash
sudo nano /opt/synteraiq/.env
```

Update:
- `DATABASE_URL` - Your PostgreSQL connection string
- `CORS_ORIGINS` - Your frontend domain(s)
- `JWT_SECRET_KEY` - Keep the generated one or set your own

### 5. Test the Deployment

```bash
# Test health endpoint
curl http://localhost/health

# Test authentication
curl -X POST http://localhost/api/v1/auth/test-token \
  -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"Test@123"}'
```

## MVP Test Data

The test data is automatically inserted via Alembic migration (`008952e6ddeb_insert_mvp_test_data.py`):

- **Account**: Example Corporation (example-corp)
- **Users**:
  - test@example.com / Test@123 (Account Owner)
  - admin@example.com / Admin@123 (System Admin)
- **Workspace**: Default Workspace

This migration is **idempotent** - it checks if data exists before inserting.

## Manual Deployment Steps

If you prefer manual setup:

### 1. System Dependencies

```bash
sudo apt update
sudo apt install -y python3.11 python3.11-venv python3-pip \
  postgresql-client nginx supervisor git build-essential libpq-dev
```

### 2. Clone Repository

```bash
sudo git clone https://github.com/SynteraIQ/synteraiq-engine.git /opt/synteraiq
cd /opt/synteraiq
```

### 3. Python Setup

```bash
python3.11 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 4. Database Setup

```bash
# Set DATABASE_URL in .env
export $(grep -v '^#' .env | xargs)

# Run migrations (includes MVP test data!)
alembic upgrade head
```

### 5. Supervisor Configuration

Create `/etc/supervisor/conf.d/synteraiq.conf`:

```ini
[program:synteraiq]
command=/opt/synteraiq/venv/bin/gunicorn api_gateway.main:app --workers 4 --worker-class uvicorn.workers.UvicornWorker --bind 127.0.0.1:8000
directory=/opt/synteraiq
user=www-data
autostart=true
autorestart=true
redirect_stderr=true
stdout_logfile=/var/log/synteraiq/app.log
environment=PATH="/opt/synteraiq/venv/bin",HOME="/home/www-data",USER="www-data"
```

### 6. Nginx Configuration

Create `/etc/nginx/sites-available/synteraiq`:

```nginx
server {
    listen 80;
    server_name your-domain.com;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

### 7. Start Services

```bash
sudo supervisorctl reread
sudo supervisorctl update
sudo supervisorctl start synteraiq
sudo systemctl restart nginx
```

## SSL Setup with Let's Encrypt

```bash
# Install Certbot
sudo apt install certbot python3-certbot-nginx

# Get SSL certificate
sudo certbot --nginx -d your-domain.com

# Auto-renewal is set up automatically
sudo certbot renew --dry-run  # Test renewal
```

## Monitoring

### View Logs

```bash
# Application logs
sudo tail -f /var/log/synteraiq/app.log

# Error logs
sudo tail -f /var/log/synteraiq/error.log

# Nginx logs
sudo tail -f /var/log/nginx/access.log
sudo tail -f /var/log/nginx/error.log
```

### Check Status

```bash
# Application status
sudo supervisorctl status synteraiq

# System resources
htop

# Database connections
sudo -u postgres psql -c "SELECT count(*) FROM pg_stat_activity;"
```

## Updates and Deployments

### Deploy Updates

```bash
cd /opt/synteraiq
git pull origin main

# Activate virtual environment
source venv/bin/activate

# Update dependencies
pip install -r requirements.txt

# Run new migrations
alembic upgrade head

# Restart application
sudo supervisorctl restart synteraiq
```

### Rollback

```bash
# Rollback to previous commit
git reset --hard HEAD~1

# Rollback database (if needed)
alembic downgrade -1

# Restart
sudo supervisorctl restart synteraiq
```

## Backup

### Database Backup

```bash
# Create backup
pg_dump -U synteraiq_user -h localhost synteraiq_db > backup_$(date +%Y%m%d).sql

# Restore backup
psql -U synteraiq_user -h localhost synteraiq_db < backup_20240101.sql
```

### Automated Backups

Add to crontab:
```bash
# Daily backup at 2 AM
0 2 * * * pg_dump -U synteraiq_user -h localhost synteraiq_db > /backups/synteraiq_$(date +\%Y\%m\%d).sql
```

## Troubleshooting

### Application Won't Start

```bash
# Check logs
sudo tail -100 /var/log/synteraiq/error.log

# Check supervisor
sudo supervisorctl status

# Test manually
cd /opt/synteraiq
source venv/bin/activate
python -m uvicorn api_gateway.main:app --host 0.0.0.0 --port 8000
```

### Database Connection Issues

```bash
# Test connection
psql -U synteraiq_user -h localhost -d synteraiq_db -c "SELECT 1;"

# Check if test data exists
psql -U synteraiq_user -h localhost -d synteraiq_db -c "SELECT * FROM accounts WHERE slug='example-corp';"
```

### Migration Issues

```bash
# Check current migration
alembic current

# Show migration history
alembic history

# Create new migration if needed
alembic revision -m "Description"
```

## Security Hardening

1. **Firewall**:
   ```bash
   sudo ufw allow 22/tcp  # SSH
   sudo ufw allow 80/tcp  # HTTP
   sudo ufw allow 443/tcp # HTTPS
   sudo ufw enable
   ```

2. **Fail2ban**:
   ```bash
   sudo apt install fail2ban
   sudo systemctl enable fail2ban
   ```

3. **SSH Key Only**:
   ```bash
   sudo nano /etc/ssh/sshd_config
   # Set: PasswordAuthentication no
   sudo systemctl restart sshd
   ```

## Performance Tuning

### PostgreSQL

Edit `/etc/postgresql/14/main/postgresql.conf`:
```
shared_buffers = 256MB
effective_cache_size = 1GB
maintenance_work_mem = 64MB
```

### Nginx

Edit `/etc/nginx/nginx.conf`:
```nginx
worker_processes auto;
worker_connections 1024;
keepalive_timeout 65;
gzip on;
```

### Application

Adjust workers in supervisor config based on CPU cores:
```
--workers 4  # Set to (2 × CPU cores) + 1
```