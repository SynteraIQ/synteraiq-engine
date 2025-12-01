# Chapter 1: Getting Started

This chapter covers the basics of accessing and navigating the SynteraIQ CapEx system.

---

## 1.1 Logging In

### Azure SSO Login (Recommended)

Most organizations use Azure Single Sign-On (SSO) for secure authentication.

**Steps:**
1. Navigate to your organization's CapEx portal URL
2. Click **"Sign in with Microsoft"**
3. Enter your organization email address
4. Complete Microsoft authentication (password + MFA if enabled)
5. You will be redirected to the CapEx dashboard

[Screenshot: Login page with Azure SSO button]

### Email/Password Login

If your organization has enabled email/password login:

1. Enter your registered email address
2. Enter your password
3. Click **"Sign In"**

> **Tip:** If you've forgotten your password, click "Forgot Password" to receive a reset link.

### First-Time Login

When logging in for the first time:
1. Complete your profile setup (name, department)
2. Review and accept the terms of service
3. Configure your notification preferences
4. You'll be taken to the main dashboard

[Screenshot: First-time setup wizard]

---

## 1.2 Understanding Your Workspace

### Account vs Workspace

The system uses a hierarchical organization structure:

| Level | Description | Example |
|-------|-------------|---------|
| **Account** | Your organization | "Acme Corporation" |
| **Workspace** | A division or business unit | "Manufacturing Division" |
| **Department** | A team within a workspace | "Engineering Department" |

You may have access to multiple workspaces depending on your role.

### Main Navigation

The application has the following main sections:

[Screenshot: Main navigation sidebar]

| Section | Purpose |
|---------|---------|
| **Dashboard** | Overview of proposals, budgets, and pending items |
| **Proposals** | Create and manage CapEx proposals |
| **Approvals** | View and act on pending approvals (for approvers) |
| **AOP** | Annual Operating Plan and budget management |
| **Chat** | AI assistant for help and quick actions |
| **Settings** | Personal and system configuration |

### Switching Workspaces

If you have access to multiple workspaces:
1. Click the workspace selector in the top navigation
2. Select the desired workspace
3. The dashboard will refresh with workspace-specific data

[Screenshot: Workspace selector dropdown]

---

## 1.3 User Profile & Settings

### Accessing Your Profile

1. Click your profile icon in the top-right corner
2. Select **"Profile"** or **"Settings"**

[Screenshot: Profile dropdown menu]

### Updating Profile Information

You can update the following information:

- **Display Name** - How your name appears to others
- **Email** - Your contact email (may be managed by SSO)
- **Phone** - Optional contact number
- **Department** - Your primary department
- **Profile Photo** - Upload a photo for easy identification

[Screenshot: Profile settings page]

### Notification Preferences

Configure how you receive notifications:

| Channel | Options |
|---------|---------|
| **Email** | Instant, Daily Digest, or Disabled |
| **In-App** | Enable/Disable notification center |
| **Teams** | Microsoft Teams integration (if enabled) |

**Notification Categories:**
- Approval requests assigned to you
- Proposal status changes
- Budget alerts
- System announcements

[Screenshot: Notification preferences page]

**Steps to configure:**
1. Go to **Settings > Notifications**
2. Toggle each notification type on/off
3. Select your preferred delivery channel
4. Click **"Save Preferences"**

---

## 1.4 Understanding Roles

The system uses two types of roles to manage access and workflow participation.

### Platform Roles (System Access)

Platform roles control what features you can access:

| Role | Capabilities |
|------|--------------|
| **Account Admin** | Full system access, user management, all configurations |
| **Finance Approver** | View all budgets, approve proposals, access reports |
| **Finance Viewer** | View-only access to budgets and reports |
| **Standard User** | Create and manage own proposals |

> **Note:** Platform roles are assigned by your system administrator.

### Business Roles (Workflow Participation)

Business roles determine your position in approval workflows:

| Role | Abbreviation | Typical Responsibilities |
|------|--------------|-------------------------|
| **Head of Department** | HOD | First-level approval for department proposals |
| **General Manager** | GM | Mid-level approval for larger expenditures |
| **Vice President** | VP | Senior approval for significant investments |
| **Chief Executive Officer** | CEO | Executive approval for major capital projects |
| **Chief Financial Officer** | CFO | Financial oversight and compliance approval |
| **Steering Planning Group** | SPG | Cross-departmental budget allocation approval |

> **Note:** Business roles are assigned per department and determine which proposals require your approval based on the approval matrix.

### Checking Your Roles

To view your assigned roles:
1. Go to **Settings > My Profile**
2. Scroll to the **"Roles & Permissions"** section
3. You'll see both your platform role and business role assignments

[Screenshot: Roles display in profile]

---

## 1.5 Dashboard Overview

After logging in, you'll land on the main Dashboard. Here's what you'll see:

### Key Widgets

[Screenshot: Main dashboard layout]

| Widget | Shows |
|--------|-------|
| **My Proposals** | Your recent proposals and their status |
| **Pending Approvals** | Proposals waiting for your approval (if approver) |
| **Budget Summary** | Department/workspace budget utilization |
| **Quick Actions** | Shortcuts to common tasks |

### Status Indicators

Proposals and approvals use color-coded status indicators:

| Color | Status |
|-------|--------|
| 🟡 Yellow | Draft - Not yet submitted |
| 🔵 Blue | Pending Approval - Awaiting decision |
| 🟢 Green | Approved - Completed successfully |
| 🔴 Red | Rejected - Declined, may be revised |
| ⚪ Gray | Cancelled/Withdrawn |

---

## 1.6 Getting Help

### Using the Chat Assistant

The AI-powered chat assistant can help you:
- Navigate the system
- Answer questions about processes
- Show your pending items
- Guide you through creating proposals

Click the **Chat** icon in the navigation to start a conversation.

### Keyboard Shortcuts

| Shortcut | Action |
|----------|--------|
| `Ctrl + /` | Open command palette |
| `Ctrl + N` | Create new proposal |
| `Ctrl + K` | Quick search |

### Support Resources

- **This Manual** - Comprehensive feature documentation
- **Chat Assistant** - Quick answers and guidance
- **Administrator** - Contact for access or configuration issues

---

## Summary

You should now be able to:
- ✅ Log in to the system using Azure SSO or email/password
- ✅ Navigate the main sections of the application
- ✅ Update your profile and notification preferences
- ✅ Understand your platform and business roles
- ✅ Interpret status indicators on the dashboard

---

[← Back to Contents](./README.md) | [Next: Dashboard →](./02-dashboard.md)
