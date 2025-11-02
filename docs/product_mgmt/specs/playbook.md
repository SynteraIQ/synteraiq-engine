# Playbook – Technical Specification

## Purpose
Represents a **domain or process configuration container** within AI Studio (e.g., CapEx, HR, Procurement).

A Playbook groups workflows, approval matrices, SLAs, and related governance configurations.

---

## Data Model
```python
class Playbook(BaseEntity, StandardEntityMixin):
    __tablename__ = "playbooks"

    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)
    workspace_id: Mapped[Optional[UUID]] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[str] = mapped_column(String(50), unique=True)
    category: Mapped[Optional[str]] = mapped_column(String(50))  # finance, hr, etc.
    description: Mapped[Optional[str]] = mapped_column(Text)
    is_custom: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


API Contracts
Method	Endpoint	Description
GET	/playbooks	List all playbooks for account/workspace
POST	/playbooks	Create a new playbook (admin only)
PATCH	/playbooks/{id}	Update playbook metadata
DELETE	/playbooks/{id}	Deactivate playbook
Seeding
INSERT INTO playbooks (account_id, name, code, category, description, is_custom, is_active)
VALUES (:account_id, 'CapEx', 'CAPEX', 'finance', 'Capital Expenditure Governance Playbook', false, true);
