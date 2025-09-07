# Frontend Integration Guide - Account Signup & Setup Flow

## Overview
This guide provides step-by-step instructions for integrating the SynteraIQ account signup and setup flow into your frontend application.

## API Base URL
```
Development: http://localhost:8000/api/v1
Production: https://api.synteraiq.com/api/v1
```

## Authentication Flow Diagram
```
┌──────────────┐      ┌──────────────┐      ┌──────────────┐
│   Signup     │ ───► │    Setup     │ ───► │   Active     │
│   (Trial)    │      │  (Workspace) │      │   Account    │
└──────────────┘      └──────────────┘      └──────────────┘
```

---

## 🔐 Step 1: Account Signup

### Endpoint
```
POST /core/accounts/public/signup
```

### Request Body
```typescript
interface SignupRequest {
  email: string;           // Required: User's email address
  password: string;        // Required: Min 8 chars, must include uppercase, lowercase, and number
  first_name?: string;     // Optional: User's first name
  last_name?: string;      // Optional: User's last name
  
  // Optional: Regional settings (auto-detected if not provided)
  country?: string;        // ISO 3166-1 alpha-3 (e.g., "USA", "IND")
  currency?: string;       // ISO 4217 (e.g., "USD", "INR")
  timezone?: string;       // IANA timezone (e.g., "America/New_York", "Asia/Kolkata")
  language?: string;       // Language code (e.g., "en-US", "en-IN")
}
```

### Response
```typescript
interface SignupResponse {
  success: boolean;
  data: {
    account: {
      id: string;
      name: string;
      slug: string;
      status: "trial";        // Account is in trial/setup-required state
      country: string;
      currency: string;
      timezone: string;
      language: string;
    };
    user: {
      id: string;
      email: string;
      first_name: string;
      last_name: string;
    };
    tokens: {
      access: string;         // JWT access token (expires in 30 minutes)
    };
  };
  message: string;
}
```

### Frontend Implementation Example (React + TypeScript)
```typescript
import axios from 'axios';

const API_BASE = process.env.REACT_APP_API_URL || 'http://localhost:8000/api/v1';

interface SignupFormData {
  email: string;
  password: string;
  firstName: string;
  lastName: string;
}

async function signup(formData: SignupFormData) {
  try {
    const response = await axios.post(`${API_BASE}/core/accounts/public/signup`, {
      email: formData.email,
      password: formData.password,
      first_name: formData.firstName,
      last_name: formData.lastName
    });

    if (response.data.success) {
      // Store the access token
      localStorage.setItem('access_token', response.data.data.tokens.access);
      localStorage.setItem('account_id', response.data.data.account.id);
      localStorage.setItem('account_status', response.data.data.account.status);
      
      // Redirect to setup page
      window.location.href = '/setup';
    }
  } catch (error) {
    console.error('Signup failed:', error.response?.data);
    throw error;
  }
}
```

### Regional Settings Auto-Detection
The API automatically detects regional settings based on email domain:
- **`.in` domains** → India (IND, INR, Asia/Kolkata, en-IN)
- **Other domains** → USA (USA, USD, America/New_York, en-US)

---

## 🏢 Step 2: Account Setup

### Endpoint
```
POST /core/accounts/setup
```
**Authorization Required**: `Bearer {access_token}`

### Request Body
```typescript
interface SetupRequest {
  workspace_name: string;      // Required: Name of the primary workspace
  company_name?: string;        // Optional: Update company name
  company_slug?: string;        // Optional: URL-friendly identifier
  workspace_admin_emails?: string[]; // Optional: Additional admin emails
}
```

### Response
```typescript
interface SetupResponse {
  success: boolean;
  account: {
    id: string;
    slug: string;
    status: "active";          // Account is now active
    type: string;
  };
  workspace: {
    id: string;
    name: string;
    slug: string;
  };
  seeded: boolean;             // RBAC roles/permissions created
  tokens?: {
    access: string;            // New token with workspace context
  };
}
```

### Frontend Implementation Example
```typescript
async function setupAccount(setupData: {
  workspaceName: string;
  companyName: string;
}) {
  const token = localStorage.getItem('access_token');
  
  if (!token) {
    window.location.href = '/signup';
    return;
  }

  try {
    const response = await axios.post(
      `${API_BASE}/core/accounts/setup`,
      {
        workspace_name: setupData.workspaceName,
        company_name: setupData.companyName,
        company_slug: setupData.companyName.toLowerCase().replace(/\s+/g, '-')
      },
      {
        headers: {
          'Authorization': `Bearer ${token}`
        }
      }
    );

    if (response.data.success) {
      // Update stored data
      localStorage.setItem('account_status', 'active');
      localStorage.setItem('workspace_id', response.data.workspace.id);
      
      // Update token if provided
      if (response.data.tokens?.access) {
        localStorage.setItem('access_token', response.data.tokens.access);
      }
      
      // Redirect to dashboard
      window.location.href = '/dashboard';
    }
  } catch (error) {
    console.error('Setup failed:', error.response?.data);
    throw error;
  }
}
```

---

## 🔄 Complete Flow Implementation

### React Component Example
```tsx
import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';

// Signup Component
export function SignupPage() {
  const [formData, setFormData] = useState({
    email: '',
    password: '',
    firstName: '',
    lastName: ''
  });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const navigate = useNavigate();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError('');

    try {
      const response = await fetch(`${API_BASE}/core/accounts/public/signup`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: formData.email,
          password: formData.password,
          first_name: formData.firstName,
          last_name: formData.lastName
        })
      });

      const data = await response.json();

      if (data.success) {
        // Store tokens and account info
        localStorage.setItem('access_token', data.data.tokens.access);
        localStorage.setItem('account_id', data.data.account.id);
        
        // Navigate to setup
        navigate('/setup');
      } else {
        setError(data.error || 'Signup failed');
      }
    } catch (err) {
      setError('Network error. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <form onSubmit={handleSubmit}>
      <h2>Create Your Account</h2>
      
      {error && <div className="error">{error}</div>}
      
      <input
        type="email"
        placeholder="Email"
        value={formData.email}
        onChange={(e) => setFormData({...formData, email: e.target.value})}
        required
      />
      
      <input
        type="password"
        placeholder="Password (min 8 characters)"
        value={formData.password}
        onChange={(e) => setFormData({...formData, password: e.target.value})}
        pattern="^(?=.*[a-z])(?=.*[A-Z])(?=.*\d).{8,}$"
        required
      />
      
      <input
        type="text"
        placeholder="First Name"
        value={formData.firstName}
        onChange={(e) => setFormData({...formData, firstName: e.target.value})}
      />
      
      <input
        type="text"
        placeholder="Last Name"
        value={formData.lastName}
        onChange={(e) => setFormData({...formData, lastName: e.target.value})}
      />
      
      <button type="submit" disabled={loading}>
        {loading ? 'Creating Account...' : 'Sign Up'}
      </button>
    </form>
  );
}

// Setup Component
export function SetupPage() {
  const [setupData, setSetupData] = useState({
    companyName: '',
    workspaceName: ''
  });
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();

  const handleSetup = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);

    const token = localStorage.getItem('access_token');
    if (!token) {
      navigate('/signup');
      return;
    }

    try {
      const response = await fetch(`${API_BASE}/core/accounts/setup`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`
        },
        body: JSON.stringify({
          company_name: setupData.companyName,
          workspace_name: setupData.workspaceName || 'Main Workspace',
          company_slug: setupData.companyName.toLowerCase().replace(/\s+/g, '-')
        })
      });

      const data = await response.json();

      if (data.success) {
        localStorage.setItem('workspace_id', data.workspace.id);
        localStorage.setItem('account_status', 'active');
        
        // Navigate to dashboard
        navigate('/dashboard');
      }
    } catch (err) {
      console.error('Setup failed:', err);
    } finally {
      setLoading(false);
    }
  };

  return (
    <form onSubmit={handleSetup}>
      <h2>Complete Your Setup</h2>
      
      <input
        type="text"
        placeholder="Company Name"
        value={setupData.companyName}
        onChange={(e) => setSetupData({...setupData, companyName: e.target.value})}
        required
      />
      
      <input
        type="text"
        placeholder="Workspace Name (e.g., Engineering, Marketing)"
        value={setupData.workspaceName}
        onChange={(e) => setSetupData({...setupData, workspaceName: e.target.value})}
        required
      />
      
      <button type="submit" disabled={loading}>
        {loading ? 'Setting up...' : 'Complete Setup'}
      </button>
    </form>
  );
}
```

---

## 🔑 Authentication Headers

After signup/login, include the JWT token in all authenticated requests:

```typescript
const authenticatedRequest = {
  headers: {
    'Authorization': `Bearer ${localStorage.getItem('access_token')}`,
    'Content-Type': 'application/json'
  }
};
```

---

## 🔍 Checking Account Status

```typescript
async function checkAccountStatus() {
  const token = localStorage.getItem('access_token');
  
  if (!token) {
    return { needsSignup: true };
  }

  try {
    const response = await axios.get(
      `${API_BASE}/core/accounts/current`,
      {
        headers: { 'Authorization': `Bearer ${token}` }
      }
    );

    const account = response.data.data;
    
    if (account.status === 'trial') {
      return { needsSetup: true };
    }
    
    return { isActive: true, account };
  } catch (error) {
    if (error.response?.status === 401) {
      return { needsSignup: true };
    }
    throw error;
  }
}
```

---

## 📝 Form Validation Rules

### Email Validation
```typescript
const validateEmail = (email: string): boolean => {
  const emailRegex = /^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/;
  return emailRegex.test(email);
};
```

### Password Validation
```typescript
const validatePassword = (password: string): string | null => {
  if (password.length < 8) {
    return "Password must be at least 8 characters";
  }
  if (!/[A-Z]/.test(password)) {
    return "Password must contain at least one uppercase letter";
  }
  if (!/[a-z]/.test(password)) {
    return "Password must contain at least one lowercase letter";
  }
  if (!/[0-9]/.test(password)) {
    return "Password must contain at least one number";
  }
  return null; // Valid
};
```

### Company Slug Validation
```typescript
const generateSlug = (text: string): string => {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '');
};
```

---

## 🎨 UI/UX Best Practices

### 1. Loading States
```tsx
// Show loading spinner during API calls
{loading && <Spinner />}

// Disable form during submission
<button disabled={loading}>
  {loading ? 'Processing...' : 'Submit'}
</button>
```

### 2. Error Handling
```tsx
// Display user-friendly error messages
{error && (
  <Alert type="error">
    {error === 'AUTH_FAILED' 
      ? 'Invalid email or password' 
      : 'Something went wrong. Please try again.'}
  </Alert>
)}
```

### 3. Success Feedback
```tsx
// Show success message before redirect
{success && (
  <Alert type="success">
    Account created! Redirecting to setup...
  </Alert>
)}
```

### 4. Progressive Disclosure
```tsx
// Guide users through the process
<StepIndicator 
  steps={['Create Account', 'Setup Workspace', 'Invite Team']}
  currentStep={1}
/>
```

---

## 🚨 Error Codes & Handling

| Status Code | Error Code | Description | User Action |
|------------|------------|-------------|-------------|
| 400 | VALIDATION_ERROR | Invalid input data | Show field-specific errors |
| 401 | AUTH_FAILED | Invalid credentials | Ask user to check email/password |
| 409 | DUPLICATE_EMAIL | Email already exists | Suggest login or password reset |
| 422 | INVALID_DATA | Request validation failed | Check required fields |
| 429 | RATE_LIMITED | Too many requests | Show retry timer |
| 500 | SERVER_ERROR | Internal error | Show generic error, retry |

### Error Handler Example
```typescript
function handleApiError(error: any): string {
  if (!error.response) {
    return 'Network error. Please check your connection.';
  }

  const { status, data } = error.response;

  switch (status) {
    case 400:
      return data.detail?.message || 'Invalid input. Please check your data.';
    case 401:
      return 'Invalid email or password.';
    case 409:
      return 'An account with this email already exists.';
    case 429:
      return 'Too many attempts. Please try again later.';
    default:
      return 'Something went wrong. Please try again.';
  }
}
```

---

## 🔄 Token Refresh

Access tokens expire after 30 minutes. Implement auto-refresh:

```typescript
class AuthService {
  private refreshTimer?: NodeJS.Timeout;

  startTokenRefresh() {
    // Refresh token 5 minutes before expiry
    this.refreshTimer = setInterval(async () => {
      await this.refreshAccessToken();
    }, 25 * 60 * 1000); // 25 minutes
  }

  async refreshAccessToken() {
    const refreshToken = localStorage.getItem('refresh_token');
    
    if (!refreshToken) {
      this.logout();
      return;
    }

    try {
      const response = await axios.post(`${API_BASE}/auth/refresh`, {
        refresh_token: refreshToken
      });

      localStorage.setItem('access_token', response.data.access_token);
      
      if (response.data.refresh_token) {
        localStorage.setItem('refresh_token', response.data.refresh_token);
      }
    } catch (error) {
      this.logout();
    }
  }

  logout() {
    localStorage.clear();
    window.location.href = '/login';
  }
}
```

---

## 🧪 Testing Checklist

### Signup Flow
- [ ] Valid email and password creates account
- [ ] Invalid email shows validation error
- [ ] Weak password shows requirements
- [ ] Duplicate email shows appropriate error
- [ ] Regional settings applied correctly (.in vs .com)
- [ ] Access token stored successfully

### Setup Flow  
- [ ] Redirects to signup if no token
- [ ] Company name updates correctly
- [ ] Workspace created successfully
- [ ] Account status changes to "active"
- [ ] Can access protected endpoints after setup

### Error Scenarios
- [ ] Network failure handled gracefully
- [ ] Invalid token redirects to login
- [ ] Rate limiting shows user message
- [ ] Server errors show retry option

---

## 📱 Mobile Considerations

### React Native Example
```typescript
import AsyncStorage from '@react-native-async-storage/async-storage';

// Store token
await AsyncStorage.setItem('access_token', token);

// Retrieve token
const token = await AsyncStorage.getItem('access_token');

// Add to headers
const headers = {
  'Authorization': `Bearer ${token}`,
  'Content-Type': 'application/json'
};
```

---

## 🔗 Related Endpoints

After account setup, these endpoints become available:

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/core/accounts/current` | GET | Get current account details |
| `/core/accounts/current` | PATCH | Update account information |
| `/core/workspaces/` | GET | List workspaces |
| `/core/users/me` | GET | Get current user profile |
| `/auth/logout` | POST | Logout and invalidate token |

---

## 💡 Tips & Recommendations

1. **Security**
   - Always use HTTPS in production
   - Store tokens in httpOnly cookies if possible
   - Implement CSRF protection
   - Clear tokens on logout

2. **Performance**
   - Cache account data locally
   - Implement optimistic UI updates
   - Debounce form validation
   - Lazy load setup component

3. **User Experience**
   - Show password strength indicator
   - Provide clear error messages
   - Auto-focus first form field
   - Show progress through setup steps

4. **Monitoring**
   - Track signup conversion rates
   - Monitor API response times
   - Log authentication failures
   - Track setup completion rates

---

## 📞 Support

For API issues or questions:
- Email: api-support@synteraiq.com
- Documentation: https://docs.synteraiq.com
- Status Page: https://status.synteraiq.com

---

## 📋 Quick Reference

```javascript
// 1. Signup
POST /core/accounts/public/signup
Body: { email, password, first_name?, last_name? }
Response: { account (trial), user, tokens }

// 2. Setup  
POST /core/accounts/setup
Headers: { Authorization: "Bearer {token}" }
Body: { workspace_name, company_name?, company_slug? }
Response: { account (active), workspace, seeded: true }

// 3. Get Current Account
GET /core/accounts/current
Headers: { Authorization: "Bearer {token}" }
Response: { account details }
```

---

*Last Updated: 2025-09-06*