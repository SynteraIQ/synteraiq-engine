# Connect IQ Documentation

**Complete documentation for Connect IQ integration platform with Azure SSO + MSAL support.**

---

## 📚 Documentation Index

### 🔥 Essential Reading

| Document | Description | Audience |
|----------|-------------|----------|
| **[📖 How Outlook Integration Works](./HOW_OUTLOOK_WORKS.md)** | ⭐ Complete explanation of current implementation | Everyone |
| **[🔄 MSAL Frontend Flow](./MSAL_FRONTEND_FLOW.md)** | ⭐ Use MSAL with Graph Client (recommended) | Developers |
| **[🎯 Individual Services](./INDIVIDUAL_SERVICES.md)** | ⭐ Connect Outlook, Teams, OneDrive separately | Developers |
| **[📋 Scope Removal Summary](./SCOPE_REMOVAL_SUMMARY.md)** | ⭐ Complete disconnect/scope removal guide | Developers |
| **[✅ Permission Revocation Complete](./PERMISSION_REVOCATION_COMPLETE.md)** | ⭐ **NEW!** Full Azure AD permission revocation | Developers |
| **[🔑 Azure Admin Consent Setup](./AZURE_ADMIN_CONSENT_SETUP.md)** | ⭐ **NEW!** Get admin consent for permission revocation | Admins |
| **[🧹 MSAL Cache Management](./MSAL_CACHE_MANAGEMENT.md)** | Force re-consent after disconnect | Developers |
| **[🔐 Azure Token Revocation](./AZURE_TOKEN_REVOCATION.md)** | Why Azure doesn't support direct revocation | Reference |
| **[🎛️ Integration Management](./INTEGRATION_MANAGEMENT.md)** | Show available integrations & status | Developers |
| **[🔄 MSAL Reuse Guide](./MSAL_REUSE_GUIDE.md)** | Alternative approach with MSAL | Developers |

### Getting Started

| Document | Description | Audience |
|----------|-------------|----------|
| **[⚡ Quick Reference](./QUICK_REFERENCE.md)** | One-page cheat sheet | Everyone |
| **[FAQ: Azure SSO](./FAQ_AZURE_SSO.md)** | ⭐ Quick answers to common questions | Everyone |
| **[Azure SSO Architecture](./AZURE_SSO_ARCHITECTURE.md)** | Complete architecture guide | Developers |
| **[Implementation with MSAL](./IMPLEMENTATION_WITH_MSAL.md)** | Step-by-step implementation | Developers |

### Planning & Architecture

| Document | Description |
|----------|-------------|
| [Implementation Plan](../../connect-iq-integration-hub.plan.md) | Full 16-step implementation plan |

---

## 🚀 Quick Start

### 1. Understand the Architecture (5 min)

**Read**: [FAQ: Azure SSO](./FAQ_AZURE_SSO.md)

**Key concepts**:
- Azure SSO = User **authentication** (login)
- Connect IQ = Service **integration** (Outlook, OneDrive, Teams)
- Two separate systems working together
- No migration needed for existing auth

### 2. Review Detailed Architecture (15 min)

**Read**: [Azure SSO Architecture](./AZURE_SSO_ARCHITECTURE.md)

**Covers**:
- Current state analysis (`azure_sso_service.py`)
- Two separate concerns (authentication vs integration)
- MSAL frontend flow
- Backend architecture
- Token management
- Security considerations

### 3. Follow Implementation Guide (30 min)

**Read**: [Implementation with MSAL](./IMPLEMENTATION_WITH_MSAL.md)

**Step-by-step**:
- Backend implementation (STEP 1-16)
- Frontend MSAL integration
- API Gateway configuration
- Testing both flows
- Multi-account user support

---

## 📖 Documentation Structure

```
docs/connect_iq/
├── README.md (this file)
├── FAQ_AZURE_SSO.md
├── AZURE_SSO_ARCHITECTURE.md
└── IMPLEMENTATION_WITH_MSAL.md

Root:
└── connect-iq-integration-hub.plan.md
```

---

## 🎯 Key Concepts

### Authentication vs Integration

#### **Authentication** (Existing - Keep)
```
Purpose: User logs into SynteraIQ
Service: azure_sso_service.py
Endpoint: /auth/azure/callback
Frontend: MSAL popup/redirect
Token: ID token (single use)
Scopes: openid, profile, email
Storage: None (validates once)
Result: SynteraIQ JWT issued
```

#### **Integration** (New - Add)
```
Purpose: Access Microsoft 365 services
Service: connect_iq/mcp/
Endpoint: /connect/microsoft/callback
Frontend: MSAL popup or backend redirect
Token: Access + refresh tokens
Scopes: Mail.Read, Files.ReadWrite, etc.
Storage: Redis (access) + PostgreSQL (refresh, encrypted)
Result: Can access Graph API
```

### Two Token Systems

| Token Type | Purpose | Lifetime | Storage | Refresh |
|------------|---------|----------|---------|---------|
| **SynteraIQ JWT** | App authentication | 1 hour | Frontend (localStorage) | Yes (manual) |
| **Microsoft Graph** | API access | 1 hour | Backend (Redis + PostgreSQL) | Yes (automatic) |

---

## 🔧 Implementation Checklist

### Phase 1: Backend (Core)
- [ ] STEP 1: Database schema & migration
- [ ] STEP 2: Configuration updates
- [ ] STEP 3: Token Manager (Redis + PostgreSQL)
- [ ] STEP 4: OAuth Handler
- [ ] STEP 5: MCP Wrapper & Graph Client
- [ ] STEP 6: Outlook Service
- [ ] STEP 7: Integration Manager

### Phase 2: Backend (API)
- [ ] STEP 8: API Gateway - Integration endpoints
- [ ] STEP 9: API Gateway - Microsoft OAuth callback
- [ ] STEP 10-12: OneDrive, Teams, Calendar services
- [ ] STEP 13: Base connector framework

### Phase 3: Frontend
- [ ] Add Settings > Integrations page
- [ ] Implement MSAL integration flow
- [ ] Add connection UI (Connect Outlook, OneDrive, etc.)
- [ ] Handle OAuth callback/completion
- [ ] Display connection status

### Phase 4: Testing & Deployment
- [ ] STEP 14-15: Unit & integration tests
- [ ] STEP 16: Documentation
- [ ] End-to-end testing
- [ ] Staging deployment
- [ ] Production deployment

---

## 🏗️ Architecture Overview

```
┌───────────────────────────────────────┐
│  Frontend (React + MSAL)              │
│  ┌─────────────────────────────────┐  │
│  │ Authentication (Existing)       │  │
│  │ - Login with Microsoft button   │  │
│  │ - MSAL popup                    │  │
│  │ - POST /auth/azure/callback     │  │
│  └─────────────────────────────────┘  │
│  ┌─────────────────────────────────┐  │
│  │ Integration (New)               │  │
│  │ - Settings > Integrations       │  │
│  │ - Connect Outlook/OneDrive      │  │
│  │ - MSAL consent                  │  │
│  │ - POST /connect/microsoft/...   │  │
│  └─────────────────────────────────┘  │
└───────────────────────────────────────┘
                ↓
┌───────────────────────────────────────┐
│  Backend (FastAPI)                    │
│  ┌─────────────────────────────────┐  │
│  │ azure_sso_service.py (Keep)     │  │
│  │ - Validate ID token             │  │
│  │ - Create/find user              │  │
│  │ - Issue SynteraIQ JWT           │  │
│  └─────────────────────────────────┘  │
│  ┌─────────────────────────────────┐  │
│  │ connect_iq/ (New)               │  │
│  │ - Store Graph tokens            │  │
│  │ - Auto-refresh tokens           │  │
│  │ - Provide Graph API access      │  │
│  └─────────────────────────────────┘  │
└───────────────────────────────────────┘
                ↓
┌───────────────────────────────────────┐
│  Azure AD + Microsoft Graph           │
│  - User authentication                │
│  - Service authorization              │
│  - Graph API (Outlook, OneDrive...)   │
└───────────────────────────────────────┘
```

---

## 🔐 Security

### Token Security

1. **ID Tokens** (Authentication):
   - Validated with JWKS
   - Single use
   - Not stored

2. **Access Tokens** (Integration):
   - Stored in Redis (ephemeral)
   - 1 hour expiration
   - Scoped per user

3. **Refresh Tokens** (Integration):
   - Stored in PostgreSQL
   - Encrypted with Fernet
   - 90-day expiration

### Best Practices

- ✅ HTTPS only in production
- ✅ State parameter for CSRF protection
- ✅ Least privilege scopes
- ✅ Audit all API calls
- ✅ Regular encryption key rotation
- ✅ Redis authentication enabled
- ✅ Secure token transmission

---

## 📊 Monitoring

### Key Metrics to Track

**Authentication** (Existing):
- Login success/failure rate
- Azure token validation errors
- User creation rate

**Integration** (New):
- Connection success rate
- OAuth consent abandonment
- Token refresh failures
- Graph API error rates
- API call latency
- Service usage (which services are popular)

### Audit Logging

Connect IQ automatically logs:
- All Graph API calls
- Token exchanges
- Integration connections/disconnections
- Scope changes
- API errors

Check `integration_audit_log` table for complete history.

---

## 🆘 Troubleshooting

### Common Issues

#### 1. "User not found" on Azure SSO login

**Cause**: User hasn't signed up yet
**Solution**: User needs to complete registration first

#### 2. "Invalid Azure token" on integration

**Cause**: Token expired or wrong scope
**Solution**: Re-authenticate via MSAL

#### 3. "Integration not found"

**Cause**: User hasn't connected service
**Solution**: User needs to connect service in Settings

#### 4. "Token refresh failed"

**Cause**: Refresh token expired/revoked
**Solution**: User needs to reconnect service

#### 5. MSAL popup blocked

**Cause**: Browser blocked popup
**Solution**: Allow popups or use redirect method

---

## 💡 FAQ

**Quick answers to common questions:**

- [Q: Do I need to migrate azure_sso_service.py?](./FAQ_AZURE_SSO.md#q1-do-i-need-to-migrate-away-from-azure_sso_servicepy) **No**
- [Q: Will this break my current login?](./FAQ_AZURE_SSO.md#q2-will-connect-iq-break-my-current-azure-sso-login) **No**
- [Q: Do I need two Azure AD apps?](./FAQ_AZURE_SSO.md#q4-do-i-need-two-azure-ad-apps) **No**
- [Q: Can password users use Connect IQ?](./FAQ_AZURE_SSO.md#q5-what-if-a-user-only-has-password-auth-no-azure-sso) **Yes**
- [Q: Where are tokens stored?](./FAQ_AZURE_SSO.md#q6-where-are-tokens-stored) **Redis + PostgreSQL**

**[View all 23 FAQs →](./FAQ_AZURE_SSO.md)**

---

## 🎓 Learning Path

### For Developers

1. **Start here**: [FAQ](./FAQ_AZURE_SSO.md) (10 min)
2. **Understand**: [Architecture](./AZURE_SSO_ARCHITECTURE.md) (20 min)
3. **Implement**: [Implementation Guide](./IMPLEMENTATION_WITH_MSAL.md) (2-3 hours)
4. **Build**: Follow [Implementation Plan](../../connect-iq-integration-hub.plan.md) (2-3 days)

### For Product/PM

1. **Overview**: Read [FAQ Q1-Q5](./FAQ_AZURE_SSO.md#general-questions)
2. **User Experience**: Review [MSAL Frontend Flow](./AZURE_SSO_ARCHITECTURE.md#msal-frontend-flow)
3. **Features**: See [Implementation Checklist](#implementation-checklist)

### For DevOps/SRE

1. **Architecture**: [Backend Architecture](./AZURE_SSO_ARCHITECTURE.md#backend-architecture)
2. **Security**: [Security Considerations](./AZURE_SSO_ARCHITECTURE.md#security-considerations)
3. **Monitoring**: [Monitoring section](#monitoring)
4. **Deployment**: [FAQ Q19-Q20](./FAQ_AZURE_SSO.md#q19-do-i-need-downtime-to-deploy-connect-iq)

---

## 🔗 Related Resources

### Microsoft Documentation

- [MSAL.js Documentation](https://learn.microsoft.com/en-us/azure/active-directory/develop/msal-overview)
- [Microsoft Graph API](https://learn.microsoft.com/en-us/graph/overview)
- [OAuth 2.0 on Microsoft Identity Platform](https://learn.microsoft.com/en-us/azure/active-directory/develop/v2-oauth2-auth-code-flow)

### Internal Documentation

- Current Auth Service: `core_platform/services/azure_sso_service.py`
- Auth Router: `api_gateway/routers/core/auth.py`
- Account Router: `api_gateway/routers/core/account.py`

---

## 📝 Summary

### What You Have

- ✅ Azure SSO working with MSAL
- ✅ Users can login via Microsoft
- ✅ `azure_sso_service.py` handles authentication
- ✅ JWT tokens for app access

### What You're Adding

- ✅ Microsoft 365 service integrations
- ✅ Outlook, OneDrive, Teams, Calendar access
- ✅ Secure token storage and management
- ✅ Automatic token refresh
- ✅ Complete audit trail

### What You're NOT Changing

- ✅ Authentication flow (keep as-is)
- ✅ User login experience (unchanged)
- ✅ `azure_sso_service.py` (untouched)
- ✅ MSAL configuration (may add integration code)

---

## ✅ Next Steps

1. **Read** the FAQ to understand the architecture
2. **Review** the detailed architecture document
3. **Follow** the implementation guide step-by-step
4. **Test** thoroughly in development
5. **Deploy** to production

**Ready? Start with the [FAQ](./FAQ_AZURE_SSO.md)!** 🚀

---

## 📞 Support

Questions? Check:
1. [FAQ](./FAQ_AZURE_SSO.md) - 23 common questions answered
2. [Architecture Doc](./AZURE_SSO_ARCHITECTURE.md) - Technical deep dive
3. [Implementation Guide](./IMPLEMENTATION_WITH_MSAL.md) - Step-by-step instructions

Still stuck? Reach out to your development team!

