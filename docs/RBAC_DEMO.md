# RBAC Demo Setup Guide

## Overview
The RBAC (Role-Based Access Control) system provides fine-grained permission management for the SynteraIQ CapEx management system. This demo creates a complete hierarchy of roles and permissions suitable for testing and demonstration.

## Quick Setup

### 1. Start the Server
```bash
task dev
```

### 2. Run Complete RBAC Setup
```bash
# Get authentication token
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/test-token \
  -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"Test@123"}' | jq -r '.access_token')

# Run complete RBAC setup
curl -X POST http://localhost:8000/api/v1/finance/capex/rbac-setup/complete-setup \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json"
```

## System Permissions (13 Total)

### AOP Management Permissions
| Permission Code | Description |
|----------------|-------------|
| `aop_full_access` | Full access to AOP management (Create/Edit/Delete/Export) |
| `aop_view` | View AOP data only |
| `aop_view_dept` | View AOP data for own department |

### Proposal Management Permissions
| Permission Code | Description |
|----------------|-------------|
| `proposal_full_access` | Full access to proposals (Create/Edit/Delete) |
| `proposal_view_dept` | View proposals from own department |
| `proposal_view_all` | View all proposals across departments |

### Approval Permissions
| Permission Code | Description |
|----------------|-------------|
| `approval_limited` | Limited approval access (View/Comment/Update) |
| `approval_authority` | Approval authority as per DoP matrix |
| `approval_final` | Final approval authority |

### Administrative Permissions
| Permission Code | Description |
|----------------|-------------|
| `user_management` | Create and manage users |
| `system_admin` | System administration access |
| `audit_view` | View audit logs and history |
| `demo_data_management` | Create and manage demo data |

## System Roles (8 Total)

### 1. SPG Team/Assistant Admin (`spg_admin`)
**Description**: Full system access - AOP Management, Proposal Management, User Management, Audit Access

**Permissions**:
- `aop_full_access`
- `proposal_full_access`
- `approval_limited`
- `user_management`
- `audit_view`
- `demo_data_management`

**Use Case**: Central finance team managing the entire CapEx system

---

### 2. IT/System Admin (`it_admin`)
**Description**: System administration - User Management, Audit Access

**Permissions**:
- `user_management`
- `system_admin`
- `audit_view`
- `aop_view`
- `proposal_view_all`

**Use Case**: IT team managing system configuration and user access

---

### 3. Initiator - All Departments (`initiator`)
**Description**: Create and manage proposals

**Permissions**:
- `proposal_full_access`
- `aop_view_dept`
- `approval_limited`

**Use Case**: Department staff who create and submit CapEx proposals

---

### 4. General Manager (`gm`)
**Description**: Department head with approval authority

**Permissions**:
- `aop_view`
- `proposal_view_dept`
- `approval_authority`

**Use Case**: Department managers approving proposals up to their limit

---

### 5. Vice President (`vp`)
**Description**: VP level approval authority

**Permissions**:
- `aop_view`
- `proposal_view_dept`
- `approval_authority`

**Use Case**: VPs approving higher-value proposals

---

### 6. Executive Vice President (`evp`)
**Description**: EVP level approval authority

**Permissions**:
- `aop_view`
- `proposal_view_dept`
- `approval_authority`

**Use Case**: EVPs approving strategic initiatives

---

### 7. Deputy CEO (`deputy_ceo`)
**Description**: Deputy CEO with final approval for >20L

**Permissions**:
- `aop_view`
- `proposal_view_all`
- `approval_final`
- `audit_view`

**Use Case**: Deputy CEO approving high-value proposals

---

### 8. Chief Executive Officer (`ceo`)
**Description**: Ultimate approval authority

**Permissions**:
- `aop_view`
- `proposal_view_all`
- `approval_final`
- `audit_view`

**Use Case**: CEO with ultimate approval authority

## Demo Users (8 Total)

| Name | Email | Role | Department | Password |
|------|-------|------|------------|----------|
| SPG Admin | spg.admin@company.com | `spg_admin` | Finance | Test@12345678 |
| IT Admin | it.admin@company.com | `it_admin` | IT Infrastructure | Test@12345678 |
| John Smith | john.smith@company.com | `gm` | IT Infrastructure | Test@12345678 |
| Sarah Johnson | sarah.johnson@company.com | `vp` | Finance | Test@12345678 |
| Michael Chen | michael.chen@company.com | `evp` | Operations | Test@12345678 |
| Emily Rodriguez | emily.rodriguez@company.com | `deputy_ceo` | Corporate | Test@12345678 |
| David Kumar | david.kumar@company.com | `ceo` | Corporate | Test@12345678 |
| Lisa Anderson | lisa.anderson@company.com | `initiator` | Manufacturing | Test@12345678 |

## API Endpoints

### Setup Endpoints

#### 1. Create All Permissions
```bash
POST /api/v1/finance/capex/rbac-setup/permissions
```

#### 2. Create All Roles
```bash
POST /api/v1/finance/capex/rbac-setup/roles
```

#### 3. Create Demo Users
```bash
POST /api/v1/finance/capex/rbac-setup/users
```

#### 4. Complete Setup (All-in-One)
```bash
POST /api/v1/finance/capex/rbac-setup/complete-setup
```

#### 5. Check Setup Status
```bash
GET /api/v1/finance/capex/rbac-setup/status
```

## Testing Different Roles

### 1. Login as SPG Admin (Full System Access)
```bash
# Login
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "spg.admin@company.com",
    "password": "Test@12345678"
  }'

# Can perform all operations:
# - Create/Edit/Delete AOP entries
# - Manage all proposals
# - Create users
# - View audit logs
# - Generate demo data
```

### 2. Login as Initiator (Create Proposals)
```bash
# Login
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "lisa.anderson@company.com",
    "password": "Test@12345678"
  }'

# Can:
# - Create new CapEx proposals
# - Edit own proposals
# - View department AOP
# - Comment on proposals
```

### 3. Login as GM (Department Approval)
```bash
# Login
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "john.smith@company.com",
    "password": "Test@12345678"
  }'

# Can:
# - View all AOP data
# - View department proposals
# - Approve proposals within authority limit
```

### 4. Login as CEO (Ultimate Authority)
```bash
# Login
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "david.kumar@company.com",
    "password": "Test@12345678"
  }'

# Can:
# - View all proposals across company
# - Final approval on any proposal
# - View audit trails
```

## Approval Hierarchy

Based on the Delegation of Powers (DoP) matrix:

```
Initiator → GM (up to 5L) → VP (up to 10L) → EVP (up to 20L) → Deputy CEO (>20L) → CEO (any amount)
```

### Approval Thresholds
- **GM**: Up to ₹5,00,000
- **VP**: Up to ₹10,00,000
- **EVP**: Up to ₹20,00,000
- **Deputy CEO**: Above ₹20,00,000
- **CEO**: No limit

## Permission Matrix

| Role | AOP Full | AOP View | AOP Dept | Proposal Full | Proposal Dept | Proposal All | Approval Ltd | Approval Auth | Approval Final | User Mgmt | System Admin | Audit View | Demo Data |
|------|----------|----------|----------|--------------|--------------|--------------|-------------|--------------|---------------|-----------|-------------|------------|-----------|
| spg_admin | ✓ | | | ✓ | | | ✓ | | | ✓ | | ✓ | ✓ |
| it_admin | | ✓ | | | | ✓ | | | | ✓ | ✓ | ✓ | |
| initiator | | | ✓ | ✓ | | | ✓ | | | | | | |
| gm | | ✓ | | | ✓ | | | ✓ | | | | | |
| vp | | ✓ | | | ✓ | | | ✓ | | | | | |
| evp | | ✓ | | | ✓ | | | ✓ | | | | | |
| deputy_ceo | | ✓ | | | | ✓ | | | ✓ | | | ✓ | |
| ceo | | ✓ | | | | ✓ | | | ✓ | | | ✓ | |

## Verification Script

```bash
#!/bin/bash
# verify_rbac.sh

echo "Verifying RBAC Setup..."

# Get token
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/test-token \
  -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"Test@123"}' | jq -r '.access_token')

# Check status
echo -e "\n1. Checking RBAC Status:"
curl -s -X GET http://localhost:8000/api/v1/finance/capex/rbac-setup/status \
  -H "Authorization: Bearer $TOKEN" | jq '.'

# List all users
echo -e "\n2. Testing user login (SPG Admin):"
curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "spg.admin@company.com",
    "password": "Test@12345678"
  }' | jq '.success'

echo -e "\n3. Testing user login (CEO):"
curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "david.kumar@company.com",
    "password": "Test@12345678"
  }' | jq '.success'

echo -e "\nRBAC Verification Complete!"
```

## Troubleshooting

### Issue: "Permission not found"
**Solution**: Run permissions setup first
```bash
curl -X POST http://localhost:8000/api/v1/finance/capex/rbac-setup/permissions
```

### Issue: "Role already exists"
**Solution**: The setup is idempotent. Existing roles are skipped automatically.

### Issue: "User creation fails"
**Solution**: Check if the user already exists. The system prevents duplicate emails.

### Issue: "Transaction rollback errors"
**Solution**: The setup now uses separate sessions for each operation to prevent cascade failures.

## Security Notes

1. **Default Password**: All demo users have the password `Test@12345678`. Change immediately in production.
2. **Email Uniqueness**: Emails must be unique within the system.
3. **Role Assignment**: Users can have multiple roles, but the demo assigns one primary role.
4. **Audit Trail**: All RBAC operations are logged in the audit system.
5. **Session Management**: Each major operation uses its own database session to ensure isolation.

## Next Steps

After setting up RBAC:

1. **Create Demo Data**: Use the demo data endpoint to create sample proposals
2. **Test Workflows**: Login as different users to test the approval workflow
3. **Monitor Audit Logs**: Check the audit trail for all operations
4. **Customize Roles**: Add or modify roles based on your organization's needs

## API Collection

Import the Postman collection from `/postman_collections/RBAC_Demo.json` for ready-to-use API calls.