# Workspace Creation Flow

## Overview
This document details the complete flow of workspace creation in the SynteraIQ platform, from API request to database persistence, including IQ module configuration.

## Table of Contents
- [Request Flow](#request-flow)
- [Data Structures](#data-structures)
- [Processing Steps](#processing-steps)
- [Error Handling](#error-handling)
- [Database Schema](#database-schema)
- [IQ Module Configuration](#iq-module-configuration)

## Request Flow

```mermaid
graph TD
    A[Client Request] --> B[API Router]
    B --> C[Permission Check]
    C --> D[Request Validation]
    D --> E[Service Handler]
    E --> F[Workspace Service]
    F --> G[Duplicate Check]
    G --> H[Create Entity]
    H --> I[IQ Module Setup]
    I --> J[Database Commit]
    J --> K[Response Transformation]
    K --> L[Client Response]
```

## Data Structures

### 1. Request Payload
**Endpoint:** `POST /api/v1/workspaces`

```json
{
  "name": "Engineering Workspace",
  "slug": "engineering-workspace",
  "description": "Main engineering team workspace",
  "is_default": false,
  "settings": {
    "environment": "production",
    "max_users": 100,
    "features": {
      "advanced_analytics": true,
      "custom_workflows": true,
      "api_access": true,
      "data_export": true,
      "ai_assistants": true,
      "collaboration": true,
      "notifications": true,
      "audit_logging": true,
      "two_factor_auth": false,
      "sso_integration": false
    },
    "iq_modules": ["capex", "field", "knowledge"],
    "timezone": "UTC",
    "locale": "en-US",
    "currency": "USD",
    "department": "Engineering",
    "project_code": "ENG-2024"
  }
}
```

### 2. Contract Models

#### WorkspaceCreateRequest
**Location:** `api_gateway/contracts/v1/core/workspace.py`

```python
class WorkspaceCreateRequest(BaseModel):
    name: str                           # Required, 1-100 chars
    slug: str                          # Required, URL-friendly
    description: Optional[str]         # Max 500 chars
    metadata: Optional[Dict[str, Any]] # Additional metadata
    is_default: bool = False           # Default workspace flag
    settings: Optional[WorkspaceSettings] # Comprehensive settings
```

#### WorkspaceSettings
**Location:** `api_gateway/contracts/v1/common/settings.py`

```python
class WorkspaceSettings(Settings):
    # Inherited from Settings:
    environment: str                   # production/staging/development
    max_users: int                     # 1-10000
    features: FeatureFlags            # Feature toggles
    iq_modules: List[str]             # Enabled IQ modules
    timezone: str                     # Default timezone
    locale: str                       # Default locale
    currency: str                     # Default currency
    
    # Workspace-specific:
    department: Optional[str]         # Department name
    project_code: Optional[str]       # Project/cost center code
```

### 3. Available IQ Modules

| Module ID | Display Name | Description |
|-----------|-------------|-------------|
| `capex` | Capital Expenditure IQ | CapEx proposal management and approval workflows |
| `field` | Field Operations IQ | Field reports, asset tracking, and operations |
| `knowledge` | Knowledge Management IQ | Document libraries, RAG, and knowledge base |
| `safety` | Safety Management IQ | Safety checklists and incident management |
| `workflow` | Workflow Automation IQ | Custom workflows and automation rules |
| `audit` | Audit & Compliance IQ | Audit trails and compliance tracking |
| `resource` | Resource Management IQ | Resource allocation and management |
| `finops` | Financial Operations IQ | Financial operations and analytics |
| `compliance` | Compliance Management IQ | Regulatory compliance management |
| `opex` | Operational Expenditure IQ | **Coming Soon** |

## Processing Steps

### Step 1: API Router Reception
**Location:** `api_gateway/routers/core/workspace.py::create_workspace()`

1. Receives `WorkspaceCreateRequest` payload
2. Authenticates user via `get_current_user` dependency
3. Checks permission `workspace.create` via `PermissionChecker`
4. Creates `ServiceHandler` with session and user context

### Step 2: Request Validation
**Location:** `api_gateway/contracts/v1/common/settings.py`

Validations performed:
- **Slug Format:** Must be URL-friendly (lowercase, hyphens, no special chars)
- **Name:** Must not be empty after stripping
- **IQ Modules:** 
  - Rejects "opex" with "coming soon" error
  - Validates against available modules list
  - Normalizes to lowercase
- **Environment:** Must be production/staging/development
- **Max Users:** Must be between 1 and 10000

### Step 3: Service Layer Processing
**Location:** `core_platform/services/core/workspace_service.py::create_workspace()`

```python
async def create_workspace(
    self,
    *,
    account_id: UUID,
    name: str,
    slug: Optional[str] = None,
    description: Optional[str] = None,
    is_default: bool = False,
    settings: Optional[Dict[str, Any]] = None
) -> Workspace:
```

**Processing steps:**

1. **Field Validation:**
   ```python
   if not name or not name.strip():
       raise ValidationException("Workspace name is required")
   if not account_id:
       raise ValidationException("Account ID is required")
   ```

2. **Slug Generation (if not provided):**
   ```python
   slug = re.sub(r'[^a-z0-9-]', '-', name.lower().strip()).strip('-')
   # "My Workspace 2024" → "my-workspace-2024"
   ```

3. **Duplicate Check:**
   ```python
   existing = await workspace_repo.get_by_slug(slug, account_id)
   if existing:
       raise DuplicateResourceException(f"Workspace with slug '{slug}' already exists")
   ```

4. **IQ Module Extraction:**
   ```python
   modules_to_enable = []
   if settings and isinstance(settings, dict):
       modules_to_enable = settings.get('iq_modules', [])
   ```

5. **Metadata Preparation:**
   ```python
   metadata = {
       'settings': settings or {},
       'iq_modules': modules_to_enable  # Top-level for quick access
   }
   ```

6. **Entity Creation:**
   ```python
   workspace = Workspace(
       account_id=account_id,
       name=name,
       slug=slug,
       description=description,
       is_default=is_default,
       metadata=metadata
   )
   workspace = await workspace_repo.create_entity(workspace)
   ```

### Step 4: IQ Module Template Creation
**Location:** `core_platform/services/core/workspace_service.py::_create_iq_templates()`

For each selected IQ module:

```python
module_setup_map = {
    'knowledge': self._setup_knowledge_iq,
    'capex': self._setup_capex_iq,
    'field': self._setup_field_iq,
    'workflow': self._setup_workflow_iq,
    'safety': self._setup_safety_iq,
    'audit': self._setup_audit_iq,
    'resource': self._setup_resource_iq,
    'finops': self._setup_finops_iq,
    'compliance': self._setup_compliance_iq
}
```

**Setup Methods (Currently TODO):**
- `_setup_knowledge_iq()` - Create document libraries, RAG configuration
- `_setup_capex_iq()` - Create CapEx proposal templates, approval workflows
- `_setup_field_iq()` - Create field report templates, asset tracking
- `_setup_workflow_iq()` - Create workflow templates, automation rules
- `_setup_safety_iq()` - Create safety checklists, incident templates

### Step 5: Database Transaction
```python
await self.session.commit()
logger.info(f"Workspace created successfully: {workspace.id}")
```

### Step 6: Response Transformation
**Location:** `api_gateway/mappers/core/workspace.py`

```python
def transform_workspace_detail_to_response(workspace_data: Any) -> Dict[str, Any]:
    return WorkspaceMapper.to_detail_dict(workspace_data)
```

## Error Handling

### Exception Types and HTTP Status Codes

| Exception | Status Code | Description | Example |
|-----------|------------|-------------|---------|
| `ValidationException` | 422 | Invalid input data | Empty workspace name |
| `DuplicateResourceException` | 409 | Resource already exists | Duplicate slug |
| `IntegrityError` | 500 | Database constraint violation | Foreign key violation |
| `Generic Exception` | 500 | Unexpected error | Network issues |

### Error Response Format
```json
{
  "success": false,
  "message": "Workspace with slug 'engineering' already exists",
  "code": "DUPLICATE_WORKSPACE",
  "timestamp": "2024-01-15T10:30:00Z"
}
```

## Database Schema

### Workspace Table
**Table:** `workspaces`

| Column | Type | Constraints | Description |
|--------|------|------------|-------------|
| `id` | UUID | PRIMARY KEY | Auto-generated unique identifier |
| `account_id` | UUID | FOREIGN KEY, NOT NULL | Links to accounts table |
| `name` | VARCHAR(255) | NOT NULL, MIN LENGTH 2 | Workspace display name |
| `slug` | VARCHAR(100) | NOT NULL, MIN LENGTH 2 | URL-friendly identifier |
| `description` | VARCHAR(500) | NULLABLE | Optional description |
| `is_default` | BOOLEAN | NOT NULL, DEFAULT false | Default workspace flag |
| `metadata` | JSONB | NULLABLE | Settings and IQ modules |
| `created_at` | TIMESTAMP | NOT NULL | Creation timestamp |
| `updated_at` | TIMESTAMP | NOT NULL | Last update timestamp |
| `created_by` | UUID | NULLABLE | User who created |
| `updated_by` | UUID | NULLABLE | User who last updated |
| `deleted_at` | TIMESTAMP | NULLABLE | Soft delete timestamp |

### Indexes
- **Unique Constraints:**
  - `uq_workspaces_account_slug`: (account_id, slug)
  - `ux_workspaces_account_lower_slug`: (account_id, LOWER(slug))

- **Performance Indexes:**
  - `ix_workspaces_account_id`: account_id
  - `ix_workspaces_name`: name
  - `ix_workspaces_created_at`: created_at
  - `ix_workspaces_default`: (account_id, is_default)
  - `ix_workspaces_active`: (account_id, deleted_at)

### Metadata Structure
```json
{
  "settings": {
    "environment": "production",
    "max_users": 100,
    "features": {
      "advanced_analytics": true,
      "custom_workflows": true
    },
    "iq_modules": ["capex", "field", "knowledge"],
    "timezone": "UTC",
    "locale": "en-US",
    "currency": "USD"
  },
  "iq_modules": ["capex", "field", "knowledge"]  // Duplicated for quick access
}
```

## IQ Module Configuration

### Module Dependencies
Some IQ modules have dependencies on foundation modules:

```yaml
capex:
  requires: [knowledge, workflow]
  
field:
  requires: [knowledge]
  
safety:
  requires: [knowledge, workflow]
  
audit:
  requires: [knowledge]
  
compliance:
  requires: [knowledge, audit]
```

### Module Setup Process

1. **Template Creation**: Create default templates for the module
2. **Workflow Setup**: Configure module-specific workflows
3. **Permission Configuration**: Set up module-specific permissions
4. **Integration Points**: Configure integrations with other modules
5. **Initial Data**: Load module-specific reference data

### Future Enhancements

1. **Async Template Creation**: Move IQ module setup to background jobs
2. **Module Dependencies**: Automatically enable required modules
3. **Module Marketplace**: Allow third-party IQ module installation
4. **Module Configuration UI**: Visual configuration for each module
5. **Module Analytics**: Track module usage and performance

## Success Response

### Complete Response Structure
```json
{
  "success": true,
  "message": "Workspace created successfully",
  "timestamp": "2024-01-15T10:30:00Z",
  "data": {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "account_id": "660e8400-e29b-41d4-a716-446655440000",
    "name": "Engineering Workspace",
    "slug": "engineering-workspace",
    "description": "Main engineering team workspace",
    "is_default": false,
    "metadata": {
      "settings": {
        "environment": "production",
        "max_users": 100,
        "features": {
          "advanced_analytics": true,
          "custom_workflows": true,
          "api_access": true,
          "data_export": true
        },
        "iq_modules": ["capex", "field", "knowledge"],
        "timezone": "UTC",
        "locale": "en-US",
        "currency": "USD"
      },
      "iq_modules": ["capex", "field", "knowledge"]
    },
    "created_at": "2024-01-15T10:30:00Z",
    "updated_at": "2024-01-15T10:30:00Z",
    "created_by": "770e8400-e29b-41d4-a716-446655440000",
    "updated_by": "770e8400-e29b-41d4-a716-446655440000"
  }
}
```

## Post-Creation Actions

After successful workspace creation:

1. **Audit Log Entry**: Created in audit_logs table
2. **Default Permissions**: Admin permissions granted to creator
3. **IQ Module Activation**: Selected modules become available
4. **Notification**: Workspace creation notification sent (if enabled)
5. **Analytics Event**: Workspace creation tracked for analytics
6. **Cache Update**: Workspace cache updated for performance

## Related APIs

- `GET /api/v1/workspaces` - List all workspaces
- `GET /api/v1/workspaces/{id}` - Get workspace details
- `PUT /api/v1/workspaces/{id}` - Update workspace
- `DELETE /api/v1/workspaces/{id}` - Soft delete workspace
- `POST /api/v1/workspaces/{id}/members` - Add workspace members
- `GET /api/v1/workspaces/metadata` - Get available IQ modules and configuration options

## Security Considerations

1. **Permission Requirements**: User must have `workspace.create` permission
2. **Account Isolation**: Workspaces are strictly isolated by account_id
3. **Slug Uniqueness**: Enforced at database level per account
4. **Audit Trail**: All workspace operations are logged
5. **Soft Delete**: Workspaces are soft-deleted for recovery
6. **Rate Limiting**: API endpoints are rate-limited to prevent abuse

## Performance Considerations

1. **Database Indexes**: Optimized for common query patterns
2. **JSONB Metadata**: Efficient storage and querying of settings
3. **Async Operations**: Database operations are async
4. **Transaction Scope**: Single transaction for consistency
5. **Caching Strategy**: Workspace data cached after creation

## Testing

### Unit Tests
- Contract validation tests
- Service layer business logic tests
- Repository CRUD operation tests

### Integration Tests
- End-to-end API tests
- Database transaction tests
- Permission verification tests

### Test Scenarios
1. Create workspace with all fields
2. Create workspace with minimal fields
3. Duplicate slug detection
4. Invalid IQ module rejection
5. Coming soon module validation
6. Permission denial scenarios
7. Transaction rollback on error

## Monitoring and Observability

### Key Metrics
- Workspace creation rate
- Average creation time
- IQ module adoption rates
- Error rates by type
- API response times

### Logging
- Info: Successful creations
- Warning: Validation failures, duplicates
- Error: Unexpected failures
- Debug: Detailed flow tracking

### Alerts
- High error rate (>5%)
- Slow creation time (>2s)
- Database connection issues
- IQ module setup failures

---

*Last Updated: January 2024*
*Version: 1.0*