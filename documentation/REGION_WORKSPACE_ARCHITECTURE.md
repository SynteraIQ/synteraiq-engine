# Region and Workspace Architecture

## Overview

The Region and Workspace architecture provides a hierarchical organization structure that supports multi-tenant applications with tier-based workspaces. This architecture enables better resource management, collaboration, and scalability.

## Architecture Hierarchy

```
Organization (Company)
    ↓
Region (Geographic/Department)
    ↓
Assistant (AI Agent)
    ↓
Workspace (User Projects)
    ↓
File Uploads & Projects
```

## Core Concepts

### 1. Organization
- **Purpose**: Top-level entity representing a company or business
- **Scope**: Contains all regions, users, and resources
- **Multi-tenancy**: Each organization is isolated from others

### 2. Region
- **Purpose**: Geographic or organizational divisions within an organization
- **Types**:
  - **Geographic**: North America, Europe, Asia-Pacific
  - **Department**: IT, Finance, Operations
  - **Business Unit**: Product A, Product B
  - **Custom**: User-defined regions

### 3. Assistant
- **Purpose**: AI agents that process data and provide services
- **Scope**: Belongs to a specific region
- **Types**: CapEx, OpEx, Custom assistants

### 4. Workspace
- **Purpose**: User workspaces for projects and collaboration
- **Tier-based**: Different capabilities based on subscription tier
- **Types**: Personal, Team, Project, Shared

## Database Schema

### Regions Table
```sql
CREATE TABLE regions (
    id UUID PRIMARY KEY,
    account_id UUID NOT NULL,
    organization_id UUID NOT NULL,
    name VARCHAR(255) NOT NULL,
    code VARCHAR(50) NOT NULL UNIQUE,
    description TEXT,
    region_type VARCHAR(50) NOT NULL DEFAULT 'geographic',
    status VARCHAR(50) NOT NULL DEFAULT 'active',
    country VARCHAR(100),
    state_province VARCHAR(100),
    city VARCHAR(100),
    timezone VARCHAR(50) DEFAULT 'UTC',
    department_name VARCHAR(100),
    business_unit VARCHAR(100),
    is_default BOOLEAN DEFAULT FALSE,
    max_assistants INTEGER,
    max_users INTEGER,
    max_storage_gb INTEGER,
    settings JSONB,
    metadata JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### Workspaces Table
```sql
CREATE TABLE workspaces (
    id UUID PRIMARY KEY,
    account_id UUID NOT NULL,
    organization_id UUID NOT NULL,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    slug VARCHAR(100) NOT NULL UNIQUE,
    workspace_type VARCHAR(50) NOT NULL DEFAULT 'personal',
    tier VARCHAR(50) NOT NULL DEFAULT 'free',
    status VARCHAR(50) NOT NULL DEFAULT 'active',
    region_id UUID NOT NULL REFERENCES regions(id),
    owner_id UUID NOT NULL REFERENCES users(id),
    is_default BOOLEAN DEFAULT FALSE,
    is_public BOOLEAN DEFAULT FALSE,
    max_members INTEGER,
    max_projects INTEGER,
    max_storage_gb INTEGER,
    max_uploads_per_month INTEGER,
    current_storage_gb DECIMAL(10,2) DEFAULT 0.0,
    current_projects_count INTEGER DEFAULT 0,
    current_members_count INTEGER DEFAULT 1,
    uploads_this_month INTEGER DEFAULT 0,
    settings JSONB,
    metadata JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### Membership Tables
```sql
-- Region memberships
CREATE TABLE region_members (
    id UUID PRIMARY KEY,
    account_id UUID NOT NULL,
    organization_id UUID NOT NULL,
    region_id UUID NOT NULL REFERENCES regions(id),
    user_id UUID NOT NULL REFERENCES users(id),
    role VARCHAR(50) NOT NULL DEFAULT 'member',
    permissions JSONB,
    is_active BOOLEAN DEFAULT TRUE,
    joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(region_id, user_id)
);

-- Workspace memberships
CREATE TABLE workspace_members (
    id UUID PRIMARY KEY,
    account_id UUID NOT NULL,
    organization_id UUID NOT NULL,
    workspace_id UUID NOT NULL REFERENCES workspaces(id),
    user_id UUID NOT NULL REFERENCES users(id),
    role VARCHAR(50) NOT NULL DEFAULT 'member',
    permissions JSONB,
    is_active BOOLEAN DEFAULT TRUE,
    is_default BOOLEAN DEFAULT FALSE,
    joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(workspace_id, user_id)
);
```

## Tier-Based Workspace System

### Free Tier 🆓
- **Workspace Type**: Shared workspace
- **Max Members**: 1 (owner only)
- **Max Projects**: 3
- **Max Storage**: 1 GB
- **Max Uploads/Month**: 10
- **Features**: Basic AI processing, 30-day data retention
- **Collaboration**: None

### Professional Tier 💼
- **Workspace Type**: Personal workspace
- **Max Members**: 5
- **Max Projects**: 20
- **Max Storage**: 10 GB
- **Max Uploads/Month**: 100
- **Features**: Full AI processing, 1-year data retention
- **Collaboration**: Share with specific users

### Enterprise Tier 🏢
- **Workspace Type**: Multiple team workspaces
- **Max Members**: Unlimited
- **Max Projects**: Unlimited
- **Max Storage**: 100 GB
- **Max Uploads/Month**: Unlimited
- **Features**: Advanced AI models, unlimited data retention
- **Collaboration**: Full team collaboration with role-based access

## Services

### RegionService
Manages regions and region memberships:

```python
class RegionService:
    def create_region(self, region_data: RegionCreate, account_id: UUID, organization_id: UUID) -> Region
    def get_region(self, region_id: UUID, account_id: UUID, organization_id: UUID) -> Optional[Region]
    def get_regions(self, account_id: UUID, organization_id: UUID, **filters) -> List[Region]
    def update_region(self, region_id: UUID, region_data: RegionUpdate, **context) -> Optional[Region]
    def delete_region(self, region_id: UUID, **context) -> bool
    def add_region_member(self, region_id: UUID, member_data: RegionMemberCreate, **context) -> RegionMember
    def get_region_stats(self, region_id: UUID, **context) -> Dict[str, Any]
```

### WorkspaceService
Manages workspaces and workspace memberships:

```python
class WorkspaceService:
    def create_workspace(self, workspace_data: WorkspaceCreate, **context) -> Workspace
    def get_workspace(self, workspace_id: UUID, **context) -> Optional[Workspace]
    def get_workspaces(self, **context, **filters) -> List[Workspace]
    def update_workspace(self, workspace_id: UUID, workspace_data: WorkspaceUpdate, **context) -> Optional[Workspace]
    def delete_workspace(self, workspace_id: UUID, **context) -> bool
    def add_workspace_member(self, workspace_id: UUID, member_data: WorkspaceMemberCreate, **context) -> WorkspaceMember
    def get_workspace_stats(self, workspace_id: UUID, **context) -> Dict[str, Any]
    def _determine_user_tier(self, user_id: UUID, **context) -> WorkspaceTier
    def _get_tier_limits(self, tier: WorkspaceTier) -> Dict[str, Any]
```

## API Endpoints

### Regions
```
GET    /api/regions                    # List regions
POST   /api/regions                    # Create region
GET    /api/regions/{region_id}        # Get region
PUT    /api/regions/{region_id}        # Update region
DELETE /api/regions/{region_id}        # Delete region
GET    /api/regions/{region_id}/stats  # Get region statistics
GET    /api/regions/{region_id}/members # List region members
POST   /api/regions/{region_id}/members # Add region member
DELETE /api/regions/{region_id}/members/{user_id} # Remove region member
```

### Workspaces
```
GET    /api/workspaces                    # List workspaces
POST   /api/workspaces                    # Create workspace
GET    /api/workspaces/{workspace_id}     # Get workspace
PUT    /api/workspaces/{workspace_id}     # Update workspace
DELETE /api/workspaces/{workspace_id}     # Delete workspace
GET    /api/workspaces/{workspace_id}/stats # Get workspace statistics
GET    /api/workspaces/{workspace_id}/members # List workspace members
POST   /api/workspaces/{workspace_id}/members # Add workspace member
DELETE /api/workspaces/{workspace_id}/members/{user_id} # Remove workspace member
```

## Usage Examples

### Creating a Region
```python
from apps.api.services.region_service import RegionService
from apps.api.schemas.region import RegionCreate

# Create a geographic region
region_data = RegionCreate(
    name="North America",
    code="NA",
    description="North American operations",
    region_type=RegionTypeEnum.GEOGRAPHIC,
    country="United States",
    timezone="America/New_York",
    is_default=True
)

region_service = RegionService(db)
region = region_service.create_region(region_data, account_id, organization_id)
```

### Creating a Workspace
```python
from apps.api.services.workspace_service import WorkspaceService
from apps.api.schemas.workspace import WorkspaceCreate

# Create a personal workspace
workspace_data = WorkspaceCreate(
    name="My Projects",
    description="Personal workspace for my projects",
    slug="my-projects",
    workspace_type=WorkspaceTypeEnum.PERSONAL,
    region_id=region.id,
    is_default=True
)

workspace_service = WorkspaceService(db)
workspace = workspace_service.create_workspace(workspace_data, account_id, organization_id, user_id)
```

### Adding Members
```python
# Add user to region
member_data = RegionMemberCreate(
    user_id=user_id,
    role="member"
)
region_service.add_region_member(region.id, member_data, account_id, organization_id)

# Add user to workspace
member_data = WorkspaceMemberCreate(
    user_id=user_id,
    role="member"
)
workspace_service.add_workspace_member(workspace.id, member_data, account_id, organization_id)
```

## Migration Strategy

### Phase 1: Database Setup
1. Run migration script to create new tables
2. Add foreign key columns to existing tables
3. Create indexes for performance

### Phase 2: Default Data Creation
1. Create default regions for existing organizations
2. Create default workspaces for existing users
3. Update user records with default region/workspace

### Phase 3: Service Integration
1. Update existing services to use new hierarchy
2. Add workspace context to file uploads
3. Update assistant creation to include region

### Phase 4: API Implementation
1. Create region and workspace API endpoints
2. Update existing endpoints to respect hierarchy
3. Add tier-based logic and limits

### Phase 5: Frontend Integration
1. Update UI to show region/workspace hierarchy
2. Add workspace switching functionality
3. Implement tier-based feature restrictions

## Benefits

### For Users
- **Clear Organization**: Logical hierarchy for resources
- **Privacy**: Personal workspaces for sensitive data
- **Collaboration**: Team workspaces for shared projects
- **Scalability**: Easy to add new regions and workspaces

### For Business
- **Resource Management**: Better control over resource allocation
- **Billing**: Clear tier-based pricing structure
- **Analytics**: Granular usage tracking per region/workspace
- **Compliance**: Geographic data residency support

### For Development
- **Modularity**: Clean separation of concerns
- **Scalability**: Easy to add new features per tier
- **Maintainability**: Clear data relationships
- **Testing**: Isolated testing environments

## Future Enhancements

### Advanced Features
- **Cross-region collaboration**: Share data between regions
- **Advanced permissions**: Granular role-based access control
- **Audit trails**: Track all changes and access
- **Backup and recovery**: Automated backup strategies

### Integration
- **SSO integration**: Single sign-on per region
- **API rate limiting**: Tier-based API limits
- **Webhook support**: Real-time notifications
- **Third-party integrations**: Connect with external tools

### Analytics
- **Usage analytics**: Detailed usage reports
- **Cost optimization**: Resource usage recommendations
- **Performance metrics**: Region/workspace performance tracking
- **Predictive scaling**: Auto-scaling based on usage patterns

## Security Considerations

### Data Isolation
- **Multi-tenant isolation**: Complete data separation between organizations
- **Region isolation**: Data stays within specified regions
- **Workspace isolation**: User data isolated within workspaces

### Access Control
- **Role-based permissions**: Granular access control
- **Audit logging**: Track all access and changes
- **Data encryption**: Encrypt sensitive data at rest and in transit

### Compliance
- **Data residency**: Support for geographic data requirements
- **GDPR compliance**: Data protection and privacy controls
- **SOC 2 compliance**: Security and availability controls

This architecture provides a solid foundation for building scalable, multi-tenant applications with flexible workspace management and tier-based features. 