# Subscription Plans Implementation

This document describes the complete end-to-end implementation of subscription plans and tiered pricing for the SynteraIQ CapEx management platform.

## Overview

The implementation provides:
- **Backend API endpoints** for plan management
- **Frontend React components** for plan display and upgrades
- **Tiered pricing system** with Free, Professional, and Enterprise plans
- **Usage tracking** and limit enforcement
- **Plan upgrade functionality**

## Architecture

### Backend Components

#### 1. Account Model (`apps/api/models/account.py`)
Enhanced with plan-related fields:
```python
class Account(Base):
    # ... existing fields ...
    
    # Plan fields
    tier = Column(String, default="free")
    plan_name = Column(String)
    plan_price = Column(Integer, default=0)
    plan_currency = Column(String, default="USD")
    plan_renewal_period = Column(String, default="monthly")
    plan_features = Column(JSON)
    plan_limits = Column(JSON)
    plan_status = Column(String, default="active")
    plan_started_at = Column(DateTime)
    plan_expires_at = Column(DateTime)
    plan_trial_ends_at = Column(DateTime)
    plan_last_payment_at = Column(DateTime)
    plan_next_payment_at = Column(DateTime)
    plan_payment_method = Column(String)
    plan_invoice_id = Column(String)
    plan_notes = Column(Text)
```

#### 2. Account Service (`apps/api/services/account_service.py`)
Contains `PricingTiers` class with static plan definitions and methods for:
- Getting tier information
- Checking feature access
- Enforcing limits
- Upgrading plans

#### 3. API Endpoints (`apps/api/routers/accounts.py`)
New endpoints added:
- `GET /accounts/plans` - Get all available plans
- `GET /accounts/{account_id}/plan` - Get current plan info
- `GET /accounts/{account_id}/usage` - Get current usage
- `POST /accounts/{account_id}/upgrade` - Upgrade plan

### Frontend Components

#### 1. Account Service (`synteraiq-ui/apps/admin/lib/account-service.ts`)
TypeScript service for API communication with:
- Plan info interfaces
- Usage tracking interfaces
- API methods for plan management
- Mock data for development

#### 2. Subscription Plans Page (`synteraiq-ui/apps/admin/app/account/plans/page.tsx`)
Complete React page featuring:
- AI processing credits banner (500 credits)
- Three plan cards (Free, Professional, Enterprise)
- Current usage display
- Plan upgrade functionality
- Loading and error states

## Pricing Models

### Platform Pricing
- **Base Platform Access**: $99/month (required)
- **Free Trial**: $0 for 14 days (0 assistants included)
- **Professional**: $199/month (5 assistants included)
- **Enterprise**: $999/month (20 assistants included)
- **Additional Assistants**: $49-199 per assistant/month
- **Features**: Cloud-based platform with included assistants
- **Limits**: Based on plan tier with included assistants
- **Add-on Services**: Premium Support ($49/month), AI Vision ($29/month), Consulting Services ($99/month)

### On-Premise Pricing
- **Base Platform License**: $5,000 one-time (required)
- **Starter**: $5,000 one-time (5 assistants included)
- **Professional**: $15,000 one-time (15 assistants included)
- **Enterprise**: $50,000 one-time (unlimited assistants)
- **Annual Support**: $2,000/year (required)
- **Additional Assistants**: $1,000-5,000 per assistant/one-time
- **Features**: Self-hosted deployment with included assistants
- **Limits**: Based on plan tier with included assistants
- **Add-on Services**: Premium Support ($500/year), AI Vision ($300/year), Consulting Services ($1,200/year)

### Pay-Per-Usage Pricing
- **Platform Access**: $99/month (required)
- **AI Queries**: $0.01 per query
- **Storage**: $0.10 per GB/month
- **File Uploads**: $0.50 per upload
- **API Calls**: $0.001 per call
- **Estimated Monthly**: $150-750 (including platform cost)
- **Features**: Platform subscription + usage-based billing
- **Limits**: Pay only for what you use
- **Add-on Services**: Premium Support ($49/month), AI Vision ($29/month), Consulting Services ($99/month)

### Per-Assistant Pricing
- **Platform Access**: $99/month (required)
- **Basic Assistant**: $49 per assistant/month (Total: $148/month)
- **Advanced Assistant**: $99 per assistant/month (Total: $198/month)
- **Custom Assistant**: $199 per assistant/month (Total: $298/month)
- **Features**: Platform subscription + per AI assistant fees
- **Limits**: Platform includes 5 regions, 10 assistants, 10 workspaces, 10 users, 10GB storage
- **Add-on Services**: Premium Support ($49/month), AI Vision ($29/month), Consulting Services ($99/month)

## Add-on Services

### Premium Support
- **Platform/Usage/Assistant**: $49/month
- **On-Premise**: $500/year
- **Features**: Priority support with dedicated team, faster response times, dedicated support channels, escalation management

### AI Vision
- **Platform/Usage/Assistant**: $29/month
- **On-Premise**: $300/year
- **Features**: Advanced AI capabilities and vision processing, computer vision for document analysis, image recognition and processing, visual data extraction

### Consulting Services
- **Platform/Usage/Assistant**: $99/month
- **On-Premise**: $1,200/year
- **Features**: Expert CapEx consulting and guidance, best practices implementation, custom workflow design, training and onboarding support

## Usage Tracking

The system tracks usage across:
- **Regions**: Geographic/organizational divisions
- **Assistants**: AI assistants per region
- **Workspaces**: User workspaces per region
- **Users**: Active users per account
- **Storage**: Total storage used in GB
- **Uploads**: Monthly file uploads

## Implementation Details

### Backend API Usage

```python
# Get available plans
GET /accounts/plans

# Get current plan
GET /accounts/{account_id}/plan

# Get current usage
GET /accounts/{account_id}/usage

# Upgrade plan
POST /accounts/{account_id}/upgrade
{
  "tier": "professional"
}
```

### Frontend Usage

```typescript
// Initialize service
const accountService = AccountService.getInstance();

// Get plan info
const planInfo = await accountService.getAccountPlan(accountId);

// Get usage
const usage = await accountService.getAccountUsage(accountId);

// Get available plans
const plans = await accountService.getAvailablePlans();

// Upgrade plan
await accountService.upgradeAccountPlan(accountId, 'professional');
```

### Navigation

The subscription plans page is accessible via:
- Sidebar navigation: "Pricing" link in Admin section
- Direct URL: `/account/plans`

## Testing

### Backend Testing
Run the test script to verify endpoints:
```bash
cd synteraiq-engine
python test_plan_endpoints.py
```

### Frontend Testing
The frontend uses mock data by default. To test with real API:
1. Uncomment the real API calls in `loadData()`
2. Ensure backend is running on `http://localhost:5001`
3. Provide valid account ID from auth context

## Deployment

### Backend Deployment
1. Ensure database migrations include plan fields
2. Deploy updated account model and service
3. Verify API endpoints are accessible

### Frontend Deployment
1. Build the Next.js application
2. Deploy to your hosting platform
3. Update API base URL in environment variables

## Future Enhancements

### Planned Features
1. **Payment Integration**: Stripe/PayPal integration for plan upgrades
2. **Usage Analytics**: Detailed usage reports and analytics
3. **Plan Downgrades**: Ability to downgrade plans
4. **Trial Periods**: Free trial for new users
5. **Custom Plans**: Enterprise custom plan creation
6. **Usage Alerts**: Notifications when approaching limits

### Technical Improvements
1. **Caching**: Redis caching for plan data
2. **Webhooks**: Payment webhook handling
3. **Audit Logs**: Plan change audit trails
4. **Rate Limiting**: API rate limiting based on plan
5. **Multi-currency**: Support for multiple currencies

## Troubleshooting

### Common Issues

1. **Import Errors**: Ensure all required services are imported
2. **Database Errors**: Verify account table has plan fields
3. **API Errors**: Check API base URL and authentication
4. **Frontend Errors**: Verify TypeScript types and imports

### Debug Steps

1. Check backend logs for API errors
2. Verify database schema includes plan fields
3. Test API endpoints directly with curl/Postman
4. Check browser console for frontend errors
5. Verify authentication tokens are valid

## Support

For issues or questions:
1. Check the troubleshooting section
2. Review API documentation
3. Test with provided test scripts
4. Contact development team

---

**Last Updated**: December 2024
**Version**: 1.0.0 