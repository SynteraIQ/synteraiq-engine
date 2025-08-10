# Deployment Guide

## Overview

This guide covers deploying SynteraIQ Engine to different environments.

## Environments

### Local Development
```bash
# Automatic bootstrap when running dev
task dev
```

### Staging (Digital Ocean App Platform)

#### 1. Initial Setup

1. **Create Digital Ocean App**:
   ```bash
   doctl apps create --spec deploy/staging/app.yaml
   ```

2. **Configure Environment Variables** in DO Console:
   - `JWT_SECRET_KEY`: Generate with `openssl rand -hex 32`
   - `STAGING_TEST_PASSWORD`: Set a secure password for staging test user
   - Database URL is automatically set by DO

3. **Deploy**:
   ```bash
   doctl apps create-deployment <app-id>
   ```

#### 2. Bootstrap Process

The bootstrap runs automatically on deploy:
1. Migrations run first (`alembic upgrade head`)
2. Bootstrap script creates:
   - Staging account (staging-corp)
   - Test user (staging@synteraiq.com)
   - Default workspace
3. API server starts

#### 3. Access Staging

- API: `https://staging.synteraiq.com/api/v1`
- Docs: `https://staging.synteraiq.com/docs`
- Health: `https://staging.synteraiq.com/health`

Test login:
```bash
curl -X POST https://staging.synteraiq.com/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "staging@synteraiq.com",
    "password": "<STAGING_TEST_PASSWORD>"
  }'
```

### Production (Digital Ocean App Platform)

#### 1. Production Setup

1. **Copy and modify app spec**:
   ```bash
   cp deploy/staging/app.yaml deploy/production/app.yaml
   ```
   
   Update:
   - Name: `synteraiq-production`
   - Domain: `api.synteraiq.com`
   - Branch: `main` or `production`
   - Database: `production: true`
   - Instance size: Scale as needed

2. **Create production bootstrap**:
   ```bash
   cp deploy/staging/bootstrap_staging.sh deploy/production/bootstrap_production.sh
   ```
   
   Modify to:
   - Use production account names
   - Create production admin user
   - Set production-specific settings

3. **Deploy to production**:
   ```bash
   doctl apps create --spec deploy/production/app.yaml
   ```

## Database Management

### Migrations

Migrations run automatically on deploy. To run manually:

```bash
# SSH into app
doctl apps console <app-id> --type shell

# Run migrations
alembic upgrade head
```

### Manual Bootstrap

If automatic bootstrap fails:

```bash
# SSH into app
doctl apps console <app-id> --type shell

# Run bootstrap
python3 scripts/bootstrap_mvp.py
```

## Environment Variables

### Required for All Environments

| Variable | Description | Example |
|----------|-------------|---------|
| `DATABASE_URL` | PostgreSQL connection string | `postgresql://...` |
| `JWT_SECRET_KEY` | Secret for JWT tokens | Generate with `openssl rand -hex 32` |
| `ENVIRONMENT` | Environment name | `development`, `staging`, `production` |

### Staging/Production Specific

| Variable | Description | Example |
|----------|-------------|---------|
| `STAGING_TEST_PASSWORD` | Password for test user | Strong password |
| `CORS_ORIGINS` | Allowed CORS origins | `https://app.synteraiq.com` |
| `LOG_LEVEL` | Logging level | `INFO`, `DEBUG`, `ERROR` |
| `SENTRY_DSN` | Error tracking (optional) | Sentry DSN URL |

## CI/CD Pipeline

### GitHub Actions (Optional)

Create `.github/workflows/deploy.yml`:

```yaml
name: Deploy to Staging

on:
  push:
    branches: [staging]

jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2
      
      - name: Install doctl
        uses: digitalocean/action-doctl@v2
        with:
          token: ${{ secrets.DIGITALOCEAN_ACCESS_TOKEN }}
      
      - name: Deploy to Digital Ocean
        run: |
          doctl apps create-deployment ${{ secrets.DO_APP_ID }}
```

## Monitoring

### Health Checks

- Local: `http://localhost:8000/health`
- Staging: `https://staging.synteraiq.com/health`
- Production: `https://api.synteraiq.com/health`

### Logs

View logs in Digital Ocean:
```bash
doctl apps logs <app-id> --follow
```

### Metrics

Digital Ocean provides built-in metrics:
- CPU usage
- Memory usage
- Response times
- Error rates

## Rollback

To rollback a deployment:

```bash
# List deployments
doctl apps list-deployments <app-id>

# Rollback to previous
doctl apps create-deployment <app-id> --rollback
```

## Security Checklist

- [ ] Strong JWT_SECRET_KEY
- [ ] Secure database passwords
- [ ] HTTPS only (handled by DO)
- [ ] CORS properly configured
- [ ] Environment variables marked as SECRET
- [ ] Database backups enabled
- [ ] Monitoring and alerts configured
- [ ] Rate limiting enabled
- [ ] SQL injection protection (SQLAlchemy)
- [ ] XSS protection (FastAPI)

## Troubleshooting

### Bootstrap Fails

1. Check database connection:
   ```bash
   doctl apps console <app-id> --type shell
   python3 -c "from sqlalchemy import create_engine; engine = create_engine('$DATABASE_URL'); engine.connect()"
   ```

2. Run bootstrap manually:
   ```bash
   python3 scripts/bootstrap_mvp.py
   ```

### API Not Starting

1. Check logs:
   ```bash
   doctl apps logs <app-id> --type run
   ```

2. Verify environment variables:
   ```bash
   doctl apps console <app-id> --type shell
   env | grep -E "(DATABASE|JWT|ENVIRONMENT)"
   ```

### Database Connection Issues

1. Check if database is accessible:
   ```bash
   doctl databases connection <db-id>
   ```

2. Verify SSL mode:
   - Digital Ocean requires `sslmode=require`

## Cost Optimization

### Staging
- Use smallest instance sizes
- Single node database
- Scale down during off-hours

### Production
- Start with professional-s instances
- Scale based on metrics
- Use database read replicas if needed
- Enable CDN for static assets