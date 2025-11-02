
---

# 🧩 **3. `/docs/specs/rolemap.md`**

```markdown
# RoleMap – Technical Specification

## Purpose
Defines *who currently holds each BusinessRole*, optionally scoped to workspace and department.
Enables workflows to dynamically route approvals and tasks.

---

## Data Model
```python
class RoleMap(BaseEntity, StandardEntityMixin):
    __tablename__ = "role_maps"

    account_id: Mapped[UUID]
    workspace_id: Mapped[Optional[UUID]]
    department_id: Mapped[Optional[UUID]]
    business_role_id: Mapped[UUID] = mapped_column(ForeignKey("business_roles.id"))
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    valid_from: Mapped[Optional[datetime]]
    valid_to: Mapped[Optional[datetime]]
    is_primary: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[Optional[str]]


Role Resolution Algorithm

def resolve_role(account_id, role_code, workspace_id=None, department_id=None):
    # 1. Find business_role_id by code
    # 2. Query role_maps filtering by account_id and role_id
    # 3. Prefer workspace match, then global
    # 4. Prefer department match, then global
    # 5. Return active primary user_id

SQL pattern
SELECT rm.user_id
FROM role_maps rm
JOIN business_roles br ON br.id = rm.business_role_id
WHERE br.code = :role
  AND rm.account_id = :account
  AND (rm.workspace_id = :workspace OR rm.workspace_id IS NULL)
  AND (rm.department_id = :department OR rm.department_id IS NULL)
ORDER BY rm.is_primary DESC
LIMIT 1;


API Contracts
Method	Endpoint	Description
GET	/role-mappings	List mappings
POST	/role-mappings	Create mapping
PATCH	/role-mappings/{id}	Update mapping
DELETE	/role-mappings/{id}	Remove mapping
GET	/roles/resolve	Resolve user by role code and context
Example Mappings
Department	BusinessRole	User	Workspace	ValidFrom
Infra	HOD	Neha Iyer	Airports	01-Apr-2024
R&D	HOD	John Reddy	Energy	01-Apr-2024
—	SPG	Manish Verma	—	01-Apr-2024
Validation Rules

One active primary mapping per (BusinessRole, Department, Workspace).

Duplicate allowed only if time-bounded via valid_to.

Auto-deactivate expired mappings.

Cascade delete when BusinessRole removed.

Changes logged for audit trail.
