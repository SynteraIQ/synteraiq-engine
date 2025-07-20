# Synteraiq Engine - Infrastructure Scripts Documentation

This document provides detailed information about the infrastructure scripts for managing PostgreSQL, Redis, and Temporal services.

## 🏗️ Infrastructure Services Overview

The Synteraiq Engine uses the following infrastructure services:

| Service | Port | Purpose | Image |
|---------|------|---------|-------|
| PostgreSQL | 5432 | Primary database | postgres:15 |
| Redis | 6379 | Caching and sessions | redis:7-alpine |
| Temporal Server | 7233 | Workflow orchestration | temporalio/auto-setup:1.22.3 |
| Temporal Web UI | 8088 | Temporal management interface | temporalio/web:1.15.0 |

## 🚀 Available Scripts

### 1. `scripts/start_infrastructure.sh` - All Infrastructure Services
Starts all infrastructure services (PostgreSQL, Redis, Temporal) using Docker Compose.

**Usage:**
```bash
./scripts/start_infrastructure.sh
```

**Features:**
- ✅ Starts PostgreSQL, Redis, Temporal Server, and Temporal Web UI
- ✅ Uses Docker Compose for orchestration
- ✅ Automatic health checks and status reporting
- ✅ Stops existing services before starting
- ✅ Comprehensive error handling

**Services Started:**
- PostgreSQL: localhost:5432
- Redis: localhost:6379
- Temporal Server: localhost:7233
- Temporal Web UI: http://localhost:8088

### 2. `scripts/start_postgres.sh` - PostgreSQL Only
Starts only the PostgreSQL database service.

**Usage:**
```bash
./scripts/start_postgres.sh
```

**Features:**
- ✅ Starts PostgreSQL database only
- ✅ Database: synteraiq_engine
- ✅ User: postgres
- ✅ Password: password
- ✅ Port: 5432

**Connection Details:**
```bash
psql -h localhost -p 5432 -U postgres -d synteraiq_engine
```

### 3. `scripts/start_redis.sh` - Redis Only
Starts only the Redis cache service.

**Usage:**
```bash
./scripts/start_redis.sh
```

**Features:**
- ✅ Starts Redis cache only
- ✅ Persistence enabled (AOF)
- ✅ Port: 6379
- ✅ Optimized for caching

**Connection Details:**
```bash
redis-cli -h localhost -p 6379
```

### 4. `scripts/start_temporal.sh` - Temporal Only
Starts only the Temporal workflow engine services.

**Usage:**
```bash
./scripts/start_temporal.sh
```

**Features:**
- ✅ Starts Temporal Server and Web UI
- ✅ Development mode enabled
- ✅ Auto-setup enabled
- ✅ Temporal Server: localhost:7233
- ✅ Temporal Web UI: http://localhost:8088

**Temporal Web UI Features:**
- View workflows and executions
- Monitor task queues
- Debug workflow issues
- Manage workflow history

### 5. `scripts/stop_infrastructure.sh` - Stop All Services
Stops all infrastructure services.

**Usage:**
```bash
./scripts/stop_infrastructure.sh
```

**Features:**
- ✅ Stops all running infrastructure services
- ✅ Shows current status before stopping
- ✅ Shows final status after stopping
- ✅ Provides restart instructions

### 6. `scripts/status_infrastructure.sh` - Service Status
Checks the status of all infrastructure services.

**Usage:**
```bash
./scripts/status_infrastructure.sh
```

**Features:**
- ✅ Shows Docker Compose service status
- ✅ Performs health checks on running services
- ✅ Tests database connections (if tools available)
- ✅ Provides service URLs and useful commands

## 🔧 Prerequisites

Before running the infrastructure scripts, ensure:

1. **Docker**: Install Docker Desktop or Docker Engine
2. **Docker Compose**: Usually comes with Docker Desktop
3. **Project Setup**: Clone the repository and navigate to synteraiq-engine directory

### Docker Installation

**macOS:**
```bash
# Install Docker Desktop
brew install --cask docker
```

**Ubuntu/Debian:**
```bash
# Install Docker Engine
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
```

**Windows:**
- Download and install Docker Desktop from https://www.docker.com/products/docker-desktop

## 🌐 Service URLs and Access

Once services are running:

### PostgreSQL Database
- **URL**: localhost:5432
- **Database**: synteraiq_engine
- **User**: postgres
- **Password**: password
- **Connection**: `psql -h localhost -p 5432 -U postgres -d synteraiq_engine`

### Redis Cache
- **URL**: localhost:6379
- **Persistence**: AOF enabled
- **Connection**: `redis-cli -h localhost -p 6379`

### Temporal Server
- **URL**: localhost:7233
- **Mode**: Development
- **Auto-setup**: Enabled
- **CLI Access**: `docker-compose exec temporal tctl`

### Temporal Web UI
- **URL**: http://localhost:8088
- **Features**: Workflow monitoring, debugging, management
- **Write API**: Enabled

## 🔍 Troubleshooting

### Common Issues

1. **"Docker is not running"**
   - Solution: Start Docker Desktop or Docker daemon
   - macOS: Open Docker Desktop application
   - Linux: `sudo systemctl start docker`

2. **"Docker Compose is not installed"**
   - Solution: Install Docker Compose
   - Usually comes with Docker Desktop
   - Manual install: `pip install docker-compose`

3. **"Port already in use"**
   - Solution: Stop existing services
   ```bash
   ./scripts/stop_infrastructure.sh
   # or manually
   docker-compose down
   ```

4. **"Cannot connect to database"**
   - Solution: Wait for services to fully start
   - Check logs: `docker-compose logs postgres`
   - Restart: `docker-compose restart postgres`

5. **"Temporal Web UI not accessible"**
   - Solution: Wait for Temporal to fully initialize
   - Check logs: `docker-compose logs temporal`
   - Verify Temporal server is running first

### Service Logs

View logs for specific services:
```bash
# PostgreSQL logs
docker-compose logs -f postgres

# Redis logs
docker-compose logs -f redis

# Temporal logs
docker-compose logs -f temporal

# Temporal Web UI logs
docker-compose logs -f temporal-web
```

### Health Checks

Test service connectivity:
```bash
# PostgreSQL
PGPASSWORD=password psql -h localhost -p 5432 -U postgres -d synteraiq_engine -c "SELECT 1;"

# Redis
redis-cli -h localhost -p 6379 ping

# Temporal
curl http://localhost:7233/health
```

## 📝 Docker Compose Configuration

The infrastructure services are defined in `docker-compose.yml`:

### PostgreSQL Configuration
```yaml
postgres:
  image: postgres:15
  environment:
    POSTGRES_DB: synteraiq_engine
    POSTGRES_USER: postgres
    POSTGRES_PASSWORD: password
  ports:
    - "5432:5432"
  volumes:
    - postgres_data:/var/lib/postgresql/data
```

### Redis Configuration
```yaml
redis:
  image: redis:7-alpine
  command: redis-server --appendonly yes
  ports:
    - "6379:6379"
  volumes:
    - redis_data:/data
```

### Temporal Configuration
```yaml
temporal:
  image: temporalio/auto-setup:1.22.3
  command: temporal server start-dev
  ports:
    - "7233:7233"

temporal-web:
  image: temporalio/web:1.15.0
  environment:
    - TEMPORAL_GRPC_ENDPOINT=temporal:7233
    - TEMPORAL_PERMIT_WRITE_API=true
  ports:
    - "8088:8088"
```

## 🎯 Development Workflow

### Full Development Setup
```bash
# 1. Start all infrastructure
./scripts/start_infrastructure.sh

# 2. Check status
./scripts/status_infrastructure.sh

# 3. Start backend (in another terminal)
./scripts/start_backend.sh

# 4. Initialize test data
./scripts/init-test-data.sh
```

### Individual Service Development
```bash
# Start only what you need
./scripts/start_postgres.sh    # Database only
./scripts/start_redis.sh       # Cache only
./scripts/start_temporal.sh    # Workflows only
```

### Service Management
```bash
# Check status
./scripts/status_infrastructure.sh

# Stop all services
./scripts/stop_infrastructure.sh

# Restart specific service
docker-compose restart postgres
```

## 📁 Script Organization

All infrastructure scripts are organized in the `scripts/` folder:

```
synteraiq-engine/
├── scripts/
│   ├── README.md                    # Quick overview
│   ├── INFRASTRUCTURE_SCRIPTS_README.md  # This file
│   ├── start_infrastructure.sh      # Start all services
│   ├── start_postgres.sh            # Start PostgreSQL
│   ├── start_redis.sh               # Start Redis
│   ├── start_temporal.sh            # Start Temporal
│   ├── stop_infrastructure.sh       # Stop all services
│   └── status_infrastructure.sh     # Check status
├── docker-compose.yml               # Service definitions
└── docker-compose.temporal.yml      # Temporal-specific config
```

## 🔄 Integration with Backend

The infrastructure services are designed to work seamlessly with the Synteraiq Engine backend:

1. **PostgreSQL**: Primary database for all application data
2. **Redis**: Session storage, caching, and job queues
3. **Temporal**: Workflow orchestration for complex business processes

### Backend Configuration
The backend automatically connects to these services using the default ports and credentials defined in the Docker Compose configuration.

### Environment Variables
The backend uses these default connection details:
- PostgreSQL: `localhost:5432/synteraiq_engine`
- Redis: `localhost:6379`
- Temporal: `localhost:7233`

## 🎉 Success Metrics

- ✅ **Scripts Created**: 6 infrastructure management scripts
- ✅ **Documentation**: Comprehensive README and troubleshooting guide
- ✅ **Docker Integration**: Full Docker Compose support
- ✅ **Health Checks**: Service status and connectivity testing
- ✅ **Error Handling**: Robust validation and error messages
- ✅ **Development Ready**: Optimized for development workflows

The infrastructure scripts provide a complete solution for managing the Synteraiq Engine's infrastructure services, making development and deployment easier and more reliable. 