# 🚀 Synteraiq Platform - Multi-Developer Setup

## Overview

This repository contains a comprehensive multi-developer setup for the Synteraiq Platform, featuring:

- **Backend**: FastAPI with Python 3.11
- **Frontend**: Next.js 14 with TypeScript
- **Database**: PostgreSQL 15
- **Workflow Engine**: Temporal
- **Package Management**: npm (frontend), pip (backend)

## 🎯 Quick Start for New Developers

### Prerequisites
- macOS (recommended) or Linux
- Git
- Homebrew (macOS) or equivalent package manager

### Fresh Installation
```bash
# Clone the repository
git clone <repository-url>
cd synteraiq-platform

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
cd synteraiq-engine
./start-dev.sh

# Terminal 4: Frontend
cd synteraiq-ui
./start-dev.sh
```

## 🌐 Access URLs

- **Frontend (Admin Dashboard)**: http://localhost:3000
- **Backend API**: http://localhost:5001
- **API Documentation**: http://localhost:5001/docs
- **Temporal UI**: http://localhost:8233

## 📁 Project Structure

```
synteraiq-platform/
├── synteraiq-engine/          # Backend API
│   ├── apps/
│   │   ├── api/              # FastAPI application
│   │   └── temporal-worker/  # Temporal workflows
│   ├── requirements.txt
│   └── run_server.py
├── synteraiq-ui/             # Frontend applications
│   ├── apps/
│   │   ├── admin/           # Admin dashboard
│   │   ├── runtime/         # Runtime application
│   │   └── website/         # Public website
│   ├── packages/            # Shared packages
│   └── package.json
├── setup-fresh-install.sh   # Complete installation
├── setup-quick.sh          # Quick setup
├── cleanup.sh              # Environment cleanup
├── start-all.sh            # Start all services
└── DEVELOPER_ONBOARDING.md # Detailed developer guide
```

## 🛠️ Development Guidelines

### Backend Development (FastAPI)

#### Key Commands
```bash
cd synteraiq-engine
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
synteraiq-engine/apps/api/
├── routers/          # API endpoints
├── models/           # Database models
├── schemas/          # Pydantic schemas
├── services/         # Business logic
├── middleware/       # Custom middleware
└── utils/           # Utility functions
```

### Frontend Development (Next.js)

#### Key Commands
```bash
cd synteraiq-ui

# Install dependencies
npm install

# Start development server
npm run dev

# Build for production
npm run build

# Run tests
npm test
```

#### Project Structure
```
synteraiq-ui/
├── apps/admin/       # Admin dashboard
├── apps/runtime/     # Runtime application
├── apps/website/     # Public website
└── packages/         # Shared packages
    ├── ui-kit/      # UI components
    ├── utils/       # Utility functions
    └── hooks/       # Custom hooks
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

#### Frontend (.env.local)
```bash
# API
NEXT_PUBLIC_API_URL=http://localhost:5001
NEXT_PUBLIC_APP_URL=http://localhost:3000

# Authentication
NEXTAUTH_URL=http://localhost:3000
NEXTAUTH_SECRET=your-secret-key

# Development
NODE_ENV=development
DEBUG=true
```

## 🧪 Testing

### Backend Testing
```bash
cd synteraiq-engine
source venv/bin/activate

# Run all tests
pytest

# Run specific test file
pytest tests/test_api.py

# Run with coverage
pytest --cov=apps
```

### Frontend Testing
```bash
cd synteraiq-ui

# Run all tests
npm test

# Run tests in watch mode
npm test -- --watch

# Run tests with coverage
npm test -- --coverage
```

## 🐛 Troubleshooting

### Common Issues

#### Port Already in Use
```bash
# Find process using port
lsof -i :5001
lsof -i :3000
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

#### Node Modules Issues
```bash
# Clear npm cache
npm cache clean --force

# Remove node_modules
rm -rf node_modules/
rm -rf */node_modules/

# Reinstall
npm install
```

#### Python Environment Issues
```bash
# Recreate virtual environment
rm -rf venv/
python3.11 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## 📚 Useful Commands

### Development
```bash
# Start all services
./start-all.sh

# Stop all services
pkill -f "python.*run_server"
pkill -f "temporal"
pkill -f "node.*dev"

# Reset database
dropdb synteraiq_engine
createdb synteraiq_engine
python init-db.sql

# Clean cache
find . -type d -name "__pycache__" -exec rm -rf {} +
find . -type f -name "*.pyc" -delete
rm -rf node_modules/
rm -rf .next/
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
- [Next.js Documentation](https://nextjs.org/docs)
- [Temporal Documentation](https://docs.temporal.io/)
- [PostgreSQL Documentation](https://www.postgresql.org/docs/)

## 🎉 Success!

Once you've completed the setup, you should have:

✅ **Backend API** running on http://localhost:5001  
✅ **Frontend Admin** running on http://localhost:3000  
✅ **Temporal UI** running on http://localhost:8233  
✅ **Database** initialized and ready  
✅ **All dependencies** installed and configured  

---

**Happy coding! 🚀**

For detailed development guidelines, see [DEVELOPER_ONBOARDING.md](DEVELOPER_ONBOARDING.md) 