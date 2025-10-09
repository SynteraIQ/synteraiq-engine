# Test Folder Cleanup Plan

## 🎯 Current Issues

1. **Inconsistent Organization**
   - Mix of `api/`, `unit/`, `integration/`, `services/` at different levels
   - `test_approval_authority_api.py` and `test_permission_system.py` in wrong location
   - Some tests in root `tests/` instead of proper subdirectories

2. **Missing Structure**
   - No clear separation of concerns
   - Hard to find specific tests
   - Inconsistent naming

3. **Duplicate Patterns**
   - Both `api/core/` and `integration/core/`
   - Unclear distinction

---

## ✅ **Proposed Clean Structure**

```
tests/
├── README.md                          # Main test documentation
├── conftest.py                        # Global fixtures
├── pytest.ini                         # Pytest configuration
│
├── unit/                              # Unit tests (no external dependencies)
│   ├── __init__.py
│   ├── conftest.py                    # Unit test fixtures
│   │
│   ├── entities/                      # Entity logic tests
│   │   ├── __init__.py
│   │   ├── core/
│   │   │   ├── test_account.py
│   │   │   ├── test_user.py
│   │   │   ├── test_workspace.py
│   │   │   ├── test_department.py
│   │   │   ├── test_rbac.py
│   │   │   └── test_user_approval_authority.py  ✅ NEW
│   │   └── finance/
│   │       └── test_approval_threshold.py
│   │
│   ├── repositories/                  # Repository tests (mocked DB)
│   │   ├── __init__.py
│   │   ├── core/
│   │   │   ├── test_account_repository.py
│   │   │   ├── test_user_repository.py
│   │   │   ├── test_workspace_repository.py
│   │   │   └── test_user_approval_authority_repository.py  ✅ NEW
│   │   └── finance/
│   │       └── test_approval_threshold_repository.py
│   │
│   ├── services/                      # Service logic tests
│   │   ├── __init__.py
│   │   ├── core/
│   │   │   ├── test_account_service.py
│   │   │   ├── test_auth_service.py
│   │   │   ├── test_user_service.py
│   │   │   ├── test_workspace_service.py
│   │   │   └── test_approval_authority_service.py  ✅ NEW
│   │   └── finance/
│   │       └── capex/
│   │           ├── test_proposal_service.py
│   │           └── test_approval_service.py
│   │
│   ├── configuration/                 # Configuration tests
│   │   ├── __init__.py
│   │   └── test_default_permissions.py  ✅ NEW
│   │
│   └── utils/                         # Utility function tests
│       ├── test_validators.py
│       └── test_helpers.py
│
├── integration/                       # Integration tests (with DB, external services)
│   ├── __init__.py
│   ├── conftest.py                    # Integration fixtures
│   │
│   ├── api/                           # API endpoint tests
│   │   ├── __init__.py
│   │   ├── core/
│   │   │   ├── test_account_api.py
│   │   │   ├── test_auth_api.py
│   │   │   ├── test_user_api.py
│   │   │   ├── test_workspace_api.py
│   │   │   ├── test_role_api.py
│   │   │   ├── test_department_api.py
│   │   │   └── test_approval_authority_api.py  ✅ NEW (MOVE)
│   │   └── finance/
│   │       └── capex/
│   │           ├── test_proposal_api.py
│   │           └── test_approval_api.py
│   │
│   ├── workflows/                     # Complete workflow tests
│   │   ├── test_account_workspace_flow.py
│   │   ├── test_signup_to_proposal_flow.py
│   │   └── test_approval_workflow.py
│   │
│   └── systems/                       # System-level integration
│       ├── test_permission_system.py  ✅ NEW (MOVE)
│       ├── test_rbac_system.py
│       └── test_audit_system.py
│
├── e2e/                               # End-to-end tests
│   ├── __init__.py
│   ├── scenarios/
│   │   ├── test_complete_capex_flow.py
│   │   └── test_user_onboarding_flow.py
│   └── README.md
│
└── fixtures/                          # Shared test data
    ├── __init__.py
    ├── accounts.py
    ├── users.py
    ├── workspaces.py
    └── approval_authorities.py  ✅ NEW
```

---

## 🔧 **Cleanup Actions**

### **Move Files**
```bash
# Move misplaced integration tests
mv tests/integration/test_approval_authority_api.py \
   tests/integration/api/core/test_approval_authority_api.py

mv tests/integration/test_permission_system.py \
   tests/integration/systems/test_permission_system.py

# Move service tests
mv tests/services/finance/capex/test_*.py \
   tests/unit/services/finance/capex/
```

### **Delete Redundant/Old Tests**
```bash
# Remove if duplicates or obsolete
tests/test_budget_error_handling.py  # Move or integrate
tests/api/test_budget_api.py         # Move to integration/api/finance/
```

### **Create Missing Directories**
```bash
mkdir -p tests/unit/entities/core
mkdir -p tests/unit/entities/finance
mkdir -p tests/unit/repositories/core
mkdir -p tests/unit/repositories/finance
mkdir -p tests/unit/services/core
mkdir -p tests/unit/services/finance/capex
mkdir -p tests/integration/api/core
mkdir -p tests/integration/api/finance/capex
mkdir -p tests/integration/workflows
mkdir -p tests/integration/systems
mkdir -p tests/fixtures
```

---

## 📋 **File Mapping**

### **Unit Tests → New Location**
| Current | New Location |
|---------|-------------|
| `unit/entities/test_user_approval_authority.py` | `unit/entities/core/test_user_approval_authority.py` |
| `unit/repositories/test_user_approval_authority_repository.py` | `unit/repositories/core/test_user_approval_authority_repository.py` |
| `unit/services/test_approval_authority_service.py` | `unit/services/core/test_approval_authority_service.py` |
| `unit/configuration/test_default_permissions.py` | ✅ Keep as is |

### **Integration Tests → New Location**
| Current | New Location |
|---------|-------------|
| `integration/test_approval_authority_api.py` | `integration/api/core/test_approval_authority_api.py` |
| `integration/test_permission_system.py` | `integration/systems/test_permission_system.py` |
| `integration/core/test_account_workspace_integration.py` | `integration/workflows/test_account_workspace_flow.py` |

### **Legacy Tests → Archive or Integrate**
| Current | Action |
|---------|--------|
| `api/core/account/test_*.py` | Move to `integration/api/core/` |
| `api/core/auth/test_*.py` | Move to `integration/api/core/` |
| `api/core/workspace/test_*.py` | Move to `integration/api/core/` |
| `services/finance/capex/test_*.py` | Move to `unit/services/finance/capex/` |

---

## ✅ **Benefits of Clean Structure**

| Benefit | Description |
|---------|-------------|
| **Clear Separation** | Unit vs Integration vs E2E obvious |
| **Easy Navigation** | Find tests by feature path |
| **Consistent Naming** | All follow same pattern |
| **Scalable** | Easy to add new tests |
| **CI/CD Friendly** | Can run subsets (unit only, etc.) |
| **Maintainable** | Clear ownership and purpose |

---

## 🎯 **Next Steps**

Would you like me to:
1. **Execute the cleanup** - Move/reorganize all test files
2. **Create pytest.ini** - Configure test running
3. **Create conftest.py** - Set up shared fixtures
4. **Update documentation** - Main tests README
5. **All of the above** - Complete cleanup

