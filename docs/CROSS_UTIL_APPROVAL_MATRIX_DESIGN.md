# Cross-Utilization: Approval Matrix Integration

**Purpose:** Define how Approval Matrix governs cross-utilization approvals  
**Key Concept:** Two separate approval chains from ONE approval matrix

---

## 🎯 The Challenge

Cross-utilization has **TWO approval needs:**

1. **Cross-Util Approval Chain** (based on shortfall amount)
   - Who approves the budget reallocation?
   
2. **Proposal Approval Chain** (based on total proposal amount)
   - Who approves the actual expenditure?

**Both should come from the SAME Approval Matrix, just checked against different amounts!**

---

## 📊 Current Approval Matrix Schema

### Existing Entities:

```python
class ApprovalMatrix(BaseEntity):
    """Approval matrix configuration per department"""
    
    __tablename__ = "approval_matrices"
    
    id: Mapped[UUID]
    account_id: Mapped[UUID]
    workspace_id: Mapped[UUID]
    department_id: Mapped[UUID]
    playbook_id: Mapped[UUID]
    name: Mapped[str]
    is_active: Mapped[bool]
    
    # Relationships
    levels: Mapped[List["ApprovalMatrixLevel"]] = relationship(
        back_populates="matrix",
        cascade="all, delete-orphan",
        order_by="ApprovalMatrixLevel.level_order"
    )


class ApprovalMatrixLevel(BaseEntity):
    """Individual approval level in the matrix"""
    
    __tablename__ = "approval_matrix_levels"
    
    id: Mapped[UUID]
    matrix_id: Mapped[UUID] = mapped_column(ForeignKey("approval_matrices.id"))
    
    level_order: Mapped[int]  # 1, 2, 3, 4...
    business_role_code: Mapped[str]  # "HOD", "VP", "EVP", "DEPUTY_CEO", "CEO"
    
    # Amount thresholds
    min_amount: Mapped[Optional[Decimal]]  # Minimum amount for this level
    max_amount: Mapped[Optional[Decimal]]  # Maximum amount for this level
    
    # If NULL/NULL → Always required regardless of amount
    # If 0/10L → Required for proposals 0-10L
    # If 10L/NULL → Required for proposals > 10L
    
    is_required: Mapped[bool] = mapped_column(default=True)
    
    # Relationships
    matrix: Mapped["ApprovalMatrix"] = relationship(back_populates="levels")
```

---

## 🆕 Enhanced Approval Matrix for Cross-Util

### Option A: Add Cross-Util Flag (Recommended) ✅

```python
class ApprovalMatrixLevel(BaseEntity):
    """Enhanced with cross-util configuration"""
    
    # ... existing fields ...
    
    # NEW: Apply to which approval type
    applies_to: Mapped[str] = mapped_column(
        String(50),
        default="both",
        comment="Which approvals this level applies to"
    )
    # Values:
    # - "both": Apply to both proposal and cross-util (default)
    # - "proposal_only": Only for proposal approvals
    # - "cross_util_only": Only for cross-util approvals
    
    # NEW: Different thresholds for cross-util (optional)
    cross_util_min_amount: Mapped[Optional[Decimal]] = mapped_column(nullable=True)
    cross_util_max_amount: Mapped[Optional[Decimal]] = mapped_column(nullable=True)
    # If NULL: Use same min_amount/max_amount for cross-util
    # If set: Use different thresholds for cross-util
```

### Example Configuration:

```python
# Department: Sales
# Approval Matrix Levels:

Level 1: HOD
- min_amount: 0
- max_amount: NULL (always required)
- applies_to: "both"
→ HOD approves all proposals AND all cross-utils

Level 2: VP
- min_amount: 5L
- max_amount: NULL
- applies_to: "both"
→ VP approves proposals > 5L AND cross-utils > 5L

Level 3: EVP
- min_amount: 10L
- max_amount: NULL
- applies_to: "proposal_only"
→ EVP approves proposals > 10L only (NOT cross-utils)

Level 4: EVP (cross-util specific)
- min_amount: 15L
- max_amount: NULL
- applies_to: "cross_util_only"
- cross_util_min_amount: 10L
→ EVP approves cross-utils > 10L (different threshold!)

Level 5: CEO
- min_amount: 20L
- max_amount: NULL
- applies_to: "both"
→ CEO approves proposals > 20L AND cross-utils > 20L
```

---

## 🔍 Query Logic

### Get Approval Chain for Amount:

```python
class ApprovalMatrixService:
    
    async def get_approval_chain_for_amount(
        self,
        department_id: UUID,
        amount: Decimal,
        approval_type: str = "proposal"  # "proposal" or "cross_util"
    ) -> List[ApprovalMatrixLevel]:
        """
        Get approval chain for given amount and type
        
        Args:
            department_id: Department ID
            amount: Amount to check
            approval_type: "proposal" or "cross_util"
        
        Returns:
            List of approval levels required, in order
        """
        
        # Get active approval matrix for department
        matrix = await self._get_active_matrix(department_id)
        
        if not matrix:
            raise ApprovalMatrixNotFoundException(
                f"No active approval matrix for department {department_id}"
            )
        
        # Filter levels based on amount and type
        required_levels = []
        
        for level in matrix.levels:
            # Check if this level applies to the approval type
            if level.applies_to == "proposal_only" and approval_type == "cross_util":
                continue  # Skip this level for cross-util
            
            if level.applies_to == "cross_util_only" and approval_type == "proposal":
                continue  # Skip this level for proposals
            
            # Determine which thresholds to use
            if approval_type == "cross_util" and level.cross_util_min_amount is not None:
                # Use cross-util specific thresholds
                min_amt = level.cross_util_min_amount
                max_amt = level.cross_util_max_amount
            else:
                # Use standard thresholds
                min_amt = level.min_amount or Decimal("0")
                max_amt = level.max_amount
            
            # Check if amount falls in this level's range
            if min_amt <= amount:
                if max_amt is None or amount <= max_amt:
                    required_levels.append(level)
        
        # Sort by level_order
        required_levels.sort(key=lambda l: l.level_order)
        
        logger.info(
            f"Approval chain for {approval_type} amount {amount}L:\n"
            f"  Required levels: {[l.business_role_code for l in required_levels]}"
        )
        
        return required_levels
```

---

## 📊 Example: Dual Approval Chain

### Scenario:
```
Department: Sales
Proposal: 200L (total)
Shortfall: 50L (cross-util needed)
```

### Approval Matrix Configuration:
```sql
-- Sales Department Approval Matrix

-- Level 1: HOD (always)
INSERT INTO approval_matrix_levels VALUES (
    id: uuid1,
    level_order: 1,
    business_role_code: 'HOD',
    min_amount: 0,
    max_amount: NULL,
    applies_to: 'both'
);

-- Level 2: Finance (always)
INSERT INTO approval_matrix_levels VALUES (
    id: uuid2,
    level_order: 2,
    business_role_code: 'FINANCE',
    min_amount: 0,
    max_amount: NULL,
    applies_to: 'proposal_only'  -- Only for proposals, not cross-util
);

-- Level 3: VP (> 5L)
INSERT INTO approval_matrix_levels VALUES (
    id: uuid3,
    level_order: 3,
    business_role_code: 'VP',
    min_amount: 50000,  -- 5L
    max_amount: NULL,
    applies_to: 'both'
);

-- Level 4: EVP (> 10L)
INSERT INTO approval_matrix_levels VALUES (
    id: uuid4,
    level_order: 4,
    business_role_code: 'EVP',
    min_amount: 100000,  -- 10L
    max_amount: NULL,
    applies_to: 'both'
);

-- Level 5: Deputy CEO (> 15L)
INSERT INTO approval_matrix_levels VALUES (
    id: uuid5,
    level_order: 5,
    business_role_code: 'DEPUTY_CEO',
    min_amount: 150000,  -- 15L
    max_amount: NULL,
    applies_to: 'both'
);

-- Level 6: CEO (> 20L)
INSERT INTO approval_matrix_levels VALUES (
    id: uuid6,
    level_order: 6,
    business_role_code: 'CEO',
    min_amount: 200000,  -- 20L
    max_amount: NULL,
    applies_to: 'both'
);
```

### Query 1: Cross-Util Approval Chain (50L)

```python
cross_util_chain = await approval_matrix_service.get_approval_chain_for_amount(
    department_id=sales_dept_id,
    amount=Decimal("50"),  # 50L shortfall
    approval_type="cross_util"
)

# Returns:
# [
#   ApprovalMatrixLevel(level=1, role="HOD"),        # Always
#   # FINANCE skipped (proposal_only)
#   ApprovalMatrixLevel(level=3, role="VP"),         # 50L > 5L
#   ApprovalMatrixLevel(level=4, role="EVP"),        # 50L > 10L
#   ApprovalMatrixLevel(level=5, role="DEPUTY_CEO"), # 50L > 15L
#   ApprovalMatrixLevel(level=6, role="CEO"),        # 50L > 20L
# ]
```

### Query 2: Proposal Approval Chain (200L)

```python
proposal_chain = await approval_matrix_service.get_approval_chain_for_amount(
    department_id=sales_dept_id,
    amount=Decimal("200"),  # 200L total proposal
    approval_type="proposal"
)

# Returns:
# [
#   ApprovalMatrixLevel(level=1, role="HOD"),        # Always
#   ApprovalMatrixLevel(level=2, role="FINANCE"),    # Always for proposals
#   ApprovalMatrixLevel(level=3, role="VP"),         # 200L > 5L
#   ApprovalMatrixLevel(level=4, role="EVP"),        # 200L > 10L
#   ApprovalMatrixLevel(level=5, role="DEPUTY_CEO"), # 200L > 15L
#   ApprovalMatrixLevel(level=6, role="CEO"),        # 200L > 20L
# ]
```

### Final Workflow:

```
Cross-Util Phase (50L):
1. ✓ Initiator submits
2. ⏳ Initiator HOD approves cross-util request
3. ⏸️ SPG allocates sources
4. ⏸️ [Dynamic] Donor HODs approve transfers
5. ⏸️ VP approves cross-util (50L)
6. ⏸️ EVP approves cross-util (50L)
7. ⏸️ Deputy CEO approves cross-util (50L)
8. ⏸️ CEO approves cross-util (50L)

Main Proposal Phase (200L):
9. ⏸️ Sales HOD approves proposal
10. ⏸️ Finance reviews proposal
11. ⏸️ VP approves proposal (200L)
12. ⏸️ EVP approves proposal (200L)
13. ⏸️ Deputy CEO approves proposal (200L)
14. ⏸️ CEO approves proposal (200L)

Note: HOD, VP, EVP, Deputy CEO, CEO all appear TWICE
      (once for cross-util, once for proposal)
```

---

## 🎨 UI: Approval Matrix Configuration

### Admin Screen:

```typescript
// ApprovalMatrixConfig.tsx

<Card>
  <CardHeader>
    <CardTitle>Approval Matrix: Sales Department</CardTitle>
  </CardHeader>
  
  <CardContent>
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Level</TableHead>
          <TableHead>Role</TableHead>
          <TableHead>Min Amount</TableHead>
          <TableHead>Max Amount</TableHead>
          <TableHead>Applies To</TableHead>
          <TableHead>Cross-Util Min</TableHead>
          <TableHead>Actions</TableHead>
        </TableRow>
      </TableHeader>
      
      <TableBody>
        <TableRow>
          <TableCell>1</TableCell>
          <TableCell>HOD</TableCell>
          <TableCell>0</TableCell>
          <TableCell>-</TableCell>
          <TableCell>
            <Badge>Both</Badge>
          </TableCell>
          <TableCell>-</TableCell>
          <TableCell>
            <Button size="sm" variant="ghost">Edit</Button>
          </TableCell>
        </TableRow>
        
        <TableRow>
          <TableCell>2</TableCell>
          <TableCell>Finance</TableCell>
          <TableCell>0</TableCell>
          <TableCell>-</TableCell>
          <TableCell>
            <Badge variant="outline">Proposal Only</Badge>
          </TableCell>
          <TableCell>-</TableCell>
          <TableCell>
            <Button size="sm" variant="ghost">Edit</Button>
          </TableCell>
        </TableRow>
        
        <TableRow>
          <TableCell>3</TableCell>
          <TableCell>VP</TableCell>
          <TableCell>5L</TableCell>
          <TableCell>-</TableCell>
          <TableCell>
            <Badge>Both</Badge>
          </TableCell>
          <TableCell>-</TableCell>
          <TableCell>
            <Button size="sm" variant="ghost">Edit</Button>
          </TableCell>
        </TableRow>
        
        <TableRow className="bg-amber-50">
          <TableCell>4</TableCell>
          <TableCell>EVP</TableCell>
          <TableCell>10L</TableCell>
          <TableCell>-</TableCell>
          <TableCell>
            <Badge>Both</Badge>
          </TableCell>
          <TableCell>
            <Input 
              type="number" 
              defaultValue="8" 
              className="w-20"
            />
            <span className="text-xs text-gray-500 ml-2">
              (Different threshold for cross-util)
            </span>
          </TableCell>
          <TableCell>
            <Button size="sm" variant="ghost">Edit</Button>
          </TableCell>
        </TableRow>
      </TableBody>
    </Table>
    
    <div className="mt-4 p-4 bg-blue-50 rounded">
      <h4 className="font-semibold text-sm mb-2">Preview:</h4>
      <div className="grid grid-cols-2 gap-4 text-sm">
        <div>
          <p className="font-medium">Proposal 50L:</p>
          <p className="text-gray-600">HOD → Finance → VP → EVP → Deputy CEO → CEO</p>
        </div>
        <div>
          <p className="font-medium">Cross-Util 50L:</p>
          <p className="text-gray-600">HOD → VP → EVP → Deputy CEO → CEO</p>
          <p className="text-xs text-amber-600">(Finance skipped for cross-util)</p>
        </div>
      </div>
    </div>
  </CardContent>
</Card>
```

---

## 🔄 Workflow Resolution Integration

### Updated Service:

```python
class WorkflowResolutionService:
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.approval_matrix_service = ApprovalMatrixService(session)
    
    async def generate_workflow_for_proposal(
        self,
        proposal: Proposal,
        cross_util_request_id: Optional[UUID] = None
    ):
        """Generate complete workflow with dual approval chains"""
        
        steps = []
        sequence = 1
        
        # Step 0: Initiator submits (auto-complete)
        steps.append({
            "id": "initiator_submit",
            "step_id": "initiator_submit",
            "name": "Initiator: Submit Proposal",
            "type": "system",
            "sequence": sequence,
            "status": "completed",
            "auto_completed": True,
            "completed_at": datetime.now()
        })
        sequence += 1
        
        if proposal.needs_cross_util and proposal.cross_util_type == "external":
            
            # Step 1: Initiator HOD approves cross-util request
            steps.append({
                "id": "initiator_hod_cross_util",
                "step_id": "initiator_hod_cross_util",
                "name": "Initiator HOD: Approve Cross-Utilization Request",
                "type": "approval",
                "sequence": sequence,
                "status": "in_progress",
                "business_role_code": "HOD",
                "is_cross_util_step": True,
                "metadata": {
                    "approval_type": "cross_util_initiation"
                }
            })
            sequence += 1
            
            # Step 2: SPG allocates
            steps.append({
                "id": "cross_util_spg",
                "step_id": "cross_util_spg",
                "name": "SPG: Allocate Budget Sources",
                "type": "approval",
                "sequence": sequence,
                "status": "pending",
                "business_role_code": "SPG",
                "is_cross_util_step": True
            })
            sequence += 1
            
            # Step 3: Placeholder for donor HODs + cross-util senior
            steps.append({
                "id": "cross_util_dynamic_placeholder",
                "step_id": "cross_util_dynamic_placeholder",
                "name": "Pending: Donor & Senior Approvals",
                "type": "placeholder",
                "sequence": sequence,
                "status": "not_started",
                "is_placeholder": True
            })
            sequence += 1
            
            # After placeholder, add main proposal approval chain
            # Use approval_type="proposal" to get proposal-specific chain
            
        # Get main approval chain from approval matrix
        proposal_chain = await self.approval_matrix_service.get_approval_chain_for_amount(
            department_id=proposal.department_id,
            amount=proposal.amount,
            approval_type="proposal"
        )
        
        for level in proposal_chain:
            steps.append({
                "id": f"approval_{level.level_order}",
                "step_id": f"approval_{level.business_role_code}_{level.level_order}",
                "name": f"{level.business_role_code}: Approve Proposal",
                "type": "approval",
                "sequence": sequence,
                "status": "pending",
                "business_role_code": level.business_role_code,
                "level_order": level.level_order,
                "amount": float(proposal.amount),
                "is_cross_util_step": False
            })
            sequence += 1
        
        return {"steps": steps}
    
    async def inject_dynamic_cross_util_steps(
        self,
        workflow_id: UUID,
        cross_util_request: CrossUtilizationRequest,
        donor_departments: List[UUID]
    ):
        """
        Replace placeholder with real steps after SPG allocation
        Called by CrossUtilizationService after SPG completes
        """
        
        workflow = await self._get_workflow(workflow_id)
        placeholder = self._find_placeholder(workflow)
        
        if not placeholder:
            logger.warning("No placeholder found")
            return
        
        start_sequence = placeholder.sequence
        await self.session.delete(placeholder)
        
        dynamic_steps = []
        sequence = start_sequence
        
        # 1. Add donor HOD steps
        for dept_id in donor_departments:
            # ... create donor HOD step ...
            sequence += 1
        
        # 2. Add cross-util senior approval steps from approval matrix
        cross_util_chain = await self.approval_matrix_service.get_approval_chain_for_amount(
            department_id=cross_util_request.requesting_entity_id,
            amount=cross_util_request.requested_amount,
            approval_type="cross_util"  # ← Key: Use cross_util type!
        )
        
        logger.info(
            f"Cross-util senior approvals ({cross_util_request.requested_amount}L):\n"
            f"  Required: {[l.business_role_code for l in cross_util_chain]}"
        )
        
        for level in cross_util_chain:
            step = WorkflowStep(
                id=uuid4(),
                workflow_id=workflow_id,
                step_id=f"cross_util_senior_{level.business_role_code}_{level.level_order}",
                step_name=f"{level.business_role_code}: Approve Cross-Utilization",
                step_type="approval",
                sequence=sequence,
                status="pending",
                context={
                    "metadata": {
                        "is_cross_util_senior_approval": True,
                        "business_role_code": level.business_role_code,
                        "level_order": level.level_order,
                        "amount": float(cross_util_request.requested_amount),
                        "approval_type": "cross_util"
                    }
                }
            )
            
            dynamic_steps.append(step)
            self.session.add(step)
            sequence += 1
        
        # 3. Renumber subsequent steps
        offset = len(dynamic_steps)
        subsequent = [s for s in workflow.steps if s.sequence > start_sequence]
        for step in subsequent:
            step.sequence += offset
        
        await self.session.flush()
        
        logger.info(f"✅ Injected {len(dynamic_steps)} dynamic steps")
```

---

## 📋 Migration for Approval Matrix

### Add new fields:

```sql
-- Add to approval_matrix_levels
ALTER TABLE approval_matrix_levels 
  ADD COLUMN applies_to VARCHAR(50) DEFAULT 'both',
  ADD COLUMN cross_util_min_amount NUMERIC(15,2),
  ADD COLUMN cross_util_max_amount NUMERIC(15,2);

-- Add check constraint
ALTER TABLE approval_matrix_levels 
  ADD CONSTRAINT chk_applies_to 
  CHECK (applies_to IN ('both', 'proposal_only', 'cross_util_only'));

-- Add index
CREATE INDEX idx_approval_matrix_levels_applies_to 
  ON approval_matrix_levels(applies_to);
```

---

## ✅ Benefits of This Approach

### 1. **Single Source of Truth** ✅
```
One approval matrix configuration per department
Configure once, applies to both proposal and cross-util
```

### 2. **Flexibility** ✅
```
Can have different thresholds for cross-util if needed
Can skip certain approvers for cross-util (e.g., Finance)
Can require extra approvers for cross-util only
```

### 3. **Maintainability** ✅
```
Update matrix once → affects both flows
No duplication of approval rules
Clear configuration UI
```

### 4. **Auditability** ✅
```
Clear which matrix version was used
Approval chains are deterministic
Easy to explain to auditors
```

---

## 🎯 PR Sequence Update

### With Approval Matrix Integration:

**PR #1:** Entity updates (cross-util + budget tracking)  
**PR #2:** Approval Matrix enhancements ← NEW!  
**PR #3:** Budget Tracking Service  
**PR #4:** Workflow Resolution updates  
**PR #5:** Cross-Util Service updates  
**PR #6:** API endpoints  
**PR #7:** Frontend UI  

---

## 📝 Summary

### Key Design:
```python
# Query approval matrix TWICE with different parameters:

# For cross-util steps (based on shortfall)
cross_util_chain = get_approval_chain_for_amount(
    amount=shortfall,        # ← Shortfall amount
    approval_type="cross_util"  # ← Cross-util type
)

# For proposal steps (based on total)
proposal_chain = get_approval_chain_for_amount(
    amount=proposal.amount,     # ← Total amount
    approval_type="proposal"    # ← Proposal type
)
```

### Configuration:
```
Admins configure ONE approval matrix with:
- Standard thresholds (min/max amount)
- Applies to: both/proposal_only/cross_util_only
- Optional: Different cross-util thresholds
```

---

**Ready to review this approval matrix design?** 🎯

