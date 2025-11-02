
---

# 🧩 **5. `/docs/specs/resolver.md`**

```markdown
# Role Resolver – Technical Specification

## Purpose
Provides the runtime service used by all workflows to determine
**which user(s)** should receive a task or approval based on context.

---

## API Contract
| Method | Endpoint | Description |
|---------|-----------|-------------|
| `GET` | `/roles/resolve` | Resolve user(s) for given role and context |

Example request:
GET /roles/resolve?role=HOD&workspace=airports&department=infra

Response:
```json
{
  "role": "HOD",
  "user": {
    "id": "uuid",
    "name": "Neha Iyer",
    "email": "neha@gmrinfra.com"
  }
}
Implementation Notes

Reads from business_roles and role_maps.

Returns fallback "unassigned" if no mapping found.

Used by Temporal worker / workflow engine to assign tasks.

Cached per workspace for fast lookup.
