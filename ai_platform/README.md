# AI Platform (handover build)

This package provides **simple chat** (`llm_gateway`) and **CapEx autofill** (`autofill`, `core.autofill_documents`). Stub layers (orchestration, universal tools registry, etc.) were removed.

## Layout

```
ai_platform/
├── llm_gateway/   # SimpleLLMClient, ChatSimpleGateway, providers, prompts
├── autofill/      # AutofillAgent, LLM field extraction
└── core/          # autofill_documents (parsing strategies)
```
