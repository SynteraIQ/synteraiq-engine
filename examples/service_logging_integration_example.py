"""
Service Logging Integration Example

This example demonstrates how the enhanced CapEx Proposal Service
integrates with the comprehensive logging system.
"""

import asyncio
from uuid import uuid4, UUID
from decimal import Decimal
from datetime import datetime, timezone
from typing import Dict, Any

# Mock database session for demonstration
class MockAsyncSession:
    def __init__(self):
        self.data = {}
    
    async def execute(self, stmt):
        # Mock database execution
        return MockResult()
    
    async def flush(self):
        # Mock flush operation
        pass
    
    async def commit(self):
        # Mock commit operation
        pass

class MockResult:
    def scalar_one_or_none(self):
        return None
    
    def scalar_one(self):
        return uuid4()


def demonstrate_logging_integration():
    """
    Demonstrate the enhanced logging capabilities in the CapEx Proposal Service.
    
    This example shows what logs would be generated during typical operations.
    """
    
    print("=== Enhanced CapEx Proposal Service Logging Integration ===\n")
    
    # Sample data for demonstration
    proposal_data = {
        "name": "New Server Infrastructure",
        "description": "Upgrade database servers for improved performance",
        "amount": Decimal("75000.00"),
        "category": "technology",
        "priority": "high",
        "justification": "Current servers are at 90% capacity and causing performance issues",
        "workspace_id": uuid4(),
        "created_by": uuid4(),
        "aop_project_id": uuid4(),
        "department_name": "IT Infrastructure"
    }
    
    print("1. PROPOSAL CREATION LOGGING")
    print("=" * 40)
    print("When creating a proposal, the following logs are generated:")
    print()
    
    print("🔍 SERVICE OPERATION LOG:")
    print(f"""
INFO - Starting CREATE operation on CapExProposal
  operation: CREATE
  entity_type: CapExProposal
  proposal_name: {proposal_data['name']}
  amount: {proposal_data['amount']}
  category: {proposal_data['category']}
  workspace_id: {proposal_data['workspace_id']}
  user_id: {proposal_data['created_by']}
""")
    
    print("📊 VALIDATION LOGGING:")
    print(f"""
DEBUG - Validating proposal amount: {proposal_data['amount']} for category {proposal_data['category']}
  amount: {float(proposal_data['amount'])}
  category: {proposal_data['category']}
  validation_rule: amount_within_limits
  
DEBUG - AOP budget validation passed: {proposal_data['amount']} <= available_budget
  aop_project_id: {proposal_data['aop_project_id']}
  requested_amount: {float(proposal_data['amount'])}
""")
    
    print("🏢 BUSINESS EVENT LOGGING:")
    print(f"""
INFO - BUSINESS: CapEx proposal 'New Server Infrastructure' created successfully
  event_type: BUSINESS
  business_event: PROPOSAL_CREATED
  entity_type: CapExProposal
  proposal_no: CPX-2025-01-5432
  amount: {float(proposal_data['amount'])}
  category: {proposal_data['category']}
""")
    
    print("📋 AUDIT TRAIL LOGGING:")
    print(f"""
INFO - AUDIT: CREATE performed on CapExProposal
  audit_action: CREATE
  entity_type: CapExProposal
  entity_id: {uuid4()}
  performed_by: {proposal_data['created_by']}
  changes: {{"initial_data": {{"name": "{proposal_data['name']}", "amount": {float(proposal_data['amount'])}, "status": "draft"}}}}
""")
    
    print("\n" + "="*80 + "\n")
    
    print("2. PROPOSAL SUBMISSION LOGGING")
    print("=" * 40)
    print("When submitting a proposal, comprehensive state change logging occurs:")
    print()
    
    print("🚀 SUBMISSION ATTEMPT LOG:")
    print(f"""
INFO - Submitting proposal for approval
  event: PROPOSAL_SUBMITTED
  proposal_id: {uuid4()}
  user_id: {uuid4()}
  has_notes: true
  notes_length: 85
""")
    
    print("⚡ STATE CHANGE LOGGING:")
    print(f"""
INFO - Updating proposal status: draft -> pending_approval
  proposal_id: {uuid4()}
  original_status: draft
  new_status: pending_approval
  submission_count: 1
  locked: true
  lock_reason: Submitted for approval
""")
    
    print("🏢 BUSINESS EVENT + AUDIT:")
    print(f"""
INFO - BUSINESS: Proposal CPX-2025-01-5432 submitted for approval
  business_event: PROPOSAL_SUBMITTED
  proposal_no: CPX-2025-01-5432
  amount: {float(proposal_data['amount'])}
  submission_count: 1
  
INFO - AUDIT: SUBMIT performed on CapExProposal
  changes: {{
    "status": {{"old": "draft", "new": "pending_approval"}},
    "is_locked": {{"old": false, "new": true}},
    "submission_count": {{"old": 0, "new": 1}}
  }}
""")
    
    print("\n" + "="*80 + "\n")
    
    print("3. PROPOSAL APPROVAL LOGGING")
    print("=" * 40)
    print("Approval operations include detailed decision tracking:")
    print()
    
    approver_id = uuid4()
    approved_amount = Decimal("65000.00")  # Reduced from original
    
    print("✅ APPROVAL PROCESS LOG:")
    print(f"""
INFO - Attempting to approve proposal
  proposal_id: {uuid4()}
  approved_by: {approver_id}
  approved_amount: {float(approved_amount)}
  amount_variance: {float(approved_amount - proposal_data['amount'])}
  has_comments: true
  
INFO - BUSINESS: Proposal CPX-2025-01-5432 approved
  business_event: PROPOSAL_APPROVED
  original_amount: {float(proposal_data['amount'])}
  approved_amount: {float(approved_amount)}
  amount_variance: {float(approved_amount - proposal_data['amount'])}
""")
    
    print("📊 AUDIT TRAIL:")
    print(f"""
INFO - AUDIT: APPROVE performed on CapExProposal
  changes: {{
    "status": {{"old": "pending_approval", "new": "approved"}},
    "approved_amount": {{"old": null, "new": {float(approved_amount)}}},
    "is_locked": {{"old": true, "new": false}}
  }}
  extra: {{
    "amount_adjustment": true,
    "approval_comments": true
  }}
""")
    
    print("\n" + "="*80 + "\n")
    
    print("4. ERROR HANDLING AND SECURITY LOGGING")
    print("=" * 40)
    print("Enhanced error handling provides detailed context:")
    print()
    
    print("🚨 VALIDATION ERROR LOGGING:")
    print(f"""
WARNING - Proposal creation validation failed: Amount exceeds maximum of 10000000
  validation_error: Amount exceeds maximum of 10000000
  validation_field: amount
  validation_rule: maximum_amount_10000000
  entity_type: CapExProposal
  user_id: {uuid4()}
""")
    
    print("🛡️ SECURITY EVENT LOGGING:")
    print(f"""
WARNING - SECURITY: Unauthorized access attempt to proposal
  event_type: SECURITY
  security_event: PERMISSION_DENIED
  user_id: {uuid4()}
  resource_type: CapExProposal
  attempted_action: UPDATE
  ip_address: 192.168.1.100
""")
    
    print("🏢 BUSINESS RULE VIOLATION:")
    print(f"""
WARNING - Business rule violation: proposal_must_be_draft_for_submission
  business_rule: proposal_must_be_draft_for_submission
  entity_type: CapExProposal
  current_status: pending_approval
  expected_status: draft
  submission_attempt_count: 2
""")
    
    print("\n" + "="*80 + "\n")
    
    print("5. PERFORMANCE MONITORING")
    print("=" * 40)
    print("Automatic performance tracking and alerts:")
    print()
    
    print("⚡ PERFORMANCE TRACKING:")
    print(f"""
INFO - Completed CREATE_CapExProposal operation
  operation: CREATE_CapExProposal
  duration_ms: 1250
  entity_type: CapExProposal
  success: true
  
WARNING - PERFORMANCE ALERT: CREATE_CapExProposal took 6500ms (threshold: 3000ms)
  event_type: PERFORMANCE
  operation: CREATE_CapExProposal
  duration_ms: 6500
  threshold_ms: 3000
  performance_ratio: 2.17
""")
    
    print("🔍 EXTERNAL SERVICE MONITORING:")
    print(f"""
INFO - External service call: workflow_engine.start_approval_workflow succeeded
  external_service: workflow_engine
  operation: start_approval_workflow
  duration_ms: 150
  success: true
  
ERROR - External service call: workflow_engine.start_approval_workflow failed
  external_service: workflow_engine
  operation: start_approval_workflow
  success: false
  error: Connection timeout after 5000ms
""")
    
    print("\n" + "="*80 + "\n")
    
    print("6. INTEGRATION BENEFITS")
    print("=" * 40)
    
    benefits = [
        "🔍 Complete Observability: Every operation is fully traced and logged",
        "🛡️ Security Monitoring: All access attempts and violations are tracked",
        "📊 Performance Tracking: Automatic alerts for slow operations",
        "📋 Compliance Ready: Complete audit trails for regulatory requirements", 
        "🐛 Easy Debugging: Rich context for faster problem resolution",
        "⚡ Production Ready: Low-overhead structured logging",
        "🤖 Monitoring Friendly: Structured data for automated analysis",
        "🔧 Developer Friendly: Consistent patterns across all services"
    ]
    
    for benefit in benefits:
        print(f"  {benefit}")
    
    print(f"\n{'='*80}")
    print("🚀 All logging is automatically generated by decorators and service patterns!")
    print("   No manual logging code needed - just use the enhanced service methods.")
    print(f"{'='*80}\n")


def demonstrate_monitoring_queries():
    """Show example monitoring queries for the enhanced logs."""
    
    print("7. MONITORING AND ALERTING QUERIES")
    print("=" * 40)
    print("Example queries for monitoring the enhanced logs:\n")
    
    queries = [
        {
            "name": "Performance Issues",
            "query": 'grep "PERFORMANCE ALERT" logs/*.log | jq \'.{operation, duration_ms, threshold_ms}\'',
            "purpose": "Find operations exceeding performance thresholds"
        },
        {
            "name": "Security Events", 
            "query": 'grep "SECURITY:" logs/*.log | jq \'{timestamp: .timestamp, event: .security_event, user: .user_id}\'',
            "purpose": "Monitor security violations and access attempts"
        },
        {
            "name": "Business Metrics",
            "query": 'grep "PROPOSAL_CREATED" logs/*.log | jq \'{amount: .amount, category: .category, timestamp: .timestamp}\'',
            "purpose": "Track proposal creation trends and amounts"
        },
        {
            "name": "Error Patterns",
            "query": 'grep "ERROR" logs/*.log | jq \'{error_type: .exception_type, operation: .operation, count: 1}\' | jq -s \'group_by(.error_type) | map({error: .[0].error_type, count: length})\'',
            "purpose": "Analyze error patterns and frequency"
        },
        {
            "name": "User Activity",
            "query": 'grep "AUDIT:" logs/*.log | jq \'{user: .performed_by, action: .audit_action, entity: .entity_type}\'',
            "purpose": "Track user activity for compliance"
        }
    ]
    
    for query in queries:
        print(f"📊 {query['name']}:")
        print(f"   Purpose: {query['purpose']}")
        print(f"   Query: {query['query']}")
        print()


def demonstrate_fastapi_integration():
    """Show how the enhanced service integrates with FastAPI routes."""
    
    print("8. FASTAPI ROUTER INTEGRATION")
    print("=" * 40)
    print("Example of enhanced service integration with routers:\n")
    
    integration_code = '''
from fastapi import APIRouter, Depends, Body
from api_gateway.dependencies.unified_handler import UnifiedHandler, transactional_handler
from core_platform.services.finance.capex.proposal_service import CapExProposalService
from core_platform.utils.logging import set_request_context

router = APIRouter()

@router.post("/proposals")
async def create_proposal(
    request_data: Dict[str, Any] = Body(...),
    handler: UnifiedHandler = Depends(transactional_handler())
) -> Dict[str, Any]:
    """Create proposal with automatic logging."""
    
    # Set logging context (done by middleware)
    set_request_context(
        request_id=handler.request_id,
        user_id=handler.current_user.id,
        account_id=handler.current_user.account_id,
        workspace_id=handler.current_user.workspace_id,
        operation="create_proposal"
    )
    
    # Enhanced service automatically logs:
    # - Operation start/completion with timing
    # - Input validation with structured errors
    # - Business events (PROPOSAL_CREATED)
    # - Audit trail (CREATE action)
    # - Performance monitoring
    # - Security checks
    service = CapExProposalService(handler.session)
    result = await service.create_proposal_data(request_data)
    
    if result.is_success:
        return handler.success(
            data=result.data,
            message=result.message
        )
    else:
        return handler.error(
            message=result.message,
            errors=result.errors
        )

@router.post("/proposals/{proposal_id}/submit")
async def submit_proposal(
    proposal_id: UUID,
    notes: str = Body(...),
    handler: UnifiedHandler = Depends(transactional_handler())
):
    """Submit proposal with comprehensive logging."""
    
    service = CapExProposalService(handler.session)
    
    # This automatically generates:
    # - Business event logging (PROPOSAL_SUBMITTED)
    # - State change audit trail
    # - Performance monitoring
    # - Security validation logging
    # - Error context if submission fails
    result = await service.submit_proposal(
        proposal_id=proposal_id,
        user_id=handler.current_user.id,
        notes=notes
    )
    
    return handler.service_result(result)
'''
    
    print("💻 Router Integration Code:")
    print("```python")
    print(integration_code)
    print("```")
    
    print("\n🎯 Key Integration Points:")
    integration_points = [
        "✅ Automatic request context setting via middleware",
        "✅ Service decorators handle all operation logging",
        "✅ Business events logged automatically",
        "✅ Audit trails generated for all state changes", 
        "✅ Performance monitoring with thresholds",
        "✅ Security events for access violations",
        "✅ Structured error responses with context",
        "✅ Zero manual logging code in routes"
    ]
    
    for point in integration_points:
        print(f"   {point}")


if __name__ == "__main__":
    demonstrate_logging_integration()
    print()
    demonstrate_monitoring_queries()
    print()
    demonstrate_fastapi_integration()
    
    print("\n" + "="*80)
    print("🎉 COMPREHENSIVE LOGGING SYSTEM INTEGRATION COMPLETE!")
    print("   The CapEx Proposal Service now has enterprise-grade logging")
    print("   with zero impact on business logic and minimal performance overhead.")
    print("="*80)