# Professional Azure SSO with OTP Verification Integration

## Overview

This document describes the professional OTP (One-Time Password) verification system integrated with Azure SSO signup flow, similar to industry standards used by OpenAI, Claude, and other enterprise platforms.

## Architecture

### Components

1. **EmailService** - Professional SendGrid integration for reliable email delivery
2. **OTPService** - Secure OTP generation, storage, and verification with Redis backend
3. **Enhanced Azure SSO Flow** - Modified callback and signup endpoints
4. **New API Endpoints** - OTP send/verify endpoints with rate limiting

### Flow Diagram

```
Azure SSO User Journey:
1. User clicks "Sign in with Microsoft" → Azure OAuth
2. Frontend receives Azure token → POST /api/v1/auth/callback
3. Backend validates Azure token → User doesn't exist
4. Response: "Email verification required" + next_steps
5. Frontend → POST /api/v1/core/otp/send (with Azure context)
6. User receives professional OTP email → 6-digit code
7. User enters OTP → POST /api/v1/core/signup-with-otp
8. Backend verifies OTP + creates account → Success
9. Welcome email sent → User logged in
```

## API Endpoints

### 1. Azure SSO Callback (Modified)
**POST** `/api/v1/auth/callback`

**Enhanced Response for New Users:**
```json
{
  "success": true,
  "user_exists": false,
  "message": "Email verification required. Please request an OTP to complete registration.",
  "user_details": {
    "email": "user@company.com",
    "first_name": "John",
    "last_name": "Doe",
    "azure_id": "...",
    "tenant_id": "..."
  },
  "azure_verified": true,
  "registration_required": true,
  "next_steps": {
    "step": "request_otp",
    "endpoint": "/api/v1/core/otp/send",
    "otp_type": "azure_sso_signup",
    "description": "Send OTP to email for verification before completing signup"
  }
}
```

### 2. Send OTP
**POST** `/api/v1/core/otp/send`

**Request:**
```json
{
  "email": "user@company.com",
  "user_name": "John Doe",
  "otp_type": "azure_sso_signup",
  "context": {
    "azure_verified": true,
    "tenant_id": "12345"
  }
}
```

**Response:**
```json
{
  "success": true,
  "data": {
    "message": "OTP sent to user@company.com",
    "expires_in_minutes": 10,
    "otp_type": "azure_sso_signup"
  }
}
```

**Features:**
- Rate limiting: 5 OTP requests per minute, 5 per hour
- Professional HTML email template
- 6-digit cryptographically secure codes
- 10-minute expiration
- Redis-based storage with automatic cleanup

### 3. Verify OTP
**POST** `/api/v1/core/otp/verify`

**Request:**
```json
{
  "email": "user@company.com",
  "otp_code": "123456",
  "otp_type": "azure_sso_signup"
}
```

**Response:**
```json
{
  "success": true,
  "data": {
    "message": "OTP verified successfully",
    "otp_type": "azure_sso_signup",
    "context": {
      "azure_verified": true,
      "tenant_id": "12345"
    }
  }
}
```

**Security Features:**
- Maximum 3 verification attempts per OTP
- Automatic cleanup after successful verification
- Detailed error codes and remaining attempts
- Anti-brute force protection

### 4. Enhanced Signup with OTP
**POST** `/api/v1/core/account/public/signup-with-otp`

**Request:**
```json
{
  "email": "user@company.com",
  "otp_code": "123456",
  "azure_token": "eyJ...",
  "azure_id": "...",
  "tenant_id": "...",
  "first_name": "John",
  "last_name": "Doe",
  "company_name": "Acme Corp",
  "slug": "acme-corp"
}
```

**Response:**
```json
{
  "success": true,
  "data": {
    "access_token": "eyJ...",
    "refresh_token": "eyJ...",
    "user": { ... },
    "account": { ... },
    "workspace": { ... }
  },
  "message": "Signup completed successfully with email verification. Welcome to SynteraIQ!"
}
```

## Email Templates

### OTP Verification Email
Professional HTML template with:
- Modern gradient design
- Clear 6-digit code display
- Expiration warning
- Security messaging
- Mobile-responsive layout
- Plain text fallback

### Welcome Email
Sent after successful signup:
- Company branding
- Feature highlights
- Quick start guidance
- Support contact information

## Configuration

### Environment Variables

```bash
# SendGrid Configuration
SENDGRID_API_KEY=SG.xxx
FROM_EMAIL=no-reply@synteraiq.com
FROM_NAME=SynteraIQ

# Azure SSO Configuration
AZURE_TENANT_ID=your-tenant-id
AZURE_CLIENT_ID=your-client-id
AZURE_CLIENT_SECRET=your-client-secret

# Redis Configuration (for OTP storage)
REDIS_URL=redis://localhost:6379/0
```

### Dependencies Added
```
sendgrid>=6.10.0
redis>=5.0.0
```

## Security Features

### OTP Security
- **Cryptographically Secure Generation**: Uses `secrets` module
- **Short Expiration**: 10-minute default expiration
- **Attempt Limiting**: Maximum 3 verification attempts
- **Rate Limiting**: 5 sends per hour per email
- **Secure Storage**: Hashed identifiers in Redis keys
- **Automatic Cleanup**: Expired OTPs automatically removed

### Email Security
- **Professional Templates**: Branded, mobile-responsive
- **Anti-Phishing**: Clear sender identification
- **Delivery Tracking**: SendGrid message IDs
- **Fallback Handling**: Graceful degradation if email fails

### Azure Integration Security
- **Token Validation**: Full JWT signature verification
- **Email Matching**: Azure token email must match signup email
- **Tenant Validation**: Configurable tenant restrictions
- **Audit Logging**: Complete audit trail

## Error Handling

### OTP Errors
- `OTP_NOT_FOUND`: OTP expired or doesn't exist
- `OTP_EXPIRED`: OTP has expired
- `INVALID_OTP`: Wrong code entered
- `MAX_ATTEMPTS_EXCEEDED`: Too many failed attempts
- `RATE_LIMIT_EXCEEDED`: Too many OTP requests

### Azure Errors
- `AZURE_TOKEN_INVALID`: Invalid or expired Azure token
- `AZURE_EMAIL_MISMATCH`: Token email doesn't match signup email
- `AZURE_SSO_NOT_CONFIGURED`: Azure SSO not properly configured

## Monitoring & Observability

### Logging
- Structured logging with request IDs
- Security event logging
- Performance metrics
- Error tracking with context

### Metrics
- OTP generation/verification rates
- Email delivery success rates
- Azure SSO success/failure rates
- User signup conversion rates

## Frontend Integration

### Recommended Flow

1. **Azure SSO Callback**
   ```javascript
   // Handle Azure callback response
   if (!response.user_exists && response.registration_required) {
     // Show OTP request form
     showOTPRequestForm(response.user_details, response.next_steps);
   }
   ```

2. **OTP Request**
   ```javascript
   // Send OTP
   const otpResponse = await fetch('/api/v1/core/otp/send', {
     method: 'POST',
     body: JSON.stringify({
       email: userDetails.email,
       user_name: `${userDetails.first_name} ${userDetails.last_name}`,
       otp_type: 'azure_sso_signup',
       context: { azure_verified: true }
     })
   });
   ```

3. **OTP Verification & Signup**
   ```javascript
   // Complete signup with OTP
   const signupResponse = await fetch('/api/v1/core/account/public/signup-with-otp', {
     method: 'POST',
     body: JSON.stringify({
       email: userDetails.email,
       otp_code: otpCode,
       azure_token: azureToken,
       // ... other fields
     })
   });
   ```

## Testing

### Unit Tests
- OTP generation and verification
- Email template rendering
- Azure token validation
- Rate limiting functionality

### Integration Tests
- End-to-end signup flow
- Email delivery testing
- Redis integration
- Error scenarios

### Load Testing
- OTP generation under load
- Email service performance
- Redis performance
- Rate limiting effectiveness

## Deployment Considerations

### Production Setup
1. **SendGrid Account**: Production API key with verified sender
2. **Redis Cluster**: High-availability Redis setup
3. **Azure App Registration**: Production Azure AD configuration
4. **Monitoring**: Set up alerts for email failures and OTP errors
5. **Rate Limiting**: Configure appropriate limits for production load

### Security Checklist
- [ ] SendGrid API key secured
- [ ] Redis access restricted
- [ ] Azure client secret secured
- [ ] Rate limits configured
- [ ] Email templates reviewed
- [ ] Audit logging enabled
- [ ] Error handling tested

## Comparison with Industry Standards

This implementation matches industry best practices used by:

- **OpenAI**: Email verification with OTP for account security
- **Claude/Anthropic**: Professional email templates and user experience
- **Microsoft**: Enterprise-grade Azure SSO integration
- **Stripe**: Secure token handling and rate limiting
- **Twilio**: Professional email delivery and templates

## Future Enhancements

1. **SMS OTP**: Add SMS delivery option via Twilio
2. **TOTP Support**: Time-based OTP for 2FA
3. **Email Customization**: Per-tenant email branding
4. **Advanced Analytics**: Detailed signup funnel metrics
5. **A/B Testing**: Email template optimization
6. **Internationalization**: Multi-language email templates

---

This professional OTP integration provides enterprise-grade security and user experience for Azure SSO signup flows, ensuring reliable email verification while maintaining the highest security standards.
