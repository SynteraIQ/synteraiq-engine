# AOP (Annual Operating Plan) Management System

## Table of Contents
- [Overview](#overview)
- [Architecture](#architecture)
- [Features](#features)
- [Installation](#installation)
- [API Documentation](#api-documentation)
- [Data Flow](#data-flow)
- [File Upload Guide](#file-upload-guide)
- [Security & Compliance](#security--compliance)
- [Testing](#testing)
- [Troubleshooting](#troubleshooting)

## Overview

The AOP Management System is a comprehensive solution for managing Annual Operating Plan projects with Excel/CSV upload capabilities, version control, and detailed analytics. It provides enterprise-grade features for budget planning, project tracking, and departmental resource allocation.

### Key Capabilities
- 📊 **Bulk Import**: Upload projects via Excel/CSV with validation
- 🔄 **Version Control**: Track all upload versions with audit trail
- 📈 **Analytics Dashboard**: Real-time metrics by department, status, priority
- 🔒 **Multi-tenancy**: Account-level isolation with JWT authentication
- ✅ **Data Validation**: Row-level error reporting with structured feedback
- 🚀 **Production Ready**: Transaction safety, logging, and monitoring

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        Client Layer                         │
├─────────────────────────────────────────────────────────────┤
│                    API Gateway (FastAPI)                    │
│  /api/v1/finance/aop/*                                     │
├─────────────────────────────────────────────────────────────┤
│                     Service Layer                           │
│  ┌──────────────────┐        ┌─────────────────┐          │
│  │ AOPUploadService │        │AOPDashboardSvc  │          │
│  └──────────────────┘        └─────────────────┘          │
├─────────────────────────────────────────────────────────────┤
│                    Repository Layer                         │
│  ┌──────────────────┐        ┌─────────────────┐          │
│  │AOPProjectRepo    │        │WorkspaceRepo    │          │
│  └──────────────────┘        └─────────────────┘          │
├─────────────────────────────────────────────────────────────┤
│                    Database (PostgreSQL)                    │
│  Tables: aop_projects, aop_project_years, workspaces       │
└─────────────────────────────────────────────────────────────┘
```

### Component Responsibilities

| Component | Location | Purpose |
|-----------|----------|---------|
| **Router** | `api_gateway/routers/finance/aop_upload_router.py` | HTTP endpoints, request validation, JWT auth |
| **Upload Service** | `assistants/finance/services/aop_upload_service.py` | Business logic, validation, versioning |
| **Dashboard Service** | `assistants/finance/services/aop_dashboard_service.py` | Metrics aggregation, analytics |
| **Schemas** | `assistants/finance/schemas/aop_upload_schema.py` | Pydantic models for validation |
| **Entities** | `core_platform/entities/finance/*.py` | SQLAlchemy ORM models |
| **Repositories** | `core_platform/data_layer/finance_repository/*.py` | Data access layer |

## Features

### 1. Version Control System
Every upload creates a new version, preserving historical data:

```python
# Version auto-increments per account
Version 1: Initial upload (15 projects)
Version 2: Q1 update (18 projects)  
Version 3: Mid-year revision (22 projects)
```

**Tracking includes:**
- Version number
- Upload timestamp
- User who uploaded
- Optional version note
- Projects created/skipped count

### 2. Comprehensive Validation

The system validates each row and provides detailed feedback:

```json
{
  "errors": [
    "Row 2: Missing required fields: Department, Cost",
    "Row 5: Invalid budget amount (must be > 0)",
    "Row 7: Duplicate project 'Infrastructure' in department 'IT'",
    "Row 10: Department 'Unknown Dept' not found"
  ]
}
```

**Validation Rules:**
- ✅ Required fields: Project Name, Department, Cost
- ✅ Budget must be positive number
- ✅ No duplicates (name + department)
- ✅ Valid enums for type/nature/priority
- ✅ Department must exist or be creatable
- ✅ File size < 10MB
- ✅ Supported formats: CSV, XLSX, XLS

### 3. Audit Trail

Complete tracking for compliance and accountability:

| Field | Description | Example |
|-------|-------------|---------|
| `uploaded_by` | User UUID | `f57cad2e-2476-4cb5-9c23-cf25abee2f8c` |
| `uploaded_at` | ISO timestamp | `2025-08-06T19:30:01.273864` |
| `version_note` | Optional description | `"Q1 2025 Budget Update"` |
| `processing_time` | Upload duration | `1.234` seconds |
| `version` | Version number | `8` |

### 4. Dashboard Analytics

Real-time metrics aggregation:

```json
{
  "total_projects": 26,
  "total_budget": 36200000.0,
  "latest_version": 8,
  "by_department": [
    {
      "dept_name": "IT Department",
      "project_count": 5,
      "total_budget": 9900000.0
    }
  ],
  "by_status": {
    "draft": 21,
    "approved": 5
  },
  "by_priority": {
    "critical": 6,
    "high": 11,
    "medium": 9
  }
}
```

## Installation

### Prerequisites
- Python 3.11+
- PostgreSQL 14+
- Virtual environment

### Setup Steps

1. **Install dependencies:**
```bash
cd /Users/sudha/GMR/CapEX/synteraiq-engine
./venv/bin/pip install -r requirements.txt
```

2. **Initialize database:**
```bash
./venv/bin/python scripts/init_gateway_db.py
```

3. **Start API server:**
```bash
./venv/bin/uvicorn api_gateway.main:app --reload --port 8000
```

4. **Load sample data (optional):**
```bash
./venv/bin/python scripts/provision_aop_sample.py
```

## API Documentation

### Authentication
All endpoints require JWT token in Authorization header:
```bash
Authorization: Bearer <jwt_token>
```

### Endpoints

#### 1. Upload AOP File
```http
POST /api/v1/finance/aop/upload
Content-Type: multipart/form-data

Parameters:
- file: Excel/CSV file (required)
- version_note: String (optional)

Response: {
  "success": true,
  "version": 8,
  "projects_created": 15,
  "projects_skipped": 3,
  "errors": [],
  "uploaded_by": "user-uuid",
  "uploaded_at": "2025-08-06T19:30:01"
}
```

#### 2. List Projects
```http
GET /api/v1/finance/aop/projects?dept_id=<uuid>&status=draft&limit=100

Query Parameters:
- dept_id: UUID (optional)
- status: draft|submitted|approved (optional)
- type: growth|maintenance|regulatory (optional)
- priority: critical|high|medium|low (optional)
- min_budget: float (optional)
- max_budget: float (optional)
- limit: int (default: 100, max: 500)
- offset: int (default: 0)

Response: [
  {
    "id": "uuid",
    "project_no": "IT-2025-001",
    "name": "Cloud Migration",
    "total_budget": 2500000.0,
    "version": 7,
    "years": [...]
  }
]
```

#### 3. Dashboard Metrics
```http
GET /api/v1/finance/aop/dashboard

Response: {
  "total_projects": 26,
  "total_budget": 36200000.0,
  "latest_version": 8,
  "by_department": [...],
  "by_status": {...},
  "by_priority": {...}
}
```

#### 4. Download Template
```http
GET /api/v1/finance/aop/export/template

Response: Excel file with sample data and instructions
```

## Data Flow

### Upload Process Flow
```mermaid
graph TD
    A[User Uploads File] --> B[Parse Excel/CSV]
    B --> C{Validate Headers}
    C -->|Invalid| D[Return Error]
    C -->|Valid| E[Load Existing Projects]
    E --> F[Get Next Version]
    F --> G[Validate Each Row]
    G --> H{Row Valid?}
    H -->|No| I[Add to Errors]
    H -->|Yes| J{Duplicate?}
    J -->|Yes| K[Skip Row]
    J -->|No| L[Add to Valid List]
    I --> M[Continue Next Row]
    K --> M
    L --> M
    M --> N{More Rows?}
    N -->|Yes| G
    N -->|No| O[Begin Transaction]
    O --> P[Bulk Insert Projects]
    P --> Q[Insert Year Allocations]
    Q --> R[Commit Transaction]
    R --> S[Return Summary]
```

## File Upload Guide

### Required Columns
| Column | Description | Example | Required |
|--------|-------------|---------|----------|
| Project Name | Unique project identifier | "Cloud Migration" | ✅ |
| Department | Department/Workspace name | "IT Department" | ✅ |
| Cost | Total budget (must be > 0) | 2500000 | ✅ |
| Project No | Project number | "IT-2025-001" | ❌ |
| Type | Project type | "growth" | ❌ |
| Nature | Project nature | "new" | ❌ |
| Priority | Priority level | "high" | ❌ |
| Description | Project description | "Migrate to AWS" | ❌ |

### Year Allocation Columns
For multi-year budgets, use these column patterns:
- `FY2025_Planned`: Planned budget for 2025
- `FY2025_Approved`: Approved budget for 2025
- `FY2026_Planned`: Planned budget for 2026
- etc.

### Sample Excel Format
```
| Project Name | Department | Cost | Type | Priority | FY2025_Planned | FY2025_Approved |
|--------------|------------|------|------|----------|----------------|-----------------|
| Cloud Migration | IT Department | 2500000 | growth | high | 1000000 | 900000 |
| ERP Upgrade | Finance | 1500000 | maintenance | critical | 750000 | 750000 |
```

### File Requirements
- **Max Size**: 10MB
- **Formats**: .csv, .xlsx, .xls
- **Encoding**: UTF-8 (with or without BOM)
- **Headers**: First row must contain column names

## Security & Compliance

### Authentication & Authorization
- **JWT Authentication**: All endpoints require valid JWT token
- **Account Isolation**: Data filtered by account_id from token
- **User Tracking**: All uploads tracked with user_id

### Data Protection
- **SQL Injection Prevention**: Parameterized queries via SQLAlchemy ORM
- **Input Sanitization**: Pydantic validation on all inputs
- **Transaction Safety**: Atomic operations with automatic rollback
- **Error Masking**: Internal errors not exposed to clients

### Audit & Compliance
- **Version History**: All versions retained for audit trail
- **User Actions**: Upload actions logged with timestamp
- **Data Integrity**: Duplicate prevention, validation rules
- **ISO 8601**: Standardized datetime format

## Testing

### Unit Tests
```bash
# Run service tests
./venv/bin/pytest tests/services/test_aop_upload_service.py -v

# Run validation tests
./venv/bin/pytest tests/services/test_aop_validation.py -v
```

### Integration Tests
```bash
# Test end-to-end upload flow
./venv/bin/python scripts/test_aop_integration.py
```

### Manual Testing with cURL

1. **Login to get token:**
```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "test@example.com", "password": "Test@123"}' \
  | jq -r '.access_token')
```

2. **Upload file:**
```bash
curl -X POST http://localhost:8000/api/v1/finance/aop/upload \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@sample.csv" \
  -F "version_note=Test upload"
```

3. **Get dashboard:**
```bash
curl -X GET http://localhost:8000/api/v1/finance/aop/dashboard \
  -H "Authorization: Bearer $TOKEN"
```

### Load Testing
```bash
# Using Apache Bench
ab -n 100 -c 10 -T "multipart/form-data" \
  -H "Authorization: Bearer $TOKEN" \
  http://localhost:8000/api/v1/finance/aop/upload
```

## Troubleshooting

### Common Issues

#### 1. Department Not Found
**Error**: `Row X: Department 'DeptName' not found`

**Solution**: Ensure department exists in workspaces table:
```python
# Check existing departments
SELECT name FROM workspaces WHERE account_id = 'your-account-id';
```

#### 2. Duplicate Projects
**Error**: `Row X: Duplicate project 'Name' in department 'Dept'`

**Solution**: Projects must be unique by name + department combination.

#### 3. Invalid Budget Format
**Error**: `Row X: Invalid budget format: ABC`

**Solution**: Budget must be a numeric value without currency symbols.

#### 4. File Too Large
**Error**: `File size (15.2MB) exceeds maximum allowed size (10MB)`

**Solution**: Split large files or increase limit in configuration.

### Debug Mode
Enable detailed logging:
```python
# In aop_upload_service.py
import logging
logging.basicConfig(level=logging.DEBUG)
```

### Database Queries
Check upload history:
```sql
-- View all versions for an account
SELECT DISTINCT version, COUNT(*) as project_count
FROM aop_projects 
WHERE account_id = 'uuid'
GROUP BY version
ORDER BY version DESC;

-- View latest projects
SELECT * FROM aop_projects
WHERE account_id = 'uuid' 
  AND version = (SELECT MAX(version) FROM aop_projects WHERE account_id = 'uuid');
```

## Performance Considerations

### Optimization Strategies
1. **Bulk Operations**: Projects inserted in batches
2. **Department Caching**: Reduces repeated queries
3. **Single Transaction**: All-or-nothing approach
4. **Indexed Columns**: account_id, dept_id, version
5. **Connection Pooling**: AsyncSession with pool

### Benchmarks
- **Small Upload** (< 100 projects): < 1 second
- **Medium Upload** (100-500 projects): 1-3 seconds  
- **Large Upload** (500-1000 projects): 3-5 seconds
- **Max File Size**: 10MB (~5000 projects)

## Future Enhancements

### Planned Features
- [ ] **Version Diff**: Compare changes between versions
- [ ] **Rollback**: Restore to previous version
- [ ] **Approval Workflow**: Multi-step approval process
- [ ] **Email Notifications**: Alert on upload completion
- [ ] **Scheduled Uploads**: Cron-based automation
- [ ] **Export History**: Download all versions
- [ ] **Bulk Updates**: Update existing projects
- [ ] **Custom Validators**: Business rule plugins

### API Versioning
Current: `/api/v1/finance/aop/*`
Future: `/api/v2/finance/aop/*` (with GraphQL support)

## Support & Maintenance

### Monitoring
- **Health Check**: `GET /api/v1/finance/aop/health`
- **Metrics**: Processing time, success rate, error patterns
- **Logs**: Structured logging with correlation IDs

### Backup & Recovery
```bash
# Backup AOP data
pg_dump -t aop_projects -t aop_project_years > aop_backup.sql

# Restore from backup
psql < aop_backup.sql
```

### Contact
- **Repository**: `/Users/sudha/GMR/CapEX/synteraiq-engine`
- **Documentation**: `/docs/aop-system/`
- **Issues**: Track in project management system

---

## License
Proprietary - SynteraIQ Engine

## Version
Document Version: 1.0.0
System Version: 8 (Latest)
Last Updated: 2025-08-06