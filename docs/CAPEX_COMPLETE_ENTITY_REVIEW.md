# CapEx Module: Complete Entity Review

**Purpose:** Review all entities for complete CapEx functionality  
**Approach:** One-by-one review with relationships and gaps

---

## 📋 Entity Inventory

### Existing Entities:
1. ✅ `CapExProposal` - Main proposal entity
2. ✅ `CapExAttachment` - File attachments
3. ✅ `CapExApprovalHistory` - Approval audit trail
4. ✅ `AOPProject` - Annual Operating Plan projects
5. ✅ `AOPProjectYear` - Multi-year AOP budgets
6. ✅ `AOPUploadHistory` - AOP import tracking
7. ✅ `ApprovalMatrix` - Department approval configuration
8. ✅ `ApprovalThreshold` - (Deprecated? Check if used)
9. ✅ `BudgetAllocation` - Budget allocations
10. ✅ `CrossUtilizationRequest` - Cross-util requests
11. ✅ `CrossUtilizationAllocation` - Cross-util allocations

### Missing/Needed Entities:
12. ❌ `BudgetReservation` - Track reserved budget
13. ❌ `BudgetTransaction` - Audit trail for budget changes
14. ❌ `WorkflowDefinition` - Workflow templates (for dry run)

---

## 🔍 Entity-by-Entity Review

---

## 1️⃣ CapExProposal

**Current Location:** `core_platform/entities/finance/capex/capex_proposal.py`

### Review:

