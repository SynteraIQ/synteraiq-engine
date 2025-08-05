# Synteraiq Engine - Vercel Deployment Guide

## Prerequisites

1. **Vercel Account**: Sign up at [vercel.com](https://vercel.com)
2. **Git Repository**: Push your code to GitHub/GitLab
3. **Database**: Set up PostgreSQL (Supabase, Neon, or Railway)
4. **Temporal**: Set up Temporal Cloud or self-hosted instance

## Step-by-Step Deployment

### 1. Database Setup

**Option A: Supabase (Recommended)**
```bash
# 1. Go to https://supabase.com
# 2. Create new project
# 3. Get connection string from Settings > Database
# 4. Copy the connection string
```

**Option B: Neon**
```bash
# 1. Go to https://neon.tech
# 2. Create new project
# 3. Get connection string
# 4. Copy the connection string
```

### 2. Environment Variables

Set these in Vercel dashboard or via CLI:

```bash
# Database
DATABASE_URL=postgresql://username:password@host:port/database

# Security
SECRET_KEY=your-super-secret-key-here
JWT_SECRET=your-jwt-secret-here

# Temporal
TEMPORAL_HOST=your-temporal-host
TEMPORAL_PORT=7233
TEMPORAL_NAMESPACE=default

# Redis (optional)
REDIS_URL=redis://your-redis-url

# CORS
ALLOWED_ORIGINS=https://your-frontend-domain.com
```

### 3. Deploy to Vercel

```bash
# Install Vercel CLI
npm install -g vercel

# Login to Vercel
vercel login

# Deploy
./deploy.sh

# Or manually:
vercel --prod
```

### 4. Database Migration

After deployment, run migrations:

```bash
# Via Vercel Functions
curl https://your-app.vercel.app/migrate

# Or via Vercel CLI
vercel functions invoke migrate
```

### 5. Verify Deployment

```bash
# Health check
curl https://your-app.vercel.app/health

# API docs
curl https://your-app.vercel.app/docs
```

## Configuration Files

- `vercel.json`: Vercel configuration
- `api/index.py`: Main API entry point
- `api/requirements.txt`: Python dependencies
- `runtime.txt`: Python version
- `api/migrate.py`: Database migration script

## Troubleshooting

### Common Issues

1. **Database Connection Error**
   - Verify DATABASE_URL is correct
   - Check database is accessible from Vercel
   - Ensure SSL is properly configured

2. **Import Errors**
   - Check all dependencies in requirements.txt
   - Verify Python version compatibility
   - Ensure proper file structure

3. **Temporal Connection Issues**
   - Verify Temporal service is running
   - Check network connectivity
   - Ensure proper authentication

### Performance Optimization

- Use connection pooling for database
- Implement caching strategies
- Optimize cold start times
- Monitor function execution times

## Monitoring

- **Vercel Analytics**: Built-in in dashboard
- **Function Logs**: Monitor in Vercel dashboard
- **Error Tracking**: Set up Sentry integration

## Security

- Use environment variables for secrets
- Enable CORS properly
- Implement rate limiting
- Regular security updates
- Use HTTPS (automatic with Vercel)

## Support

For issues:
1. Check Vercel function logs
2. Verify environment variables
3. Test database connectivity
4. Review deployment configuration
