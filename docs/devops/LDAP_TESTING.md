# LDAP Configuration and Testing Guide

This guide covers how to configure and test LDAP authentication for SynteraIQ Engine (e.g., GMR corporate directory). LDAP is used to verify user credentials against an Active Directory or LDAP server before provisioning or looking up users in the application database.

---

## Environment Variables

All LDAP settings are read from environment variables. Add these to `.env` or docker-compose `environment`:

| Variable | Required | Description |
|----------|----------|-------------|
| `LDAP_AUTH_ENABLED` | Yes | Set to `true` to enable LDAP auth |
| `LDAP_SERVER_URI` | Yes | LDAP server URI, e.g. `ldap://ldap.gmrgroup.int:389` or `ldaps://ldap.gmrgroup.int:636` |
| `LDAP_BASE_DN` | Yes | Base DN for search, e.g. `DC=gmrgroup,DC=int` |
| `LDAP_DIRECT_BIND_TEMPLATE` | For direct bind | Template for bind DN, e.g. `{username}@gmrgroup.int` |
| `LDAP_BIND_DN` | For search+bind | Service account DN, e.g. `CN=svc_ldap,OU=ServiceAccounts,DC=gmrgroup,DC=int` |
| `LDAP_BIND_PASSWORD` | For search+bind | Service account password |
| `LDAP_USER_SEARCH_FILTER` | Optional | Filter for user lookup, e.g. `(&(objectClass=user)(sAMAccountName={username}))` |
| `LDAP_USER_ATTRIBUTE_EMAIL` | Optional | Attribute for email (default: `mail`) |
| `LDAP_USER_ATTRIBUTE_FIRST_NAME` | Optional | Attribute for first name (default: `givenName`) |
| `LDAP_USER_ATTRIBUTE_LAST_NAME` | Optional | Attribute for last name (default: `sn`) |
| `LDAP_CONNECT_TIMEOUT` | Optional | Connect timeout in seconds (default: `10`) |
| `LDAP_RECEIVE_TIMEOUT` | Optional | Receive timeout in seconds (default: `10`) |
| `LDAP_USE_EXTERNAL_API` | For API mode | Set to `true` to use an external LDAP gateway HTTP API instead of direct ldap3 |
| `LDAP_EXTERNAL_API_URL` | For API mode | URL of the login API (default: GHIAL LDAP gateway URL) |
| `LDAP_EXTERNAL_API_TIMEOUT` | Optional | HTTP timeout in seconds (default: `10`) |

---

## Authentication Modes

### 0. LDAP via external HTTP API

Credential verification is done by calling an external HTTP API (e.g. GHIAL LDAP gateway) with GET and query params `username` and `password`. The login field is sent as `username` and can be **email or employee ID** (validation is relaxed when this mode is on).

**Required env:**
- `LDAP_AUTH_ENABLED=true`
- `LDAP_USE_EXTERNAL_API=true`
- `LDAP_EXTERNAL_API_URL` (optional; has a default)

**Example .env:**
```bash
LDAP_AUTH_ENABLED=true
LDAP_USE_EXTERNAL_API=true
LDAP_EXTERNAL_API_URL=https://ghialpaxloads.ghialapps.in/LDAPAcessHUB/api/login
LDAP_EXTERNAL_API_TIMEOUT=10
```

Users can sign in with either email or employee ID in the same login field. Ensure users are provisioned in the app (with matching email/identifier) before login.

---

## Authentication Modes (direct ldap3)

### 1. Direct Bind (userPrincipalName style)

User logs in with email or username; the system binds using a template like `{username}@gmrgroup.int`.

**Required env:**
- `LDAP_AUTH_ENABLED=true`
- `LDAP_SERVER_URI`
- `LDAP_BASE_DN`
- `LDAP_DIRECT_BIND_TEMPLATE` (e.g. `{username}@gmrgroup.int`)

**Example .env:**
```bash
LDAP_AUTH_ENABLED=true
LDAP_SERVER_URI=ldaps://ldap.gmrgroup.int:636
LDAP_BASE_DN=DC=gmrgroup,DC=int
LDAP_DIRECT_BIND_TEMPLATE={username}@gmrgroup.int
LDAP_USER_SEARCH_FILTER=(&(objectClass=user)(sAMAccountName={username}))
LDAP_USER_ATTRIBUTE_EMAIL=mail
LDAP_USER_ATTRIBUTE_FIRST_NAME=givenName
LDAP_USER_ATTRIBUTE_LAST_NAME=sn
```

### 2. Search-then-Bind (service account)

Service account binds first, searches for the user, then binds as the user to verify the password.

**Required env:**
- `LDAP_AUTH_ENABLED=true`
- `LDAP_SERVER_URI`
- `LDAP_BASE_DN`
- `LDAP_BIND_DN`
- `LDAP_BIND_PASSWORD`
- `LDAP_USER_SEARCH_FILTER` (must contain `{username}`)

**Example .env:**
```bash
LDAP_AUTH_ENABLED=true
LDAP_SERVER_URI=ldaps://ldap.gmrgroup.int:636
LDAP_BASE_DN=DC=gmrgroup,DC=int
LDAP_BIND_DN=CN=svc_ldap,OU=ServiceAccounts,DC=gmrgroup,DC=int
LDAP_BIND_PASSWORD=your_service_account_password
LDAP_USER_SEARCH_FILTER=(&(objectClass=user)(mail={username}))
LDAP_USER_ATTRIBUTE_EMAIL=mail
LDAP_USER_ATTRIBUTE_FIRST_NAME=givenName
LDAP_USER_ATTRIBUTE_LAST_NAME=sn
```

---

## Testing LDAP Locally

### 1. Start a test LDAP server (optional)

Use [ForgeRock Directory Services](https://directory.apache.org/apacheds/) or [OpenLDAP Docker image](https://hub.docker.com/_/openldap) for local testing:

```bash
# Example: OpenLDAP via Docker
docker run -d --name ldap-test \
  -e LDAP_ORGANISATION="Test Org" \
  -e LDAP_DOMAIN="test.local" \
  -e LDAP_BASE_DN="dc=test,dc=local" \
  -e LDAP_ADMIN_PASSWORD=admin \
  -p 389:389 \
  osixia/openldap:1.5.0
```

Adjust env vars to match your test LDAP schema.

### 2. Run Python connectivity test

```python
# test_ldap.py
import os
os.environ["LDAP_AUTH_ENABLED"] = "true"
os.environ["LDAP_SERVER_URI"] = "ldap://localhost:389"
os.environ["LDAP_BASE_DN"] = "dc=test,dc=local"
os.environ["LDAP_DIRECT_BIND_TEMPLATE"] = "cn={username},dc=test,dc=local"

from core_platform.services.ldap_service import verify_credentials

result = verify_credentials("your_test_user", "your_test_password")
print("LDAP result:", result)
```

Run from the engine root:
```bash
cd synteraiq-engine
python -c "
import os
os.environ['LDAP_AUTH_ENABLED'] = 'true'
os.environ['LDAP_SERVER_URI'] = 'ldap://your-ldap-host:389'
os.environ['LDAP_BASE_DN'] = 'DC=gmrgroup,DC=int'
os.environ['LDAP_DIRECT_BIND_TEMPLATE'] = '{username}@gmrgroup.int'
from core_platform.services.ldap_service import verify_credentials
r = verify_credentials('your_email@gmrgroup.int', 'your_password')
print('OK' if r else 'FAIL')
"
```

### 3. Test via login API

```bash
curl -X POST https://3.110.126.182/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "your_email@gmrgroup.int", "password": "your_password"}'
```

---

## Common Issues and Troubleshooting

| Symptom | Possible cause | Action |
|---------|----------------|--------|
| `LDAP auth not configured` | `LDAP_AUTH_ENABLED` not `true` or required vars missing | Check env vars; ensure `LDAP_SERVER_URI`, `LDAP_BASE_DN` and either `LDAP_DIRECT_BIND_TEMPLATE` or (`LDAP_BIND_DN` + `LDAP_BIND_PASSWORD` + `LDAP_USER_SEARCH_FILTER`) are set |
| Connection timeout | Firewall, wrong host/port, TLS required | Verify `LDAP_SERVER_URI` (use `ldaps://` for 636), network access |
| Bind failed | Wrong credentials, wrong bind DN template | Check `LDAP_DIRECT_BIND_TEMPLATE` format (e.g. `{username}@domain`) or service account |
| User not found | Search filter or base DN incorrect | Adjust `LDAP_USER_SEARCH_FILTER` and `LDAP_BASE_DN`; verify attribute names |
| ldap3 not available | Missing dependency | Run `pip install ldap3` (not needed when using external API) |
| External API non-2xx / timeout | Wrong URL, network, or invalid credentials | Check `LDAP_EXTERNAL_API_URL`, network/firewall; ensure httpx is installed |

---

## User Provisioning

**Add User (admin):** Admins can create users with either a full email or an employee/user ID. LDAP resolution is optional: when the corporate directory is configured, the engine may resolve the ID to an email; if LDAP is disabled or resolution fails, the value entered is stored as the sign-in identifier and creation still succeeds. No LDAP connection or permissions are required to add a user.

When LDAP auth succeeds at login:

1. The engine looks up the user by email (from LDAP attributes) or by the original identifier (e.g. employee ID) in the application database.
2. If the user exists, login completes.
3. If the user does not exist, the engine returns an error and the user must be provisioned (e.g., by an admin) before they can log in.

Ensure LDAP users are provisioned in the SynteraIQ user table (or via sign-up flow if enabled) before expecting successful login.

---

## Related Files

- [core_platform/services/ldap_service.py](../../core_platform/services/ldap_service.py) – LDAP verification logic
- [core_platform/services/auth_service.py](../../core_platform/services/auth_service.py) – Auth flow that calls LDAP
- [core_platform/config.py](../../core_platform/config.py) – LDAP env variable definitions

---

**Last updated:** February 2025
