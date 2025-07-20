# 🚀 Synteraiq Engine - Backend API

## Overview

Synteraiq Engine is a powerful backend API built with FastAPI, featuring:

- **FastAPI**: Modern, fast web framework for building APIs
- **PostgreSQL**: Robust relational database
- **Temporal**: Workflow orchestration engine
- **SQLAlchemy**: Database ORM
- **Pydantic**: Data validation and serialization

## 🎯 Quick Start

### Prerequisites
- macOS (recommended) or Linux
- Git
- Homebrew (macOS) or equivalent package manager

### Fresh Installation
```bash
# Clone the repository
git clone <repository-url>
cd synteraiq-engine

# Run fresh installation (recommended for new developers)
./setup-fresh-install.sh
```

### Quick Setup (for existing developers)
```bash
# Quick setup for existing developers
./setup-quick.sh
```

## 🧹 Environment Management

### Cleanup (when you need a fresh start)
```bash
# Clean up the entire environment
./cleanup.sh

# Then run fresh installation
./setup-fresh-install.sh
```

## 🚀 Development Workflow

### Start All Services (Recommended)
```bash
./start-all.sh
```

### Start Services Individually
```bash
# Terminal 1: Temporal Server
./start-temporal.sh

# Terminal 2: Temporal Worker
./start-worker.sh

# Terminal 3: Backend API
./start-dev.sh
```

## 🌐 Access URLs

- **Backend API**: http://localhost:5001
- **API Documentation**: http://localhost:5001/docs
- **Temporal UI**: http://localhost:8233

## 📁 Project Structure

```
synteraiq-engine/
├── apps/
│   ├── api/              # FastAPI application
│   │   ├── routers/      # API endpoints
│   │   ├── models/       # Database models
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

## 🛠️ Development Guidelines

### Backend Development (FastAPI)

#### Key Commands
```bash
# Activate virtual environment
source venv/bin/activate

# Run server
python run_server.py

# Run tests
pytest

# Database migrations
python -m alembic upgrade head
```

#### Project Structure
```
apps/api/
├── routers/          # API endpoints
├── models/           # Database models
├── schemas/          # Pydantic schemas
├── services/         # Business logic
├── middleware/       # Custom middleware
└── utils/           # Utility functions
```

### Database Development

#### PostgreSQL Setup
```bash
# Start PostgreSQL
brew services start postgresql@15

# Connect to database
psql synteraiq_engine

# Create new migration
python -m alembic revision --autogenerate -m "description"
```

#### Database Guidelines
- Use SQLAlchemy ORM
- Implement proper foreign key relationships
- Add database indexes for performance
- Use transactions for data consistency

### Workflow Development (Temporal)

#### Project Structure
```
apps/temporal-worker/
├── main.go          # Worker entry point
├── workflows/       # Workflow definitions
└── activities/      # Activity implementations
```

#### Key Commands
```bash
cd apps/temporal-worker

# Run worker
go run main.go

# Build worker
go build -o worker main.go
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
python3.11 -m venv venv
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
python init-db.sql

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
