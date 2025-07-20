# Synteraiq Engine - Startup Scripts

This document describes the updated startup scripts that include the correct Python interpreter and PYTHONPATH configuration.

## 🚀 Available Scripts

### 1. `scripts/start_backend.sh` - Basic Backend Server
Starts the FastAPI backend server with proper configuration.

**Usage:**
```bash
./scripts/start_backend.sh
```

**Features:**
- ✅ Uses virtual environment Python (`./venv/bin/python`)
- ✅ Sets PYTHONPATH for module resolution
- ✅ Kills existing processes on port 5001
- ✅ Starts with auto-reload enabled
- ✅ Includes all FastAPI routers

### 2. `scripts/start_dev.sh` - Development Environment
Starts the backend server with development features and additional checks.

**Usage:**
```bash
./scripts/start_dev.sh
```

**Features:**
- ✅ All features from `start_backend.sh`
- ✅ Checks if virtual environment exists
- ✅ Verifies PostgreSQL is running
- ✅ Enhanced logging (debug level)
- ✅ Helpful startup messages with URLs

### 3. `scripts/test_startup.sh` - Configuration Test
Tests the startup configuration to ensure everything is ready.

**Usage:**
```bash
./scripts/test_startup.sh
```

**Checks:**
- ✅ Virtual environment exists
- ✅ FastAPI is installed
- ✅ Main app can be imported
- ✅ PostgreSQL is running

### 4. `scripts/init-test-data.sh` - Test Data Initialization
Initializes the database with test data for development.

**Usage:**
```bash
./scripts/init-test-data.sh
```

**Features:**
- ✅ Drops and recreates all tables
- ✅ Creates test account, organization, and user
- ✅ Sets up user roles and permissions
- ✅ Uses proper password hashing

## 🔧 Technical Details

### Correct Configuration
The scripts now use the proper configuration that was discovered during troubleshooting:

```bash
# ✅ Correct way to start the server
source venv/bin/activate && PYTHONPATH=. ./venv/bin/python -m uvicorn apps.api.main:app --reload --host 0.0.0.0 --port 5001
```

### Key Changes Made

1. **Python Interpreter**: Uses `./venv/bin/python` instead of `python`
2. **PYTHONPATH**: Sets `PYTHONPATH=.` for module resolution
3. **Process Management**: Kills existing uvicorn processes before starting
4. **Error Handling**: Added checks for virtual environment and PostgreSQL
5. **Directory Management**: Scripts automatically change to project root

## 📋 Prerequisites

Before running the startup scripts, ensure:

1. **Virtual Environment**: Run `./setup-backend.sh` or `./setup-fresh-install.sh`
2. **PostgreSQL**: Running on localhost:5432
3. **Test Data**: Run `./scripts/init-test-data.sh` for test data

## 🌐 Available Endpoints

Once the server is running, these endpoints are available:

- **API Base**: http://localhost:5001
- **Health Check**: http://localhost:5001/health
- **API Documentation**: http://localhost:5001/docs
- **Auth Test**: http://localhost:5001/auth/test-token
- **User Info**: http://localhost:5001/auth/me

## 🧪 Test Credentials

- **Email**: `test@example.com`
- **Account**: Test Account
- **Organization**: Test Organization
- **Role**: Super Admin

## 🔍 Troubleshooting

### Common Issues

1. **"No module named 'fastapi'"**
   - Solution: Ensure virtual environment is activated and FastAPI is installed

2. **"Address already in use"**
   - Solution: The script automatically kills existing processes, but you can manually run:
     ```bash
     pkill -f "uvicorn.*5001" || true
     ```

3. **"Module not found" errors**
   - Solution: Ensure PYTHONPATH is set correctly

### Testing Configuration

Run the test script to verify everything is set up correctly:
```bash
./scripts/test_startup.sh
```

## 📝 Script Dependencies

The scripts depend on these files being present:
- `venv/` - Virtual environment directory
- `apps/api/main.py` - FastAPI application
- `requirements.txt` - Python dependencies

## 🎯 Quick Start

1. **Setup**: `./setup-fresh-install.sh`
2. **Test Data**: `./scripts/init-test-data.sh`
3. **Start Server**: `./scripts/start_backend.sh`
4. **Test**: Visit http://localhost:5001/auth/test-token

## 🔄 Development Workflow

For development, use:
```bash
./scripts/start_dev.sh
```

This provides enhanced logging and better error messages for debugging.

## 📁 Script Organization

All scripts are now organized in the `scripts/` folder for better project structure:

```
synteraiq-engine/
├── scripts/
│   ├── start_backend.sh
│   ├── start_dev.sh
│   ├── test_startup.sh
│   ├── init-test-data.sh
│   └── STARTUP_SCRIPTS_README.md
├── apps/
├── venv/
└── ...
```

This organization makes it easier to:
- Find and manage all startup scripts
- Keep the project root clean
- Maintain consistent script locations
- Share scripts across team members 