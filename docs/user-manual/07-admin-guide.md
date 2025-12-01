# Chapter 7: Administrator Guide

This chapter is for system administrators who configure and manage the CapEx platform.

---

## 7.1 Administrator Overview

### Administrator Responsibilities

As an administrator, you are responsible for:
- Managing users and access
- Configuring business roles and approval matrices
- Setting up departments and workspaces
- Uploading and managing AOP data
- Monitoring system health and usage

### Accessing Admin Features

Admin features are available if you have the **Account Admin** role.

Navigate to **Settings** in the main menu to access configuration options.

[Screenshot: Admin settings menu]

---

## 7.2 User Management

### Viewing Users

Navigate to **Settings > Users** to see all users in your organization.

[Screenshot: User management page]

| Column | Description |
|--------|-------------|
| **Name** | User's display name |
| **Email** | Login email address |
| **Role** | Assigned platform role |
| **Department** | Primary department |
| **Status** | Active, Inactive, Pending |
| **Last Login** | Most recent login time |

### Adding New Users

**For Azure SSO Organizations:**
Users are automatically created when they first log in via SSO.

**For Email/Password Organizations:**
1. Click **"Add User"**
2. Enter user details (name, email)
3. Select a platform role
4. Assign to department(s)
5. Click **"Create User"**
6. User receives an invitation email

[Screenshot: Add user form]

### Assigning Platform Roles

Platform roles control system access:

| Role | Permissions |
|------|-------------|
| **Account Admin** | Full access to all features and settings |
| **Finance Approver** | View all budgets, approve proposals |
| **Finance Viewer** | View-only access to budgets and reports |
| **Standard User** | Create proposals, view own data |

To change a user's role:
1. Click on the user row
2. Select **"Edit"**
3. Change the **Platform Role** dropdown
4. Click **"Save"**

### Deactivating Users

To deactivate a user (e.g., employee departure):
1. Open the user details
2. Click **"Deactivate"**
3. Confirm the action
4. User can no longer log in

> **Note:** Deactivating preserves historical data (proposals, approvals). Use this instead of deleting.

### Managing User Access

Control what users can access:
- **Workspace membership** - Which workspaces they can access
- **Department assignment** - Which departments they belong to
- **Business role mapping** - Their role in approval workflows

---

## 7.3 Business Role Configuration

### Understanding Business Roles

Business roles define positions in approval workflows:

| Role | Abbreviation | Purpose |
|------|--------------|---------|
| **Head of Department** | HOD | First-level department approvals |
| **General Manager** | GM | Mid-level approvals |
| **Vice President** | VP | Senior approvals |
| **Chief Executive Officer** | CEO | Executive approvals |
| **Chief Financial Officer** | CFO | Financial oversight |
| **Steering Planning Group** | SPG | Cross-department budget allocation |

### Viewing Business Roles

Navigate to **Settings > Business Roles**

[Screenshot: Business roles list]

### Creating Business Roles

1. Click **"Add Business Role"**
2. Enter role details:
   - **Name**: Display name (e.g., "General Manager")
   - **Slug**: Short identifier (e.g., "gm")
   - **Description**: Purpose of the role
3. Click **"Create"**

### Mapping Users to Business Roles

Assign users to business roles per department:

[Screenshot: Business role mapping]

1. Navigate to **Settings > Role Mappings**
2. Select a department
3. For each business role, select the user(s) assigned
4. Save the mappings

**Example:**
```
Engineering Department:
  HOD: John Smith
  GM: Sarah Johnson

IT Department:
  HOD: Mike Chen
  GM: Sarah Johnson (same GM for multiple depts)
```

> **Note:** A user can have different business roles in different departments.

### Role Resolution

When a proposal is submitted, the system resolves approvers:
1. Looks up the proposal's department
2. Finds users mapped to required business roles
3. Assigns them as approvers in sequence

---

## 7.4 Approval Matrix Setup

### Understanding the Approval Matrix

The approval matrix defines:
- Which approval levels are required based on proposal amount
- Which business roles approve at each level
- SLA time for each level

### Viewing the Approval Matrix

Navigate to **Settings > Approval Matrix**

[Screenshot: Approval matrix configuration]

### Configuring Amount Thresholds

Define approval levels based on proposal amounts:

| Amount Range | Level 1 | Level 2 | Level 3 | Level 4 |
|--------------|---------|---------|---------|---------|
| ₹0 - ₹10L | HOD | - | - | - |
| ₹10L - ₹50L | HOD | GM | - | - |
| ₹50L - ₹100L | HOD | GM | VP | - |
| ₹100L+ | HOD | GM | VP | CEO |

### Adding an Approval Tier

1. Click **"Add Tier"**
2. Define the amount range (min, max)
3. Add approval levels:
   - Select business role for each level
   - Set SLA hours (default: 72 hours)
   - Configure options (comments required, delegation allowed)
4. Save the tier

[Screenshot: Add approval tier form]

### Setting SLA Times

For each approval level, set the expected response time:

| SLA | Use Case |
|-----|----------|
| 24 hours | Critical/urgent approvals |
| 48 hours | High priority |
| 72 hours | Standard (default) |
| 168 hours | Low priority (1 week) |

### Approval Options

Configure options per approval level:

| Option | Description |
|--------|-------------|
| **Requires Comments** | Approver must add comments |
| **Allows Delegation** | Approver can delegate to others |
| **Auto-Escalate** | Escalate if SLA exceeded |
| **Decision Type** | Any one approver vs All must approve |

---

## 7.5 Department & Workspace Setup

### Creating Departments

Navigate to **Settings > Departments**

[Screenshot: Department management]

To create a department:
1. Click **"Add Department"**
2. Enter department name
3. Select parent department (for hierarchy)
4. Assign a department head (optional)
5. Click **"Create"**

### Department Hierarchy

Departments can be organized hierarchically:

```
Organization
├── Operations
│   ├── Manufacturing
│   ├── Quality Control
│   └── Logistics
├── Corporate
│   ├── Finance
│   ├── HR
│   └── Legal
└── Technology
    ├── IT Infrastructure
    ├── Software Development
    └── Data Analytics
```

### Workspace Configuration

Workspaces are higher-level organizational units:

1. Navigate to **Settings > Workspaces**
2. Create or edit workspaces
3. Assign departments to workspaces
4. Set workspace-level settings

### Adding Users to Workspaces

1. Open workspace details
2. Click **"Manage Members"**
3. Search and add users
4. Set their department within the workspace
5. Save changes

---

## 7.6 AOP Configuration

### Excel Column Mappings

Configure how Excel columns are mapped during AOP upload:

[Screenshot: AOP settings / column mapping]

Navigate to **Settings > AOP Configuration**

### Default Column Mappings

| System Field | Recognized Column Names |
|--------------|------------------------|
| Project Name | Name, Project Name, Title, Project |
| Department | Department, Dept, Division |
| Budget Amount | Budget, Planned, Amount, FY Budget |
| Type | Type, Project Type, Category |
| Priority | Priority, Urgency, Importance |

### Adding Custom Mappings

1. Click **"Add Mapping"**
2. Enter the system field
3. Add column name aliases (comma-separated)
4. Save the mapping

**Example:**
```
System Field: "FY2025 Budget"
Aliases: "Budget 2025", "FY25", "2025 Planned", "Budget FY2025-26"
```

### Upload Settings

Configure upload behavior:

| Setting | Description |
|---------|-------------|
| **Default Unit** | Lakhs, Crores, or Absolute |
| **Update Mode** | Create new / Update existing / Both |
| **Validation Level** | Strict / Lenient |
| **Auto-Assign Dept** | Auto-match department names |

---

## 7.7 Notification Settings

### Notification Categories

Configure which notifications are sent:

[Screenshot: Notification settings]

| Category | Events |
|----------|--------|
| **Approval** | New approval, Reminder, Decision made |
| **Proposal** | Status changes, Comments |
| **Budget** | Threshold alerts, Shortfalls |
| **System** | Maintenance, Announcements |

### Email Configuration

Configure email notification behavior:

| Setting | Options |
|---------|---------|
| **Frequency** | Instant, Hourly digest, Daily digest |
| **Include Details** | Full details vs Summary only |
| **Reply-To Address** | Custom reply address |

### Notification Templates

Customize notification content (if supported):
1. Navigate to **Settings > Notification Templates**
2. Select a template to edit
3. Modify subject and body
4. Use placeholders for dynamic content
5. Save and preview

---

## 7.8 System Monitoring

### User Activity

Monitor user activity:
- Login frequency
- Feature usage
- Proposal creation rates

### Audit Logs

View system audit logs:
1. Navigate to **Settings > Audit Logs**
2. Filter by date, user, or action type
3. View details of each logged action

| Logged Actions |
|----------------|
| User login/logout |
| Proposal created/updated |
| Approval decisions |
| Configuration changes |
| Role assignments |

### System Health

Monitor system status:
- API response times
- Background job status
- Storage usage
- Integration status

---

## 7.9 Best Practices for Administrators

### Initial Setup Checklist

1. **Configure departments** - Set up organizational structure
2. **Define business roles** - Create all needed workflow roles
3. **Map users to roles** - Assign business roles per department
4. **Set up approval matrix** - Define thresholds and approval chains
5. **Upload AOP data** - Import budget allocations
6. **Test workflow** - Submit a test proposal to verify setup
7. **Train users** - Communicate processes and expectations

### Ongoing Maintenance

| Task | Frequency |
|------|-----------|
| Review user access | Monthly |
| Update role mappings | As needed (role changes) |
| Adjust approval matrix | Annually or per policy changes |
| Upload new AOP data | Start of fiscal year |
| Monitor audit logs | Weekly |
| Review pending approvals | Daily (check for stuck items) |

### Security Recommendations

1. **Least privilege** - Assign minimum necessary permissions
2. **Regular review** - Audit user access periodically
3. **Prompt deactivation** - Disable departed employees immediately
4. **Strong passwords** - Enforce password policies (if not using SSO)
5. **Monitor admins** - Review admin actions in audit logs

### Common Configuration Mistakes

| Mistake | Impact | Prevention |
|---------|--------|------------|
| Missing role mapping | Proposals stuck without approver | Verify all departments have role mappings |
| Wrong amount thresholds | Incorrect approval chains | Test with sample amounts |
| Duplicate users | Confusion and access issues | Use SSO, deactivate duplicates |
| Missing departments | Users can't submit proposals | Create all departments before going live |

---

## Summary

You should now be able to:
- Manage users and their access
- Configure business roles and map users to them
- Set up the approval matrix with appropriate thresholds
- Create and organize departments and workspaces
- Configure AOP upload settings
- Manage notification settings
- Monitor system activity and audit logs
- Follow best practices for system administration

---

[Back to Chat Assistant](./06-chat-assistant.md) | [Next: FAQ](./08-faq.md)
