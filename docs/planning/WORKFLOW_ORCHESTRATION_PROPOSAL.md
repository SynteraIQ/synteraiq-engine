# Workflow Orchestration Structure Proposal

## Current Structure (Confusing)
```
temporal-worker/    # Go worker (unclear purpose)
worker/            # Python worker (generic name)
```

## Proposed Structure - Option 1: Unified Orchestration
```
orchestration/                    # Core workflow orchestration engine
├── temporal/                     # Temporal-based orchestration
│   ├── go-worker/               # Go implementation
│   │   ├── capex/
│   │   ├── opex/
│   │   └── main.go
│   └── python-worker/           # Python implementation
│       ├── workflows/
│       └── worker.py
├── core/                        # Shared orchestration logic
│   ├── interfaces/              # Workflow interfaces
│   └── models/                  # Workflow models
└── README.md                    # Orchestration documentation
```

## Proposed Structure - Option 2: Workflow Engine
```
workflow_engine/                  # Platform workflow engine
├── temporal/                     # Temporal implementation
│   ├── workers/
│   │   ├── go/                 # Go workers
│   │   └── python/             # Python workers
│   └── workflows/              # Workflow definitions
├── executors/                   # Different execution engines
│   ├── temporal/               # Temporal executor
│   └── local/                  # Local executor (for testing)
└── definitions/                 # Workflow definitions
    ├── capex/
    └── opex/
```

## Proposed Structure - Option 3: Platform Orchestrator (Recommended)
```
platform_orchestrator/           # Core platform orchestration
├── temporal_engine/             # Temporal-based engine
│   ├── go_workers/             # Go workers
│   │   ├── capex/
│   │   ├── opex/
│   │   ├── go.mod
│   │   └── main.go
│   └── python_workers/         # Python workers
│       ├── capex_workflow.py
│       ├── opex_workflow.py
│       └── worker.py
├── workflow_definitions/        # Shared workflow definitions
│   ├── capex/
│   ├── opex/
│   └── common/
└── orchestration_core/         # Core orchestration logic
    ├── interfaces/
    └── models/
```

## Benefits of Recommended Structure

1. **Clear Purpose**: "platform_orchestrator" clearly indicates this is the core orchestration engine
2. **Technology Clarity**: "temporal_engine" shows we're using Temporal
3. **Language Organization**: Separate folders for Go and Python workers
4. **Workflow Definitions**: Centralized workflow definitions
5. **Extensibility**: Easy to add new workflow engines (e.g., Airflow, Prefect)

## Implementation Plan

1. Create `platform_orchestrator` directory structure
2. Move `temporal-worker/*` to `platform_orchestrator/temporal_engine/go_workers/`
3. Move `worker/*` to `platform_orchestrator/temporal_engine/python_workers/`
4. Create shared workflow definitions
5. Update imports and documentation
6. Remove old directories
