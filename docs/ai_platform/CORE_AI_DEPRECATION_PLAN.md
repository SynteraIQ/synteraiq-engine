# Core AI Deprecation & Migration Plan

## Goals
- Stop new dependencies on `core_ai`.
- Move callers to `ai_platform/core` without breaking behavior.
- Remove unused/duplicate code so the unified platform is clear.

## Scope
- Embeddings, vector DB, chunking, extraction modules currently in `core_ai/`.
- Callers across `api_gateway`, `core_platform`, `flow`, `ai_platform`.
- Tests referencing `core_ai`.

## Approach
1) **Flag legacy**: Add `core_ai/LEGACY.md` stating deprecation; no new imports allowed.
2) **Shims first**: In `ai_platform/core/`, create thin wrappers that re-export current `core_ai` classes for:
   - Embeddings (`BaseEmbedding`, OpenAI/HF/Bedrock, configs, factory)
   - Vector DB (`BaseVectorDB`, Pinecone, configs/factory)
   - Chunking (`BaseChunker`, all chunkers, configs/factory)
   - Extraction (`BaseExtractor`, PDF/Text/Metadata, models)
   Keep signatures identical; no logic changes.
3) **Flip imports incrementally**:
   - Sweep with `rg "core_ai"` and update imports module-by-module (start with `ai_platform` + `core_platform` services, then `flow`, then tests).
   - Commit in small batches to isolate risk.
4) **Prune unused**:
   - For any `core_ai` file with zero references after flips, delete it.
   - Remove dead tests targeting deleted modules.
5) **Guardrails**:
   - Add a lint/test check that fails on new `core_ai` imports (simple `rg` in CI).
   - Optionally keep a stub `core_ai/__init__.py` that raises a clear ImportError once deletion phase starts.
6) **Retire `core_ai`**:
   - After all callers use `ai_platform/core` shims, delete remaining `core_ai` code and tests.
   - Leave a compatibility notice in `core_ai/LEGACY.md` pointing to new paths.

## Deliverables (order)
- `core_ai/LEGACY.md` (deprecation notice).
- Shims in `ai_platform/core/` re-exporting `core_ai` components.
- Updated imports across services/flows/tests.
- CI guard for `core_ai` imports.
- Removal of unused `core_ai` files/tests.

## Risks & Mitigations
- **Behavior drift**: keep shims thin; no logic edits. Add spot tests comparing old vs shimmed classes if feasible.
- **Missed imports**: run `rg "core_ai"` in repo; add CI guard.
- **Long tail**: handle stragglers (scripts, notebooks) before deletion; provide migration map in `LEGACY.md`.
