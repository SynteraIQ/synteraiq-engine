# Database Setup Guide

This guide covers setting up PostgreSQL for Synteraiq Engine in both local development and production environments.

## Prerequisites

- Docker and Docker Compose (recommended)
- PostgreSQL 15+ (if not using Docker)
- Python 3.11+

## Local Development Setup

### Option 1: Using Docker (Recommended)

1. **Start the database services:**
   ```bash
   docker-compose up -d postgres redis
   ```

2. **Run the setup script:**
   ```bash
   ./setup-local.sh
   ```

3. **Start the API server:**
   ```bash
   uvicorn apps.api.main:app --reload --host 0.0.0.0 --port 5001
   ```

### Option 2: Manual PostgreSQL Setup

1. **Install PostgreSQL:**
   ```bash
   # macOS
   brew install postgresql
   brew services start postgresql
   
   # Ubuntu/Debian
   sudo apt-get update
   sudo apt-get install postgresql postgresql-contrib
   sudo systemctl start postgresql
   ```

2. **Create database:**
   ```bash
   psql -U postgres -c "CREATE DATABASE synteraiq_engine;"
   ```

3. **Set up environment:**
   ```bash
   cp env.example .env
   # Edit .env with your database credentials
   ```

4. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

5. **Initialize database:**
   ```bash
   python -m apps.api.db.init_db
   ```

## Production Setup

### Environment Configuration

1. **Copy production environment template:**
   ```bash
   cp env.production .env.production
   ```

2. **Update production values:**
   - Database credentials
   - API keys
   - Domain settings
   - Security keys

### Using Docker Compose

1. **Set environment variables:**
   ```bash
   export POSTGRES_PASSWORD="your-secure-password"
   export REDIS_PASSWORD="your-redis-password"
   ```

2. **Start production services:**
   ```bash
   docker-compose -f docker-compose.production.yml up -d
   ```

### Manual Production Setup

1. **Set up PostgreSQL server:**
   ```bash
   # Create production database
   createdb synteraiq_production
   
   # Create application user
   createuser synteraiq_user
   psql -c "ALTER USER synteraiq_user WITH PASSWORD 'your-secure-password';"
   psql -c "GRANT ALL PRIVILEGES ON DATABASE synteraiq_production TO synteraiq_user;"
   ```

2. **Configure environment:**
   ```bash
   export DATABASE_URL="postgresql://synteraiq_user:your-secure-password@localhost:5432/synteraiq_production"
   export ENVIRONMENT="production"
   ```

3. **Initialize database:**
   ```bash
   python -m apps.api.db.init_db
   ```

## Database Configuration

### Connection Pool Settings

The application uses SQLAlchemy connection pooling with configurable settings:

```bash
# Environment variables for database configuration
DB_POOL_SIZE=10          # Number of connections in pool
DB_MAX_OVERFLOW=20       # Maximum overflow connections
DB_POOL_TIMEOUT=30       # Connection timeout in seconds
DB_POOL_RECYCLE=1800     # Connection recycle time in seconds
DB_ECHO=False           # Enable SQL logging
```

### Production Recommendations

- **Pool Size:** 20-50 connections depending on load
- **Max Overflow:** 30-100 connections
- **Pool Recycle:** 1800 seconds (30 minutes)
- **Enable SSL:** Always use SSL in production
- **Backup Strategy:** Set up automated backups

## Database Schema

The application creates the following main tables:

- `accounts` - Multi-tenant account information
- `organizations` - Organizations within accounts
- `users` - User accounts and authentication
- `assistants` - AI assistant configurations
- `capex_*` - CapEx management tables
- `workflows` - Workflow definitions and instances
- `file_uploads` - File upload tracking

## Troubleshooting

### Common Issues

1. **Connection refused:**
   - Check if PostgreSQL is running
   - Verify port 5432 is accessible
   - Check firewall settings

2. **Authentication failed:**
   - Verify username/password in DATABASE_URL
   - Check pg_hba.conf configuration
   - Ensure user has proper permissions

3. **Database does not exist:**
   - Create the database manually
   - Check database name in DATABASE_URL

### Health Checks

Test database connectivity:
```bash
python -c "from apps.api.db.database import test_db_connection; test_db_connection()"
```

### Logs

Check application logs for database errors:
```bash
# Docker
docker-compose logs api

# Manual
tail -f logs/app.log
```

## Backup and Recovery

### Automated Backups

Set up automated backups using cron:
```bash
# Daily backup script
0 2 * * * pg_dump synteraiq_production > /backups/synteraiq_$(date +\%Y\%m\%d).sql
```

### Manual Backup

```bash
# Create backup
pg_dump synteraiq_production > backup.sql

# Restore backup
psql synteraiq_production < backup.sql
```

## Security Considerations

1. **Use strong passwords** for database users
2. **Enable SSL** for database connections in production
3. **Restrict network access** to database server
4. **Regular security updates** for PostgreSQL
5. **Monitor access logs** for suspicious activity
6. **Use connection pooling** to prevent connection exhaustion 