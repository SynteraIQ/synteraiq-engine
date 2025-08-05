# CapEx Approval Workflow with Temporal

This document describes the implementation of a comprehensive CapEx approval workflow using Temporal for reliable, scalable, and observable business process automation.

## 🏗️ Architecture Overview

The CapEx approval workflow is built using Temporal, providing:
- **Reliability**: Automatic retries, timeouts, and error handling
- **Observability**: Complete workflow history and monitoring
- **Scalability**: Distributed execution with horizontal scaling
- **Durability**: Persistent workflow state and recovery

## 📁 Project Structure

```
synteraiq-engine/
├── apps/
│   ├── api/
│   │   ├── services/
│   │   │   └── capex_workflow_service.py    # Temporal integration service
│   │   └── routers/
│   │       └── capex_workflow.py            # API endpoints for workflows
│   └── worker/
│       ├── __init__.py
│       ├── worker.py                        # Temporal worker
│       └── workflows/
│           ├── __init__.py
│           └── capex_workflow.py            # Workflow definitions
├── docker-compose.temporal.yml              # Temporal server setup
├── run_worker.py                            # Worker startup script
└── requirements.txt                         # Dependencies (includes temporalio)
```

## 🚀 Quick Start

### 1. Start Temporal Server

```bash
# Start Temporal server with PostgreSQL
docker-compose -f docker-compose.temporal.yml up -d

# Verify Temporal is running
curl http://localhost:7233/health
```

### 2. Start the Worker

```bash
# Install dependencies
pip install -r requirements.txt

# Start the workflow worker
python run_worker.py
```

### 3. Start the API Server

```bash
# Start the FastAPI server
python run_server.py
```

### 4. Access Temporal Web UI

Open http://localhost:8088 to monitor workflows, view history, and debug issues.

## 🔄 Workflow Process

### CapEx Approval Workflow Steps

1. **Request Validation**
   - Validate proposal data and business rules
   - Check for required fields and constraints
   - Apply business logic validation

2. **Workflow Determination**
   - Determine approval steps based on amount thresholds
   - Configure approver roles and timeouts
   - Set up escalation paths

3. **Multi-Level Approval**
   - Department Review (all requests)
   - Finance Review (>$10K)
   - Executive Approval (>$100K)
   - Board Approval (>$1M)

4. **Notification & Escalation**
   - Send notifications to approvers
   - Handle timeouts and escalations
   - Track approval decisions

5. **Status Updates**
   - Update proposal status in database
   - Create audit logs
   - Send final notifications

## 📊 Workflow Data Models

### CapExRequest
```python
@dataclass
class CapExRequest:
    id: str
    title: str
    description: str
    amount: float
    department: str
    requestor_id: str
    requestor_name: str
    category: str
    justification: str
    expected_roi: float
    timeline: str
    attachments: List[str]
    account_id: str
    organization_id: str
    created_at: datetime
```

### ApprovalStep
```python
@dataclass
class ApprovalStep:
    step_number: int
    name: str
    approval_level: ApprovalLevel
    required_approvers: int
    timeout_hours: int
    approver_group_id: Optional[str] = None
    approver_role: Optional[str] = None
    is_required: bool = True
    can_escalate: bool = False
```

### ApprovalDecision
```python
@dataclass
class ApprovalDecision:
    step_number: int
    approver_id: str
    approver_name: str
    decision: ApprovalStatus
    comments: Optional[str] = None
    decided_at: datetime
    approved_amount: Optional[float] = None
    conditions: Optional[str] = None
```

## 🛠️ API Endpoints

### Workflow Management

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/capex/workflow/start/{proposal_id}` | Start approval workflow |
| GET | `/capex/workflow/status/{workflow_id}` | Get workflow status |
| POST | `/capex/workflow/approve/{workflow_id}` | Submit approval decision |
| POST | `/capex/workflow/cancel/{workflow_id}` | Cancel workflow |
| POST | `/capex/workflow/escalate/{workflow_id}` | Escalate workflow |
| GET | `/capex/workflow/history/{workflow_id}` | Get workflow history |
| GET | `/capex/workflow/active` | List active workflows |
| POST | `/capex/workflow/sync/{proposal_id}` | Sync workflow status |
| GET | `/capex/workflow/proposal/{proposal_id}/workflow` | Get proposal workflow info |

### Example Usage

#### Start a Workflow
```bash
curl -X POST "http://localhost:8000/capex/workflow/start/123e4567-e89b-12d3-a456-426614174000" \
  -H "Authorization: Bearer YOUR_TOKEN"
```

#### Submit Approval Decision
```bash
curl -X POST "http://localhost:8000/capex/workflow/approve/workflow-123" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "step_number": 1,
    "decision": "approved",
    "comments": "Approved based on business case",
    "approved_amount": 50000
  }'
```

## 🔧 Configuration

### Temporal Configuration

The workflow uses the following Temporal configuration:

- **Task Queue**: `capex-approval-queue`
- **Server**: `localhost:7233`
- **Web UI**: `localhost:8088`

### Approval Thresholds

| Amount Range | Required Approvals | Timeout |
|--------------|-------------------|---------|
| $0 - $10K | Department Head | 48 hours |
| $10K - $100K | Department + Finance | 72 hours |
| $100K - $1M | Department + Finance + Executive | 96 hours |
| $1M+ | Department + Finance + Executive + Board | 168 hours |

## 📈 Monitoring & Observability

### Temporal Web UI
- **URL**: http://localhost:8088
- **Features**:
  - Workflow execution history
  - Real-time status monitoring
  - Error tracking and debugging
  - Performance metrics

### Workflow Metrics
- Execution time per step
- Approval/rejection rates
- Timeout frequency
- Escalation patterns

### Logging
All workflow activities are logged with structured data:
```python
logger.info(f"Validating CapEx request: {request.id}")
logger.info(f"Step {step.step_number} approved")
logger.error(f"Workflow failed for request {request.id}: {str(e)}")
```

## 🔄 Workflow States

### ApprovalStatus Enum
- `PENDING`: Workflow is waiting for approval
- `APPROVED`: All steps approved
- `REJECTED`: One or more steps rejected
- `ESCALATED`: Workflow escalated to higher level
- `EXPIRED`: Workflow timed out
- `CANCELLED`: Workflow cancelled

### ApprovalLevel Enum
- `DEPARTMENT`: Department-level approval
- `FINANCE`: Finance team approval
- `EXECUTIVE`: Executive-level approval
- `BOARD`: Board-level approval

## 🚨 Error Handling

### Retry Policies
- **Validation**: 3 attempts with exponential backoff
- **Notifications**: 2 attempts with 5-minute intervals
- **Approval Waiting**: No retries (timeout-based)

### Timeout Handling
- **Step Timeouts**: Automatic escalation
- **Workflow Timeouts**: Status set to EXPIRED
- **Network Errors**: Retry with exponential backoff

### Escalation Logic
- Automatic escalation on timeout
- Manual escalation via API
- Escalation to next approval level
- Notification to managers

## 🔐 Security

### Authentication
- All API endpoints require authentication
- User context passed to workflow activities
- Audit trail for all approval decisions

### Authorization
- Role-based access control
- Approval permissions per user group
- Workflow visibility based on organization

## 🧪 Testing

### Unit Tests
```bash
# Test workflow activities
python -m pytest tests/test_capex_workflow.py

# Test API endpoints
python -m pytest tests/test_capex_workflow_api.py
```

### Integration Tests
```bash
# Test with Temporal server
python -m pytest tests/test_workflow_integration.py
```

### Manual Testing
1. Start Temporal server
2. Start worker
3. Start API server
4. Create CapEx proposal
5. Start workflow
6. Submit approval decisions
7. Monitor in Temporal Web UI

## 📚 Dependencies

### Core Dependencies
- `temporalio`: Temporal Python SDK
- `fastapi`: API framework
- `sqlalchemy`: Database ORM
- `pydantic`: Data validation

### Development Dependencies
- `pytest`: Testing framework
- `pytest-asyncio`: Async testing support
- `docker-compose`: Local development setup

## 🚀 Deployment

### Production Setup
1. **Temporal Server**: Deploy to Kubernetes or cloud
2. **Worker**: Deploy as separate service
3. **API**: Deploy with load balancer
4. **Database**: Use managed PostgreSQL
5. **Monitoring**: Set up Prometheus/Grafana

### Environment Variables
```bash
TEMPORAL_HOST=your-temporal-server
TEMPORAL_PORT=7233
DATABASE_URL=your-database-url
REDIS_URL=your-redis-url
```

## 🔄 Migration & Updates

### Workflow Versioning
- Temporal supports workflow versioning
- Backward compatibility maintained
- Gradual rollout of new versions

### Database Migrations
```bash
# Run database migrations
alembic upgrade head

# Create new migration
alembic revision --autogenerate -m "Add workflow fields"
```

## 📞 Support

### Troubleshooting
1. Check Temporal Web UI for workflow status
2. Review worker logs for activity errors
3. Verify database connectivity
4. Check API authentication

### Common Issues
- **Worker not connecting**: Verify Temporal server is running
- **Workflow stuck**: Check for timeout or error conditions
- **API errors**: Verify authentication and permissions

## 🎯 Future Enhancements

### Planned Features
- **Parallel Approvals**: Multiple approvers at same level
- **Conditional Logic**: Dynamic workflow paths
- **Integration**: Email/Slack notifications
- **Analytics**: Approval metrics dashboard
- **Mobile**: Approval mobile app

### Performance Optimizations
- **Caching**: Redis for workflow state
- **Batching**: Batch approval notifications
- **Async Processing**: Background task processing
- **Horizontal Scaling**: Multiple worker instances

---

This implementation provides a robust, scalable, and observable CapEx approval workflow using Temporal's powerful workflow engine. The system handles complex business logic, provides comprehensive monitoring, and ensures reliable execution of approval processes.
