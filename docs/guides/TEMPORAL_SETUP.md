# Synteraiq Engine - Temporal & Redis Setup

This document describes the complete setup for Temporal workflow engine and Redis caching in the Synteraiq Engine.

## 🏗️ Architecture Overview

The Synteraiq Engine now includes:

- **PostgreSQL**: Primary database for application data
- **Redis**: Caching and session storage
- **Temporal Server**: Workflow orchestration with PostgreSQL backend
- **Temporal Web UI**: Web interface for monitoring workflows
- **Temporal Worker**: Go-based worker for executing CapEx workflows
- **FastAPI**: Python API server with Temporal client integration

## 🚀 Quick Start

### 1. Start All Services

```bash
# Start Temporal, Redis, and related services
./start_temporal.sh

# Or manually with docker-compose
docker-compose up -d postgres redis temporal temporal-web temporal-worker
```

### 2. Start API Server

```bash
# Start the FastAPI server
python3 run_server.py
```

### 3. Check Status

```bash
# Check all service status
./status_temporal.sh
```

## 📋 Service Details

### PostgreSQL Database
- **Port**: 5432
- **Database**: synteraiq_engine
- **User**: postgres
- **Password**: password

### Redis Cache
- **Port**: 6379
- **Features**: AOF persistence enabled
- **Health Check**: Automatic ping verification

### Temporal Server
- **Port**: 7233
- **Backend**: PostgreSQL
- **Features**: Auto-setup with schema migration
- **Health Check**: Cluster health verification

### Temporal Web UI
- **Port**: 8088
- **URL**: http://localhost:8088
- **Features**: Workflow monitoring and management

### Temporal Worker
- **Language**: Go
- **Task Queue**: CAPEX_TASK_QUEUE
- **Workflows**: CapExApprovalWorkflow
- **Activities**: WaitForManualApproval, UpdateDatabaseStatus

## 🔧 Configuration

### Environment Variables

Create a `.env` file in the root directory:

```env
# Database
DATABASE_URL=postgresql://postgres:password@localhost:5432/synteraiq_engine

# Redis
REDIS_URL=redis://localhost:6379/0

# Temporal
TEMPORAL_HOST=localhost:7233

# API Server
API_HOST=0.0.0.0
API_PORT=5001
```

### Docker Compose Services

The `docker-compose.yml` includes:

1. **postgres**: PostgreSQL database
2. **redis**: Redis cache server
3. **temporal**: Temporal server with PostgreSQL backend
4. **temporal-web**: Temporal Web UI
5. **temporal-worker**: Go worker for CapEx workflows

## 🔄 Workflow Integration

### CapEx Approval Workflow

The system includes a complete CapEx approval workflow:

1. **Trigger**: API endpoint `/temporal/capex/approval`
2. **Workflow**: `CapExApprovalWorkflow` in Go
3. **Activities**:
   - `WaitForManualApproval`: Polls for approval decision
   - `UpdateDatabaseStatus`: Updates project status

### API Endpoints

- `POST /temporal/capex/approval`: Start CapEx approval workflow
- `GET /temporal/capex/status/{workflow_id}`: Get workflow status
- `POST /temporal/capex/update-status`: Update request status
- `GET /temporal/capex/approval-status/{request_id}`: Get approval status

## 🛠️ Development

### Building Temporal Worker

```bash
# Navigate to worker directory
cd apps/temporal-worker

# Build Go worker
go mod download
go build -o main .

# Or build with Docker
docker build -t synteraiq-temporal-worker .
```

### Testing Workflows

1. Start all services
2. Trigger a CapEx approval workflow via API
3. Monitor in Temporal Web UI
4. Check workflow execution and status updates

### Debugging

```bash
# View service logs
docker-compose logs -f temporal
docker-compose logs -f temporal-worker
docker-compose logs -f postgres
docker-compose logs -f redis

# Check API server logs
tail -f synteraiq_engine.log
```

## 🔍 Monitoring

### Health Checks

All services include health checks:

- **PostgreSQL**: `pg_isready` verification
- **Redis**: Ping command verification
- **Temporal**: Cluster health check
- **Worker**: Process verification

### Web Interfaces

- **Temporal Web UI**: http://localhost:8088
- **API Documentation**: http://localhost:5001/docs
- **API Health Check**: http://localhost:5001/health

## 🚨 Troubleshooting

### Common Issues

1. **Port Conflicts**: Ensure ports 5432, 6379, 7233, 8088, 5001 are available
2. **Database Connection**: Check PostgreSQL is running and accessible
3. **Temporal Connection**: Verify Temporal server is healthy
4. **Worker Issues**: Check Go worker logs for compilation errors

### Reset Services

```bash
# Stop all services
docker-compose down

# Remove volumes (WARNING: This will delete data)
docker-compose down -v

# Restart services
./start_temporal.sh
```

## 📚 Additional Resources

- [Temporal Documentation](https://docs.temporal.io/)
- [Redis Documentation](https://redis.io/documentation)
- [PostgreSQL Documentation](https://www.postgresql.org/docs/)
- [FastAPI Documentation](https://fastapi.tiangolo.com/)

## 🔄 Migration from SQLite

The setup has been migrated from SQLite to PostgreSQL for Temporal:

- **Before**: Temporal used SQLite (file-based)
- **After**: Temporal uses PostgreSQL (production-ready)
- **Benefits**: Better scalability, concurrent access, backup capabilities
