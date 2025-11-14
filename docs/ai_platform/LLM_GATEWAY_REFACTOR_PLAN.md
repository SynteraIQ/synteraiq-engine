# LLM Gateway Refactor Plan (Parallel Rollout)

## 1. Goals
- Preserve all existing LLM behaviour (`llm/` package) while we build the next-generation gateway inside `ai_platform`.
- Avoid breaking downstream services (autofill, AskIQ, LangChain tools) during the transition.
- Introduce a modular structure that supports multiple providers (OpenAI, Claude, Bedrock, future LiteLLM/MCP integration).
- Provide a clear cut-over path with measurable checkpoints and rollback strategy.

## 2. Current State
### 2.1 Production Stack
- Located in `llm/` root package.
- Key modules:
  - `client.py` (`EnhancedLLMClient`, `create_llm_client`)
  - `router.py` (provider selection)
  - `providers/` (OpenAI, Claude, legacy Bedrock)
  - `langchain/` (CapEx budget & proposal tools)
  - `memory/`, `metrics/`, `parser/`, `prompts/` utilities.

### 2.2 Experimental Stack
- Located in `core_ai/llm/`.
- Minimal interfaces (`BaseLLM`, sandbox providers).
- Not referenced by production code today; serves as inspiration (LiteLLM adapter).

## 3. Target Architecture
We now maintain a parallel implementation under `ai_platform/llm_gateway/` so consumers can migrate gradually.

```
ai_platform/
  llm_gateway/
    __init__.py                # public API (LLMClient, create_llm_client)
    client.py                   # routing + memory + caching
    types.py                    # enums and request/response dataclasses
    errors.py                   # custom exception hierarchy
    provider_base.py            # TokenBucket, CircuitBreaker, BaseLLMProvider
    providers/
      openai.py
      claude.py
      bedrock.py
      (... future providers e.g. LiteLLM, Azure ...)
    prompts/
      registry.py               # abstract registry interfaces + defaults
    memory/
    metrics/
    parser/
    router.py                   # IntelligentRouter copy
```

Key principles:
- Core gateway is domain-agnostic (prompts/chains injected via registries).
- Providers are modular and each handles its own auth.
- Router operates over a provider map passed from the client.

## 4. Migration Strategy
### 4.1 Phase A – Parallel Structure ✅
- Copy existing gateway modules into `ai_platform/llm_gateway`.
- Split `base.py` into `types.py`, `provider_base.py`, `errors.py` for clarity.
- Introduce prompt/chain registries instead of hard-coded FinOps helpers.
- Add first-class Bedrock adapter using `langchain-aws` (configurable via env/config).
- Keep legacy `llm/` untouched for now.

### 4.2 Phase B – Consumer Opt-in
1. Update CapEx autofill flow to import from `ai_platform.llm_gateway` and inject the CapEx prompt registry (defined in a CapEx-specific module outside the gateway).
2. Update AskIQ to use the new client (ensuring prompts and chains are registered correctly).
3. Update LangChain agent tooling.
4. Confirm behaviour via integration tests after each migration (Autofill, AskIQ, etc.).

### 4.3 Phase C – Default Switch
1. Once all consumers point to `ai_platform.llm_gateway`, replace exports in `llm/__init__.py` with forwarders to the new package, optionally logging a warning.
2. Archive or remove the legacy providers once we verify parity.

### 4.4 Phase D – Cleanup
1. Move any domain-specific prompts/chains (FinOps, CapEx) into their respective feature modules.
2. Update documentation (`ASK_AI_CAPEX_AGENT_DESIGN.md`, others) to reference the new module.
3. Consider removing the parallel structure entirely if there is no rollback risk.

## 5. Bedrock Support Roadmap ✅ (initial)
- Implemented `providers/bedrock.py` using LangChain AWS wrappers.
- `_setup_providers` now registers Bedrock when `bedrock_config`/AWS env variables are present.
- Router treats Bedrock like any other provider; future work may add compliance hints (`aws_only`).

## 6. LiteLLM & Future Providers (Deferred)
- Introduce a `LiteLLMProvider` when we have multi-vendor routing conditions.
- Consider adapters for Azure OpenAI, Google Vertex, etc., based on customer demand.
- Each provider will follow the same pattern as Bedrock (config passthrough, lazy clients, cost estimation).

## 7. Guardrails & Testing
- `python -m compileall ai_platform/llm_gateway` used as basic syntax check after changes.
- During migration, run targeted integration tests (Autofill, AskIQ) under both old/new gateways.
- Monitor latency/cost metrics post-cutover.
- Rollback remains trivial during Phase B: just revert imports back to `llm/`.

## 8. Open Questions / Follow-ups
- Where to store domain-specific prompt registries (CapEx, future playbooks).
- Whether to expose providers via dependency injection (tool registry) instead of direct imports.
- Observability enhancements to capture provider-level metrics uniformly.
- LiteLLM timing – only implement when we have a multi-model use case.

## 9. Next Actions
1. Prepare CapEx-specific prompt/chain registry in a domain module (outside gateway).
2. Plan consumer migrations (Autofill first, then AskIQ).
3. Gather configuration requirements from Bedrock customer (regions, permissions).
4. Revise documentation once migration completes and old gateway is retired.
