# CapEx Audit Trail Design - Complete Budget Visibility

**Date:** October 29, 2024  
**Purpose:** Comprehensive audit trail for CapEx tracking entire AOP budget lifecycle  
**Compliance:** SOX, Financial Audits, Budget Governance

---

## 🎯 Requirements

### What We Need to Track:

1. **Proposal Lifecycle**
   - Who created, when, what fields
   - All field changes (before/after)
   - Status transitions
   - Approval decisions

2. **Budget Movements**
   - Reserve → Allocate → Spend flow
   - Cross-departmental transfers
   - AOP project linkages
   - Budget source changes

3. **Cross-Utilization Trail**
   - Who requested, how much
   - Who allocated from which projects
   - Donor HOD approvals/rejections
   - Budget transfer events

4. **Approval Chain**
   - Each approval/rejection with reason
   - Time taken at each level
   - Reassignments
   - Escalations

5. **Financial Compliance**
   - Amount changes (with justification)
   - Budget vs actual tracking
   - Variance analysis
   - Cost breakdown changes

---

## 🗄️ Audit Trail Entities

### 1. CapExAuditLog (Enhanced) - Main Audit Trail

```python
class CapExAuditLog(BaseEntity):
    """
    Comprehensive audit log for all CapEx proposal changes
    Immutable records - NEVER update/delete
    """
    
    __tablename__ = "capex_audit_logs"
    
    # What was changed
    proposal_id: Mapped[UUID] = mapped_column(
        ForeignKey("capex_proposals.id"),
        nullable=False,
        index=True
    )
    
    # Event Classification
    event_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
        comment="Type of event that occurred"
    )
    # Values:
    # - "created": Proposal created
    # - "field_changed": Field value changed
    # - "status_changed": Status transition
    # - "submitted": Submitted for approval
    # - "approved": Approved by someone
    # - "rejected": Rejected by someone
    # - "budget_reserved": Budget reserved
    # - "budget_allocated": Budget allocated
    # - "budget_released": Budget released
    # - "cross_util_created": Cross-util request created
    # - "cross_util_allocated": Cross-util allocation
    # - "cross_util_transferred": Budget transferred
    # - "locked": Proposal locked
    # - "unlocked": Proposal unlocked
    # - "attachment_added": File attached
    # - "attachment_removed": File removed
    
    event_category: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
        comment="Category for grouping"
    )
    # Values: "lifecycle", "budget", "approval", "cross_util", "compliance"
    
    # Who did it
    performed_by: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )
    
    performed_by_role: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        comment="Role at time of action: initiator, hod, spg, finance, ceo"
    )
    
    # When
    performed_at: Mapped[datetime] = mapped_column(
        default=datetime.now,
        nullable=False,
        index=True
    )
    
    # What changed (if field change)
    field_name: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        comment="Name of field that changed"
    )
    
    old_value: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Previous value (JSON for complex types)"
    )
    
    new_value: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="New value (JSON for complex types)"
    )
    
    # Context & Metadata
    context: Mapped[dict] = mapped_column(
        JSONB,
        default=dict,
        comment="Additional context about the event"
    )
    # Example:
    # {
    #   "workflow_step_id": "uuid",
    #   "approval_level": 2,
    #   "budget_source": "aop_project_id",
    #   "cross_util_request_id": "uuid",
    #   "ip_address": "192.168.1.1",
    #   "user_agent": "Mozilla/5.0..."
    # }
    
    # Human-readable description
    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="Human-readable description of what happened"
    )
    # Example: "Amount changed from ₹100L to ₹150L by John Doe (HOD)"
    
    # Notes/Reason
    notes: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Notes or reason provided by user"
    )
    
    # Relationships
    proposal: Mapped["CapExProposal"] = relationship(viewonly=True)
    user: Mapped["User"] = relationship(viewonly=True)
    
    __table_args__ = (
        # Performance indexes
        Index("ix_capex_audit_proposal_time", "proposal_id", "performed_at"),
        Index("ix_capex_audit_event_type", "event_type", "performed_at"),
        Index("ix_capex_audit_category", "event_category", "performed_at"),
        Index("ix_capex_audit_user", "performed_by", "performed_at"),
        
        # Compliance indexes
        Index("ix_capex_audit_budget_events", "proposal_id", "event_category",
              postgresql_where=text("event_category = 'budget'")),
        Index("ix_capex_audit_approval_events", "proposal_id", "event_category",
              postgresql_where=text("event_category = 'approval'")),
    )
```

### 2. CapExBudgetMovement - Budget-Specific Trail

```python
class CapExBudgetMovement(BaseEntity):
    """
    Detailed tracking of budget movements for AOP visibility
    Links proposals, AOP projects, and budget allocations
    """
    
    __tablename__ = "capex_budget_movements"
    
    # What
    proposal_id: Mapped[UUID] = mapped_column(
        ForeignKey("capex_proposals.id"),
        nullable=False,
        index=True
    )
    
    # Movement Type
    movement_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True
    )
    # Values:
    # - "reserve": Budget reserved for proposal
    # - "release": Budget reservation released
    # - "allocate": Budget allocated (proposal approved)
    # - "transfer_out": Budget transferred out (donor)
    # - "transfer_in": Budget transferred in (recipient)
    # - "adjust": Manual adjustment
    # - "spend": Actual spending recorded
    
    # From/To
    from_entity_type: Mapped[Optional[str]] = mapped_column(String(50))
    from_entity_id: Mapped[Optional[UUID]]
    from_entity_name: Mapped[Optional[str]] = mapped_column(String(255))
    
    to_entity_type: Mapped[Optional[str]] = mapped_column(String(50))
    to_entity_id: Mapped[Optional[UUID]]
    to_entity_name: Mapped[Optional[str]] = mapped_column(String(255))
    
    # Amount
    amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 2),
        nullable=False
    )
    
    currency: Mapped[str] = mapped_column(String(10), default="Lacs")
    
    # Budget Allocation Link
    budget_allocation_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("budget_allocations.id"),
        nullable=True
    )
    
    # Before/After State
    before_allocated: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 2))
    after_allocated: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 2))
    before_reserved: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 2))
    after_reserved: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 2))
    before_available: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 2))
    after_available: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 2))
    
    # Cross-Util Context
    cross_util_request_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("cross_utilization_requests.id"),
        nullable=True
    )
    
    cross_util_allocation_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("cross_utilization_allocations.id"),
        nullable=True
    )
    
    # Fiscal Year
    fiscal_year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    
    # Who & When
    performed_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    performed_at: Mapped[datetime] = mapped_column(default=datetime.now, index=True)
    
    # Reason & Context
    reason: Mapped[Optional[str]] = mapped_column(Text)
    context: Mapped[dict] = mapped_column(JSONB, default=dict)
    
    # Relationships
    proposal: Mapped["CapExProposal"] = relationship(viewonly=True)
    budget_allocation: Mapped[Optional["BudgetAllocation"]] = relationship(viewonly=True)
    
    __table_args__ = (
        # AOP-level tracking indexes
        Index("ix_capex_budget_fiscal", "fiscal_year", "performed_at"),
        Index("ix_capex_budget_allocation", "budget_allocation_id", "performed_at"),
        Index("ix_capex_budget_cross_util", "cross_util_request_id", "performed_at"),
        Index("ix_capex_budget_movement_type", "movement_type", "fiscal_year"),
    )
```

### 3. CapExApprovalHistory (Enhanced)

```python
class CapExApprovalHistory(BaseEntity):
    """
    Detailed approval decision tracking
    """
    
    __tablename__ = "capex_approval_history"
    
    # What
    proposal_id: Mapped[UUID] = mapped_column(
        ForeignKey("capex_proposals.id"),
        nullable=False,
        index=True
    )
    
    # Workflow Context
    workflow_step_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("workflow_steps.id"),
        nullable=True
    )
    
    step_name: Mapped[str] = mapped_column(String(255))
    approval_level: Mapped[int] = mapped_column(Integer, comment="1, 2, 3...")
    
    # Decision
    decision: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        comment="approved, rejected, returned, escalated"
    )
    
    # Who
    decided_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    decided_by_role: Mapped[str] = mapped_column(String(50), comment="HOD, VP, CEO, etc")
    decided_at: Mapped[datetime] = mapped_column(default=datetime.now, index=True)
    
    # Time Metrics
    assigned_at: Mapped[Optional[datetime]]
    time_taken_minutes: Mapped[Optional[int]] = mapped_column(
        Integer,
        comment="Time taken to decide in minutes"
    )
    
    # Decision Details
    notes: Mapped[Optional[str]] = mapped_column(Text)
    conditions: Mapped[Optional[str]] = mapped_column(
        Text,
        comment="Conditions attached to approval"
    )
    
    # Amount Context (if amount-based approval)
    proposal_amount_at_time: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 2))
    threshold_min: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 2))
    threshold_max: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 2))
    
    # Metadata
    context: Mapped[dict] = mapped_column(JSONB, default=dict)
    
    __table_args__ = (
        Index("ix_capex_approval_proposal_time", "proposal_id", "decided_at"),
        Index("ix_capex_approval_decision", "decision", "decided_at"),
        Index("ix_capex_approval_role", "decided_by_role", "decided_at"),
    )
```

### 4. CapExCrossUtilHistory - Cross-Util Specific

```python
class CapExCrossUtilHistory(BaseEntity):
    """
    Track complete cross-utilization history
    Links proposals, requests, allocations, approvals
    """
    
    __tablename__ = "capex_cross_util_history"
    
    # What
    proposal_id: Mapped[UUID] = mapped_column(ForeignKey("capex_proposals.id"))
    cross_util_request_id: Mapped[UUID] = mapped_column(
        ForeignKey("cross_utilization_requests.id")
    )
    
    # Event
    event_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True
    )
    # Values:
    # - "request_created": Cross-util request initiated
    # - "initiator_hod_approved": Initiator's HOD approved
    # - "initiator_hod_rejected": Initiator's HOD rejected
    # - "spg_allocated": SPG selected donor projects
    # - "donor_hod_approved": Donor HOD approved transfer
    # - "donor_hod_rejected": Donor HOD rejected transfer
    # - "senior_approved": Senior leadership approved
    # - "senior_rejected": Senior leadership rejected
    # - "budget_transferred": Budget actually transferred
    # - "completed": Cross-util completed
    
    # Who
    performed_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    performed_by_role: Mapped[str] = mapped_column(String(50))
    performed_at: Mapped[datetime] = mapped_column(default=datetime.now, index=True)
    
    # Details
    allocation_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("cross_utilization_allocations.id"),
        nullable=True
    )
    
    donor_department_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("departments.id"),
        nullable=True
    )
    
    amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 2))
    
    # Context
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    
    __table_args__ = (
        Index("ix_capex_cross_util_hist_request", "cross_util_request_id", "performed_at"),
        Index("ix_capex_cross_util_hist_event", "event_type", "performed_at"),
        Index("ix_capex_cross_util_hist_donor", "donor_department_id", "performed_at"),
    )
```

---

## 🔧 Audit Service

```python
class CapExAuditService:
    """Service for comprehensive CapEx audit logging"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def log_proposal_created(
        self,
        proposal: CapExProposal,
        created_by: UUID
    ):
        """Log proposal creation"""
        
        audit = CapExAuditLog(
            id=uuid4(),
            proposal_id=proposal.id,
            event_type="created",
            event_category="lifecycle",
            performed_by=created_by,
            performed_by_role="initiator",
            description=f"Proposal '{proposal.name}' created with amount ₹{proposal.amount}L",
            context={
                "proposal_no": proposal.proposal_no,
                "department_id": str(proposal.department_id),
                "amount": float(proposal.amount),
                "category": proposal.category,
                "cross_util_type": proposal.cross_util_type
            }
        )
        
        self.session.add(audit)
    
    async def log_field_change(
        self,
        proposal_id: UUID,
        field_name: str,
        old_value: Any,
        new_value: Any,
        changed_by: UUID,
        reason: Optional[str] = None
    ):
        """Log field value change"""
        
        # Convert complex objects to JSON
        old_str = json.dumps(old_value) if isinstance(old_value, (dict, list)) else str(old_value)
        new_str = json.dumps(new_value) if isinstance(new_value, (dict, list)) else str(new_value)
        
        audit = CapExAuditLog(
            id=uuid4(),
            proposal_id=proposal_id,
            event_type="field_changed",
            event_category="lifecycle",
            performed_by=changed_by,
            field_name=field_name,
            old_value=old_str,
            new_value=new_str,
            description=f"Field '{field_name}' changed from '{old_value}' to '{new_value}'",
            notes=reason,
            context={"field_type": type(new_value).__name__}
        )
        
        self.session.add(audit)
    
    async def log_budget_movement(
        self,
        proposal_id: UUID,
        movement_type: str,
        amount: Decimal,
        budget_allocation: BudgetAllocation,
        performed_by: UUID,
        reason: Optional[str] = None,
        **kwargs
    ):
        """Log budget movement"""
        
        movement = CapExBudgetMovement(
            id=uuid4(),
            proposal_id=proposal_id,
            movement_type=movement_type,
            amount=amount,
            currency="Lacs",
            budget_allocation_id=budget_allocation.id,
            fiscal_year=budget_allocation.fiscal_year,
            before_allocated=budget_allocation.allocated_amount,
            before_reserved=getattr(budget_allocation, 'reserved', Decimal('0')),
            before_available=budget_allocation.available_budget,
            performed_by=performed_by,
            reason=reason,
            context=kwargs
        )
        
        self.session.add(movement)
        
        # Also log in main audit
        audit = CapExAuditLog(
            id=uuid4(),
            proposal_id=proposal_id,
            event_type=f"budget_{movement_type}",
            event_category="budget",
            performed_by=performed_by,
            description=f"Budget {movement_type}: ₹{amount}L",
            context={
                "budget_allocation_id": str(budget_allocation.id),
                "fiscal_year": budget_allocation.fiscal_year,
                **kwargs
            },
            notes=reason
        )
        
        self.session.add(audit)
        
        await self.session.flush()
    
    async def log_cross_util_event(
        self,
        proposal_id: UUID,
        request_id: UUID,
        event_type: str,
        performed_by: UUID,
        performed_by_role: str,
        **kwargs
    ):
        """Log cross-utilization event"""
        
        hist = CapExCrossUtilHistory(
            id=uuid4(),
            proposal_id=proposal_id,
            cross_util_request_id=request_id,
            event_type=event_type,
            performed_by=performed_by,
            performed_by_role=performed_by_role,
            details=kwargs
        )
        
        self.session.add(hist)
        
        # Also log in main audit
        audit = CapExAuditLog(
            id=uuid4(),
            proposal_id=proposal_id,
            event_type=event_type,
            event_category="cross_util",
            performed_by=performed_by,
            performed_by_role=performed_by_role,
            description=f"Cross-util: {event_type.replace('_', ' ').title()}",
            context={
                "cross_util_request_id": str(request_id),
                **kwargs
            }
        )
        
        self.session.add(audit)
        
        await self.session.flush()
    
    async def get_proposal_timeline(
        self,
        proposal_id: UUID
    ) -> List[dict]:
        """Get complete timeline for a proposal"""
        
        stmt = select(CapExAuditLog).where(
            CapExAuditLog.proposal_id == proposal_id
        ).order_by(CapExAuditLog.performed_at)
        
        result = await self.session.execute(stmt)
        logs = result.scalars().all()
        
        return [
            {
                "event_type": log.event_type,
                "category": log.event_category,
                "performed_by": log.performed_by,
                "performed_at": log.performed_at,
                "description": log.description,
                "details": {
                    "field_name": log.field_name,
                    "old_value": log.old_value,
                    "new_value": log.new_value,
                    "notes": log.notes,
                    "context": log.context
                }
            }
            for log in logs
        ]
    
    async def get_budget_trail(
        self,
        proposal_id: UUID
    ) -> List[dict]:
        """Get complete budget movement trail"""
        
        stmt = select(CapExBudgetMovement).where(
            CapExBudgetMovement.proposal_id == proposal_id
        ).order_by(CapExBudgetMovement.performed_at)
        
        result = await self.session.execute(stmt)
        movements = result.scalars().all()
        
        return [
            {
                "movement_type": m.movement_type,
                "amount": float(m.amount),
                "from": {
                    "type": m.from_entity_type,
                    "name": m.from_entity_name
                },
                "to": {
                    "type": m.to_entity_type,
                    "name": m.to_entity_name
                },
                "budget_state": {
                    "before": {
                        "allocated": float(m.before_allocated or 0),
                        "reserved": float(m.before_reserved or 0),
                        "available": float(m.before_available or 0)
                    },
                    "after": {
                        "allocated": float(m.after_allocated or 0),
                        "reserved": float(m.after_reserved or 0),
                        "available": float(m.after_available or 0)
                    }
                },
                "performed_at": m.performed_at,
                "reason": m.reason
            }
            for m in movements
        ]
    
    async def get_aop_budget_summary(
        self,
        fiscal_year: int,
        department_id: Optional[UUID] = None
    ) -> dict:
        """Get AOP-level budget summary from audit trail"""
        
        # Query all budget movements for fiscal year
        stmt = select(CapExBudgetMovement).where(
            CapExBudgetMovement.fiscal_year == fiscal_year
        )
        
        if department_id:
            stmt = stmt.join(CapExProposal).where(
                CapExProposal.department_id == department_id
            )
        
        result = await self.session.execute(stmt)
        movements = result.scalars().all()
        
        # Aggregate statistics
        summary = {
            "fiscal_year": fiscal_year,
            "total_reserved": sum(
                m.amount for m in movements if m.movement_type == "reserve"
            ),
            "total_allocated": sum(
                m.amount for m in movements if m.movement_type == "allocate"
            ),
            "total_transferred_out": sum(
                m.amount for m in movements if m.movement_type == "transfer_out"
            ),
            "total_transferred_in": sum(
                m.amount for m in movements if m.movement_type == "transfer_in"
            ),
            "movement_count": len(movements),
            "by_month": {}  # Group by month
        }
        
        return summary
```

---

## 📊 Reporting Queries

### 1. Proposal Complete History:
```sql
SELECT 
    cal.performed_at,
    cal.event_type,
    cal.event_category,
    u.name as performed_by_name,
    cal.description,
    cal.field_name,
    cal.old_value,
    cal.new_value,
    cal.notes
FROM capex_audit_logs cal
JOIN users u ON cal.performed_by = u.id
WHERE cal.proposal_id = :proposal_id
ORDER BY cal.performed_at;
```

### 2. AOP Budget Trail:
```sql
SELECT 
    cbm.performed_at,
    cbm.movement_type,
    cbm.amount,
    cbm.from_entity_name,
    cbm.to_entity_name,
    cbm.before_available,
    cbm.after_available,
    p.proposal_no,
    p.name as proposal_name
FROM capex_budget_movements cbm
JOIN capex_proposals p ON cbm.proposal_id = p.id
WHERE cbm.fiscal_year = :fiscal_year
  AND cbm.budget_allocation_id = :budget_allocation_id
ORDER BY cbm.performed_at;
```

### 3. Cross-Util Complete Flow:
```sql
SELECT 
    ccuh.performed_at,
    ccuh.event_type,
    u.name as performed_by_name,
    ccuh.performed_by_role,
    ccuh.amount,
    d.name as donor_department,
    ccuh.notes
FROM capex_cross_util_history ccuh
JOIN users u ON ccuh.performed_by = u.id
LEFT JOIN departments d ON ccuh.donor_department_id = d.id
WHERE ccuh.cross_util_request_id = :request_id
ORDER BY ccuh.performed_at;
```

---

## 🎨 UI - Audit Trail Viewer

```typescript
<ProposalAuditTrail proposalId={proposalId}>
  <Tabs>
    <TabsList>
      <TabsTrigger value="timeline">Complete Timeline</TabsTrigger>
      <TabsTrigger value="budget">Budget Movements</TabsTrigger>
      <TabsTrigger value="approvals">Approval History</TabsTrigger>
      <TabsTrigger value="cross_util">Cross-Utilization</TabsTrigger>
    </TabsList>
    
    <TabsContent value="timeline">
      <Timeline>
        {auditLogs.map(log => (
          <TimelineItem key={log.id}>
            <Badge>{log.event_category}</Badge>
            <Time>{log.performed_at}</Time>
            <User>{log.performed_by_name} ({log.performed_by_role})</User>
            <Description>{log.description}</Description>
            
            {log.field_name && (
              <FieldChange>
                <Label>{log.field_name}</Label>
                <ValueChange>
                  <Old>{log.old_value}</Old>
                  <Arrow>→</Arrow>
                  <New>{log.new_value}</New>
                </ValueChange>
              </FieldChange>
            )}
            
            {log.notes && (
              <Notes>{log.notes}</Notes>
            )}
          </TimelineItem>
        ))}
      </Timeline>
    </TabsContent>
    
    <TabsContent value="budget">
      <BudgetMovementTrail>
        {budgetMovements.map(movement => (
          <MovementCard key={movement.id}>
            <Header>
              <Badge variant={getBadgeVariant(movement.movement_type)}>
                {movement.movement_type}
              </Badge>
              <Amount>₹{movement.amount}L</Amount>
            </Header>
            
            <Flow>
              <Source>{movement.from_entity_name}</Source>
              <Arrow>→</Arrow>
              <Target>{movement.to_entity_name}</Target>
            </Flow>
            
            <StateComparison>
              <Before>
                <Label>Before</Label>
                <Values>
                  Allocated: {movement.before_allocated}L
                  Reserved: {movement.before_reserved}L
                  Available: {movement.before_available}L
                </Values>
              </Before>
              
              <After>
                <Label>After</Label>
                <Values>
                  Allocated: {movement.after_allocated}L
                  Reserved: {movement.after_reserved}L
                  Available: {movement.after_available}L
                </Values>
              </After>
            </StateComparison>
            
            {movement.reason && (
              <Reason>{movement.reason}</Reason>
            )}
          </MovementCard>
        ))}
      </BudgetMovementTrail>
    </TabsContent>
  </Tabs>
</ProposalAuditTrail>
```

---

## ✅ Implementation Plan

### PR #4: Audit Trail Entities (3 hours)
- Create CapExAuditLog (enhanced)
- Create CapExBudgetMovement
- Create CapExCrossUtilHistory  
- Enhance CapExApprovalHistory

### PR #5: Audit Service (2 hours)
- Implement CapExAuditService
- Integrate with ProposalService
- Integrate with BudgetTrackingService
- Integrate with CrossUtilizationService

### PR #6: Audit UI (2 hours)
- Audit trail viewer component
- Budget movement visualization
- Export to Excel/PDF for auditors

---

## 🎯 Key Benefits

1. ✅ **Complete Visibility:** Every change tracked
2. ✅ **AOP Budget Tracking:** Full lifecycle from allocation to spend
3. ✅ **Cross-Util Trail:** Complete donor/recipient flow
4. ✅ **Compliance Ready:** SOX, financial audits
5. ✅ **Immutable:** Audit records never modified
6. ✅ **Performance:** Indexed for fast queries
7. ✅ **Reporting:** Pre-built queries for common reports

---

**This gives you complete budget visibility across the entire AOP!** ✅

