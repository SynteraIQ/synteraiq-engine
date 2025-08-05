# Proposal to Clarify Model Confusion

## Current Confusion
- "Models" means different things in different places
- Database models vs Framework classes are mixed

## Option 1: Rename Database Models (Recommended)
```
api/
├── entities/           # Database entities (was models/)
│   ├── core/          # User, Account, etc.
│   ├── domains/       # CapEx, OpEx entities
│   └── integrations/  # Chat, FileUpload entities
├── routers/
├── services/
└── schemas/

agents/                 # Agent framework (stays as is)
├── core/
│   └── base_agent.py  # Agent classes/models
└── domains/

assistants/            # Assistant framework (stays as is)
├── core/
│   └── base_assistant.py
└── domains/
```

## Option 2: Separate Frameworks into API
```
api/
├── entities/            # Keep as database models
├── frameworks/        # Move agent/assistant cores here
│   ├── agents/
│   │   └── base_agent.py
│   └── assistants/
│       └── base_assistant.py
└── ...

agents/                # Only implementations
├── domains/
│   └── capex/
└── autofill_agent.py

assistants/           # Only implementations
└── domains/
```

## Option 3: Clear Naming Convention
```
api/
├── db_models/        # Clearly database models
│   ├── core/
│   └── domains/
└── ...

agents/               # Framework with its models
└── core/
    └── base_agent.py

assistants/          # Framework with its models
└── core/
    └── base_assistant.py
```

## Recommendation: Option 1
- Rename `/api/entities/` to `/api/entities/`
- This clearly indicates these are database entities
- Keeps frameworks (agents/assistants) independent
- Clear separation: entities = database, agents/assistants = business logic
