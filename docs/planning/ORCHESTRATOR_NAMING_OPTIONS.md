# Orchestrator Naming Options

## Current Issues
- `platform_orchestrator` - Too long, redundant
- We already know it's for the platform

## Naming Options

### Option 1: `workflows/`
```
workflows/
├── temporal/
│   ├── go_workers/
│   └── python_workers/
├── definitions/
└── core/
```
**Pros**: Simple, clear purpose
**Cons**: Might be confused with domain workflows

### Option 2: `orchestrator/`
```
orchestrator/
├── temporal/
│   ├── go_workers/
│   └── python_workers/
├── definitions/
└── core/
```
**Pros**: Concise, matches agent orchestrator pattern
**Cons**: Generic

### Option 3: `temporal/`
```
temporal/
├── workers/
│   ├── go/
│   └── python/
├── workflows/
└── core/
```
**Pros**: Technology-specific, clear
**Cons**: Locked to Temporal

### Option 4: `engine/`
```
engine/
├── temporal/
│   ├── go_workers/
│   └── python_workers/
├── workflows/
└── core/
```
**Pros**: Generic enough for future engines
**Cons**: Too generic?

### Option 5: `flow/` (Recommended)
```
flow/
├── temporal/
│   ├── go_workers/
│   └── python_workers/
├── definitions/
└── core/
```
**Pros**:
- Short and memorable
- Indicates workflow/process flow
- Not tied to specific technology
- Easy to type/reference

## Recommendation: `flow/`

Clean, short, and indicates its purpose without being overly specific or generic.
