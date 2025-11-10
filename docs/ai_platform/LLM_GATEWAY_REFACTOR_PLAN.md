# LLM Gateway Refactor Plan (Parallel Rollout)

## 1. Goals
- Preserve all existing LLM behaviour (`llm/` package) while we build the next-generation gateway inside `ai_platform`.
- Avoid breaking downstream services (autofill, AskIQ, LangChain tools) during the transition.
- Introduce a modular structure that supports multiple providers (OpenAI, Claude, LiteLLM, future MCP integration).
- Provide a clear cut-over path with measurable checkpoints and rollback strategy.

## 2. Current State
### 2.1 Production Stack
- Located in `llm/` root package.
- Key modules:
  - `client.py` (`EnhancedLLMClient`, `create_llm_client`)
  - `router.py` (`IntelligentRouter`, provider selection)
  - `providers/` (OpenAI, Claude, experimental Bedrock demo)
  - `langchain/` (CapEx budget & proposal tools)
  - `memory/`, `metrics/`, `parser/`, `prompts/` utilities.
- Consumers: Autofill service, AskIQ, LangChain agents.

### 2.2 Experimental Stack
- Located in `core_ai/llm/`.
- Minimal interfaces (`BaseLLM`) and sandboxed provider adapters (OpenAI, Bedrock, LiteLLM).
- Not referenced by production code today.

## 3. Target Architecture (Phase 1)
We will scaffolding a new gateway under `ai_platform/llm_gateway/` while leaving the current one untouched.

```
ai_platform/
  llm_gateway/
    __init__.py        # re-export create_llm_client
    client.py          # EnhancedLLMClient (migrated)
    router.py          # Intelligent routing
    providers/
      __init__.py
      openai.py
      claude.py
      litellm.py       # new provider wrapper
    prompts/
      __init__.py
      finops.py        # shared prompt resources (subset of current prompts)
    observability.py   # logging, metrics hooks (optional)
```

Key principles:
- Keep the public API identical (`create_llm_client`, `EnhancedLLMClient`)
- Inject configuration via existing environment variables (OpenAI/Claude) plus new LiteLLM knobs.
- Import existing utilities (memory, parser) without duplication; migrate only the pieces we actually use.

## 4. Migration Strategy
### 4.1 Phase A – Parallel Structure
1. Copy the relevant modules into `ai_platform/llm_gateway/`.
2. Add wrappers in `llm/__init__.py` and `llm/client.py` that import from the new location but emit a `DeprecationWarning` to the logs.
3. Run test suites to ensure behaviour matches (same responses, caching, logging).

### 4.2 Phase B – Consumer Opt-in
1. Update one feature at a time to import from `ai_platform.llm_gateway` (start with Autofill, then AskIQ).
2. Gate each change behind feature flags / environment variables if necessary.
3. Monitor latency, cost, error metrics before moving to the next consumer.

### 4.3 Phase C – Default Switch
1. Once all production consumers reference `ai_platform.llm_gateway`, flip the default export in `llm/__init__.py` to point to the new module without warnings.
2. Archive or remove unused files in `llm/` (after ensuring no imports remain).

### 4.4 Phase D – Cleanup
1. Move experimental code (`core_ai/llm/`) into a sandbox folder or mark it as deprecated via module comments.
2. Update documentation (`ASK_AI_CAPEX_AGENT_DESIGN`, workflows) to reference the new gateway path.

## 5. LiteLLM Integration Plan
While the parallel structure is in place we can add LiteLLM support to the new gateway:
1. Implement `ai_platform/llm_gateway/providers/litellm.py` using the existing `core_ai` example.
2. Extend `create_llm_client` to pick up LiteLLM config (`LITELLM_API_KEY`, `LITELLM_BASE_URL`, default models).
3. Update `IntelligentRouter` with routing heuristics (e.g., low-cost fallback, specific task types).
4. Document usage in README and expose feature flags (`ENABLE_LITELLM=true`).
5. Write integration tests (mocked responses) so CI does not require the external service.

## 6. Guardrails & Testing
- **Unit tests**: replicate current coverage for `EnhancedLLMClient`, router, providers.
- **Integration tests**: run the autofill flow and AskIQ tests against both old and new gateways until cut-over.
- **Observability**: ensure logging + cost tracking emit the same fields so dashboards stay consistent.
- **Rollback**: because we keep the old package untouched during Phase A, we can revert to it instantly if a regression occurs.

## 7. Timeline (Rough)
1. Week 1: Extract modules, create `ai_platform/llm_gateway`, add wrappers.
2. Week 2: Consumer opt-in (Autofill) + LiteLLM provider skeleton.
3. Week 3: AskIQ migration + observability validation.
4. Week 4: Remove deprecated imports, update docs, archive old package.

Dates can flex depending on other feature work; the important part is to sequence the migration so production remains stable.

## 8. Open Questions
- Should we split prompt libraries by domain (CapEx vs others) as part of the move?
- Do we need to support additional providers (Azure OpenAI, Bedrock) before the switch?
- How do we expose provider selection to playbooks (per-domain configuration vs global)?
- Can we collapse the experimental `core_ai/llm` package into a `sandbox/` folder to avoid confusion?

## 9. Next Steps
1. Review this plan with platform & infra stakeholders.
2. Spin up a tracking issue / epic for the migration.
3. Start Phase A by scaffolding `ai_platform/llm_gateway` with read-only copies of the current modules.
