# IQ Modules Frontend Flow

## Core Concept
IQ Modules are managed at the **Account Level** but Product modules require a **Workspace** to be enabled.

## Module Categories

### Product Modules (Require Workspace)
- **CapExIQ** - Capital expenditure management
- **FieldIQ** - Field engineering assistant

### Platform Modules (Account-wide)
- **Foundation** - Tenant isolation, organizational structure, and user management (always enabled)
- **Governance** - Roles, permissions, policies, and compliance
- **Integrations & Insights** - External connections, analytics, and business intelligence
- **Automation** - Chat, templates, rules, and workflow automation (coming soon)

## User Journey

### 1. Account without Workspaces

**User Action:** Views IQ Modules catalog
**System Shows:**
- All modules with "Workspace Required" badge on Product modules
- "Create Workspace" call-to-action
- Platform modules as available (if user has permissions)

**Next Step:** User must create workspace before enabling Product modules

### 2. Account with Workspaces

**User Action:** Views IQ Modules catalog
**System Shows:**
- Which workspaces have each module enabled
- Setup progress for each deployment
- "Enable in Workspace" action for Product modules

### 3. Enabling a Module

**User Action:** Clicks "Enable Module" for a workspace
**System Response:**
- Module is enabled for that specific workspace
- If setup required, shows setup checklist
- Returns setup status with progress percentage

### 4. Module Setup

**User Action:** Configures module setup steps
**System Tracks:**
- Required steps (cannot skip)
- Optional steps (can skip)
- Overall progress percentage
- Setup persists per workspace

### 5. Using Enabled Modules

**Prerequisites:**
- Module is enabled in workspace
- User has required permissions
- Setup is complete (if required)

**Access:** Through quick actions or module navigation

## API Endpoints

### Get IQ Modules Catalog
```
GET /api/v1/core/accounts/iq-modules
```
Returns complete catalog with workspace deployment info

### Enable Module
```
POST /api/v1/core/workspaces/{workspace_id}/modules/{module_id}/enable
```
Enables module for specific workspace

### Disable Module
```
POST /api/v1/core/workspaces/{workspace_id}/modules/{module_id}/disable
```
Disables module but preserves setup data

### List Workspace Modules
```
GET /api/v1/core/workspaces/{workspace_id}/modules
```
Shows modules enabled in specific workspace

### Get Module Setup Status
```
GET /api/v1/core/workspaces/{workspace_id}/modules/{module_id}/setup
```
Returns setup progress for module in workspace

### Update Module Setup
```
POST /api/v1/core/workspaces/{workspace_id}/modules/{module_id}/setup/{step_id}
```
Configures a specific setup step

### Get Setup Checklist
```
GET /api/v1/core/workspaces/modules/{module_id}/setup-checklist
```
Returns list of setup requirements for a module

## Key Response Fields

### Module Status
- `requires_workspace` - If workspace is prerequisite
- `can_access` - User has permission to view
- `can_setup` - User can configure (admin)
- `can_activate` - User can enable/disable (admin)
- `setup_required` - Needs configuration
- `deployments` - List of workspaces with this module

### Setup Status
- `is_complete` - All required steps done
- `progress_percentage` - 0-100
- `missing_required_steps` - Steps that must be completed

### Workspace Context
- `account_has_workspaces` - At least one workspace exists
- `total_workspaces` - Number of workspaces
- `current_workspace` - Active workspace context

## Permission Model

All access is **permission-based**, not role-based:
- Module shows `required_permissions` array
- User needs ANY ONE permission from the list (OR logic)
- Quick actions filtered by `required_permission` field

## UI States to Handle

### Module Card States
1. **Coming Soon** - Module not yet available
2. **No Access** - User lacks permissions
3. **Workspace Required** - No workspace exists (Product modules)
4. **Not Enabled** - Available but not activated
5. **Setup Required** - Enabled but needs configuration
6. **Active** - Enabled and ready to use

### Setup Progress States
1. **Not Started** - 0% progress
2. **In Progress** - Some steps completed
3. **Complete** - All required steps done

## Navigation

### Quick Actions
Each module provides quick actions with:
- `href` - URL template like `/{slug}/finance/capex/proposals`
- Replace `{slug}` with workspace or account slug
- Filter by user permissions

### Module Access Points
1. Account Settings → IQ Modules
2. Workspace Settings → Modules
3. Main Navigation (if module enabled and setup complete)

## Error Scenarios

### Common Cases
- **No Workspace** - Cannot enable Product modules
- **No Permission** - Cannot access/configure module
- **Setup Incomplete** - Cannot use module features
- **Module Already Enabled** - Show current status
- **Configuration Invalid** - Validation errors in setup

## Success Metrics

### Module Adoption
- Workspace has at least one module enabled
- Module setup is 100% complete
- Users accessing module features

### Setup Completion
- All required steps marked complete
- No validation errors
- Module features accessible

## Testing Scenarios

1. **New Account Flow**
   - No workspaces → Create workspace → Enable module → Setup → Use

2. **Existing Account Flow**
   - Has workspace → Enable module → Setup → Use

3. **Multi-Workspace Flow**
   - Enable same module in multiple workspaces
   - Each workspace has independent setup

4. **Permission-Based Flow**
   - Admin sees all modules and can configure
   - Regular user sees only permitted modules
   - No-access user sees restricted view

## API Response Examples

### Get IQ Modules Catalog Response
```json
{
  "success": true,
  "data": {
    "modules": [
      {
        "id": "capex",
        "name": "CapExIQ",
        "description": "AI CapexEx Approvals",
        "enabled": false,           // Not enabled in workspace
        "can_access": false,         // User lacks capex permissions
        "can_setup": true,          // Admin can configure
        "can_activate": true,       // Admin can enable/disable
        "setup_required": false,
        "setup_status": null,
        "required_permissions": ["capex.proposal.read", "capex.proposal.create"],
        "quick_actions": [...]
      },
      {
        "id": "governance",
        "name": "Governance",
        "description": "RBAC, policies, and audit",
        "enabled": false,
        "can_access": true,         // User has role.read, audit.read
        "can_setup": true,
        "can_activate": true,
        "setup_required": false,
        "required_permissions": ["role.read", "audit.read"]
      }
    ],
    "metadata": {
      "user_context": {
        "is_admin": true,
        "permission_count": 25
      }
    }
  }
}
```

### Foundation Module
The **Foundation** module is always enabled and provides organizational structure:
- **Account (Tenant)**: Complete isolation between customers
- **Workspaces**: Logical separation within tenant
- **Departments**: Organizational hierarchy
- **Users**: People in the organization
- **Invitations**: User onboarding

This module requires no setup and is available immediately after account creation.

### Governance Module
The **Governance** module manages access control and compliance:
- **Roles**: Collections of permissions
- **Permissions**: Granular access controls
- **Policies**: Rules and compliance settings
- **Audit Trail**: Activity tracking
- **Security**: Access control settings

### Integrations & Insights Module
The **Integrations & Insights** module combines external connections with analytics:
- **Integrations**: API management, webhooks, third-party connectors
- **Data Sync**: Real-time synchronization with external systems
- **Analytics**: Custom dashboards, KPIs, and metrics
- **Business Intelligence**: Report builder, data visualization
- **Insights**: Predictive analytics and trend analysis

### Automation Module (Coming Soon)
The **Automation** module will provide intelligent automation capabilities:
- **AI Chat**: Conversational AI assistant for users
- **Templates**: Document and process templates
- **Rules Engine**: Business rules and conditional logic
- **Workflow Automation**: Automated processes and approvals
- **Scheduled Tasks**: Triggers and scheduled automation

### Account Admin Permission Set
Account Admin has 25 essential permissions:
- **Account**: read, update
- **Workspace**: create, read, update, delete
- **Users**: create, read, update, delete
- **Roles**: create, read, update, delete, assign
- **Departments**: create, read, update, delete
- **Memberships**: create, read, update, delete
- **Audit**: read, export

This means Account Admin will see:
- `can_setup: true` and `can_activate: true` for ALL modules (management rights)
- `can_access: true` ONLY for modules where they have usage permissions:
  - ✅ Governance (has role.read, audit.read)
  - ✅ FieldIQ (no permissions required)
  - ❌ CapExIQ (needs capex.* permissions)
  - ❌ Analytics (needs telemetry.read)
  - ❌ Integrations (needs system.config)

## Notes

- Platform modules (Governance, Analytics) don't require workspace
- Product modules (CapEx, Field) require workspace first
- Setup data persists even if module is disabled
- Each workspace independently tracks module setup
- All included in login/signup response to reduce API calls