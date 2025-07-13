# Account Signup → Admin Review → Provision Workflow

This document describes the complete workflow for handling account signup requests in the SynteraIQ platform, from initial request submission to account provisioning.

## Overview

The workflow consists of three main stages:

1. **Account Signup** - Public signup request submission
2. **Admin Review** - Administrative review and approval/rejection
3. **Provision** - Automatic account creation and setup

## Architecture

### Backend Components

#### Models
- `AccountSignupRequest` - Stores signup request data
- `Account` - Multi-tenant account model
- `AccountAdmin` - Account-level administrators
- `AccountInvitation` - Invitations to join accounts

#### Services
- `AccountService` - Handles all account and signup request operations
- Signup request management (create, list, approve, reject, provision)
- Account provisioning from approved requests

#### API Endpoints

**Public Endpoints (No Authentication Required)**
```
POST /public/signup - Submit signup request
GET  /public/health - Health check
```

**Admin Endpoints (Authentication Required)**
```
GET    /accounts/signup-requests - List all signup requests
GET    /accounts/signup-requests/{id} - Get specific request
PUT    /accounts/signup-requests/{id} - Update request
POST   /accounts/signup-requests/{id}/approve - Approve request
POST   /accounts/signup-requests/{id}/reject - Reject request
POST   /accounts/signup-requests/{id}/provision - Provision account
```

### Frontend Components

#### Website (Public)
- `apps/website/app/request-access/page.tsx` - Public signup form
- Enhanced UI with industry/company size fields
- Real-time validation and feedback

#### Admin Interface
- `apps/admin/app/signup-requests/page.tsx` - Admin review interface
- Request listing with filtering
- Approval/rejection workflow
- Account provisioning

## Workflow Stages

### 1. Account Signup

**User Journey:**
1. User visits `/request-access` page
2. Fills out signup form with:
   - Organization name
   - Contact information (name, email, phone)
   - Business details (industry, company size)
   - Intended use description
3. Submits form to `/public/signup` endpoint
4. Receives confirmation and request ID

**Technical Flow:**
```python
# 1. Form submission
POST /public/signup
{
  "organization_name": "Acme Corp",
  "contact_name": "John Doe",
  "contact_email": "john@acme.com",
  "contact_phone": "+1-555-123-4567",
  "intended_use": "AI-powered expense management",
  "industry": "technology",
  "company_size": "51-200"
}

# 2. Request creation
signup_request = AccountSignupRequest(
    organization_name="Acme Corp",
    contact_name="John Doe",
    contact_email="john@acme.com",
    status=SignupRequestStatus.PENDING,
    expires_at=datetime.utcnow() + timedelta(days=30)
)

# 3. Response
{
  "id": "uuid",
  "status": "pending",
  "submitted_at": "2024-01-15T10:30:00Z",
  "expires_at": "2024-02-14T10:30:00Z"
}
```

### 2. Admin Review

**Admin Journey:**
1. Admin accesses signup requests dashboard
2. Views list of pending requests with details
3. Reviews request information and intended use
4. Takes action: Approve, Reject, or Provision

**Available Actions:**

#### Approve Request
```python
POST /accounts/signup-requests/{id}/approve
{
  "review_notes": "Approved after security review"
}
```

#### Reject Request
```python
POST /accounts/signup-requests/{id}/reject
{
  "rejection_reason": "Does not meet security requirements",
  "review_notes": "Contact sales team for enterprise options"
}
```

#### Provision Account (from approved request)
```python
POST /accounts/signup-requests/{id}/provision
```

### 3. Account Provisioning

**Automatic Process:**
1. System creates new `Account` record
2. Generates unique account slug from organization name
3. Sets account status to `ACTIVE`
4. Links provisioned account to signup request
5. Updates request status to `PROVISIONED`

**Provisioning Details:**
```python
# Account creation
account = Account(
    name=signup_request.organization_name,
    slug=generate_slug(signup_request.organization_name),
    email=signup_request.contact_email,
    status=AccountStatus.ACTIVE,
    description=f"Account provisioned from signup request {request_id}"
)

# Update signup request
signup_request.status = SignupRequestStatus.PROVISIONED
signup_request.provisioned_account_id = account.id
signup_request.provisioned_at = datetime.utcnow()
```

## Request Status Flow

```
PENDING → UNDER_REVIEW → APPROVED → PROVISIONED
    ↓
REJECTED
    ↓
CANCELLED
```

### Status Descriptions

- **PENDING** - Initial state, awaiting admin review
- **UNDER_REVIEW** - Admin is reviewing the request
- **APPROVED** - Request approved, ready for provisioning
- **REJECTED** - Request rejected with reason
- **PROVISIONED** - Account created and active
- **CANCELLED** - Request cancelled (expired or withdrawn)

## Security & Validation

### Input Validation
- Email format validation
- Required field validation
- Duplicate request prevention
- XSS protection on text fields

### Access Control
- Public endpoints for signup requests
- Admin-only endpoints for review/approval
- Request expiration (30 days)
- Rate limiting on public endpoints

### Data Protection
- PII handling compliance
- Secure storage of contact information
- Audit trail for all actions
- GDPR-compliant data retention

## Email Notifications

### Request Submitted
- Confirmation email to requester
- Notification to admin team

### Request Reviewed
- Approval/rejection email to requester
- Include review notes and next steps

### Account Provisioned
- Welcome email with account details
- Login instructions and next steps

## Monitoring & Analytics

### Metrics Tracked
- Signup request volume
- Approval/rejection rates
- Time to review
- Time to provision
- Industry distribution
- Company size distribution

### Dashboard Features
- Request status overview
- Pending request alerts
- Performance metrics
- Trend analysis

## Configuration

### Environment Variables
```bash
# Request expiration (days)
SIGNUP_REQUEST_EXPIRY_DAYS=30

# Admin notification email
ADMIN_NOTIFICATION_EMAIL=admin@synteraiq.com

# Email service configuration
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_USERNAME=notifications@synteraiq.com
SMTP_PASSWORD=secure_password
```

### Database Schema
```sql
-- Signup requests table
CREATE TABLE account_signup_requests (
    id UUID PRIMARY KEY,
    organization_name VARCHAR(255) NOT NULL,
    contact_name VARCHAR(255) NOT NULL,
    contact_email VARCHAR(255) NOT NULL,
    contact_phone VARCHAR(50),
    intended_use TEXT,
    industry VARCHAR(100),
    company_size VARCHAR(50),
    status VARCHAR(20) DEFAULT 'pending',
    submitted_at TIMESTAMP DEFAULT NOW(),
    expires_at TIMESTAMP,
    reviewed_by UUID,
    reviewed_at TIMESTAMP,
    review_notes TEXT,
    rejection_reason TEXT,
    provisioned_account_id UUID REFERENCES accounts(id),
    provisioned_at TIMESTAMP,
    extra_metadata JSONB
);
```

## Testing

### Unit Tests
- Request creation validation
- Status transition logic
- Account provisioning
- Email notification sending

### Integration Tests
- End-to-end signup workflow
- Admin review process
- Account provisioning
- API endpoint testing

### Manual Testing Scenarios
1. **Happy Path**: Submit → Approve → Provision
2. **Rejection Path**: Submit → Reject with reason
3. **Expiration**: Request expires after 30 days
4. **Duplicate Prevention**: Same email, multiple requests
5. **Admin Interface**: Review and action buttons

## Deployment

### Backend Deployment
1. Update database schema
2. Deploy new API endpoints
3. Configure email service
4. Set environment variables

### Frontend Deployment
1. Deploy updated signup form
2. Deploy admin interface
3. Update API configuration
4. Test end-to-end workflow

## Future Enhancements

### Planned Features
- **Automated Review**: AI-powered request screening
- **Tiered Approval**: Multi-level approval workflow
- **Integration**: CRM and sales tool integration
- **Analytics**: Advanced reporting and insights
- **Customization**: Configurable approval rules

### Scalability Considerations
- Database indexing for large request volumes
- Caching for frequently accessed data
- Queue system for email notifications
- Horizontal scaling for API endpoints

## Troubleshooting

### Common Issues

**Request Not Appearing in Admin Interface**
- Check request status (should be 'pending')
- Verify admin permissions
- Check database connection

**Provisioning Fails**
- Verify request is approved
- Check account slug uniqueness
- Review database constraints

**Email Notifications Not Sent**
- Verify SMTP configuration
- Check email service status
- Review application logs

### Debug Commands
```bash
# Check request status
curl -X GET "http://localhost:5001/accounts/signup-requests"

# Create test request
curl -X POST "http://localhost:5001/public/signup" \
  -H "Content-Type: application/json" \
  -d '{"organization_name":"Test Corp","contact_name":"Test User","contact_email":"test@example.com"}'

# Approve request
curl -X POST "http://localhost:5001/accounts/signup-requests/{id}/approve" \
  -H "Content-Type: application/json" \
  -d '{"review_notes":"Test approval"}'
```

## Support

For technical support or questions about the signup workflow:

- **Documentation**: This README and API docs
- **Issues**: GitHub issue tracker
- **Email**: support@synteraiq.com
- **Slack**: #synteraiq-support

---

*Last updated: January 2024* 