# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Development Commands

### Task-based Development (Recommended)
```bash
# Complete setup (first time)
task setup

# Start development environment
task dev                    # Starts services + API server
task api:dev               # API server only
task worker                # Python Temporal worker only

# Service management
task services:up           # Start Docker services (Postgres, Temporal)
task services:down         # Stop all services
task services:status       # Check service status
task services:logs         # View service logs

# Database operations
task db:init               # Initialize with test data (creates DB if needed)
task db:reset              # Drop and recreate database
task db:migrate            # Run database migrations
task db:shell              # Open PostgreSQL shell via Docker

# Testing
task test                  # Run all tests
task test:api              # API endpoint tests
task test:auth             # Authentication tests
task test:capex            # CapEx workflow tests

# Maintenance
task clean                 # Clean cache and temp files
task clean:all             # Clean everything including Docker volumes
task info                  # Show project URLs and status
```

### Direct Commands (Alternative)
```bash
# Python environment
source venv/bin/activate
python -m uvicorn apps.api.main:app --reload --host 0.0.0.0 --port 5001

# Database operations (via Docker)
docker-compose exec postgres createdb -U postgres synteraiq-engine
docker-compose exec postgres psql -U postgres -d synteraiq-engine < init-db.sql
python -c "from apps.api.db.init_db import init_db; init_db()"
python run_migration.py  # Run custom migrations

# Testing
python test_auth.py
python test_capex_workflow.py
python test_server.py

# Temporal worker
python run_worker.py

# Go Temporal worker
cd apps/temporal-worker && go run main.go
```

## Architecture Overview

### FastAPI Application Structure
- **Entry Point**: `apps/api/main.py` - Main FastAPI application with all router registrations
- **Models**: `apps/api/models/` - SQLAlchemy ORM models with PostgreSQL backend
- **Routers**: `apps/api/routers/` - API endpoint definitions organized by domain
- **Services**: `apps/api/services/` - Business logic layer
- **Schemas**: `apps/api/schemas/` - Pydantic models for request/response validation
- **Middleware**: `apps/api/middleware/` - Authentication and multi-tenant support

### Key Domain Models
- **Accounts/Organizations**: Multi-tenant architecture with account-based isolation
- **Users/Groups**: Role-based access control with user groups
- **CapEx System**: Capital expenditure proposal workflow management
- **Assistants**: AI assistant integration with LangChain
- **Workflows**: Temporal-based workflow orchestration
- **File Uploads**: Smart document processing and metadata extraction

### Temporal Integration
- **Go Worker**: `apps/temporal-worker/` - Go-based Temporal activities and workflows
- **Python Worker**: `apps/worker/` - Python-based workflow definitions
- **Dual Architecture**: Both Go and Python workers for different workflow types

### AI/ML Components
- **Assistant System**: `assistants/capex/` - Specialized CapEx intake assistant
- **LangChain Integration**: Document processing and intelligent form filling
- **Autofill Service**: AI-powered form completion from uploaded documents

## Development Environment

### Required Services
- **PostgreSQL**: Primary database (port 5432) - via Docker
- **Temporal Server**: Workflow orchestration (port 7233, UI on 8233) - via Docker
- **FastAPI Server**: Main application (port 5001) - local Python

### Environment Configuration
- Copy `.env.example` to `.env` and customize settings
- Docker services use containerized databases
- Local development connects to containerized services

### Key Dependencies
- **FastAPI**: Web framework with automatic API documentation
- **SQLAlchemy**: ORM with PostgreSQL driver
- **Temporal**: Workflow orchestration
- **LangChain**: AI/ML document processing
- **Pandas/OpenPyXL**: Excel file processing

## Multi-Language Components

### Python Components
- Main FastAPI application
- Database models and migrations
- AI/ML processing services
- Python-based Temporal workflows

### Go Components  
- High-performance Temporal workers
- Located in `apps/temporal-worker/`
- Built with `go build` or run with `go run main.go`

## Testing Strategy

### Test Organization
- Individual test files for each major component
- Integration tests for full workflow scenarios
- Authentication and authorization testing
- Database connection and model validation tests

### No Standard Test Framework
- Tests are standalone Python scripts
- Execute directly with `python test_*.py`
- No pytest or unittest framework configured

## Common Development Workflows

### Adding New API Endpoints
1. Create Pydantic schemas in `apps/api/schemas/`
2. Define database models in `apps/api/models/`
3. Implement business logic in `apps/api/services/`
4. Create router endpoints in `apps/api/routers/`
5. Register router in `apps/api/main.py`

### Database Schema Changes
1. Modify models in `apps/api/models/`
2. Create migration scripts if using Alembic
3. Test with database recreation scripts

### Temporal Workflow Development
1. Define workflows in Go (`apps/temporal-worker/`) or Python (`apps/worker/`)
2. Test with Temporal UI at http://localhost:8233
3. Use workflow management scripts for lifecycle operations

## Port Configuration
- **5001**: FastAPI application server
- **5432**: PostgreSQL database (Docker)
- **7233**: Temporal server (Docker)
- **8233**: Temporal web UI (Docker)

## Quick Start for New Developers
```bash
# 1. Install prerequisites: Task, Docker, Python 3.11+
# 2. Clone repository and setup
task setup

# 3. Start development
task dev

# 4. Access application
# API: http://localhost:5001/docs
# Temporal UI: http://localhost:8233

# Database access (if needed)
task db:shell    # PostgreSQL shell via Docker
```

## Important Notes
- **PostgreSQL runs in Docker only** - no local installation needed
- **Database operations use Docker exec** - all DB commands go through container
- **Python connects to containerized DB** - uses postgresql://postgres:postgres@localhost:5432/synteraiq-engine