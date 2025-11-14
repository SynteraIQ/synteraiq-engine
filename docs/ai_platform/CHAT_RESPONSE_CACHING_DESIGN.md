## Chat Response Caching Design

### 1. Purpose
- Reduce end-to-end response time for repeat questions (esp. playbook dashboards).
- Lower load on LLM provider and underlying CapEx services.
- Preserve determinism: cached content must only be served when safe to reuse.

### 2. Scope
- Applies to `ChatService` in `core_platform`.
- Covers tool-based responses (e.g., project status summary) and pure LLM answers.
- Excludes long-running streaming jobs and mutation workflows.

### 3. Goals & Non-Goals
- **Goals**
  - Introduce a deterministic caching layer with observability (hits/misses).
  - Support different TTLs for dev, staging, prod.
  - Ensure cache keys respect multi-tenant boundaries.
- **Non-Goals**
  - Persist user-specific mutable data (e.g., draft proposals).
  - Replace existing prompt-template cache.
  - Ship cross-service invalidation in this iteration.

### 4. High-Level Architecture
1. **Cache client lifecycle**
   - Promote `BaseRedisClient` to a singleton factory.
   - Inject the client into `ChatService` so it can be reused across requests.
2. **Cache strategy**
   - **Tool layer** (`ToolRegistry.execute`): cache JSON-serialisable `ToolOutput`.
   - **LLM layer** (`_process_with_llm`): cache LLM text & suggestions after sanitising metadata.
   - **Hybrid**: tool result first; if absent, LLM may populate cache.
3. **Key schema**
   - `chat:tool:<tool_name>:<account_id>:<workspace_id>:<hash(payload|context)>`
   - `chat:llm:<playbook_id>:<account_id>:<workspace_id>:<hash(message|context|tool_catalog)>`
   - Hash computed with SHA256 over a canonical JSON dump to avoid order issues.
4. **Value schema**
   - JSON payload with:
     - `version` (for schema evolution).
     - `created_at` (ISO timestamp).
     - `ttl_seconds` (for debugging).
     - `data` (tool result or `ChatResponse` snapshot).

### 5. Cache Flow
1. Incoming request → compute cache key.
2. Attempt cache read:
   - Log `CACHE_HIT` / `CACHE_MISS` with key prefix and request id.
3. On miss:
   - Execute tool or LLM path.
   - If success & payload is cacheable → write to Redis with TTL.
4. Return response to caller regardless of cache path.

### 6. TTL Guidelines
| Context                    | Environment | Default TTL | Rationale                               |
|---------------------------|-------------|-------------|-----------------------------------------|
| Tool results (AOP status) | dev         | 5 minutes   | Encourage reuse while data is stable    |
| Tool results              | prod        | 60 seconds  | Limit staleness; data changes frequently|
| Pure LLM QA               | dev         | 10 minutes  | Useful during testing                   |
| Pure LLM QA               | prod        | 0 (disabled) | Avoid hallucinated reuse without guard  |

TTL values configurable via `settings.chat_cache_tool_ttl` & `settings.chat_cache_llm_ttl`.

### 7. Invalidation Strategy
- **Time-based**: TTL expiry handles freshness for read-only insights.
- **Event-based (future)**:
  - Proposal submission/approval → delete keys matching `chat:tool:list_proposals:*`.
  - Budget mutation → delete `chat:tool:get_*budget*`.
- Provide helper `ChatCache.invalidate(prefix, account_id, workspace_id)` for future integrations.

### 8. Error Handling & Fallback
- Redis read/write failures should not block responses:
  ```python
  try:
      cached = cache.get(key)
  except RedisError:
      logger.warning("CACHE_READ_FAILED", extra={"key": key, ...})
      cached = None
  ```
- Writes guarded similarly; errors logged but ignored.

### 9. Observability
- Log structure:
  - `CACHE_HIT`, `CACHE_MISS`, `CACHE_STORE`, `CACHE_EVICT`.
  - Include `key_prefix`, `user_id`, `workspace_id`, `tool_name`/`playbook_id`, `ttl`.
- Metrics (future):
  - Expose counters via Prometheus exporter.
  - Monitor hit ratio and Redis latency.

### 10. Rollout Plan
1. Implement singleton Redis client and helper module `chat_cache.py`.
2. Wire tool execution caching behind feature flag (`CHAT_TOOL_CACHE_ENABLED`).
3. Add LLM cache path, default disabled in prod.
4. Ship to dev/staging, monitor logs & metrics.
5. Document TTLs and invalidation triggers.

### 11. Follow-Up Work
- Cross-service invalidation hooks.
- Fine-grained per-tool TTL overrides.
- UI indicator when a response comes from cache (optional).
- Cache compression for large payloads (evaluated after initial rollout).

### 12. Related Caching Layers (for future expansion)

| Layer | Scope | Key pattern | TTL / Invalidation | Notes |
|-------|-------|-------------|--------------------|-------|
| Prompt template cache | Rendered system prompts, tool instructions | `prompt:<template_id>:<version>` | Long TTL (hours/days). Bump the version to invalidate. | Already partially implemented today. Low risk. |
| Tool result cache | `ToolOutput` payloads (AOP status summary, budget tables) | `chat:tool:<tool_name>:<account_id>:<workspace_id>:SHA(payload+context)` | Short TTL (prod: 30-120s; dev: longer). Delete on domain writes. | High leverage for repeated dashboard-style queries. |
| LLM response cache | Final `ChatResponse` text/suggestions | `chat:llm:<playbook_id>:<account_id>:<workspace_id>:SHA(message+context+tool_catalog)` | Optional; short TTL; only enable when responses are deterministic. | Useful for FAQ-like prompts but should remain opt-in. |
| Memory cache (session-local) | In-process state (conversation history, filters) | Process local (LRU/dict keyed by session) | TTL = session lifetime; evict on inactivity. | Reduces DB/Redis chatter for the active chat. |
| API call memoization | Tool-level REST/SQL reads | `api:<service>:<params_hash>` | Align with upstream freshness; invalidate on write. | Keeps duplicate GETs from hammering the DB within a session. |
| Embedding/vector cache (future RAG) | Embedding vectors & similarity results | `embedding:<doc_id>:<segment_id>` | Long TTL; invalidate when source content changes. | Slot in when a RAG layer is introduced. |

**General best practices:**
- Use a pooled/singleton Redis client per process; avoid init/shutdown for every request.
- Wrap cache reads/writes in try/except so outages degrade gracefully (log and continue).
- Include tenant identifiers (account, workspace, user) in every key to prevent data leakage.
- Log `CACHE_HIT`, `CACHE_MISS`, `CACHE_STORE`, `CACHE_EVICT` with key prefix, ids, TTL for observability.
- Version cache value schemas (`{"version":1, ...}`) so future changes are backward compatible.
- Drive TTLs via configuration (`settings`) to differentiate dev/staging/prod behaviour.
- Provide helper APIs (e.g. `ChatCache.invalidate(prefix, account_id, workspace_id)`) so future event hooks (proposal approvals, budget mutations) can evict the right keys.

