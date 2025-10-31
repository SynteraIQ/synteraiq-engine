# 🚀 Synteraiq Engine - Backend API

## Overview

Synteraiq Engine is a powerful backend API built with FastAPI, featuring:

- **FastAPI**: Modern, fast web framework for building APIs
- **PostgreSQL**: Robust relational database
- **Temporal**: Workflow orchestration engine
- **SQLAlchemy**: Database ORM
- **Pydantic**: Data validation and serialization

## 📚 Documentation

- **[Onboarding Guide](ONBOARDING.md)** - Start here if you're new to the project!
- **[Best Practices](BEST_PRACTICES.md)** - Code style, patterns, and guidelines
- **[Architecture Docs](docs/architecture/)** - System design and architecture
- **[Connect IQ](./docs/connect_iq/README.md)** - ⭐ **Microsoft 365 Integration** (Azure SSO + MSAL + Outlook/OneDrive/Teams)

## 🎯 Quick Start

### Prerequisites
- [Task](https://taskfile.dev/installation/) - Task runner
- [Docker & Docker Compose](https://docs.docker.com/get-docker/) - Container runtime
- Python 3.11+

### Installation (One Command!)
```bash
# Clone the repository
git clone <repository-url>
cd synteraiq-engine

# Complete setup: Python env, Docker services, database, demo data, test user
task setup

# Start development server
task dev
```

The `task setup` command will:
1. ✅ Create Python virtual environment
2. ✅ Install all dependencies
3. ✅ Start Docker services (PostgreSQL, Temporal)
4. ✅ Initialize database with tables
5. ✅ Create demo data (accounts, workspaces, users)
6. ✅ Add test user for quick login
7. ✅ Display credentials and next steps

### Alternative: Manual Setup
```bash
# 1. Create virtual environment and install dependencies
task setup:python

# 2. Start infrastructure services
task services:up

# 3. Initialize database
task db:init

# 4. Start development server
task api:dev
```

### Restarting Services

#### Restart Only Backend Server

**Option 1: Using the restart script**
```bash
./scripts/setup/restart-backend.sh
```

**Option 2: Manual restart**
```bash
# 1. Find the backend process
ps aux | grep -E "uvicorn|fastapi|main:app" | grep -v grep

# 2. Stop the backend (replace PID with actual process ID)
kill <PID>

# 3. Start the backend again
cd synteraiq-engine
./venv/bin/python -m uvicorn apps.api.main:app --host 0.0.0.0 --port 5002 --reload
```

#### Restart Docker Services
```bash
# Restart all services
docker-compose restart

# Restart specific service
docker-compose restart postgres
docker-compose restart redis
docker-compose restart temporal
```

## 🌐 Access URLs

- **API Gateway**: http://localhost:8000
- **API Documentation**: http://localhost:8000/docs
- **API ReDoc**: http://localhost:8000/redoc
- **Temporal UI**: http://localhost:8233

## 🔐 Test Credentials

After running `task setup`, you can login with:

**Quick Test User:**
- Email: `test@example.com`
- Password: `Test@123`

**Demo Users:**
- Admin: `admin@demo.com` / `Admin@123`
- Manager: `manager@demo.com` / `Manager@123`
- User: `user@demo.com` / `User@123`

## 📁 Project Structure

```
synteraiq-engine/
├── apps/
│   ├── api/              # FastAPI application
│   │   ├── routers/      # API endpoints
│   │   ├── entities/       # Database models
│   │   ├── schemas/      # Pydantic schemas
│   │   ├── services/     # Business logic
│   │   ├── middleware/   # Custom middleware
│   │   └── utils/        # Utility functions
│   └── temporal-worker/  # Temporal workflows
├── requirements.txt
├── run_server.py
├── setup-fresh-install.sh
├── setup-quick.sh
├── cleanup.sh
├── start-all.sh
└── DEVELOPER_ONBOARDING.md
```

## 🛠️ Development

### Common Tasks
```bash
# Development workflow
task dev                    # Start full development environment
task api:dev               # Start only FastAPI server
task worker                # Start Python Temporal worker

# Service management
task services:up           # Start infrastructure (DB, Temporal)
task services:down         # Stop all services
task services:status       # Check service status
task services:logs         # View service logs

# Database operations
task db:reset              # Reset database (drop/recreate)
task db:init               # Initialize with test data
task db:shell              # Open PostgreSQL shell (via Docker)

# Testing
task test                  # Run all tests
task test:api              # Test API endpoints
task test:auth             # Test authentication
task test:capex            # Test CapEx workflows

# Maintenance
task clean                 # Clean cache and temp files
task clean:all             # Clean everything including Docker volumes
task info                  # Show project URLs and info
```

### Environment Configuration
```bash
# Copy environment template and customize
cp .env.example .env
# Edit .env with your specific settings
```

## 🔧 Configuration

### Environment Variables

The setup scripts automatically create environment files:

#### Backend (.env)
```bash
# Database
DATABASE_URL=postgresql://localhost/synteraiq_engine
DB_HOST=localhost
DB_PORT=5432

# API
API_HOST=0.0.0.0
API_PORT=5001
DEBUG=true

# JWT
JWT_SECRET_KEY=your-secret-key
JWT_ALGORITHM=HS256

# Temporal
TEMPORAL_HOST=localhost
TEMPORAL_PORT=7233
```

## 🧪 Testing

### Backend Testing
```bash
# Activate virtual environment
source venv/bin/activate

# Run all tests
pytest

# Run specific test file
pytest tests/test_api.py

# Run with coverage
pytest --cov=apps
```

## 🐛 Troubleshooting

### Common Issues

#### Port Already in Use
```bash
# Find process using port
lsof -i :5001
lsof -i :7233

# Kill process
kill -9 <PID>
```

#### Database Connection Issues
```bash
# Check PostgreSQL status
brew services list | grep postgresql

# Restart PostgreSQL
brew services restart postgresql@15

# Check database exists
psql -l | grep synteraiq_engine
```

#### Python Environment Issues
```bash
# Recreate virtual environment
rm -rf venv/
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

#### Temporal Issues
```bash
# Check Temporal server
temporal server status

# Restart Temporal
pkill -f temporal
temporal server start-dev --db-filename /tmp/temporal.db
```

## 📚 Useful Commands

### Development
```bash
# Start all services
./start-all.sh

# Stop all services
pkill -f "python.*run_server"
pkill -f "temporal"

# Reset database
dropdb synteraiq_engine
createdb synteraiq_engine
psql -d synteraiq_engine -f scripts/db/init-db.sql

# Clean cache
find . -type d -name "__pycache__" -exec rm -rf {} +
find . -type f -name "*.pyc" -delete
```

### Git Workflow
```bash
# Create feature branch
git checkout -b feature/your-feature-name

# Commit changes
git add .
git commit -m "feat: add your feature description"

# Push to remote
git push origin feature/your-feature-name

# Create pull request
# Use conventional commit messages
```

## 📞 Support

### Getting Help
1. Check the [DEVELOPER_ONBOARDING.md](DEVELOPER_ONBOARDING.md) for detailed information
2. Review existing issues on GitHub
3. Ask in team chat
4. Create a new issue with detailed information

### Useful Resources
- [FastAPI Documentation](https://fastapi.tiangolo.com/)
- [Temporal Documentation](https://docs.temporal.io/)
- [PostgreSQL Documentation](https://www.postgresql.org/docs/)
- [SQLAlchemy Documentation](https://docs.sqlalchemy.org/)

## 🎉 Success!

Once you've completed the setup, you should have:

✅ **Backend API** running on http://localhost:5001
✅ **Temporal UI** running on http://localhost:8233
✅ **Database** initialized and ready
✅ **All dependencies** installed and configured

---

**Happy coding! 🚀**

For detailed development guidelines, see [DEVELOPER_ONBOARDING.md](DEVELOPER_ONBOARDING.md)
