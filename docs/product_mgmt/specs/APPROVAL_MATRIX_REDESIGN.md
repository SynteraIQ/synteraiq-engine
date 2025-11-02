# 🎯 Approval Matrix Redesign

**Date:** October 25, 2025
**Status:** Pre-implementation Design
**Reason:** No customers yet, redesign while we can!

---

## 📊 **GMR's Actual Approval Matrix**

| Amount Range | Level 1 | Level 2 | Level 3 | Level 4 | Level 5 |
|--------------|---------|---------|---------|---------|---------|
| ≤ ₹5 Lacs | GM | - | - | - | - |
| >₹5L & ≤₹10L | GM | VP | - | - | - |
| >₹10L & ≤₹15L | GM | VP | EVP | - | - |
| >₹15L & ≤₹20L | GM | VP | EVP | Dy. CEO | - |
| >₹20L | GM | VP | EVP | Dy. CEO | CEO |

---

## 🏗️ **New Design: ApprovalMatrix + ApprovalLevel**

### **ApprovalMatrix (Amount Range)**
```python
class ApprovalMatrix(BaseEntity, StandardEntityMixin):
    """
    Defines an approval requirement based on amount range.
    Each matrix entry can have multiple approval levels.
    """
    __tablename__ = "approval_matrices"

    # Scoping
    account_id: Mapped[UUID] = ForeignKey("accounts.id")
    workspace_id: Mapped[UUID] = ForeignKey("workspaces.id")
    playbook_id: Mapped[Optional[UUID]] = ForeignKey("playbooks.id")

    # Amount Range
    min_amount: Mapped[Decimal] = Column(DECIMAL(15, 2), nullable=False)
    max_amount: Mapped[Optional[Decimal]] = Column(DECIMAL(15, 2), nullable=True)  # NULL = unlimited

    # Metadata
    name: Mapped[str] = Column(String(100), nullable=False)  # e.g., "₹5-10L Range"
    description: Mapped[Optional[str]] = Column(Text, nullable=True)
    is_active: Mapped[bool] = Column(Boolean, default=True)

    # Relationships
    levels: Mapped[List["ApprovalLevel"]] = relationship(
        "ApprovalLevel",
        back_populates="matrix",
        cascade="all, delete-orphan",
        order_by="ApprovalLevel.level_order"
    )
```

### **ApprovalLevel (Sequential Approvers)**
```python
class ApprovalLevel(BaseEntity, StandardEntityMixin):
    """
    Defines a single approval level within an approval matrix.
    Multiple levels create an approval chain (GM → VP → EVP → CEO).
    """
    __tablename__ = "approval_levels"

    # Parent Matrix
    matrix_id: Mapped[UUID] = ForeignKey("approval_matrices.id", ondelete="CASCADE")

    # Level Configuration
    level_order: Mapped[int] = Column(Integer, nullable=False)  # 1, 2, 3, 4, 5
    role_code: Mapped[str] = Column(String(50), nullable=False)  # "GM", "VP", "EVP", "CEO"
    role_title: Mapped[str] = Column(String(100), nullable=False)  # "General Manager"

    # Optional: Auto-approval rules per level
    auto_approve_below: Mapped[Optional[Decimal]] = Column(DECIMAL(15, 2), nullable=True)
    skip_if_budgeted: Mapped[bool] = Column(Boolean, default=False)
    skip_if_recurring: Mapped[bool] = Column(Boolean, default=False)

    # SLA (optional)
    sla_hours: Mapped[Optional[int]] = Column(Integer, nullable=True)

    # Relationship
    matrix: Mapped["ApprovalMatrix"] = relationship("ApprovalMatrix", back_populates="levels")

    __table_args__ = (
        # Unique level per matrix
        UniqueConstraint("matrix_id", "level_order", name="uq_approval_level_order"),
        # Unique role per matrix (can't have GM twice in same range)
        UniqueConstraint("matrix_id", "role_code", name="uq_approval_level_role"),
        # Ensure valid level order
        CheckConstraint("level_order >= 1 AND level_order <= 10", name="ck_valid_level_order"),
        # Indexes
        Index("ix_approval_level_matrix", "matrix_id"),
        Index("ix_approval_level_order", "matrix_id", "level_order"),
    )
```

---

## 📝 **Example Data**

### **Matrix Record 1: ₹0-5L**
```python
ApprovalMatrix(
    id="uuid-1",
    name="₹0-5 Lacs",
    min_amount=0,
    max_amount=500000,
    levels=[
        ApprovalLevel(level_order=1, role_code="GM", role_title="General Manager")
    ]
)
```

### **Matrix Record 2: ₹5-10L**
```python
ApprovalMatrix(
    id="uuid-2",
    name="₹5-10 Lacs",
    min_amount=500001,
    max_amount=1000000,
    levels=[
        ApprovalLevel(level_order=1, role_code="GM", role_title="General Manager"),
        ApprovalLevel(level_order=2, role_code="VP", role_title="Vice President")
    ]
)
```

### **Matrix Record 3: >₹20L**
```python
ApprovalMatrix(
    id="uuid-3",
    name=">₹20 Lacs",
    min_amount=2000001,
    max_amount=None,  # Unlimited
    levels=[
        ApprovalLevel(level_order=1, role_code="GM", role_title="General Manager"),
        ApprovalLevel(level_order=2, role_code="VP", role_title="Vice President"),
        ApprovalLevel(level_order=3, role_code="EVP", role_title="Executive VP"),
        ApprovalLevel(level_order=4, role_code="DY_CEO", role_title="Deputy CEO"),
        ApprovalLevel(level_order=5, role_code="CEO", role_title="Chief Executive Officer")
    ]
)
```

---

## 🎨 **UI Design (Linear-Style)**

### **List View:**
```
┌─────────────────────────────────────────────────────┐
│ Approval Thresholds                    [+ New Range]│
├─────────────────────────────────────────────────────┤
│ Amount Range  │ Approval Chain          │ Status    │
├─────────────────────────────────────────────────────┤
│ ₹0 - 5L      │ GM                      │ Active    │
│ ₹5L - 10L    │ GM → VP                 │ Active    │
│ ₹10L - 15L   │ GM → VP → EVP           │ Active    │
│ ₹15L - 20L   │ GM → VP → EVP → Dy.CEO  │ Active    │
│ >₹20L        │ GM → VP → EVP → Dy.CEO  │ Active    │
│              │    → CEO                │           │
└─────────────────────────────────────────────────────┘
```

### **Create/Edit Dialog:**
```
┌──────────────────────────────────────┐
│ Configure Approval Range         [X] │
├──────────────────────────────────────┤
│                                      │
│ Amount Range                         │
│ Min: [₹5,00,000  ]                  │
│ Max: [₹10,00,000 ] (leave empty = ∞)│
│                                      │
│ Name: [₹5-10 Lacs]                  │
│                                      │
│ Approval Levels (Sequential)         │
│ ┌──────────────────────────────────┐ │
│ │ Level 1 ☑ Required               │ │
│ │ Role: [GM ▼]                     │ │
│ │ Title: [General Manager]         │ │
│ └──────────────────────────────────┘ │
│                                      │
│ ┌──────────────────────────────────┐ │
│ │ Level 2 ☑ Required               │ │
│ │ Role: [VP ▼]                     │ │
│ │ Title: [Vice President]          │ │
│ └──────────────────────────────────┘ │
│                                      │
│ [+ Add Level]                        │
│                                      │
│         [Cancel]  [Save Range]       │
└──────────────────────────────────────┘
```

---

## ✅ **Implementation Plan**

### **Phase 1: Backend (2-3 hours)**
1. Create `ApprovalMatrix` entity
2. Create `ApprovalLevel` entity
3. Create migration to:
   - Create new tables
   - Migrate existing `approval_thresholds` data (if any)
   - Drop old table (or keep for audit)
4. Update repositories
5. Update services
6. Update API contracts/mappers
7. Update API router

### **Phase 2: Frontend (2-3 hours)**
1. Update types
2. Update React Query hooks
3. Build list page (shows approval chains)
4. Build create dialog (multi-level form)
5. Build edit dialog
6. Test CRUD

### **Total Time:** 4-6 hours

---

## 🎯 **Benefits of This Approach**

✅ **Matches GMR's actual matrix** exactly
✅ **Scalable** - Easy to add more levels
✅ **Clear relationships** - One range, many levels
✅ **Easy to query** - Get all approvers for an amount
✅ **Flexible** - Each level can have its own rules
✅ **Future-proof** - Can add parallel approvals later

---

## 🚀 **Next Steps**

1. ✅ You approve this design
2. ✅ I create the entities
3. ✅ I create the migration
4. ✅ I update the services
5. ✅ I update the API
6. ✅ I build the UI

**Shall I proceed with this redesign?** 🎯

