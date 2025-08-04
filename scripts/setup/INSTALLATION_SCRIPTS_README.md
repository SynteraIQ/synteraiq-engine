# Synteraiq Engine - Installation & Upgrade Scripts Documentation

This document provides detailed information about the installation and upgrade scripts for the Synteraiq Engine project.

## 🚀 Installation Scripts Overview

The Synteraiq Engine provides comprehensive scripts for installation, upgrade, and system management:

| Script | Purpose | Use Case |
|--------|---------|----------|
| `install.sh` | Complete fresh installation | New development environment setup |
| `upgrade.sh` | Upgrade existing installation | Update dependencies and services |
| `clean_install.sh` | Clean installation | Remove everything and start fresh |
| `check_system.sh` | System validation | Verify prerequisites and configuration |

## 📋 Prerequisites

Before running installation scripts, ensure:

1. **Operating System**: macOS or Linux (Ubuntu/Debian/CentOS/RHEL)
2. **Package Manager**: Homebrew (macOS) or apt/yum/dnf (Linux)
3. **Internet Connection**: Required for downloading dependencies
4. **Administrative Access**: Required for system package installation

## 🚀 Available Scripts

### 1. `scripts/setup/install.sh` - Complete Installation
Performs a complete installation of the Synteraiq Engine development environment.

**Usage:**
```bash
./scripts/setup/install.sh
```

**What it installs:**
- ✅ **System Dependencies**: Python 3, Node.js, Go, PostgreSQL, Redis, Docker
- ✅ **Python Environment**: Virtual environment with all dependencies
- ✅ **Go Environment**: Go modules and dependencies for Temporal worker
- ✅ **Database Setup**: PostgreSQL database creation and initialization
- ✅ **Infrastructure Services**: Docker containers for PostgreSQL, Redis, Temporal, Temporal worker
- ✅ **Testing**: Validates all installations and connections

**Features:**
- ✅ **Cross-Platform**: Supports macOS and Linux
- ✅ **Automatic Detection**: Detects OS and package managers
- ✅ **Error Handling**: Comprehensive validation and error reporting
- ✅ **Service Management**: Starts infrastructure services automatically
- ✅ **Health Checks**: Tests all installations and connections

**Installation Process:**
1. **System Requirements Check**: Validates OS and prerequisites
2. **System Dependencies**: Installs Python, Node.js, Go, PostgreSQL, Redis, Docker
3. **Python Environment**: Creates virtual environment and installs dependencies
4. **Go Environment**: Sets up Go modules for Temporal worker
5. **Database Setup**: Creates PostgreSQL database and runs initialization
6. **Infrastructure Services**: Starts Docker containers for services including Temporal worker
7. **Testing**: Validates all installations and connections

### 2. `scripts/setup/upgrade.sh` - Upgrade Existing Installation
Upgrades an existing Synteraiq Engine installation with latest dependencies.

**Usage:**
```bash
./scripts/setup/upgrade.sh
```

**What it upgrades:**
- ✅ **System Packages**: Updates package managers and system packages
- ✅ **Python Packages**: Upgrades all Python dependencies
- ✅ **Node.js Packages**: Updates npm packages (if applicable)
- ✅ **Docker Images**: Pulls latest Docker images
- ✅ **Database Schema**: Runs migrations (if available)

**Features:**
- ✅ **Backup Creation**: Creates backup before upgrading
- ✅ **Selective Upgrades**: Optional upgrades to latest versions
- ✅ **Rollback Support**: Backup files for potential rollback
- ✅ **Service Restart**: Restarts infrastructure services
- ✅ **Testing**: Validates upgraded system

**Upgrade Process:**
1. **Backup Creation**: Creates timestamped backup of current state
2. **System Updates**: Updates package managers and system packages
3. **Python Upgrades**: Upgrades pip, setuptools, and all packages
4. **Node.js Upgrades**: Updates npm packages (optional)
5. **Docker Upgrades**: Pulls latest images and restarts services
6. **Database Migrations**: Runs schema updates (if available)
7. **Testing**: Validates upgraded system

### 3. `scripts/setup/clean_install.sh` - Clean Installation
Removes all existing installations and performs a clean setup.

**Usage:**
```bash
./scripts/setup/clean_install.sh
```

**⚠️ WARNING**: This script will DELETE ALL DATA!

**What it removes:**
- 🗑️ **Virtual Environment**: Removes Python virtual environment
- 🗑️ **Node Modules**: Removes Node.js dependencies
- 🗑️ **Docker Resources**: Stops and removes containers, volumes, images
- 🗑️ **Cache Files**: Cleans Python cache and temporary files
- 🗑️ **Database Files**: Removes local database files

**Features:**
- ✅ **Safety Confirmation**: Requires explicit confirmation
- ✅ **Service Cleanup**: Stops all running services
- ✅ **Complete Removal**: Removes all project-related files
- ✅ **Docker Cleanup**: Removes containers, volumes, and images
- ✅ **Optional Installation**: Option to run fresh installation

**Clean Installation Process:**
1. **Warning Display**: Shows what will be removed
2. **Confirmation**: Requires "YES" confirmation
3. **Service Stop**: Stops all running services
4. **File Removal**: Removes all project files and directories
5. **Docker Cleanup**: Removes Docker resources
6. **Optional Install**: Option to run fresh installation

### 4. `scripts/setup/check_system.sh` - System Validation
Comprehensive system check and validation script.

**Usage:**
```bash
./scripts/setup/check_system.sh
```

**What it checks:**
- ✅ **System Information**: OS, architecture, CPU, memory
- ✅ **Prerequisites**: Python, Node.js, PostgreSQL, Redis, Docker
- ✅ **Project Structure**: Virtual environment, dependencies
- ✅ **Port Availability**: All required service ports
- ✅ **Service Status**: Infrastructure services status
- ✅ **Connections**: Database and Redis connectivity

**Features:**
- ✅ **Comprehensive Check**: Validates all system components
- ✅ **Version Validation**: Checks minimum version requirements
- ✅ **Port Scanning**: Verifies port availability
- ✅ **Service Testing**: Tests service connectivity
- ✅ **Detailed Reporting**: Provides clear status and recommendations

**Check Categories:**
1. **System Information**: OS, kernel, architecture, resources
2. **Prerequisites**: All required software and tools
3. **Project Structure**: Virtual environment and dependencies
4. **Port Availability**: Service port conflicts
5. **Infrastructure Services**: Docker services status
6. **Database Connections**: PostgreSQL and Redis connectivity

## 🔧 Installation Requirements

### System Requirements

**Minimum Requirements:**
- **CPU**: 2 cores
- **Memory**: 4GB RAM
- **Storage**: 10GB free space
- **Network**: Internet connection

**Recommended Requirements:**
- **CPU**: 4+ cores
- **Memory**: 8GB+ RAM
- **Storage**: 20GB+ free space
- **Network**: Stable internet connection

### Software Requirements

**Required Software:**
- **Python**: 3.11+ (or 3.8+ minimum)
- **Node.js**: 18.0.0+
- **Go**: 1.20.0+ (for Temporal worker)
- **PostgreSQL**: 13.0+
- **Redis**: 6.0.0+
- **Docker**: 20.0.0+
- **Docker Compose**: 2.0.0+

**Package Managers:**
- **macOS**: Homebrew
- **Ubuntu/Debian**: apt
- **CentOS/RHEL**: yum/dnf

## 🌐 Installation Scenarios

### Scenario 1: Fresh Development Environment
```bash
# 1. Check system requirements
./scripts/setup/check_system.sh

# 2. Install everything
./scripts/setup/install.sh

# 3. Initialize test data
./scripts/test/init-test-data.sh

# 4. Start development
./scripts/setup/start_dev.sh
```

### Scenario 2: Upgrading Existing Installation
```bash
# 1. Check current state
./scripts/setup/check_system.sh

# 2. Upgrade everything
./scripts/setup/upgrade.sh

# 3. Test upgraded system
./scripts/test/test_startup.sh

# 4. Start services
./scripts/setup/start_infrastructure.sh
```

### Scenario 3: Clean Installation
```bash
# 1. Clean everything (WARNING: Deletes all data)
./scripts/setup/clean_install.sh

# 2. Fresh installation
./scripts/setup/install.sh

# 3. Setup development environment
./scripts/test/init-test-data.sh
```

### Scenario 4: Troubleshooting
```bash
# 1. Comprehensive system check
./scripts/setup/check_system.sh

# 2. Fix issues based on recommendations
./scripts/setup/install.sh  # or specific fixes

# 3. Test system
./scripts/test/test_startup.sh
```

## 🔍 Troubleshooting

### Common Installation Issues

1. **"Homebrew not found" (macOS)**
   - Solution: Install Homebrew from https://brew.sh/
   ```bash
   /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
   ```

2. **"Docker not running"**
   - Solution: Start Docker Desktop (macOS) or Docker daemon (Linux)
   - macOS: Open Docker Desktop application
   - Linux: `sudo systemctl start docker`

3. **"Permission denied"**
   - Solution: Use sudo for system package installation
   ```bash
   sudo ./scripts/setup/install.sh
   ```

4. **"Port already in use"**
   - Solution: Stop existing services
   ```bash
   ./scripts/setup/stop_infrastructure.sh
   # or manually
   lsof -ti:5432 | xargs kill -9
   ```

5. **"Virtual environment not found"**
   - Solution: Run installation script
   ```bash
   ./scripts/setup/install.sh
   ```

### Upgrade Issues

1. **"Backup failed"**
   - Solution: Check disk space and permissions
   ```bash
   df -h
   ls -la backups/
   ```

2. **"Dependencies conflict"**
   - Solution: Use clean installation
   ```bash
   ./scripts/setup/clean_install.sh
   ./scripts/setup/install.sh
   ```

3. **"Database migration failed"**
   - Solution: Check database connection and permissions
   ```bash
   ./scripts/setup/check_system.sh
   ```

### System Check Issues

1. **"Python dependencies missing"**
   - Solution: Install missing packages
   ```bash
   source venv/bin/activate
   pip install -r requirements.txt
   ```

2. **"Service not running"**
   - Solution: Start infrastructure services
   ```bash
   ./scripts/setup/start_infrastructure.sh
   ```

3. **"Connection failed"**
   - Solution: Check service status and configuration
   ```bash
   ./scripts/setup/status_infrastructure.sh
   ```

## 📝 Backup and Recovery

### Backup Locations
- **Backup Directory**: `backups/YYYYMMDD_HHMMSS/`
- **Backup Contents**:
  - `requirements.txt.backup`
  - `package-lock.json.backup`
  - `pip_freeze.backup`

### Recovery Process
```bash
# 1. Check available backups
ls -la backups/

# 2. Restore from backup
cp backups/YYYYMMDD_HHMMSS/requirements.txt.backup requirements.txt
cp backups/YYYYMMDD_HHMMSS/package-lock.json.backup package-lock.json

# 3. Reinstall dependencies
./scripts/setup/install.sh
```

## 🎯 Best Practices

### Installation Best Practices
1. **Always check system first**: Run `check_system.sh` before installation
2. **Use clean environment**: Ensure no conflicting services are running
3. **Follow recommended order**: Install → Initialize → Start
4. **Test after installation**: Validate all components work correctly

### Upgrade Best Practices
1. **Create backups**: Always backup before upgrading
2. **Test in staging**: Test upgrades in non-production environment
3. **Upgrade incrementally**: Upgrade one component at a time if possible
4. **Monitor after upgrade**: Check system performance and stability

### Maintenance Best Practices
1. **Regular system checks**: Run `check_system.sh` periodically
2. **Keep dependencies updated**: Run `upgrade.sh` regularly
3. **Monitor disk space**: Ensure sufficient space for backups and logs
4. **Document changes**: Keep track of configuration changes

## 📁 Script Organization

All installation scripts are organized in the `scripts/` folder:

```
synteraiq-engine/
├── scripts/
│   ├── README.md                    # Quick overview
│   ├── INSTALLATION_SCRIPTS_README.md  # This file
│   ├── install.sh                   # Complete installation
│   ├── upgrade.sh                   # Upgrade existing installation
│   ├── clean_install.sh             # Clean installation
│   ├── check_system.sh              # System validation
│   ├── start_infrastructure.sh      # Start infrastructure
│   ├── start_backend.sh             # Start backend
│   └── init-test-data.sh            # Initialize test data
├── requirements.txt                 # Python dependencies
├── package.json                     # Node.js dependencies
├── docker-compose.yml               # Infrastructure services
└── backups/                         # Backup directory
```

## 🎉 Success Metrics

- ✅ **Scripts Created**: 4 installation and upgrade scripts
- ✅ **Documentation**: Comprehensive guides and troubleshooting
- ✅ **Cross-Platform**: Support for macOS and Linux
- ✅ **Error Handling**: Robust validation and error reporting
- ✅ **Backup Support**: Automatic backup creation and recovery
- ✅ **Testing**: System validation and health checks

The installation and upgrade scripts provide a complete solution for managing the Synteraiq Engine development environment, making setup, maintenance, and troubleshooting easier and more reliable. 