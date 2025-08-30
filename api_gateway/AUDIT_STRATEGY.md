# Audit Logging Strategy

## Two-Layer Audit Approach

### 1. **Router Layer (API Auditing)**
Logs WHO accessed WHAT endpoint, WHEN, and FROM WHERE

```python
# Router: Log API access and security events
@router.post("/auth/login")
async def login(
    request: Request,
    client_ip: str = Depends(get_client_ip),
    user_agent: str = Depends(get_user_agent)
):
    # Audit the login attempt (success or failure)
    audit_logger.log_authentication(
        success=True,
        email=email,
        ip_address=client_ip,
        user_agent=user_agent
    )
```

**Router logs these events:**
- Authentication attempts (login/logout)
- Authorization failures (403 Forbidden)
- Rate limit violations
- API endpoint access
- File uploads/downloads
- Data exports

### 2. **Service Layer (Business Auditing)**
Logs WHAT changed, HOW it changed, and WHY

```python
# Service: Log business state changes
class CapExProposalService:
    async def approve_proposal(
        self,
        proposal_id: UUID,
        approver_id: UUID,
        request_context: Optional[Dict] = None
    ):
        # Business logic
        proposal.status = "approved"
        
        # Audit the business event
        await self.audit_log.record(
            action="PROPOSAL_APPROVED",
            entity_id=proposal_id,
            user_id=approver_id,
            changes={"status": ["pending", "approved"]},
            context=request_context  # Includes request_id, IP if passed
        )
```

**Service logs these events:**
- Entity creation/updates/deletion
- Status transitions
- Approval/rejection decisions
- Business rule violations
- Calculations and computations

## Implementation Pattern

### Router with Context Passing
```python
@router.post("/proposals/{id}/approve")
async def approve_proposal(
    id: UUID,
    request_id: str = Depends(get_request_id),
    client_ip: str = Depends(get_client_ip),
    current_user: CurrentUser = Depends(get_current_user)
):
    # 1. Router logs API access
    audit_logger.log(
        action=AuditAction.API_ACCESS,
        endpoint="/proposals/approve",
        user_id=current_user.id,
        ip_address=client_ip,
        request_id=request_id
    )
    
    # 2. Pass context to service for business auditing
    request_context = {
        "request_id": request_id,
        "ip_address": client_ip,
        "initiated_via": "web_api"
    }
    
    service = CapExProposalService(session)
    result = await service.approve_proposal(
        proposal_id=id,
        approver_id=current_user.id,
        request_context=request_context  # Service can include this in its audit
    )
    
    return result
```

### Service with Audit Context
```python
class CapExProposalService:
    async def approve_proposal(
        self,
        proposal_id: UUID,
        approver_id: UUID,
        request_context: Optional[Dict] = None
    ):
        proposal = await self.repo.get(proposal_id)
        
        # Business logic
        old_status = proposal.status
        proposal.status = "approved"
        await self.repo.save(proposal)
        
        # Business audit with optional HTTP context
        audit_entry = {
            "action": "PROPOSAL_APPROVED",
            "entity_type": "proposal",
            "entity_id": proposal_id,
            "user_id": approver_id,
            "changes": {
                "status": [old_status, "approved"],
                "approved_at": datetime.now(),
                "approved_by": approver_id
            }
        }
        
        # Include HTTP context if available
        if request_context:
            audit_entry.update(request_context)
        
        await self.audit_service.log(audit_entry)
```

## Benefits of This Approach

1. **Separation of Concerns**
   - Routers handle HTTP/API concerns
   - Services handle business logic
   - Each logs what it knows best

2. **Complete Audit Trail**
   - API access patterns (router)
   - Business state changes (service)
   - Both linked by request_id

3. **Flexibility**
   - Services can be called from CLI, jobs, etc. (still get audited)
   - Routers can log even if service fails
   - Different retention policies for different audit types

4. **Performance**
   - Router logging can be async/fire-and-forget
   - Service logging can be transactional
   - Can use different storage (API logs → log files, Business audit → database)

## Quick Decision Guide

### Log at ROUTER when:
- Recording API access
- Tracking authentication attempts
- Monitoring rate limits
- Capturing HTTP-specific context
- Logging permission checks

### Log at SERVICE when:
- Recording state changes
- Tracking business operations
- Capturing entity modifications
- Recording calculations/decisions
- Logging workflow transitions

### Log at BOTH when:
- Critical operations (money, sensitive data)
- Compliance requirements
- Need complete traceability