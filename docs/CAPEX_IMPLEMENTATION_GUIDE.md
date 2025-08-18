# CapEx Management System - Complete Implementation Guide

## Table of Contents
1. [System Overview](#system-overview)
2. [Architecture](#architecture)
3. [Complete Flow](#complete-flow)
4. [API Documentation](#api-documentation)
5. [Database Schema](#database-schema)
6. [Configuration](#configuration)
7. [Testing Guide](#testing-guide)
8. [Deployment](#deployment)

---

## System Overview

The CapEx (Capital Expenditure) Management System provides end-to-end workflow for managing capital expenditure proposals with AI-powered document processing, multi-currency support, and comprehensive approval workflows.

### Key Features
- **AOP Integration**: Link proposals to Annual Operating Plan projects
- **Document Intelligence**: AI-powered extraction from PDFs, Excel, Word documents
- **Attachment Management**: Secure file storage with metadata tracking
- **Multi-Currency Support**: Handle international operations with exchange rates
- **Rich Context Autofill**: LLM uses AOP budgets, instructions, and attachments
- **Audit Trail**: Complete tracking with soft deletes and versioning

---

## Architecture

### Layered Architecture
```
┌──────────────────────────────────────────────────────┐
│                   Frontend (React/Vue)                │
└──────────────────────────────────────────────────────┘
                           ↓
┌──────────────────────────────────────────────────────┐
│                   API Gateway                         │
│  ├── Routers (HTTP endpoints)                        │
│  ├── Contracts (Request/Response models)             │
│  └── Mappers (Contract ↔ Schema conversion)          │
└──────────────────────────────────────────────────────┘
                           ↓
┌──────────────────────────────────────────────────────┐
│                  Service Layer                        │
│  ├── ProposalService (Business logic)                │
│  ├── AttachmentService (File operations)             │
│  ├── AutofillService (LLM integration)               │
│  └── AutofillContextService (Context aggregation)    │
└──────────────────────────────────────────────────────┘
                           ↓
┌──────────────────────────────────────────────────────┐
│                   Data Layer                          │
│  ├── Repositories (Database operations)              │
│  └── Entities (SQLAlchemy models)                    │
└──────────────────────────────────────────────────────┘
                           ↓
┌──────────────────────────────────────────────────────┐
│              Storage & External Services              │
│  ├── PostgreSQL (Metadata & relationships)           │
│  ├── File System (Document storage)                  │
│  └── LLM Service (OpenAI/Anthropic)                  │
└──────────────────────────────────────────────────────┘
```

### File Storage Architecture
```
/var/synteraiq/attachments/           # Configurable base path
├── {account_id}/                     # Account isolation
│   └── {proposal_id}/                # Proposal grouping
│       └── {timestamp}_{filename}    # Unique file storage
```

---

## Complete Flow

### 1. AOP Upload → Projects Creation
```mermaid
graph LR
    A[Excel Upload] --> B[Parse & Validate]
    B --> C[Create AOP Projects]
    C --> D[Create Year Allocations]
    D --> E[Track Upload History]
```

**Endpoint**: `POST /api/v1/aop/upload`
```bash
curl -X POST http://localhost:8000/api/v1/aop/upload \
  -H "Authorization: Bearer {token}" \
  -F "file=@aop_budget_2025.xlsx" \
  -F "fiscal_year=2025"
```

### 2. Proposal Creation with AOP Link
```mermaid
graph LR
    A[Select AOP Project] --> B[Create Proposal]
    B --> C[Validate Budget]
    C --> D[Link to AOP]
    D --> E[Set Instructions]
```

**Endpoint**: `POST /api/v1/proposals`
```json
{
  "name": "Server Room Expansion",
  "description": "Expand capacity by 50%",
  "justification": "Current capacity at 85%",
  "instructions": "Priority implementation for Q2 2025",
  "category": "budgeted",
  "aop_project_id": "uuid-here",
  "budget_requested": 750000,
  "currency": "USD"
}
```

### 3. Attachment Upload
```mermaid
graph LR
    A[Select Files] --> B[Validate Size/Type]
    B --> C[Store to Filesystem]
    C --> D[Save Metadata to DB]
    D --> E[Generate Access URL]
```

**Endpoint**: `POST /api/v1/proposals/{proposal_id}/attachments`
```bash
curl -X POST http://localhost:8000/api/v1/proposals/{id}/attachments \
  -H "Authorization: Bearer {token}" \
  -F "file=@vendor_quote.pdf" \
  -F "attachment_type=quotation" \
  -F "description=Primary vendor quote"
```

### 4. Enhanced Autofill with Context
```mermaid
graph LR
    A[Upload Documents] --> B[Gather Context]
    B --> C[AOP Budget Data]
    B --> D[Proposal Instructions]
    B --> E[Attachment Metadata]
    C --> F[LLM Processing]
    D --> F
    E --> F
    F --> G[Extracted Data]
    G --> H[Store Attachments]
```

**Endpoint**: `POST /api/v1/autofill/v2/process`
```bash
curl -X POST http://localhost:8000/api/v1/autofill/v2/process \
  -H "Authorization: Bearer {token}" \
  -F "files=@quote.pdf" \
  -F "files=@specs.docx" \
  -F "proposal_type=budgeted" \
  -F "aop_id={aop_project_id}" \
  -F "proposal_id={proposal_id}" \
  -F "store_attachments=true" \
  -F "additional_context=Focus on ROI and timeline"
```

### 5. Reprocess from Stored Attachments
```mermaid
graph LR
    A[Select Proposal] --> B[Load Attachments]
    B --> C[Fetch Context]
    C --> D[Re-run LLM]
    D --> E[Updated Data]
```

**Endpoint**: `POST /api/v1/autofill/v2/reprocess/{proposal_id}`

---

## API Documentation

### Core Endpoints

#### Authentication
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/auth/login` | User login |
| GET | `/auth/me` | Get current user |
| POST | `/auth/logout` | Logout |

#### AOP Management
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/aop/projects` | Create AOP project |
| GET | `/aop/projects` | List AOP projects |
| GET | `/aop/projects/{id}` | Get project details |
| POST | `/aop/upload` | Upload Excel/CSV |
| GET | `/aop/dashboard` | Dashboard metrics |

#### Proposal Management
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/proposals` | Create proposal |
| GET | `/proposals` | List proposals |
| GET | `/proposals/{id}` | Get proposal |
| PATCH | `/proposals/{id}` | Update proposal |
| DELETE | `/proposals/{id}` | Delete proposal |
| POST | `/proposals/{id}/submit` | Submit for approval |

#### Attachments
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/proposals/{id}/attachments` | Upload attachment |
| GET | `/proposals/{id}/attachments` | List attachments |
| GET | `/proposals/attachments/{id}/download` | Download file |
| DELETE | `/proposals/attachments/{id}` | Delete attachment |

#### Autofill (Enhanced)
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/autofill/v2/process` | Process with storage |
| POST | `/autofill/v2/reprocess/{id}` | Reprocess from attachments |
| GET | `/autofill/v2/file-limits` | Get upload limits |

---

## Database Schema

### Core Tables

#### capex_proposals
```sql
CREATE TABLE capex_proposals (
    id UUID PRIMARY KEY,
    proposal_no VARCHAR(50) NOT NULL,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    justification TEXT,
    instructions TEXT,  -- NEW: Implementation instructions
    category VARCHAR(50),
    status VARCHAR(50),
    budget_requested DECIMAL(15,2),
    currency VARCHAR(3),
    aop_project_id UUID REFERENCES aop_projects(id),
    -- Audit fields
    created_at TIMESTAMP,
    updated_at TIMESTAMP,
    created_by UUID,
    updated_by UUID,
    deleted_at TIMESTAMP  -- Soft delete
);
```

#### capex_attachments
```sql
CREATE TABLE capex_attachments (
    id UUID PRIMARY KEY,
    proposal_id UUID REFERENCES capex_proposals(id) ON DELETE CASCADE,
    file_name VARCHAR(255) NOT NULL,
    file_extension VARCHAR(10),
    mime_type VARCHAR(100),
    file_size INTEGER,
    storage_path VARCHAR(500),  -- Filesystem path
    checksum VARCHAR(64),       -- SHA-256 hash
    attachment_type VARCHAR(50), -- quotation, invoice, etc.
    status VARCHAR(20),          -- available, deleted
    virus_scanned BOOLEAN,
    download_count INTEGER DEFAULT 0,
    -- Audit fields
    uploaded_by UUID,
    uploaded_at TIMESTAMP,
    deleted_at TIMESTAMP
);
```

#### aop_projects
```sql
CREATE TABLE aop_projects (
    id UUID PRIMARY KEY,
    project_no VARCHAR(50) NOT NULL,
    name VARCHAR(255) NOT NULL,
    department VARCHAR(100),
    type VARCHAR(100),     -- GROWTH, MAINTENANCE
    nature VARCHAR(100),   -- INFRASTRUCTURE, SOFTWARE
    priority VARCHAR(50),
    status VARCHAR(100),
    -- Versioning
    version INTEGER DEFAULT 1,
    is_current BOOLEAN DEFAULT true,
    -- Relationships
    workspace_id UUID,
    account_id UUID
);
```

#### aop_project_years
```sql
CREATE TABLE aop_project_years (
    id UUID PRIMARY KEY,
    project_id UUID REFERENCES aop_projects(id),
    fiscal_year INTEGER,
    currency VARCHAR(3),
    planned DECIMAL(15,2),
    approved DECIMAL(15,2),
    actuals_till_date DECIMAL(15,2),
    estimate DECIMAL(15,2),
    UNIQUE(project_id, fiscal_year)
);
```

---

## Configuration

### Environment Variables
```bash
# Database
DATABASE_URL=postgresql://user:pass@localhost/synteraiq_engine

# Storage
CAPEX_STORAGE_PATH=/var/synteraiq/attachments
MAX_FILE_SIZE_MB=10
MAX_TOTAL_SIZE_MB=50

# LLM Service
OPENAI_API_KEY=sk-...
LLM_MODEL=gpt-4-turbo-preview
LLM_TEMPERATURE=0.7

# Security
JWT_SECRET_KEY=your-secret-key
JWT_ALGORITHM=HS256
JWT_EXPIRATION_HOURS=24
```

### Storage Configuration (storage.yaml)
```yaml
storage:
  type: filesystem  # or 's3', 'azure'
  filesystem:
    base_path: /var/synteraiq/attachments
    permissions: '0755'
  
  limits:
    max_file_size_mb: 10
    max_total_size_mb: 50
    max_files_per_request: 10
    allowed_extensions:
      - .pdf
      - .doc
      - .docx
      - .xls
      - .xlsx
      - .png
      - .jpg
      - .jpeg
  
  backup:
    enabled: true
    path: /backup/synteraiq
    retention_days: 90
```

---

## Testing Guide

### 1. Setup Test Environment
```bash
# Create test database
createdb synteraiq_test

# Run migrations
alembic upgrade head

# Create test user
python scripts/create_test_user.py
```

### 2. Test Flow with Postman

Import the Postman collection: `postman_collections/CapEx_Complete_Flow.postman_collection.json`

**Test Sequence**:
1. **Login** → Get access token
2. **Create AOP Project** → Get project ID
3. **Create Proposal** → Link to AOP
4. **Upload Attachments** → Store files
5. **Run Autofill** → Extract data with context
6. **Reprocess** → Use stored attachments
7. **Submit for Approval** → Start workflow

### 3. File Size Testing
```python
# Test script for file limits
import requests

# Test single large file (should fail)
large_file = create_test_file(size_mb=15)
response = upload_file(large_file)
assert response.status_code == 413

# Test multiple files within limit (should pass)
files = [create_test_file(size_mb=5) for _ in range(3)]
response = upload_files(files)
assert response.status_code == 200
```

### 4. Context Enhancement Testing
```python
# Test autofill with full context
context_test_data = {
    "aop_project_id": "uuid-here",
    "proposal_id": "uuid-here",
    "additional_context": "Extract vendor payment terms"
}

response = autofill_with_context(files, context_test_data)
assert "vendor_payment_terms" in response.json()
assert response.json()["aop_budget"]["available"] > 0
```

---

## Deployment

### On-Premise Deployment

#### 1. Directory Structure
```bash
/opt/synteraiq/
├── app/              # Application code
├── data/
│   ├── postgres/     # Database files
│   └── attachments/  # Document storage
├── logs/             # Application logs
└── backup/           # Backup location
```

#### 2. Docker Compose (docker-compose.yml)
```yaml
version: '3.8'

services:
  postgres:
    image: postgres:15
    environment:
      POSTGRES_DB: synteraiq_engine
      POSTGRES_USER: synteraiq
      POSTGRES_PASSWORD: ${DB_PASSWORD}
    volumes:
      - ./data/postgres:/var/lib/postgresql/data
    
  app:
    build: .
    environment:
      DATABASE_URL: postgresql://synteraiq:${DB_PASSWORD}@postgres/synteraiq_engine
      CAPEX_STORAGE_PATH: /data/attachments
    volumes:
      - ./data/attachments:/data/attachments
      - ./logs:/app/logs
    ports:
      - "8000:8000"
    depends_on:
      - postgres
```

#### 3. Backup Strategy
```bash
#!/bin/bash
# backup.sh - Run daily via cron

# Backup database
pg_dump $DATABASE_URL > /backup/db_$(date +%Y%m%d).sql

# Backup attachments
rsync -av /data/attachments/ /backup/attachments/

# Cleanup old backups (keep 90 days)
find /backup -name "*.sql" -mtime +90 -delete
```

#### 4. Monitoring
```yaml
# prometheus.yml
scrape_configs:
  - job_name: 'synteraiq'
    static_configs:
      - targets: ['localhost:8000']
    metrics_path: '/metrics'
```

### Production Checklist

- [ ] **Security**
  - [ ] Enable HTTPS with valid certificates
  - [ ] Configure firewall rules
  - [ ] Set strong JWT secret
  - [ ] Enable rate limiting
  - [ ] Implement virus scanning

- [ ] **Storage**
  - [ ] Configure backup location
  - [ ] Set appropriate file permissions
  - [ ] Enable storage monitoring
  - [ ] Plan for growth (disk space)

- [ ] **Database**
  - [ ] Configure connection pooling
  - [ ] Set up replication (optional)
  - [ ] Schedule regular backups
  - [ ] Monitor query performance

- [ ] **Monitoring**
  - [ ] Set up application logs
  - [ ] Configure metrics collection
  - [ ] Create alerting rules
  - [ ] Dashboard for key metrics

- [ ] **Performance**
  - [ ] Configure caching (Redis)
  - [ ] Optimize database indexes
  - [ ] Set appropriate worker counts
  - [ ] Configure CDN for attachments

---

## Troubleshooting

### Common Issues

#### 1. File Upload Fails
```bash
# Check storage permissions
ls -la /var/synteraiq/attachments

# Check disk space
df -h /var/synteraiq

# Check file size limits
curl http://localhost:8000/api/v1/autofill/v2/file-limits
```

#### 2. LLM Context Not Working
```python
# Enable debug logging
import logging
logging.basicConfig(level=logging.DEBUG)

# Check context sources
response = autofill_with_debug(files)
print(response.headers['X-Context-Sources'])
```

#### 3. Database Migration Issues
```bash
# Check current version
alembic current

# Show migration history
alembic history

# Rollback if needed
alembic downgrade -1
```

---

## API Examples

### Complete Flow Example
```python
import requests
from pathlib import Path

BASE_URL = "http://localhost:8000/api/v1"
TOKEN = "your-jwt-token"

headers = {"Authorization": f"Bearer {TOKEN}"}

# 1. Create AOP Project
aop_data = {
    "project": {
        "name": "Infrastructure Upgrade",
        "department": "IT",
        "type": "GROWTH",
        "priority": "high"
    },
    "years": [{
        "fiscal_year": 2025,
        "planned": 2000000,
        "approved": 2000000
    }]
}
aop_response = requests.post(
    f"{BASE_URL}/aop/projects",
    json=aop_data,
    headers=headers
)
aop_id = aop_response.json()["id"]

# 2. Create Proposal
proposal_data = {
    "name": "Server Room Expansion",
    "description": "Expand capacity",
    "justification": "Business growth",
    "instructions": "Q2 2025 implementation",
    "category": "budgeted",
    "aop_project_id": aop_id,
    "budget_requested": 750000,
    "currency": "USD"
}
proposal_response = requests.post(
    f"{BASE_URL}/proposals",
    json=proposal_data,
    headers=headers
)
proposal_id = proposal_response.json()["id"]

# 3. Upload and Process Documents with Context
files = [
    ('files', open('vendor_quote.pdf', 'rb')),
    ('files', open('technical_spec.docx', 'rb'))
]
autofill_data = {
    'proposal_type': 'budgeted',
    'aop_id': aop_id,
    'proposal_id': proposal_id,
    'store_attachments': 'true',
    'additional_context': 'Extract vendor details and timeline'
}
autofill_response = requests.post(
    f"{BASE_URL}/autofill/v2/process",
    data=autofill_data,
    files=files,
    headers=headers
)

# 4. Update Proposal with Extracted Data
extracted = autofill_response.json()
update_data = {
    "vendor_details": {"primary": extracted["vendor"]},
    "expected_completion_date": "2025-06-30T00:00:00Z"
}
requests.patch(
    f"{BASE_URL}/proposals/{proposal_id}",
    json=update_data,
    headers=headers
)

# 5. Submit for Approval
submit_data = {
    "comments": "Ready for review",
    "urgent": False
}
requests.post(
    f"{BASE_URL}/proposals/{proposal_id}/submit",
    json=submit_data,
    headers=headers
)

print(f"Proposal {proposal_id} submitted with {len(files)} attachments")
```

---

## Performance Optimization

### 1. Database Indexes
```sql
-- Frequently queried fields
CREATE INDEX idx_proposals_status_account ON capex_proposals(status, account_id);
CREATE INDEX idx_attachments_proposal_type ON capex_attachments(proposal_id, attachment_type);
CREATE INDEX idx_aop_projects_dept ON aop_projects(department, account_id);
```

### 2. Caching Strategy
```python
# Redis caching for AOP data
@cache.memoize(timeout=3600)  # 1 hour
def get_aop_project(project_id):
    return db.query(AOPProject).filter_by(id=project_id).first()
```

### 3. Async Processing
```python
# Background tasks for heavy operations
@background_task
async def process_large_attachment(attachment_id):
    # Extract text
    # Generate thumbnails
    # Update metadata
    pass
```

---

## Security Considerations

### 1. File Upload Security
- Validate MIME types against content
- Implement virus scanning (ClamAV)
- Enforce file size limits
- Sanitize filenames
- Use UUID-based storage paths

### 2. Access Control
- Validate user owns proposal before attachment access
- Implement rate limiting on downloads
- Use presigned URLs with expiration
- Audit all file operations

### 3. Data Protection
- Encrypt sensitive fields at rest
- Use HTTPS for all communications
- Implement field-level access control
- Regular security audits

---

## Future Enhancements

1. **Cloud Storage Migration**
   - S3/Azure Blob Storage integration
   - CDN for global distribution
   - Automatic backup to cloud

2. **Advanced AI Features**
   - OCR for scanned documents
   - Multi-language support
   - Automatic categorization
   - Anomaly detection

3. **Workflow Enhancements**
   - Multi-level approvals
   - Conditional routing
   - Email notifications
   - Mobile app support

4. **Analytics Dashboard**
   - Spending trends
   - Approval metrics
   - Department comparisons
   - Predictive budgeting

---

## Support & Maintenance

### Log Locations
- Application: `/var/log/synteraiq/app.log`
- Database: `/var/log/postgresql/postgresql.log`
- Nginx: `/var/log/nginx/access.log`

### Health Checks
- API Health: `GET /health`
- Database: `GET /health/db`
- Storage: `GET /health/storage`

### Contact
- Technical Support: support@synteraiq.com
- Documentation: https://docs.synteraiq.com
- Issue Tracking: https://github.com/synteraiq/capex-system

---

*Last Updated: January 2025*
*Version: 1.0.0*