# SynteraIQ Engine - Development Setup Guide

## Prerequisites

- **Python 3.10+** (Recommended: Python 3.11)
- PostgreSQL 14+
- Redis (for caching and Celery)
- Git

## Quick Setup

### 1. Clone the Repository

```bash
git clone <repository-url>
cd synteraiq-engine
```

### 2. Automated Setup (Recommended)

**The easiest way is to use the automated setup task:**

```bash
# Complete initial setup with Python version detection
task setup

# If you need a completely fresh environment (removes existing venv)
task setup:fresh
```

The setup task will:
- 🐍 Automatically detect compatible Python version (3.10+)
- 📦 Create virtual environment with the best available Python
- 📦 Install all dependencies from requirements.txt
- 🐳 Start PostgreSQL and Redis services
- ✅ Verify everything is working

### 3. Manual Setup (If needed)

**Only if automated setup fails:**

```bash
# Check available Python versions
python3 --version  # If this shows 3.10+, use python3
python3.11 --version  # Or use specific version if available

# Create virtual environment with Python 3.11 (recommended)
python3.11 -m venv venv

# Or if your default python3 is 3.10+
python3 -m venv venv

# Activate virtual environment
source venv/bin/activate

# Upgrade pip and install dependencies
pip install --upgrade pip setuptools wheel
pip install -r requirements.txt
```

### 4. Environment Configuration

Copy the example environment file and configure:

```bash
cp .env.example .env
```

Edit `.env` with your configuration:
```env
# Database
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/synteraiq
SYNC_DATABASE_URL=postgresql://user:password@localhost:5432/synteraiq

# Redis
REDIS_URL=redis://localhost:6379/0

# Security
SECRET_KEY=your-secret-key-here
JWT_SECRET_KEY=your-jwt-secret-key-here

# API Keys (if needed)
OPENAI_API_KEY=your-openai-key
ANTHROPIC_API_KEY=your-anthropic-key
```

### 5. Database Setup

```bash
# Run database migrations
task db:init

# Or manually
alembic upgrade head

# Seed initial data (optional)
task db:seed
```

### 6. Start Development Server

```bash
# Using task (recommended)
task dev

# Or manually
uvicorn api_gateway.main:app --reload --host 0.0.0.0 --port 8000
```

## Common Issues and Solutions

### Issue 1: Python Version Error

**Error:** `ERROR: Could not find a version that satisfies the requirement click==8.2.1`

**Solution:** You're using Python < 3.10. Install Python 3.10+ and run fresh setup:

```bash
# For Ubuntu/Debian Linux:
sudo apt update
sudo apt install python3.11 python3.11-venv python3.11-dev build-essential

# For CentOS/RHEL/Fedora Linux:
sudo dnf install python3.11 python3.11-devel gcc

# For macOS:
brew install python@3.11

# Then run fresh setup:
task setup:fresh
```

### Issue 2: Database Connection Error

**Error:** `asyncpg.exceptions.InvalidCatalogNameError: database "synteraiq" does not exist`

**Solution:** Create the database:

```bash
# Connect to PostgreSQL
psql -U postgres

# Create database
CREATE DATABASE synteraiq;
\q

# Run migrations
task db:init
```

### Issue 3: Redis Connection Error

**Error:** `redis.exceptions.ConnectionError: Error 61 connecting to localhost:6379`

**Solution:** Start Redis:

```bash
# macOS
brew services start redis

# Linux
sudo systemctl start redis

# Or run in foreground
redis-server
```

### Issue 4: Import Errors

**Error:** Module import errors after setup

**Solution:** Ensure you're in the activated virtual environment:

```bash
# Check if venv is activated
which python
# Should show: /path/to/project/venv/bin/python

# If not, activate it
source venv/bin/activate
```

## Development Workflow

### Running Tests

```bash
# Run all tests
task test

# Run specific test file
pytest tests/test_proposals.py

# Run with coverage
pytest --cov=core_platform tests/
```

### Code Quality

```bash
# Run linting
task lint

# Format code
task format

# Type checking
task typecheck
```

### Database Operations

```bash
# Create new migration
task db:migration:new "description"

# Apply migrations
task db:init

# Reset database (CAUTION: Deletes all data)
task reset
```

## Project Structure

```
synteraiq-engine/
├── api_gateway/           # API layer (routers, contracts, dependencies)
│   ├── routers/          # FastAPI routers
│   ├── contracts/        # Pydantic models for API
│   └── dependencies/     # Dependency injection
├── core_platform/        # Business logic layer
│   ├── entities/        # SQLAlchemy ORM models
│   ├── services/        # Business logic services
│   └── repositories/    # Data access layer
├── flow/                # Workflow engine
├── assistants/          # AI assistants
├── tests/              # Test suite
├── alembic/            # Database migrations
└── docs/               # Documentation
```

## Useful Commands

```bash
# Development
task dev              # Start development server
task setup           # Initial project setup
task reset           # Reset database and setup

# Database
task db:init         # Run migrations
task db:seed         # Seed test data
task db:reset        # Drop and recreate database

# Testing
task test            # Run tests
task test:coverage   # Run tests with coverage

# Code Quality
task lint            # Run linters
task format          # Format code
task typecheck       # Type checking

# Utilities
task clean           # Clean temporary files
task down           # Stop all services
```

## Test Credentials

For development and testing:

- **Email:** test@example.com
- **Password:** Test@123
- **Account:** Example Corporation

## Support

If you encounter issues not covered here:

1. Check the [CLAUDE.md](./CLAUDE.md) file for architecture guidelines
2. Review recent commits for changes
3. Contact the development team

## Important Notes

1. **Never commit `.env` file** - It contains secrets
2. **Always use virtual environment** - Avoid system Python pollution
3. **Run migrations after pulling** - Database schema might have changed
4. **Use Python 3.10+** - Required for dependency compatibility
5. **Test before committing** - Run `task test` before pushing changes

---

Last Updated: January 2025