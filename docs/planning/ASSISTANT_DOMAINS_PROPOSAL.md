# Assistant Domains Structure Proposal

## Current (Nested)
```
assistants/
└── domains/
    ├── capex/
    └── opex/
```

## Proposed (Flat) ✓
```
assistants/
├── core/
├── finops/    # Financial Operations (includes CapEx/OpEx)
├── hr/        # Human Resources
├── tax/       # Tax & Compliance
├── legal/     # Legal & Contracts
└── it/        # IT Services
```

## Benefits
1. **Cleaner** - One less nesting level
2. **Clearer** - Direct domain names
3. **Business-aligned** - Matches real departments
4. **Scalable** - Easy to add new domains

## Domain Mapping
- `capex/` + `opex/` → `finops/` (Financial Operations)
- More intuitive business domains
