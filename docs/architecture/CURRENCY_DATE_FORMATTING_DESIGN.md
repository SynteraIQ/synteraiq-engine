# Currency & Date Formatting Centralization Design Document

**Version**: 1.0
**Date**: 2025-01-14
**Status**: Design Phase
**Authors**: Engineering Team

---

## Table of Contents

1. [Executive Summary](#executive-summary)
2. [Current State Analysis](#current-state-analysis)
3. [Proposed Architecture](#proposed-architecture)
4. [Technical Specifications](#technical-specifications)
5. [Implementation Phases](#implementation-phases)
6. [Testing Strategy](#testing-strategy)
7. [Migration & Rollout](#migration--rollout)
8. [Appendices](#appendices)

---

## Executive Summary

### Problem Statement

The application currently has hardcoded currency symbols (₹) and date formats across the entire codebase:
- **Backend**: 14+ files with hardcoded INR currency
- **Frontend**: 51+ files with hardcoded ₹ symbols
- **Impact**: Cannot support multi-currency accounts (USD, EUR, GBP)

Despite having the infrastructure (Account.currency, BaseDisplayMapper, CurrencyService), these settings are not being used for formatting.

### Proposed Solution

Inject account settings into the formatting pipeline:

**Backend Flow**:
```
Account.currency → CurrentUser → Routers → Mappers → BaseDisplayMapper.format_currency()
```

**Frontend Flow**:
```
/api/v1/auth/me → AccountSettingsContext → Components → formatCurrency() utility
```

### Expected Outcomes

- ✅ Multi-currency support (INR, USD, EUR, GBP)
- ✅ Locale-aware date formatting
- ✅ Timezone-aware displays
- ✅ Single source of truth (Account settings)
- ✅ Zero breaking changes (backward compatible)

### Timeline

- **Phase 1-3 (Backend)**: 3 weeks
- **Phase 4-6 (Frontend)**: 3 weeks
- **Testing & Rollout**: 2 weeks
- **Total**: 8 weeks

---

## Current State Analysis

### Backend Audit Summary

#### Infrastructure (✅ Good)

**CurrencyService** (`core_platform/services/finance/budget/currency_service.py`):
- `get_account_currency(account_id)` - Fetches from Account.currency
- Supports INR (₹), USD ($), EUR (€), GBP (£)
- Has `format_amount()` method with locale formatting

**BaseDisplayMapper** (`api_gateway/mappers/base_display_mapper.py`):
- `format_currency(amount, currency="INR")` - Supports dynamic currency
- `format_display_date(dt, account_timezone)` - Supports timezone conversion
- Already exists, just not being used correctly

**Account Entity**:
- `currency` field (ISO 4217 code, default: 'INR')
- `timezone` field (IANA timezone, default: 'Asia/Kolkata')
- `language` field (BCP 47, default: 'en-IN')

#### Issues (❌ Bad)

1. **Hardcoded ₹ in Router Messages** (6 locations)
   ```python
   # api_gateway/routers/finance/capex/cross_utilization.py:263,314,780,850,914
   message=f"Allocated ₹{total_allocated:,.2f}"

   # api_gateway/routers/finance/capex/budget.py:307
   f"  Min Available: ₹{min_available}"
   ```

2. **Hardcoded Defaults in Mappers** (8 locations)
   ```python
   # api_gateway/mappers/finance/capex/approval.py:173,174,203-205,231-232,264
   "budget_available_display": "₹0.0L"
   "budget_requested_display": f"₹{amount}L"
   ```

3. **format_currency() Called Without Currency Parameter**
   ```python
   # All mappers default to "INR"
   ApprovalMapper.format_currency(amount)  # Missing currency param
   ```

4. **currency_utils.py Ignores Currency Parameter**
   ```python
   # core_platform/utils/currency_utils.py:34
   return "₹0"  # Always uses ₹ regardless of currency param
   ```

#### Critical Files

**Services**:
- `core_platform/services/finance/budget/currency_service.py` ✅
- `core_platform/services/finance/capex/proposal/proposal_service.py`
- `core_platform/services/finance/capex/budget/mutation_service.py`

**Mappers**:
- `api_gateway/mappers/base_display_mapper.py` ✅
- `api_gateway/mappers/finance/capex/approval.py` ❌
- `api_gateway/mappers/finance/capex/proposal.py` ❌
- `api_gateway/mappers/finance/budget_mapper.py` ❌
- `api_gateway/mappers/finance/capex/aop_mapper.py` ❌

**Routers**:
- `api_gateway/routers/finance/capex/*.py` ❌
- `api_gateway/routers/finance/budget/*.py` ❌

**Dependencies**:
- `api_gateway/dependencies/auth.py` ❌ (CurrentUser needs enhancement)

### Frontend Audit Summary

#### Infrastructure (✅ Good)

**Format Utilities** (`apps/admin/src/shared/utils/format.ts`):
```typescript
formatCurrency(amount: number): string {
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',  // ❌ Hardcoded
  }).format(amount);
}
```

**Date Formatter** (`apps/admin/src/shared/utils/date-formatter.ts`):
```typescript
const getUserLocale = (): string => {
  return 'en-IN'; // ❌ Hardcoded India locale
};
```

**Settings Infrastructure**:
- WorkspaceInfo has `default_currency` and `timezone` fields
- SignupResponse includes `account.currency`, `account.timezone`, `account.language`
- **NOT being used for formatting**

#### Issues (❌ Bad)

1. **Hardcoded ₹ Symbol** (51 files)
   - Approval matrix forms: 6 instances
   - API type definitions: Hardcoded defaults
   - Mock/test data: All use ₹
   - Component displays: Hardcoded symbols

2. **Hardcoded 'INR' Currency** (12 files)
   ```typescript
   new Intl.NumberFormat('en-IN', {
     currency: 'INR',  // ❌ Hardcoded
   })
   ```

3. **Hardcoded 'en-IN' Locale** (date-formatter.ts)
   - All date formatting assumes Indian locale
   - No timezone conversion
   - Hardcoded 12-hour format

4. **No AccountSettingsContext**
   - Settings exist but no way to access them in components
   - No React context provider
   - Each component would need to fetch independently

#### Critical Files

**Utilities**:
- `apps/admin/src/shared/utils/format.ts` ❌
- `apps/admin/src/shared/utils/date-formatter.ts` ❌

**Components** (51 files with hardcoded ₹):
- `apps/admin/src/features/capex/approval-matrix/ui/*.tsx`
- `apps/admin/src/features/capex/proposals/ui/*.tsx`
- `apps/admin/src/features/capex/approvals/*.tsx`
- `apps/admin/src/features/shared/budget/ui/*.tsx`

**Context Providers**:
- `apps/admin/src/shared/providers/WorkspaceContext.tsx` ⚠️ (has settings but unused)
- **MISSING**: `AccountSettingsContext.tsx` (needs to be created)

---

## Proposed Architecture

### Data Flow Diagram

```
┌─────────────────┐
│  Account Table  │
│  - currency     │──────┐
│  - timezone     │      │
│  - language     │      │
└─────────────────┘      │
                         ▼
                ┌─────────────────┐
                │ CurrencyService │
                │  .get_account_  │
                │   currency()    │
                └─────────────────┘
                         │
                         ▼
        ╔════════════════════════════════╗
        ║     BACKEND: CurrentUser       ║
        ║  Enhanced Dependency Injection ║
        ║                                ║
        ║  + account_currency: str       ║
        ║  + currency_symbol: str        ║
        ║  + account_timezone: str       ║
        ║  + locale: str                 ║
        ╚════════════════════════════════╝
                         │
           ┌─────────────┼─────────────┐
           ▼             ▼             ▼
        Router       Router        Router
           │             │             │
           └─────────────┼─────────────┘
                         │ Pass currency
                         ▼
                 ╔═══════════════╗
                 ║    Mappers    ║
                 ╚═══════════════╝
                         │
                         ▼
          ╔══════════════════════════╗
          ║   BaseDisplayMapper      ║
          ║  .format_currency(       ║
          ║    amount, currency      ║  ✅ Dynamic
          ║  )                       ║
          ╚══════════════════════════╝
                         │
                         ▼
                  API Response
                  {
                    amount_display: "$50K"  ✅
                  }
                         │
                         │ HTTP
                         ▼
        ╔════════════════════════════════╗
        ║    FRONTEND: React Query       ║
        ║   Fetch /api/v1/auth/me        ║
        ╚════════════════════════════════╝
                         │
                         ▼
        ╔════════════════════════════════╗
        ║  AccountSettingsContext        ║
        ║   Provider (React Context)     ║
        ║                                ║
        ║  currency: "USD"               ║
        ║  currencySymbol: "$"           ║
        ║  timezone: "America/New_York"  ║
        ║  locale: "en-US"               ║
        ╚════════════════════════════════╝
                         │
           ┌─────────────┼─────────────┐
           ▼             ▼             ▼
      Component     Component     Component
           │             │             │
           └─────────────┼─────────────┘
                         │ useAccountSettings()
                         ▼
          ╔══════════════════════════╗
          ║  Centralized Utilities   ║
          ║  - formatCurrency()      ║  ✅ Dynamic
          ║  - formatDate()          ║  ✅ Dynamic
          ║  - formatDateTime()      ║  ✅ Timezone-aware
          ╚══════════════════════════╝
                         │
                         ▼
                   UI Display
                   "$50,000" or "₹50L"  ✅
```

---

## Technical Specifications

> **ARCHITECTURE DECISION (2025-01-14)**:
>
> We decided to use a **simple constants module** (`core_platform/constants/currency.py`) instead of the more complex `CurrencyService` from the budget module. This follows the YAGNI principle - we don't need complex currency logic right now.
>
> **Implementation**:
> - Created `core_platform/constants/currency.py` with `CURRENCY_CONFIG` dict
> - Added helper functions: `get_currency_symbol()`, `get_currency_locale()`, `get_currency_name()`
> - This module is ~130 lines and has no external dependencies
>
> **Why**:
> - Budget module is not in use yet
> - We only need symbol/locale lookups, not currency conversions
> - Simple constants are easier to maintain and test
> - Can move to CurrencyService later if complex logic is needed
>
> The rest of this document references "CurrencyService" - mentally substitute with "currency constants module" where appropriate.

### Backend Changes

#### 1. Enhance CurrentUser Dependency

**File**: `api_gateway/dependencies/auth.py`

**Before**:
```python
class CurrentUser:
    id: UUID
    email: str
    account_id: UUID
    workspace_id: Optional[UUID]
```

**After**:
```python
class CurrentUser:
    id: UUID
    email: str
    account_id: UUID
    workspace_id: Optional[UUID]

    # NEW: Account Settings
    account_currency: str = "INR"           # From Account.currency
    currency_symbol: str = "₹"              # From currency constants
    account_timezone: str = "Asia/Kolkata"  # From Account.timezone
    locale: str = "en-IN"                   # From Account.language
```

**Update get_current_user()**:
```python
async def get_current_user(
    token: str = Depends(oauth2_scheme),
    session: AsyncSession = Depends(get_async_session)
) -> CurrentUser:
    # ... existing user authentication ...

    # Fetch account settings (with caching)
    account = await session.get(Account, user.account_id)

    # Get currency config from constants
    from core_platform.constants import get_currency_symbol, get_currency_locale
    currency_code = account.currency or "INR"

    return CurrentUser(
        id=user.id,
        email=user.email,
        account_id=user.account_id,
        workspace_id=workspace_id,
        # NEW
        account_currency=currency_code,
        currency_symbol=get_currency_symbol(currency_code),
        account_timezone=account.timezone or "Asia/Kolkata",
        locale=account.language or get_currency_locale(currency_code)
    )
```

**Performance**: Add Redis caching for account settings (optional Phase 2)

#### 2. Update All Mappers

**Pattern**: Add `currency` parameter to mapper methods

**Example - ApprovalMapper**:
```python
@classmethod
def to_list_item_response(
    cls,
    enriched_data: Dict[str, Any],
    currency: str = "INR"  # NEW parameter
) -> Dict[str, Any]:
    return {
        "amount": amount,
        "amount_display": cls.format_currency(amount, currency),  # Pass currency
        ...
    }
```

**Files to Update**:
- `api_gateway/mappers/finance/capex/approval.py` (8 format_currency calls)
- `api_gateway/mappers/finance/capex/proposal.py` (7 format_currency calls)
- `api_gateway/mappers/finance/budget_mapper.py` (15 format_currency calls)
- `api_gateway/mappers/finance/capex/aop_mapper.py` (20+ format_currency calls)
- `api_gateway/mappers/core/department.py` (2 format_currency calls)

#### 3. Update All Routers

**Pattern**: Pass currency from CurrentUser to mappers

**Example - Approval Router**:
```python
@router.get("/approvals")
async def list_approvals(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    result = await service.list_approvals(...)

    # Pass currency to mapper
    response_data = ApprovalMapper.to_list_item_response(
        result.data,
        currency=current_user.account_currency  # NEW
    )

    # Use currency symbol in messages
    return handler.success_response(
        data=response_data,
        message=f"Retrieved {count} approvals (amounts in {current_user.currency_symbol})"
    )
```

**Files to Update**:
- `api_gateway/routers/finance/capex/approval_matrix.py`
- `api_gateway/routers/finance/capex/proposal.py`
- `api_gateway/routers/finance/capex/cross_utilization.py` (6 hardcoded ₹)
- `api_gateway/routers/finance/capex/budget.py` (1 hardcoded ₹)
- `api_gateway/routers/finance/budget/*.py`

#### 4. Fix currency_utils.py

**File**: `core_platform/utils/currency_utils.py`

```python
def format_currency(
    amount: Optional[Decimal],
    currency: str = "LACS",
    locale: str = "en_IN"
) -> str:
    # Get currency config from constants module
    from core_platform.constants import CURRENCY_CONFIG, get_currency_symbol

    # Map LACS/CRORES to INR
    if currency.upper() in ["LACS", "LAKHS", "LAC", "CRORES", "CRORE", "CR"]:
        symbol = get_currency_symbol("INR")
        # ... existing Lacs/Crores logic with dynamic symbol
    else:
        # Use actual currency (USD, EUR, GBP)
        symbol = get_currency_symbol(currency.upper())
        formatted = f"{symbol}{amount_float:,.2f}"

    return formatted
```

### Frontend Changes

#### 1. Create AccountSettingsContext

**New File**: `apps/admin/src/shared/providers/AccountSettingsContext.tsx`

```typescript
interface AccountSettings {
  currency: string;           // "INR" | "USD" | "EUR" | "GBP"
  currencySymbol: string;     // "₹" | "$" | "€" | "£"
  timezone: string;           // "Asia/Kolkata" | "America/New_York"
  locale: string;             // "en-IN" | "en-US"
  country: string;            // "IND" | "USA"
}

export const AccountSettingsProvider: React.FC = ({ children }) => {
  const { data: user } = useAuth();  // Fetch from /api/v1/auth/me

  const settings: AccountSettings = {
    currency: user?.account?.currency || "INR",
    currencySymbol: getCurrencySymbol(user?.account?.currency),
    timezone: user?.account?.timezone || "Asia/Kolkata",
    locale: user?.account?.language || "en-IN",
    country: user?.account?.country || "IND"
  };

  return (
    <AccountSettingsContext.Provider value={settings}>
      {children}
    </AccountSettingsContext.Provider>
  );
};

export const useAccountSettings = () => {
  const context = useContext(AccountSettingsContext);
  if (!context) {
    throw new Error("useAccountSettings must be used within AccountSettingsProvider");
  }
  return context;
};
```

#### 2. Update Format Utilities

**File**: `apps/admin/src/shared/utils/format.ts`

```typescript
import { useAccountSettings } from '@/shared/providers/AccountSettingsContext';

export const formatCurrency = (amount: number): string => {
  const { currency, locale } = useAccountSettings();

  // For Indian locale, use custom Lacs/Crores formatting
  if (locale === 'en-IN' && currency === 'INR') {
    return formatIndianCurrency(amount);
  }

  // Standard Intl formatting for other currencies
  return new Intl.NumberFormat(locale, {
    style: 'currency',
    currency: currency,  // ✅ Dynamic
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  }).format(amount);
};
```

#### 3. Update Date Formatter

**File**: `apps/admin/src/shared/utils/date-formatter.ts`

```typescript
import { useAccountSettings } from '@/shared/providers/AccountSettingsContext';

const getUserLocale = (): string => {
  const { locale } = useAccountSettings();
  return locale || 'en-US';  // ✅ Dynamic with fallback
};

export const formatDateTime = (
  date: string | Date | null | undefined,
  options?: Intl.DateTimeFormatOptions
): string => {
  const { locale, timezone } = useAccountSettings();

  const defaultOptions: Intl.DateTimeFormatOptions = {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: locale === 'en-IN' || locale === 'en-US',  // ✅ Dynamic
    timeZone: timezone,  // ✅ Convert to user timezone
    ...options
  };

  return dateObj.toLocaleString(locale, defaultOptions);
};
```

#### 4. Remove Hardcoded Currency Symbols

**Pattern**: Replace hardcoded `₹` with `currencySymbol`

**Example - Approval Matrix Dialog**:
```typescript
// Before
<span className="...">₹</span>
placeholder="e.g., ₹5L-10L Budgeted"

// After
import { useAccountSettings } from '@/shared/providers/AccountSettingsContext';

const { currencySymbol } = useAccountSettings();

<span className="...">{currencySymbol}</span>
placeholder={`e.g., ${currencySymbol}5L-10L Budgeted`}
```

---

## Implementation Phases

### Phase 1: Backend Infrastructure (Week 1)

**Goal**: Set up currency/timezone injection without breaking existing functionality

**Tasks**:
1. Enhance `CurrentUser` class with new fields
2. Update `get_current_user()` to fetch account settings
3. Add tests for CurrentUser enhancement
4. Deploy to staging

**Deliverables**:
- Updated `api_gateway/dependencies/auth.py`
- Unit tests for account settings fetching
- Integration tests for CurrentUser

**Risk**: None (backward compatible, additive change)

### Phase 2: Backend Mappers (Week 2)

**Goal**: Update all mappers to accept and use currency parameter

**Tasks**:
1. Update `BaseDisplayMapper` date formatting methods
2. Update `ApprovalMapper` (8 locations)
3. Update `ProposalMapper` (7 locations)
4. Update `BudgetMapper` (15 locations)
5. Update `AOPMapper` (20+ locations)
6. Add mapper tests with different currencies

**Deliverables**:
- Updated mapper files (5 files)
- Unit tests for each mapper with USD/EUR/INR
- Documentation updates

**Risk**: Medium (many files, potential for regression)
**Mitigation**: Comprehensive test coverage for each mapper

### Phase 3: Backend Routers (Week 3)

**Goal**: Pass currency from CurrentUser to all mappers

**Tasks**:
1. Update approval routers (4 files)
2. Update proposal routers (3 files)
3. Update budget routers (5 files)
4. Update cross-utilization routers (1 file)
5. Replace hardcoded ₹ in response messages
6. Add integration tests

**Deliverables**:
- Updated router files (13 files)
- Integration tests with different currencies
- API documentation updates

**Risk**: Medium (user-facing changes)
**Mitigation**: Beta testing with test accounts

### Phase 4: Frontend Infrastructure (Week 4)

**Goal**: Create AccountSettingsContext and update utilities

**Tasks**:
1. Create `AccountSettingsContext.tsx`
2. Add to root layout provider tree
3. Update `format.ts` utility
4. Update `date-formatter.ts` utility
5. Add helper to get currency symbol
6. Add tests for utilities

**Deliverables**:
- `AccountSettingsContext.tsx`
- Updated format utilities (2 files)
- Unit tests for formatters
- Storybook examples

**Risk**: Low (infrastructure only)

### Phase 5: Frontend Component Migration (Weeks 5-6)

**Goal**: Remove all hardcoded currency symbols and local formatters

**Tasks**:
1. Update approval matrix forms (6 files)
2. Update approval components (10 files)
3. Update proposal components (15 files)
4. Update budget components (8 files)
5. Update API hooks (2 files)
6. Remove local formatCurrency implementations (12 locations)

**Deliverables**:
- Updated components (51 files)
- Visual regression tests
- QA test plan

**Risk**: High (many files, visual changes)
**Mitigation**:
- Automated visual regression testing
- Feature flag for gradual rollout
- Rollback plan ready

### Phase 6: Testing & Validation (Week 7)

**Goal**: Comprehensive testing across all currencies and locales

**Tasks**:
1. Create test accounts for USD, EUR, GBP, INR
2. Test all approval flows with different currencies
3. Test cross-utilization with currency mixing
4. Test date displays across timezones
5. Performance testing (caching)
6. Security review

**Deliverables**:
- Test report with screenshots
- Performance benchmarks
- Security audit report

**Risk**: Medium (may discover edge cases)

### Phase 7: Documentation & Rollout (Week 8)

**Goal**: Deploy to production with monitoring

**Tasks**:
1. Update API documentation
2. Update user documentation
3. Create admin guide for currency settings
4. Gradual rollout (10% → 50% → 100%)
5. Monitor error rates and performance
6. Gather user feedback

**Deliverables**:
- Updated documentation
- Rollout plan
- Monitoring dashboard
- Post-deployment report

---

## Testing Strategy

### Unit Tests

**Backend**:
```python
# Test CurrentUser with different currencies
def test_current_user_with_usd():
    user = CurrentUser(
        account_currency="USD",
        currency_symbol="$",
        ...
    )
    assert user.currency_symbol == "$"

# Test mappers with different currencies
def test_approval_mapper_usd():
    data = {...}
    result = ApprovalMapper.to_list_item_response(data, currency="USD")
    assert result["amount_display"] == "$50,000"

def test_approval_mapper_inr():
    data = {...}
    result = ApprovalMapper.to_list_item_response(data, currency="INR")
    assert result["amount_display"] == "₹50.00 L"
```

**Frontend**:
```typescript
// Test formatCurrency with different settings
describe('formatCurrency', () => {
  it('formats USD correctly', () => {
    mockAccountSettings({ currency: 'USD', locale: 'en-US' });
    expect(formatCurrency(50000)).toBe('$50,000');
  });

  it('formats INR in Lakhs', () => {
    mockAccountSettings({ currency: 'INR', locale: 'en-IN' });
    expect(formatCurrency(5000000)).toBe('₹50.00 L');
  });
});
```

### Integration Tests

**Backend**:
- Test full approval flow with USD account
- Test proposal creation with EUR account
- Test cross-utilization with currency mixing
- Test API responses have correct currency symbols

**Frontend**:
- Test approval chain displays correct currency
- Test proposal forms accept and display correct currency
- Test budget cards show correct formatting
- Test date displays in correct timezone

### E2E Tests

**Scenarios**:
1. Create INR account → Submit proposal → See ₹ throughout
2. Create USD account → Submit proposal → See $ throughout
3. Change account currency → Verify all displays update
4. Cross-utilization between INR and USD projects → Verify conversion

---

## Migration & Rollout

### Backward Compatibility

**No Breaking Changes**:
- Default currency remains "INR"
- Default locale remains "en-IN"
- Existing accounts continue working
- API response structure unchanged (only values change based on settings)

### Rollout Strategy

**Week 8: Staging Deployment**
1. Deploy backend changes to staging
2. Deploy frontend changes to staging
3. Create test accounts for each currency
4. Run full test suite
5. Manual QA testing
6. Performance benchmarking

**Week 8: Production Rollout**

**Day 1-2**: Backend Only (API Changes)
- Deploy backend changes to production
- All accounts continue using INR (default)
- Monitor for errors

**Day 3-4**: Frontend Rollout (10% of users)
- Feature flag enabled for 10% of users
- Monitor error rates, performance
- Gather user feedback

**Day 5-6**: Increase to 50%
- Feature flag enabled for 50% of users
- Continue monitoring

**Day 7**: Full Rollout (100%)
- Feature flag enabled for all users
- Remove feature flag code

### Rollback Plan

**If issues detected**:
1. Revert frontend deployment (serves old bundle)
2. Database unchanged (no data migration occurred)
3. Backend continues serving with fallback to INR
4. Investigate issue in staging
5. Fix and redeploy

---

## Appendices

### Appendix A: File Change Summary

**Backend** (20 files):
```
✏️  api_gateway/dependencies/auth.py
✏️  api_gateway/mappers/base_display_mapper.py
✏️  api_gateway/mappers/finance/capex/approval.py
✏️  api_gateway/mappers/finance/capex/proposal.py
✏️  api_gateway/mappers/finance/budget_mapper.py
✏️  api_gateway/mappers/finance/capex/aop_mapper.py
✏️  api_gateway/mappers/core/department.py
✏️  api_gateway/routers/finance/capex/approval_matrix.py
✏️  api_gateway/routers/finance/capex/proposal.py
✏️  api_gateway/routers/finance/capex/cross_utilization.py
✏️  api_gateway/routers/finance/capex/budget.py
✏️  api_gateway/routers/finance/budget/insights.py
✏️  api_gateway/routers/finance/budget/departments.py
✏️  api_gateway/routers/finance/budget/trends.py
✏️  core_platform/utils/currency_utils.py
🆕 tests/unit/mappers/test_approval_mapper_currency.py
🆕 tests/unit/mappers/test_proposal_mapper_currency.py
🆕 tests/integration/test_multi_currency_flow.py
🆕 docs/api/CURRENCY_FORMATTING.md
```

**Frontend** (60+ files):
```
🆕 apps/admin/src/shared/providers/AccountSettingsContext.tsx
✏️  apps/admin/src/shared/utils/format.ts
✏️  apps/admin/src/shared/utils/date-formatter.ts
✏️  apps/admin/src/shared/providers/WorkspaceContext.tsx
✏️  apps/admin/app/layout.tsx
✏️  apps/admin/src/features/capex/approval-matrix/ui/*.tsx (6 files)
✏️  apps/admin/src/features/capex/proposals/ui/*.tsx (15 files)
✏️  apps/admin/src/features/capex/approvals/*.tsx (10 files)
✏️  apps/admin/src/features/shared/budget/ui/*.tsx (8 files)
✏️  apps/admin/src/features/capex/approvals/api/*.ts (2 files)
🆕 apps/admin/src/shared/utils/__tests__/format.test.ts
🆕 apps/admin/src/shared/providers/__tests__/AccountSettings.test.tsx
🆕 docs/frontend/FORMATTING_GUIDE.md
```

### Appendix B: Supported Currencies

| Code | Symbol | Name | Supported |
|------|--------|------|-----------|
| INR  | ₹      | Indian Rupee | ✅ Phase 1 |
| USD  | $      | US Dollar | ✅ Phase 1 |
| EUR  | €      | Euro | ✅ Phase 1 |
| GBP  | £      | British Pound | ✅ Phase 1 |
| AUD  | A$     | Australian Dollar | ⏳ Phase 2 |
| CAD  | C$     | Canadian Dollar | ⏳ Phase 2 |

### Appendix C: Configuration Reference

**Backend - Account Table**:
```sql
CREATE TABLE accounts (
  id UUID PRIMARY KEY,
  currency VARCHAR(10) DEFAULT 'INR',  -- ISO 4217
  timezone VARCHAR(50) DEFAULT 'Asia/Kolkata',  -- IANA
  language VARCHAR(10) DEFAULT 'en-IN',  -- BCP 47
  ...
);
```

**Frontend - Environment Variables**:
```bash
# Optional: Override default polling/refresh behavior
NEXT_PUBLIC_CURRENCY_REFRESH_INTERVAL=60000  # 1 minute
```

---

## Success Criteria

### Functional Requirements
- ✅ USD account shows $ throughout UI and API responses
- ✅ EUR account shows € throughout UI and API responses
- ✅ GBP account shows £ throughout UI and API responses
- ✅ INR account shows ₹ and Lacs/Crores notation
- ✅ Dates display in user's timezone
- ✅ Date format follows locale (DD/MM/YYYY vs MM/DD/YYYY)

### Non-Functional Requirements
- ✅ No breaking changes to existing accounts
- ✅ API response time increase < 10ms
- ✅ Frontend render time unchanged
- ✅ No new errors in production
- ✅ 100% backward compatibility

### User Acceptance
- ✅ Admin can change account currency in settings
- ✅ All numbers update immediately after currency change
- ✅ Approval chain shows correct currency
- ✅ Budget cards show correct currency
- ✅ Proposal forms show correct currency symbol

---

**Document Version History**

| Version | Date | Changes | Author |
|---------|------|---------|--------|
| 1.0 | 2025-01-14 | Initial design document | Engineering Team |

---

**Next Steps**

1. Review and approve this design document
2. Prioritize implementation phases
3. Allocate resources (2 backend + 2 frontend developers)
4. Kick off Phase 1 (Backend Infrastructure)
5. Create detailed sprint plans for each phase
