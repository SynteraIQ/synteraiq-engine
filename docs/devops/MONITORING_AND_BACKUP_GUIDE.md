# Monitoring and Backup Guide for DevOps Engineers

This guide covers monitoring and backup procedures for the SynteraIQ platform (synteraiq-engine, synteraiq-ui, Temporal, PostgreSQL, Redis, S3). It targets DevOps engineers responsible for operating and recovering the system.

---

## Architecture Overview

```mermaid
flowchart TB
    subgraph monitoring [Monitoring]
        Health[Health Endpoints]
        DockerHC[Docker Healthchecks]
        Prom[Prometheus Optional]
        Grafana[Grafana Optional]
        Logs[Log Aggregation]
    end

    subgraph backup [Backup Targets]
        PG[PostgreSQL]
        Redis[Redis]
        S3[S3 Attachments]
        Config[Config Env]
    end

    EngineAPI[Engine API] --> Health
    EngineAPI --> PG
    EngineAPI --> Redis
    EngineAPI --> S3
    Health --> Prom
    Prom --> Grafana
```

---

## 1. Monitoring

### 1.1 Health Endpoints

The Engine API exposes health check endpoints suitable for load balancers, orchestrators, and external monitors.

| Endpoint | Purpose |
|----------|---------|
| `GET /health` | Legacy, basic liveness (backward compatibility) |
| `GET /api/v1/health` | Basic status, uptime |
| `GET /api/v1/health/ready` | Readiness (includes database connectivity) |
| `GET /api/v1/health/live` | Liveness (app alive, no DB check) |

**curl examples:**

```bash
# Basic liveness
curl -s http://localhost:5001/health

# API-prefixed health (basic)
curl -s http://localhost:5001/api/v1/health

# Readiness (includes DB check - use for Kubernetes readiness probe)
curl -s http://localhost:5001/api/v1/health/ready

# Liveness (use for Kubernetes liveness probe)
curl -s http://localhost:5001/api/v1/health/live
```

**Expected responses:**

```json
// GET /health or GET /api/v1/health
{
  "status": "healthy",
  "timestamp": "2025-02-13T12:00:00.000000",
  "uptime_seconds": 3600
}

// GET /api/v1/health/ready (success)
{
  "status": "ready",
  "timestamp": "2025-02-13T12:00:00.000000",
  "database": "connected",
  "uptime_seconds": 3600
}

// GET /api/v1/health/ready (failure)
{
  "status": "not_ready",
  "timestamp": "2025-02-13T12:00:00.000000",
  "database": "disconnected",
  "error": "connection refused",
  "uptime_seconds": 3600
}

// GET /api/v1/health/live
{
  "status": "alive",
  "timestamp": "2025-02-13T12:00:00.000000"
}
```

Reference: [api_gateway/routers/health.py](../../api_gateway/routers/health.py).

---

### 1.2 Docker Healthchecks

Docker Compose defines healthchecks for all critical services. Use `docker ps` to see health status.

| Service | Healthcheck | Interval |
|---------|-------------|----------|
| postgres | `pg_isready -U postgres -d synteraiq_engine` | 10s |
| temporal | `tctl --address temporal:7233 workflow list` | 30s |
| temporal-web | `wget --spider http://localhost:8088` | 30s |
| redis | `redis-cli ping` | 10s |
| temporal-worker | `pgrep -f flow.temporal.worker` | 30s |
| nginx | `nginx -t` | 30s |

**Verify health status:**

```bash
docker ps
# Check STATUS column: "Up X minutes (healthy)" or "(unhealthy)"
```

---

### 1.3 External Monitoring (Prometheus/Grafana)

The Engine API does not currently expose a `/metrics` Prometheus endpoint. You can monitor it via:

**Option A: Health endpoint scraping**

Use a tool that can parse JSON health responses (e.g., Blackbox exporter with JSON parsing, or custom exporter). Example Prometheus config for Blackbox:

```yaml
# prometheus.yml
scrape_configs:
  - job_name: 'synteraiq-health'
    metrics_path: /api/v1/health/ready
    static_configs:
      - targets: ['engineapi:5001']
    relabel_configs:
      - source_labels: [__address__]
        target_label: __param_target
      - replacement: http
        target_label: __param_scheme
      - target_label: __address__
        replacement: blackbox-exporter:9115
```

**Option B: Add Prometheus metrics (future)**

The ai-evaluation service has a Prometheus metrics pattern you can follow: add a `/metrics` endpoint and use `prometheus_client` in Python. For now, rely on health checks and logs.

**Grafana dashboard suggestions:**

- Uptime: probe success rate for `/api/v1/health/live`
- Latency: response time for `/api/v1/health/ready`
- Error rate: failed readiness checks

---

### 1.4 Logging

**Engine API logs:**

- Location: Rotating file handler in [api_gateway/main.py](../../api_gateway/main.py)
- Max file size: 10MB
- Backup count: 5
- Log level: Configurable via `LOG_LEVEL` env

**Container logs:**

```bash
# Engine API
docker logs synteraiq_engine

# Follow logs
docker logs -f synteraiq_engine

# Temporal worker
docker logs synteraiq_temporal_worker
```

**Centralized logging options:**

- Loki + Promtail (self-hosted)
- CloudWatch Logs (AWS)
- Datadog, New Relic (SaaS)

Ensure logs include correlation IDs for request tracing across services.

---

### 1.5 Alerting

**Recommended alerts:**

| Alert | Condition | Severity |
|-------|-----------|----------|
| Health check failure | `/api/v1/health/ready` returns non-200 for 2+ consecutive checks | Critical |
| Liveness failure | `/api/v1/health/live` returns non-200 | Critical |
| Database disconnected | `status: not_ready`, `database: disconnected` | Critical |
| Container unhealthy | Docker healthcheck fails | High |

**Tools:**

- UptimeRobot, Pingdom: HTTP monitoring of health endpoints
- Prometheus Alertmanager: If using Prometheus
- PagerDuty, Opsgenie: Incident management

**Runbook (high level):**

1. Health check fails: Check engineapi container, DB connectivity, nginx
2. Container unhealthy: `docker logs <container>`, restart if needed
3. Database disconnected: Verify PostgreSQL/Valkey, network, credentials

---

## 2. Backup

### 2.1 PostgreSQL

**Local (Docker Compose):**

```bash
# Application DB (synteraiq_engine)
docker exec synteraiq_postgres pg_dump -U postgres synteraiq_engine | gzip > backup_synteraiq_engine_$(date +%Y%m%d).sql.gz

# Temporal DB (if using in-container postgres)
docker exec temporal-postgres pg_dump -U temporal temporal | gzip > backup_temporal_$(date +%Y%m%d).sql.gz
```

**Volume backup (alternative):**

```bash
# Backup postgres_data volume
docker run --rm -v synteraiq_postgres_data:/data -v $(pwd):/backup alpine tar czf /backup/postgres_data_$(date +%Y%m%d).tar.gz -C /data .
```

**Managed PostgreSQL (DigitalOcean, AWS RDS, etc.):**

- Enable automated daily backups in provider console
- Verify backup retention (e.g., 7 days)
- Test restore periodically
- For point-in-time recovery, ensure WAL archiving is enabled

**Schedule:** Daily recommended. Retention: 7–30 days depending on RPO.

---

### 2.2 Redis

**Local:**

```bash
# Trigger RDB snapshot (if appendonly enabled, AOF is also persisted)
docker exec synteraiq_redis redis-cli BGSAVE

# Copy RDB file from volume
docker cp synteraiq_redis:/data/dump.rdb ./backup_redis_$(date +%Y%m%d).rdb
```

**Managed Redis (DigitalOcean Valkey, AWS ElastiCache):**

- Use provider snapshot/backup features
- Redis is primarily cache; prioritize PostgreSQL and S3 for recovery

---

### 2.3 S3 (Attachments)

Attachments are stored in the S3 bucket defined by `SYNTERAIQ_S3_BUCKET_NAME` in [prod/docker-compose.yml](../../prod/docker-compose.yml).

**S3 versioning:**

- Enable versioning on the bucket for accidental-delete recovery
- Configure lifecycle rules for old versions if needed

**Backup via aws s3 sync:**

```bash
aws s3 sync s3://synteraiq-bucket ./backup_s3_$(date +%Y%m%d) --profile your-profile
```

**Cross-region replication (optional):**

- Enable CRR in bucket settings for disaster recovery
- Use a different region for replica bucket

---

### 2.4 Configuration

**What to back up (non-secret):**

- `docker-compose.yml`, `prod/docker-compose.yml`
- Nginx config: `prod/nginx.conf`
- Environment variable names (not values) for documentation

**Secrets:**

- Keep `.env` and secrets in a vault (e.g., HashiCorp Vault, AWS Secrets Manager)
- Do not commit secrets to version control

---

## 3. Recovery

**Order of restore:**

1. **PostgreSQL** – Restore application DB and Temporal DB (if applicable)
2. **S3** – Restore attachments if bucket was lost
3. **Redis** – Restore only if cache state is critical (usually optional)

**PostgreSQL restore (local):**

```bash
# Stop services that use DB
docker compose down

# Restore
gunzip -c backup_synteraiq_engine_20250213.sql.gz | docker exec -i synteraiq_postgres psql -U postgres synteraiq_engine

# Restart
docker compose up -d
```

**Temporal DB restore:**

- Restore Temporal DB before starting temporal-worker
- Restart Temporal server, then temporal-worker

**Verification after restore:**

1. Check health: `curl http://localhost:5001/api/v1/health/ready`
2. Verify Temporal: `tctl workflow list`
3. Verify S3: List attachments via API or console
4. Smoke test login and a workflow

---

## Related Docs

- [SEED_PLAYBOOK_INSTRUCTIONS.md](./SEED_PLAYBOOK_INSTRUCTIONS.md) – Playbook seeding
- [PRODUCTION_ARCHITECTURE.md](../../deployment/PRODUCTION_ARCHITECTURE.md) – Production layout
- [TEMPORAL_WORKER_DEPLOYMENT.md](../../deployment/TEMPORAL_WORKER_DEPLOYMENT.md) – Worker deployment

---

**Last updated:** February 2025
