# CapEx Flow Improvements & Cleanup

## 1. Entity & Schema Improvements

### ✅ Completed
- [x] Added `instructions` field to CapExProposal
- [x] Created CapExAttachment entity with proper relationships
- [x] Proper base entity usage (BaseEntity with audit trail)

### 🔧 Recommended Improvements

#### A. Data Consistency
```python
# Issue: Inconsistent field naming
# Current: proposal_no, project_no (different naming conventions)
# Recommendation: Use consistent naming
- proposal_no → proposal_number
- project_no → project_number
```

#### B. Entity Relationships
```python
# Add back-reference in CapExProposal entity
attachments = relationship(
    "CapExAttachment",
    back_populates="proposal",
    cascade="all, delete-orphan",
    order_by="CapExAttachment.uploaded_at"
)
```

## 2. Service Layer Improvements

### A. Autofill Service Integration
```python
# Current Issue: Autofill doesn't use uploaded attachments
# Solution: Pass attachments to autofill service

async def autofill_from_proposal(
    self,
    proposal_id: UUID,
    include_attachments: bool = True
) -> CapExForm:
    """Generate autofill from existing proposal and its attachments"""
    # Load proposal with attachments
    # Extract text from attachments
    # Use LLM to generate form data
```

### B. File Service Consolidation
```python
# Current: Separate attachment handling in autofill
# Recommendation: Use AttachmentService for all file operations
```

## 3. Contract & API Improvements

### A. Response Model Consistency
```python
# Add instructions to ProposalResponse ✅
# Add attachments list to ProposalResponse ✅
# Ensure all monetary fields specify currency context
```

### B. Autofill Contract Enhancement
```python
class AutoFillRequest:
    # Add attachment_ids field
    attachment_ids: Optional[List[UUID]] = Field(
        None,
        description="Use existing attachments for autofill"
    )
```

## 4. Workflow Integration Points

### A. Proposal Creation Flow
1. **AOP Selection** → Validates budget availability
2. **Document Upload** → Store as attachments
3. **Autofill Generation** → Use attachments + AOP data
4. **Instructions Generation** → LLM generates approval notes
5. **Submission** → Trigger workflow with all data

### B. Missing Integration
```python
# Need: Link autofill results to proposal creation
async def create_proposal_from_autofill(
    autofill_response: AutoFillResponse,
    attachment_ids: List[UUID]
) -> ProposalResponse:
    """Create proposal from autofill data"""
```

## 5. Database & Migration Cleanup

### A. Index Optimization
```sql
-- Add composite index for common queries
CREATE INDEX ix_capex_proposals_account_status_workspace 
ON capex_proposals(account_id, status, workspace_id);

-- Add index for attachment queries
CREATE INDEX ix_capex_attachments_proposal_type 
ON capex_attachments(proposal_id, attachment_type);
```

### B. Constraint Validation
- Ensure all foreign keys have proper ON DELETE behavior
- Add CHECK constraints for enums where appropriate

## 6. Testing Requirements

### A. End-to-End Flow Tests
1. Upload AOP Excel → Create projects
2. Create proposal → Link to AOP
3. Upload attachments → Store metadata
4. Run autofill → Generate proposal data
5. Submit proposal → Start workflow

### B. Edge Cases
- Large file uploads (test 10MB limit)
- Multiple attachments (test batch operations)
- Currency conversions
- Version conflicts

## 7. Performance Optimizations

### A. Query Optimization
```python
# Use eager loading for related data
stmt = select(CapExProposal).options(
    selectinload(CapExProposal.attachments),
    selectinload(CapExProposal.aop_project)
)
```

### B. Caching Strategy
- Cache AOP project data (changes infrequently)
- Cache exchange rates
- Cache user permissions

## 8. Security Enhancements

### A. File Upload Security
- Implement actual virus scanning (not just flags)
- Validate MIME types against file content
- Sanitize file names

### B. Access Control
- Validate user can access proposal's attachments
- Implement download rate limiting
- Add audit logging for sensitive operations

## 9. API Documentation

### A. OpenAPI Enhancements
- Add detailed examples for each endpoint
- Document error responses
- Include workflow diagrams

### B. Postman Collection Structure
```
CapEx Flow Collection/
├── 1. Setup & Auth/
│   ├── Login
│   └── Get Token
├── 2. AOP Management/
│   ├── Upload AOP Excel
│   ├── List AOP Projects
│   └── Get Project Details
├── 3. Proposal Creation/
│   ├── Create Proposal
│   ├── Upload Attachments
│   └── Update Proposal
├── 4. Autofill/
│   ├── Autofill from Documents
│   └── Autofill from Attachments
├── 5. Workflow/
│   ├── Submit for Approval
│   └── Check Status
└── 6. Reporting/
    ├── Dashboard Metrics
    └── Export Data
```

## 10. Code Cleanup Tasks

### A. Remove Dead Code
- [ ] Remove duplicate service files
- [ ] Clean up unused imports
- [ ] Remove commented code blocks

### B. Standardize Patterns
- [ ] Use consistent error handling
- [ ] Standardize logging format
- [ ] Unify response formats

### C. Fix Import Paths
```python
# Current: core_platform.services.finance.capex_autofill_service_simple
# Should be: core_platform.services.finance.capex.autofill_service
```

## Priority Actions

1. **High Priority**
   - Fix autofill service import path
   - Integrate attachments with autofill
   - Add instructions to proposal workflow

2. **Medium Priority**
   - Optimize database queries
   - Add missing indexes
   - Enhance error messages

3. **Low Priority**
   - Rename fields for consistency
   - Add comprehensive logging
   - Update documentation