# API Gateway Structure

## Organization Principles

The API Gateway follows a domain-driven structure with clear separation between:
- **Core**: Authentication, users, accounts, workspaces
- **Finance**: Financial modules (CapEx, AOP, Budget)
- **Workflow**: Process automation and approvals
- **Analytics**: Reporting and insights

## Directory Structure

```
api_gateway/
├── contracts/                  # API Contracts (Request/Response Models)
│   ├── common/                # Shared contracts
│   │   ├── base.py           # Base response models
│   │   └── errors.py         # Error responses
│   ├── requests/             # Request contracts
│   │   └── finance/
│   │       ├── capex/       # CapEx requests
│   │       │   ├── autofill.py
│   │       │   └── proposal.py
│   │       ├── aop/         # AOP requests
│   │       └── budget/      # Budget requests
│   └── responses/            # Response contracts
│       └── finance/
│           ├── capex/       # CapEx responses
│           ├── aop/         # AOP responses
│           └── budget/      # Budget responses
│
├── routers/                   # API Endpoints
│   ├── core/                 # Core platform routes
│   │   ├── auth_router.py   # Authentication
│   │   ├── user_router.py   # User management
│   │   ├── account_router.py # Account management
│   │   └── workspace_router.py # Workspace management
│   │
│   ├── finance/              # Financial routes
│   │   ├── capex/          # CapEx module
│   │   │   ├── proposal_router.py  # CRUD operations
│   │   │   ├── autofill_router.py  # AI autofill
│   │   │   └── approval_router.py  # Approval workflows
│   │   ├── aop/            # Annual Operating Plan
│   │   │   └── aop_router.py
│   │   └── budget/         # Budget management (future)
│   │
│   ├── workflow/             # Workflow routes
│   │   ├── flow_router.py   # Workflow execution
│   │   ├── definition_router.py # Workflow definitions
│   │   └── monitoring_router.py # Workflow monitoring
│   │
│   ├── analytics_router.py  # Analytics & reporting
│   └── health_router.py     # Health checks
│
└── main.py                   # FastAPI application

```

## URL Structure

All APIs follow this pattern:
```
/api/v1/{domain}/{module}/{resource}/{action}
```

Examples:
- `/api/v1/finance/capex/proposals` - List CapEx proposals
- `/api/v1/finance/capex/autofill` - AI autofill endpoint
- `/api/v1/finance/capex/approvals` - Approval operations
- `/api/v1/finance/aop/projects` - AOP projects
- `/api/v1/core/users` - User management
- `/api/v1/workflow/executions` - Workflow executions

## Adding New Modules

To add a new module (e.g., Procurement):

1. **Create Contracts**:
   ```
   contracts/requests/finance/procurement/
   contracts/responses/finance/procurement/
   ```

2. **Create Routers**:
   ```
   routers/finance/procurement/
   ├── __init__.py
   ├── purchase_order_router.py
   └── vendor_router.py
   ```

3. **Register in main.py**:
   ```python
   from api_gateway.routers.finance.procurement import (
       purchase_order_router,
       vendor_router
   )
   
   app.include_router(
       purchase_order_router,
       prefix=f"{settings.API_V1_STR}/finance/procurement",
       tags=["Procurement"]
   )
   ```

## Benefits

1. **Scalable**: Easy to add new domains and modules
2. **Discoverable**: Clear structure helps developers find code
3. **Maintainable**: Each module is self-contained
4. **Type-safe**: Contracts provide strong typing
5. **Consistent**: Same patterns across all modules