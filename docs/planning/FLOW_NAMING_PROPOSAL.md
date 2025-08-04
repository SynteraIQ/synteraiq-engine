# Flow Directory Naming Proposal

## Current (Too Long)
```
flow/
├── temporal_engine/
├── workflow_definitions/
└── orchestration_core/
```

## Proposed (Short & Clear)
```
flow/
├── temporal/          # was temporal_engine
│   ├── go/           # was go_workers  
│   └── python/       # was python_workers
├── defs/             # was workflow_definitions
└── core/             # was orchestration_core
```

## Alternative Options
```
flow/
├── engine/           # or temporal/
├── specs/            # or defs/
└── base/             # or core/
```

## Benefits
- Shorter paths: `flow/temporal/go/` vs `flow/temporal_engine/go_workers/`
- Easier to type and navigate
- Still clear in purpose
- Consistent with our preference for short names