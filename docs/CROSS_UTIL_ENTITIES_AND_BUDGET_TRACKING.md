# Cross-Utilization: Entity Design & Budget Tracking

**Date:** October 29, 2024  
**Purpose:** Finalize all entities, relationships, and budget tracking logic  
**Approach:** Clean implementation, proper architecture, small PRs

---

## 🗄️ Entity Relationship Diagram

```
┌─────────────────────┐
│   Proposal          │
├─────────────────────┤
│ id                  │
│ amount              │◄──────┐
│ department_id       │       │
│ cross_util_type     │       │ Triggers
│ status              │       │
└─────────────────────┘       │
                              │
┌─────────────────────────────┴───────────────────────────┐
│   CrossUtilizationRequest                               │
├─────────────────────────────────────────────────────────┤
│ id                                                       │
│ triggering_entity_type (CapExProposal)                  │
│ triggering_entity_id (proposal_id)                      │
│ requesting_entity_type (Department)                     │
│ requesting_entity_id (dept_id)                          │
│ type (internal/external)                                │
│ requested_amount (shortfall)                            │◄─── Key: This is the shortfall
│ total_allocated                                         │
│ total_reserved                                          │◄─── New: Reserved during pending
│ status (draft/pending/allocated/completed/rejected)    │
│ initiated_by                                            │
│ approved_by_initiator_hod                               │◄─── New: Initiator HOD approval
│ approved_by_initiator_hod_at                            │
└─────────────────────────────────────────────────────────┘
         │                        │
         │ Has Many               │ References
         ↓                        ↓
┌─────────────────────────────────────────────────────────┐
│   CrossUtilizationAllocation                            │
├─────────────────────────────────────────────────────────┤
│ id                                                       │
│ request_id                                              │
│ donor_budget_id ──────────────┐                         │
│ donor_department_id           │◄─── New: Explicit dept  │
│ donor_project_id (AOP)        │                         │
│ donor_name                    │                         │
│ donor_code                    │                         │
│ allocated_amount              │                         │
│ allocated_by (SPG user)       │                         │
│ allocated_at                  │                         │
│ approved_by_donor_hod         │◄─── New: Donor HOD      │
│ approved_by_donor_hod_at      │                         │
│ status (pending/approved/rejected/transferred)          │
└─────────────────────────────────────────────────────────┘
                                 │
                                 │ References
                                 ↓
┌─────────────────────────────────────────────────────────┐
│   BudgetAllocation (Existing)                           │
├─────────────────────────────────────────────────────────┤
│ id                                                       │
│ account_id                                              │
│ workspace_id                                            │
│ department_id                                           │
│ playbook_id                                             │
│ fiscal_year                                             │
│ category                                                │
│ total_budget                                            │◄─── Total allocated budget
│ allocated                                               │◄─── Amount used (proposals)
│ reserved                                                │◄─── New: Reserved (pending)
│ available (computed)                                    │◄─── total - allocated - reserved
│ aop_project_id                                          │◄─── Links to AOP project
│ is_active                                               │
└─────────────────────────────────────────────────────────┘
         │
         │ Links to
         ↓
┌─────────────────────────────────────────────────────────┐
│   AOPProject                                            │
├─────────────────────────────────────────────────────────┤
│ id                                                       │
│ project_no                                              │
│ name                                                     │
│ department_id                                           │
│ fiscal_year                                             │
│ years (relationship)                                    │
└─────────────────────────────────────────────────────────┘
         │
         │ Has Many
         ↓
┌─────────────────────────────────────────────────────────┐
│   AOPProjectYear                                        │
├─────────────────────────────────────────────────────────┤
│ id                                                       │
│ aop_project_id                                          │
│ fiscal_year                                             │
│ planned                                                 │◄─── Planned budget
│ actual                                                  │
└─────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────┐
│   BudgetReservation (New)                               │
├─────────────────────────────────────────────────────────┤
│ id                                                       │
│ budget_allocation_id                                    │◄─── Which budget
│ reservation_type (proposal/cross_util)                  │
│ entity_type (CapExProposal/CrossUtilRequest)           │
│ entity_id                                               │
│ amount                                                  │◄─── Reserved amount
│ status (active/released/converted)                     │
│ reserved_at                                             │
│ released_at                                             │
│ expires_at                                              │◄─── Auto-release after X days
└─────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────┐
│   BudgetTransaction (New - Audit Trail)                 │
├─────────────────────────────────────────────────────────┤
│ id                                                       │
│ budget_allocation_id                                    │
│ transaction_type (reserve/release/allocate/transfer)   │
│ amount                                                  │
│ before_allocated                                        │
│ after_allocated                                         │
│ before_reserved                                         │
│ after_reserved                                          │
│ before_available                                        │
│ after_available                                         │
│ entity_type                                             │
│ entity_id                                               │
│ performed_by                                            │
│ performed_at                                            │
│ notes                                                   │
└─────────────────────────────────────────────────────────┘
```

---

## 💰 Budget Tracking: The Complete Picture

### States of Budget:

```
Total Budget = 1000L (from AOP)

├─ Allocated = 600L (confirmed, used by approved proposals)
├─ Reserved = 200L (pending, locked by proposals in approval)
└─ Available = 200L (free, can be used)

Formula: Available = Total - Allocated - Reserved
```

### Budget Lifecycle:

```
1. Proposal Created → Reserve Budget
   Total: 1000L
   Allocated: 600L
   Reserved: 200L + 50L = 250L
   Available: 150L

2. Proposal Approved → Convert Reserve to Allocated
   Total: 1000L
   Allocated: 600L + 50L = 650L
   Reserved: 250L - 50L = 200L
   Available: 150L

3. Proposal Rejected → Release Reserve
   Total: 1000L
   Allocated: 650L
   Reserved: 200L - 50L = 150L
   Available: 200L
```

---

## 📊 Entity Details

### 1. CrossUtilizationRequest (Updated)

```python
class CrossUtilizationRequest(BaseEntity):
    """Cross-utilization request with budget tracking"""
    
    __tablename__ = "cross_utilization_requests"
    
    # Identifiers
    id: Mapped[UUID] = mapped_column(primary_key=True)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    workspace_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("workspaces.id"), 
        nullable=True
    )
    playbook_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("playbooks.id"), 
        nullable=True
    )
    
    # Triggering Entity (What triggered this request)
    triggering_entity_type: Mapped[str] = mapped_column(String(50))  # "CapExProposal"
    triggering_entity_id: Mapped[UUID]
    
    # Requesting Entity (Who needs the budget)
    requesting_entity_type: Mapped[str] = mapped_column(String(50))  # "Department"
    requesting_entity_id: Mapped[UUID]  # Department ID
    
    # Type
    type: Mapped[str] = mapped_column(String(20))  # "internal" or "external"
    
    # Amounts
    requested_amount: Mapped[Decimal] = mapped_column(
        Numeric(15, 2),
        nullable=False,
        comment="Shortfall amount needed"
    )
    total_allocated: Mapped[Decimal] = mapped_column(
        Numeric(15, 2),
        default=Decimal("0.00"),
        comment="Total amount allocated from donor projects"
    )
    total_reserved: Mapped[Decimal] = mapped_column(
        Numeric(15, 2),
        default=Decimal("0.00"),
        comment="Total amount reserved (pending donor HOD approval)"
    )
    
    # Status
    status: Mapped[str] = mapped_column(String(50))
    # Values:
    # - "draft": Just created
    # - "pending_initiator_hod": Waiting for initiator's HOD
    # - "pending_spg": Waiting for SPG allocation
    # - "pending_donor_hods": Waiting for donor HOD approvals
    # - "pending_senior": Waiting for senior approvals
    # - "allocated": All approvals done, budget transferred
    # - "rejected": Rejected at any stage
    # - "completed": Workflow complete
    
    # Initiator HOD Approval (NEW)
    approved_by_initiator_hod: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("users.id"),
        nullable=True,
        comment="Initiator's HOD who approved the cross-util request"
    )
    approved_by_initiator_hod_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)
    initiator_hod_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Justification
    justification: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Audit
    initiated_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        default=datetime.now,
        onupdate=datetime.now
    )
    
    # Relationships
    allocations: Mapped[List["CrossUtilizationAllocation"]] = relationship(
        back_populates="request",
        cascade="all, delete-orphan"
    )
```

### 2. CrossUtilizationAllocation (Updated)

```python
class CrossUtilizationAllocation(BaseEntity):
    """Allocation from a donor project with tracking"""
    
    __tablename__ = "cross_utilization_allocations"
    
    # Identifiers
    id: Mapped[UUID] = mapped_column(primary_key=True)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    request_id: Mapped[UUID] = mapped_column(
        ForeignKey("cross_utilization_requests.id"),
        nullable=False
    )
    
    # Donor Information
    donor_budget_id: Mapped[UUID] = mapped_column(
        ForeignKey("budget_allocations.id"),
        nullable=False,
        comment="Which budget allocation this comes from"
    )
    donor_department_id: Mapped[UUID] = mapped_column(
        ForeignKey("departments.id"),
        nullable=False,
        comment="Donor department (for easy querying)"
    )
    donor_project_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("aop_projects.id"),
        nullable=True,
        comment="Source AOP project (if applicable)"
    )
    donor_name: Mapped[str] = mapped_column(String(255))
    donor_code: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    
    # Amount
    allocated_amount: Mapped[Decimal] = mapped_column(
        Numeric(15, 2),
        nullable=False
    )
    
    # SPG Allocation
    allocated_by: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"),
        comment="SPG user who made this allocation"
    )
    allocated_at: Mapped[datetime] = mapped_column(default=datetime.now)
    
    # Donor HOD Approval (NEW)
    approved_by_donor_hod: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("users.id"),
        nullable=True,
        comment="Donor department HOD who approved this transfer"
    )
    approved_by_donor_hod_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)
    donor_hod_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Status
    status: Mapped[str] = mapped_column(String(50), default="pending")
    # Values:
    # - "pending": SPG allocated, waiting for donor HOD
    # - "approved": Donor HOD approved, budget reserved
    # - "rejected": Donor HOD rejected
    # - "transferred": Budget actually transferred (after all approvals)
    
    # Audit
    created_at: Mapped[datetime] = mapped_column(default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        default=datetime.now,
        onupdate=datetime.now
    )
    
    # Relationships
    request: Mapped["CrossUtilizationRequest"] = relationship(
        back_populates="allocations"
    )
    donor_budget: Mapped["BudgetAllocation"] = relationship()
    donor_department: Mapped["Department"] = relationship()
```

### 3. BudgetAllocation (Updated)

```python
class BudgetAllocation(BaseEntity):
    """Budget allocation with reservation tracking"""
    
    __tablename__ = "budget_allocations"
    
    # ... existing fields ...
    
    # Budget Tracking
    total_budget: Mapped[Decimal] = mapped_column(
        Numeric(15, 2),
        nullable=False,
        comment="Total budget allocated (from AOP or other source)"
    )
    allocated: Mapped[Decimal] = mapped_column(
        Numeric(15, 2),
        default=Decimal("0.00"),
        comment="Amount confirmed allocated (approved proposals)"
    )
    reserved: Mapped[Decimal] = mapped_column(
        Numeric(15, 2),
        default=Decimal("0.00"),
        comment="Amount reserved (proposals in approval, pending cross-util)"
    )
    
    # Computed property
    @property
    def available(self) -> Decimal:
        """Calculate available budget"""
        return self.total_budget - self.allocated - self.reserved
    
    # AOP Project Link
    aop_project_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("aop_projects.id"),
        nullable=True,
        comment="Link to AOP project if this budget comes from AOP"
    )
```

### 4. BudgetReservation (NEW)

```python
class BudgetReservation(BaseEntity):
    """Track budget reservations for pending proposals/requests"""
    
    __tablename__ = "budget_reservations"
    
    # Identifiers
    id: Mapped[UUID] = mapped_column(primary_key=True)
    budget_allocation_id: Mapped[UUID] = mapped_column(
        ForeignKey("budget_allocations.id"),
        nullable=False
    )
    
    # What is reserving this budget
    reservation_type: Mapped[str] = mapped_column(String(50))
    # Values: "proposal", "cross_util_allocation"
    
    entity_type: Mapped[str] = mapped_column(String(50))
    # Values: "CapExProposal", "CrossUtilizationAllocation"
    
    entity_id: Mapped[UUID] = mapped_column(nullable=False)
    
    # Amount
    amount: Mapped[Decimal] = mapped_column(
        Numeric(15, 2),
        nullable=False
    )
    
    # Status
    status: Mapped[str] = mapped_column(String(50), default="active")
    # Values:
    # - "active": Currently reserved
    # - "released": Reservation released (proposal rejected)
    # - "converted": Converted to allocation (proposal approved)
    
    # Timestamps
    reserved_at: Mapped[datetime] = mapped_column(default=datetime.now)
    released_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(
        nullable=True,
        comment="Auto-release after this time (if proposal stalled)"
    )
    
    # Audit
    reserved_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Relationships
    budget_allocation: Mapped["BudgetAllocation"] = relationship()
```

### 5. BudgetTransaction (NEW - Audit Trail)

```python
class BudgetTransaction(BaseEntity):
    """Immutable audit trail for all budget changes"""
    
    __tablename__ = "budget_transactions"
    
    # Identifiers
    id: Mapped[UUID] = mapped_column(primary_key=True)
    budget_allocation_id: Mapped[UUID] = mapped_column(
        ForeignKey("budget_allocations.id"),
        nullable=False
    )
    
    # Transaction Type
    transaction_type: Mapped[str] = mapped_column(String(50), nullable=False)
    # Values:
    # - "reserve": Reserve budget for pending proposal
    # - "release": Release reserved budget
    # - "allocate": Convert reserve to allocated
    # - "transfer_out": Transfer budget to another dept (cross-util donor)
    # - "transfer_in": Receive budget from another dept (cross-util recipient)
    # - "adjustment": Manual adjustment
    
    # Amount
    amount: Mapped[Decimal] = mapped_column(
        Numeric(15, 2),
        nullable=False
    )
    
    # Before/After State (for audit)
    before_allocated: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    after_allocated: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    before_reserved: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    after_reserved: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    before_available: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    after_available: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    
    # Related Entity
    entity_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    entity_id: Mapped[Optional[UUID]] = mapped_column(nullable=True)
    
    # Audit
    performed_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    performed_at: Mapped[datetime] = mapped_column(default=datetime.now)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Relationships
    budget_allocation: Mapped["BudgetAllocation"] = relationship()
```

---

## 🔄 Budget Tracking Service

### Core Operations:

```python
class BudgetTrackingService:
    """Service for all budget operations with proper tracking"""
    
    async def reserve_budget(
        self,
        budget_allocation_id: UUID,
        amount: Decimal,
        entity_type: str,
        entity_id: UUID,
        reserved_by: UUID,
        notes: Optional[str] = None
    ) -> BudgetReservation:
        """
        Reserve budget for a pending proposal or cross-util
        
        Steps:
        1. Check if enough available budget
        2. Create BudgetReservation record
        3. Update BudgetAllocation.reserved
        4. Create BudgetTransaction for audit
        """
        
        budget = await self.budget_repo.get_by_id(budget_allocation_id)
        
        # Check availability
        if budget.available < amount:
            raise InsufficientBudgetError(
                f"Insufficient budget. Available: {budget.available}, Requested: {amount}"
            )
        
        # Record state before
        before_reserved = budget.reserved
        before_available = budget.available
        
        # Create reservation
        reservation = BudgetReservation(
            id=uuid4(),
            budget_allocation_id=budget_allocation_id,
            reservation_type="proposal" if entity_type == "CapExProposal" else "cross_util",
            entity_type=entity_type,
            entity_id=entity_id,
            amount=amount,
            status="active",
            reserved_by=reserved_by,
            notes=notes
        )
        
        self.session.add(reservation)
        
        # Update budget allocation
        budget.reserved += amount
        
        # Create audit transaction
        transaction = BudgetTransaction(
            id=uuid4(),
            budget_allocation_id=budget_allocation_id,
            transaction_type="reserve",
            amount=amount,
            before_allocated=budget.allocated,
            after_allocated=budget.allocated,
            before_reserved=before_reserved,
            after_reserved=budget.reserved,
            before_available=before_available,
            after_available=budget.available,
            entity_type=entity_type,
            entity_id=entity_id,
            performed_by=reserved_by,
            notes=f"Reserved {amount} for {entity_type}"
        )
        
        self.session.add(transaction)
        await self.session.flush()
        
        logger.info(
            f"✅ Reserved {amount} from budget {budget_allocation_id}\n"
            f"   Available: {before_available} → {budget.available}"
        )
        
        return reservation
    
    async def release_reservation(
        self,
        reservation_id: UUID,
        released_by: UUID,
        reason: str
    ):
        """Release a budget reservation (proposal rejected)"""
        
        reservation = await self.reservation_repo.get_by_id(reservation_id)
        budget = reservation.budget_allocation
        
        # Record state before
        before_reserved = budget.reserved
        before_available = budget.available
        
        # Update reservation
        reservation.status = "released"
        reservation.released_at = datetime.now()
        reservation.notes = f"{reservation.notes}\nReleased: {reason}"
        
        # Update budget
        budget.reserved -= reservation.amount
        
        # Create audit transaction
        transaction = BudgetTransaction(
            id=uuid4(),
            budget_allocation_id=budget.id,
            transaction_type="release",
            amount=reservation.amount,
            before_allocated=budget.allocated,
            after_allocated=budget.allocated,
            before_reserved=before_reserved,
            after_reserved=budget.reserved,
            before_available=before_available,
            after_available=budget.available,
            entity_type=reservation.entity_type,
            entity_id=reservation.entity_id,
            performed_by=released_by,
            notes=f"Released reservation: {reason}"
        )
        
        self.session.add(transaction)
        await self.session.flush()
        
        logger.info(
            f"✅ Released {reservation.amount} back to budget {budget.id}\n"
            f"   Available: {before_available} → {budget.available}"
        )
    
    async def convert_reservation_to_allocation(
        self,
        reservation_id: UUID,
        approved_by: UUID
    ):
        """Convert reservation to actual allocation (proposal approved)"""
        
        reservation = await self.reservation_repo.get_by_id(reservation_id)
        budget = reservation.budget_allocation
        
        # Record state before
        before_allocated = budget.allocated
        before_reserved = budget.reserved
        before_available = budget.available
        
        # Update reservation
        reservation.status = "converted"
        reservation.released_at = datetime.now()
        
        # Update budget: reserved → allocated
        budget.reserved -= reservation.amount
        budget.allocated += reservation.amount
        
        # Create audit transaction
        transaction = BudgetTransaction(
            id=uuid4(),
            budget_allocation_id=budget.id,
            transaction_type="allocate",
            amount=reservation.amount,
            before_allocated=before_allocated,
            after_allocated=budget.allocated,
            before_reserved=before_reserved,
            after_reserved=budget.reserved,
            before_available=before_available,
            after_available=budget.available,
            entity_type=reservation.entity_type,
            entity_id=reservation.entity_id,
            performed_by=approved_by,
            notes="Converted reservation to allocation (proposal approved)"
        )
        
        self.session.add(transaction)
        await self.session.flush()
        
        logger.info(
            f"✅ Converted {reservation.amount} from reserved to allocated\n"
            f"   Allocated: {before_allocated} → {budget.allocated}\n"
            f"   Reserved: {before_reserved} → {budget.reserved}"
        )
    
    async def transfer_budget(
        self,
        from_budget_id: UUID,
        to_budget_id: UUID,
        amount: Decimal,
        cross_util_request_id: UUID,
        performed_by: UUID
    ):
        """Transfer budget between departments (cross-util)"""
        
        from_budget = await self.budget_repo.get_by_id(from_budget_id)
        to_budget = await self.budget_repo.get_by_id(to_budget_id)
        
        # From budget: allocated → reduced
        from_budget.allocated -= amount
        
        # To budget: allocated → increased (or total if needed)
        # Decision: Should we increase total_budget or allocated?
        # Option A: Increase total_budget (gives recipient more budget)
        # Option B: Increase allocated (tracks it was transferred)
        # Recommendation: Option A for flexibility
        to_budget.total_budget += amount
        
        # Create donor transaction
        donor_txn = BudgetTransaction(
            id=uuid4(),
            budget_allocation_id=from_budget_id,
            transaction_type="transfer_out",
            amount=amount,
            before_allocated=from_budget.allocated + amount,
            after_allocated=from_budget.allocated,
            before_reserved=from_budget.reserved,
            after_reserved=from_budget.reserved,
            before_available=from_budget.available + amount,
            after_available=from_budget.available,
            entity_type="CrossUtilizationRequest",
            entity_id=cross_util_request_id,
            performed_by=performed_by,
            notes=f"Transferred {amount} to another department"
        )
        
        # Create recipient transaction
        recipient_txn = BudgetTransaction(
            id=uuid4(),
            budget_allocation_id=to_budget_id,
            transaction_type="transfer_in",
            amount=amount,
            before_allocated=to_budget.allocated,
            after_allocated=to_budget.allocated,
            before_reserved=to_budget.reserved,
            after_reserved=to_budget.reserved,
            before_available=to_budget.available - amount,
            after_available=to_budget.available,
            entity_type="CrossUtilizationRequest",
            entity_id=cross_util_request_id,
            performed_by=performed_by,
            notes=f"Received {amount} from another department"
        )
        
        self.session.add(donor_txn)
        self.session.add(recipient_txn)
        await self.session.flush()
        
        logger.info(
            f"✅ Transferred {amount}\n"
            f"   From: Budget {from_budget_id} (Available: {from_budget.available})\n"
            f"   To: Budget {to_budget_id} (Available: {to_budget.available})"
        )
```

---

## 📋 Migration Plan

### PR #1: Core Entities
```sql
-- Add to cross_utilization_requests
ALTER TABLE cross_utilization_requests 
  ADD COLUMN total_reserved NUMERIC(15,2) DEFAULT 0.00,
  ADD COLUMN approved_by_initiator_hod UUID REFERENCES users(id),
  ADD COLUMN approved_by_initiator_hod_at TIMESTAMP,
  ADD COLUMN initiator_hod_notes TEXT;

-- Add to cross_utilization_allocations
ALTER TABLE cross_utilization_allocations 
  ADD COLUMN donor_department_id UUID REFERENCES departments(id),
  ADD COLUMN approved_by_donor_hod UUID REFERENCES users(id),
  ADD COLUMN approved_by_donor_hod_at TIMESTAMP,
  ADD COLUMN donor_hod_notes TEXT;

-- Add to budget_allocations
ALTER TABLE budget_allocations 
  ADD COLUMN reserved NUMERIC(15,2) DEFAULT 0.00;
```

### PR #2: Budget Tracking Tables
```sql
-- Create budget_reservations
CREATE TABLE budget_reservations (
    id UUID PRIMARY KEY,
    budget_allocation_id UUID REFERENCES budget_allocations(id),
    reservation_type VARCHAR(50) NOT NULL,
    entity_type VARCHAR(50) NOT NULL,
    entity_id UUID NOT NULL,
    amount NUMERIC(15,2) NOT NULL,
    status VARCHAR(50) DEFAULT 'active',
    reserved_at TIMESTAMP DEFAULT NOW(),
    released_at TIMESTAMP,
    expires_at TIMESTAMP,
    reserved_by UUID REFERENCES users(id),
    notes TEXT
);

CREATE INDEX idx_budget_reservations_budget ON budget_reservations(budget_allocation_id);
CREATE INDEX idx_budget_reservations_entity ON budget_reservations(entity_type, entity_id);
CREATE INDEX idx_budget_reservations_status ON budget_reservations(status);
```

### PR #3: Audit Trail
```sql
-- Create budget_transactions
CREATE TABLE budget_transactions (
    id UUID PRIMARY KEY,
    budget_allocation_id UUID REFERENCES budget_allocations(id),
    transaction_type VARCHAR(50) NOT NULL,
    amount NUMERIC(15,2) NOT NULL,
    before_allocated NUMERIC(15,2),
    after_allocated NUMERIC(15,2),
    before_reserved NUMERIC(15,2),
    after_reserved NUMERIC(15,2),
    before_available NUMERIC(15,2),
    after_available NUMERIC(15,2),
    entity_type VARCHAR(50),
    entity_id UUID,
    performed_by UUID REFERENCES users(id),
    performed_at TIMESTAMP DEFAULT NOW(),
    notes TEXT
);

CREATE INDEX idx_budget_transactions_budget ON budget_transactions(budget_allocation_id);
CREATE INDEX idx_budget_transactions_type ON budget_transactions(transaction_type);
CREATE INDEX idx_budget_transactions_performed_at ON budget_transactions(performed_at DESC);
```

---

## ✅ Next Steps: Small PRs

### PR Sequence:
1. **Entity Updates** (1 hour)
2. **Budget Tracking Service** (2 hours)
3. **Migration Scripts** (30 min)
4. **Tests for Budget Service** (1 hour)
5. **Workflow Integration** (2 hours)
6. **UI Updates** (2 hours)

---

**This gives us a solid foundation! Review this design first before we proceed? ** 🎯

