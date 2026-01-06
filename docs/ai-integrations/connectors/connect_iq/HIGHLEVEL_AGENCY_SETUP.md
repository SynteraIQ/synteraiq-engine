# HighLevel Agency Account Setup

This guide explains how to set up HighLevel Agency provisioning for SynteraIQ, so that each workspace automatically gets a HighLevel location/sub-account when they enable the HighLevel app.

## Overview

When a workspace enables the HighLevel app, SynteraIQ automatically provisions a HighLevel location (sub-account) for them using the Agency API. This requires:

1. A HighLevel **Agency Unlimited Plan** ($297/month) - Starter plan is NOT sufficient
2. An **Agency API Token** from that account
3. The token configured in environment variables

**Plan Comparison:**
- **Starter ($97/month)**: ✅ **Good for POC/Testing** - Use Manual Token Mode (users provide their own tokens)
- **Agency Unlimited ($297/month)**: ✅ **Required for Production** - Automatic provisioning for unlimited workspaces

**Recommendation for POC:**
- Start with **Starter Plan** + Manual Token Mode
- Test the integration with a few workspaces
- Upgrade to **Agency Unlimited** when ready for production/automatic provisioning

## Setup Steps

### 1. Create HighLevel Agency Account

**⚠️ Important: Plan Requirements**

- **Starter Plan ($97/month)**: ❌ **NOT sufficient** - Limited to 1-2 sub-accounts only
- **Agency Unlimited Plan ($297/month)**: ✅ **Recommended** - Supports unlimited sub-accounts and Agency API access
- **Agency Pro Plan ($497/month)**: ✅ **Also works** - Includes everything in Unlimited + SaaS mode, advanced reporting, rebilling tools

**For SynteraIQ Integration:**
- **Agency Unlimited ($297/month)** is sufficient - Has everything needed (unlimited sub-accounts + Agency API access)
- **Agency Pro ($497/month)** - Only needed if you want SaaS mode, advanced reporting, or rebilling tools

**⚠️ Important: API Access Limitation**
- **Trial accounts do NOT have API access** - API access is only available for **paid** Agency Unlimited/Pro plans
- You need to **upgrade to paid** to get Agency API Token access
- However, you can still test the integration using **Manual Token Mode** (see below)

**Recommendation:**
- **Option 1**: Start with **Agency Unlimited ($297/month)** - Pay for one month to test
  - Get full API access immediately
  - Test automatic provisioning
  - Cancel after testing if needed (no long-term commitment)
- **Option 2**: Use **Manual Token Mode** for testing (no payment needed)
  - Use your own HighLevel account token (if you have one)
  - Or have test users provide their own tokens
  - Test the integration without Agency API

**Steps for Paid Plan:**
1. Sign up for **Agency Unlimited Plan** and **upgrade to paid** (not just trial)
2. Navigate to Agency settings/API settings
3. Generate Agency API Token
4. Test integration

### 2. Generate Agency API Token

**Where to Find API Token:**

The location may vary depending on your HighLevel UI version. Try these locations:

1. **Settings → Company** (most common)
   - Navigate to **Settings** → **Company**
   - Look for API key/token section
   - The API key will be displayed above the "Update Company" button

2. **Settings → API** (if available)
   - Navigate to **Settings** → **API**
   - Generate a new **Agency API Token**

3. **Agency Settings → API** (for Agency accounts)
   - Navigate to **Agency Settings** → **API**
   - Look for Agency API Token section

4. **Developer/Integrations Section**
   - Some accounts have it under **Settings** → **Integrations** or **Developer** section

**If you still can't find it:**

1. **Check Your Plan Type:**
   - Go to **Settings** → **Billing** or **Account** → **Subscription**
   - Verify you're on **Agency Unlimited** or **Agency Pro** (not Starter)
   - API access is **only** available on Agency Unlimited/Pro plans

2. **Trial Account Considerations:**
   - Trial accounts should have full API access if on Agency Unlimited
   - If you signed up for **Starter plan trial**, API access is NOT included
   - You may need to **upgrade to Agency Unlimited** to get API access

3. **Account Type Check:**
   - Make sure you're logged into the **Agency account** (not a location/sub-account)
   - Agency API tokens are only available at the Agency level

4. **Activation Delay:**
   - Sometimes API access takes a few minutes to activate after signup
   - Try logging out and back in
   - Wait 10-15 minutes and check again

5. **Contact Support:**
   - If you're confirmed on Agency Unlimited but still don't see API settings
   - Contact HighLevel support - they can enable it or guide you to the correct location

**Note**: The Agency API Token is different from a regular location API token. It has permissions to create and manage sub-accounts/locations.

### 3. Configure Environment Variables

Add the following to your `.env` file:

```bash
# HighLevel Agency Provisioning
GHL_AGENCY_TOKEN=your_agency_api_token_here
GHL_AGENCY_API_BASE=https://services.leadconnectorhq.com
```

Replace `your_agency_api_token_here` with your actual Agency API token.

### 4. Test the Configuration

When a workspace enables HighLevel:

1. Backend checks if `GHL_AGENCY_TOKEN` is configured
2. If configured, makes a `POST /locations` request to HighLevel Agency API
3. HighLevel creates a new location/sub-account
4. Returns `location_id` and `api_token` for that location
5. SynteraIQ stores the location details and API token securely

## Manual Token Mode (For POC/Testing)

**⚠️ Important Clarification**: Manual Token Mode **still requires an API token**, but it uses a **Location API Token** (not Agency API Token).

**Two Types of API Tokens:**
1. **Agency API Token** - For automatic provisioning (creating sub-accounts)
   - Requires: **Paid** Agency Unlimited/Pro plan
   - Not available on trial accounts

2. **Location API Token** (Private Integration Token) - For accessing a specific location's data
   - Requires: **Paid** Starter plan ($97/month) or higher
   - May or may not be available on trial accounts (depends on HighLevel's trial restrictions)

**When to Use Manual Token Mode:**
- ✅ You have a **paid** HighLevel account (Starter $97/month or higher)
- ✅ You can generate a Location API Token from Settings → Private Integrations
- ✅ You want to test the integration without paying for Agency Unlimited
- ✅ You have test users with paid HighLevel accounts

**How to Get Location API Token:**

1. Log into your HighLevel account (must be paid Starter or higher)
2. Navigate to **Settings → Private Integrations**
3. Click **"Create new Integration"**
4. Provide a name and description
5. Select the required permissions/scopes
6. Generate the token
7. **Copy and save it immediately** (won't be shown again)

**Using Manual Token Mode:**

If `GHL_AGENCY_TOKEN` is not configured, users can enable HighLevel by providing their own Location API token in the request body:

```json
{
  "api_token": "your_location_api_token_here"
}
```

**Manual Token Mode Requirements:**
- ✅ **SynteraIQ**: No HighLevel subscription needed (no Agency plan required)
- ❌ **Each User/Workspace**: Needs their own **paid** HighLevel account (Starter $97/month minimum)
- ❌ **Trial accounts**: May not have API access - need to upgrade to paid plan
- ✅ Good for: POC/Testing if you already have a paid HighLevel account

**Agency Unlimited Mode (Automatic Provisioning):**
- ✅ **SynteraIQ**: Needs Agency Unlimited ($297/month) or Agency Pro ($497/month)
- ✅ **Each User/Workspace**: Gets free sub-account (no individual subscription needed)
- ✅ Good for: Production, scaling, automatic provisioning
- ✅ Better value: If you have many workspaces, Agency Unlimited is more cost-effective
- ✅ **30-day free trial available** - Test before committing

**When to Use Each Mode:**

| Scenario | Recommended Mode | Cost | Notes |
|----------|-----------------|------|-------|
| POC with no test users | Agency Unlimited (paid) | $297/month | API access requires paid plan (not trial) |
| POC with no test users (no payment) | Manual Token | $0 | Use your own HighLevel account token |
| POC with 1-2 test users who have HighLevel | Manual Token | $0 | Users provide their own tokens |
| Testing with users who don't have HighLevel | Agency Unlimited (paid) | $297/month | API access requires paid plan |
| Production with many workspaces | Agency Unlimited (paid) | $297/month | Flat rate, better value |
| Production with few workspaces | Manual Token | $0 | If users have accounts |

**Plan Options:**
- **Agency Unlimited ($297/month)**: ✅ **Recommended** - Has everything needed (unlimited sub-accounts + Agency API)
- **Agency Pro ($497/month)**: ✅ Also works - Extra features (SaaS mode, advanced reporting, rebilling) - only needed if you want those

**For Your Situation (No Test Users, Trial Account):**

**Option 1: Pay for Agency Unlimited ($297/month)** ⭐ Recommended
- ✅ Full Agency API access immediately
- ✅ Create unlimited test sub-accounts
- ✅ Test full automatic provisioning
- ✅ Can cancel after one month if not needed
- ❌ Requires payment ($297/month)

**Option 2: Pay for Starter Plan ($97/month) + Manual Token Mode**
- ✅ Lower cost than Agency Unlimited
- ✅ Get Location API token access
- ✅ Test basic integration functionality
- ❌ Limited to your own account (1-2 locations)
- ❌ Cannot test automatic provisioning
- ❌ Still requires payment (trial doesn't include API access)

**Option 3: Wait for Production**
- ❌ Cannot test integration during POC
- ✅ No payment needed now
- ⚠️ Will need to pay for Agency Unlimited when going to production anyway

**Bottom Line**: HighLevel requires a **paid plan** for any API access (Agency or Location tokens). Trial accounts don't have API access.

## Troubleshooting

### Error: "GHL_AGENCY_TOKEN not configured"

**Solution**: Add `GHL_AGENCY_TOKEN` to your `.env` file with your Agency API token.

### Error: "HighLevel Agency API error (401)"

**Possible causes**:
- Invalid or expired Agency API token
- Token doesn't have Agency permissions

**Solution**:
- Verify the token in HighLevel Agency settings
- Generate a new Agency API token
- Ensure your account has Agency-level access

### Error: "HighLevel Agency API error (400/422)"

**Possible causes**:
- Invalid request payload
- Missing required fields in location creation request

**Solution**: Check HighLevel Agency API documentation for required fields and update the provisioning service accordingly.

### Error: "Failed to connect to HighLevel Agency API"

**Possible causes**:
- Network connectivity issues
- Incorrect `GHL_AGENCY_API_BASE` URL

**Solution**:
- Verify network connectivity
- Check that `GHL_AGENCY_API_BASE` is correct (default: `https://services.leadconnectorhq.com`)

## API Flow

```
User enables HighLevel app
    ↓
Backend checks GHL_AGENCY_TOKEN
    ↓
POST /locations to HighLevel Agency API
    ↓
HighLevel creates location/sub-account
    ↓
Returns location_id + api_token
    ↓
SynteraIQ stores location details
    ↓
HighLevel app enabled for workspace
```

## References

- [HighLevel Agency API Documentation](https://highlevel.stoplight.io/docs/integrations) (Agency API section)
- HighLevel Support: Contact HighLevel support for Agency account setup assistance

