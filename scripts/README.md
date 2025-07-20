# Synteraiq Engine - Scripts

This folder contains all the startup and utility scripts for the Synteraiq Engine project.

## 📁 Scripts Overview

| Script | Description | Usage |
|--------|-------------|-------|
| `start_backend.sh` | Start the FastAPI backend server | `./scripts/start_backend.sh` |
| `start_dev.sh` | Start backend in development mode with enhanced logging | `./scripts/start_dev.sh` |
| `test_startup.sh` | Test startup configuration and dependencies | `./scripts/test_startup.sh` |
| `init-test-data.sh` | Initialize database with test data | `./scripts/init-test-data.sh` |

### 🏗️ Infrastructure Scripts

| Script | Description | Usage |
|--------|-------------|-------|
| `start_infrastructure.sh` | Start all infrastructure services (PostgreSQL, Redis, Temporal) | `./scripts/start_infrastructure.sh` |
| `start_postgres.sh` | Start PostgreSQL database only | `./scripts/start_postgres.sh` |
| `start_redis.sh` | Start Redis cache only | `./scripts/start_redis.sh` |
| `start_temporal.sh` | Start Temporal workflow engine only | `./scripts/start_temporal.sh` |
| `stop_infrastructure.sh` | Stop all infrastructure services | `./scripts/stop_infrastructure.sh` |
| `status_infrastructure.sh` | Check status of all infrastructure services | `./scripts/status_infrastructure.sh` |

### 🔧 Installation & Upgrade Scripts

| Script | Description | Usage |
|--------|-------------|-------|
| `install.sh` | Complete installation of all dependencies and services | `./scripts/install.sh` |
| `upgrade.sh` | Upgrade existing installations and dependencies | `./scripts/upgrade.sh` |
| `clean_install.sh` | Clean installation (removes existing data) | `./scripts/clean_install.sh` |
| `check_system.sh` | Comprehensive system check and validation | `./scripts/check_system.sh` |

## 🚀 Quick Start

### Backend Development
1. **Test Configuration**: `./scripts/test_startup.sh`
2. **Initialize Test Data**: `./scripts/init-test-data.sh`
3. **Start Backend**: `./scripts/start_backend.sh`
4. **Start Development**: `./scripts/start_dev.sh`

### Infrastructure Services
1. **Start All Infrastructure**: `./scripts/start_infrastructure.sh`
2. **Check Status**: `./scripts/status_infrastructure.sh`
3. **Stop Services**: `./scripts/stop_infrastructure.sh`

### Installation & Setup
1. **System Check**: `./scripts/check_system.sh`
2. **Fresh Installation**: `./scripts/install.sh`
3. **Upgrade Existing**: `./scripts/upgrade.sh`
4. **Clean Installation**: `./scripts/clean_install.sh`

## 📖 Detailed Documentation

For detailed information about each script, see [STARTUP_SCRIPTS_README.md](./STARTUP_SCRIPTS_README.md).

## 🔧 Script Features

- ✅ **Automatic Directory Navigation**: Scripts automatically change to project root
- ✅ **Virtual Environment Management**: Proper Python interpreter selection
- ✅ **Process Management**: Kills existing processes before starting
- ✅ **Error Handling**: Comprehensive checks and error messages
- ✅ **Development Ready**: Includes debugging and logging features 