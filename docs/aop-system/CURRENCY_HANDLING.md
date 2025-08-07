# Multi-Currency Handling in AOP System

## Current Implementation Gaps

### Problem
When a user uploads a file with amounts like:
- `1000000` - Is this INR, USD, EUR?
- `$1,000,000` - Clearly USD
- `₹10,00,000` - Clearly INR (with Indian numbering)
- `EUR 1.000.000` - Clearly EUR

Currently, the system:
1. Strips all currency symbols
2. Defaults everything to USD
3. Loses currency context

## Recommended Solution

### 1. Currency Detection Strategy

```python
def detect_currency(value: str, context: Dict) -> Tuple[Decimal, str]:
    """
    Detect currency from value and context.
    
    Priority order:
    1. Explicit symbol in value (₹, $, €, £)
    2. Column header hint (e.g., "Cost_INR", "Budget_USD")
    3. Account default currency
    4. System default (USD)
    """
    
    # Check for currency symbols
    if '₹' in value or 'Rs' in value or 'INR' in value:
        return parse_indian_amount(value), 'INR'
    elif '$' in value or 'USD' in value:
        return parse_us_amount(value), 'USD'
    elif '€' in value or 'EUR' in value:
        return parse_european_amount(value), 'EUR'
    elif '£' in value or 'GBP' in value:
        return parse_uk_amount(value), 'GBP'
    
    # Check column header
    column_name = context.get('column_name', '').upper()
    if 'INR' in column_name:
        return parse_indian_amount(value), 'INR'
    elif 'USD' in column_name:
        return parse_us_amount(value), 'USD'
    
    # Use account default
    account_currency = context.get('account_currency', 'USD')
    return parse_amount_for_currency(value, account_currency), account_currency
```

### 2. Enhanced Database Schema

```sql
-- Add to accounts table
ALTER TABLE accounts ADD COLUMN default_currency VARCHAR(3) DEFAULT 'USD';
ALTER TABLE accounts ADD COLUMN secondary_currencies JSON;

-- Add to aop_projects table  
ALTER TABLE aop_projects ADD COLUMN display_currency VARCHAR(3);
ALTER TABLE aop_projects ADD COLUMN base_amount_usd DECIMAL(15,2);

-- Exchange rates table
CREATE TABLE exchange_rates (
    id UUID PRIMARY KEY,
    from_currency VARCHAR(3),
    to_currency VARCHAR(3),
    rate DECIMAL(10,6),
    effective_date DATE,
    source VARCHAR(50),
    created_at TIMESTAMP
);
```

### 3. Multi-Currency Upload Format

#### Option A: Explicit Currency Column
```csv
Project Name,Department,Amount,Currency,Type
Cloud Migration,IT,2500000,USD,growth
Local Server,IT,10000000,INR,maintenance
```

#### Option B: Currency in Column Headers
```csv
Project Name,Department,Cost_USD,Cost_INR,Type
Cloud Migration,IT,2500000,,growth
Local Server,IT,,10000000,maintenance
```

#### Option C: Currency Symbols in Values
```csv
Project Name,Department,Cost,Type
Cloud Migration,IT,$2500000,growth
Local Server,IT,₹1,00,00,000,maintenance
European Project,IT,€2000000,strategic
```

### 4. Implementation Changes

#### Update `_parse_amount` Method

```python
def _parse_amount_with_currency(self, value: Any, column_name: str = None) -> Tuple[Decimal, str]:
    """
    Parse amount and detect currency.
    
    Returns:
        Tuple of (amount, currency_code)
    """
    if value is None:
        raise ValueError("Amount is None")
    
    str_value = str(value).strip()
    original_value = str_value
    
    # Detect currency
    currency = 'USD'  # Default
    
    # Check for Indian Rupee
    if any(marker in str_value for marker in ['₹', 'Rs.', 'Rs', 'INR']):
        currency = 'INR'
        str_value = str_value.replace('₹', '').replace('Rs.', '').replace('Rs', '').replace('INR', '')
        # Handle Indian numbering (10,00,000)
        str_value = str_value.replace(',', '')
        
    # Check for US Dollar
    elif any(marker in str_value for marker in ['$', 'USD']):
        currency = 'USD'
        str_value = str_value.replace('$', '').replace('USD', '')
        str_value = str_value.replace(',', '')
        
    # Check for Euro
    elif any(marker in str_value for marker in ['€', 'EUR']):
        currency = 'EUR'
        str_value = str_value.replace('€', '').replace('EUR', '')
        # Handle European formatting (1.000.000,50)
        str_value = str_value.replace('.', '').replace(',', '.')
        
    # Check for British Pound
    elif any(marker in str_value for marker in ['£', 'GBP']):
        currency = 'GBP'
        str_value = str_value.replace('£', '').replace('GBP', '')
        str_value = str_value.replace(',', '')
    
    # Check column name hints
    elif column_name:
        col_upper = column_name.upper()
        if 'INR' in col_upper:
            currency = 'INR'
        elif 'USD' in col_upper:
            currency = 'USD'
        elif 'EUR' in col_upper:
            currency = 'EUR'
        elif 'GBP' in col_upper:
            currency = 'GBP'
    
    # If no currency detected, check account default
    if currency == 'USD' and not any(marker in original_value for marker in ['$', 'USD']):
        # Get account's default currency
        currency = self.account_currency or 'USD'
    
    # Clean and parse
    str_value = str_value.strip()
    amount = Decimal(str_value)
    
    return amount, currency
```

#### Update Year Allocation Extraction

```python
def _extract_year_allocations(self, row: Dict, total_budget: Decimal, 
                             budget_currency: str) -> List[Dict]:
    """Extract year allocations with currency support."""
    years = {}
    current_year = datetime.now().year
    
    for key, value in row.items():
        if not key or not value:
            continue
        
        key_upper = str(key).upper()
        
        # Parse year and currency from column
        # Examples: FY2025_Planned_INR, FY2025_USD, 2025_Budget_EUR
        for year in range(current_year, current_year + 7):
            if str(year) in key_upper or f'FY{year}' in key_upper:
                # Detect currency from column name
                column_currency = budget_currency  # Default to project currency
                for curr in ['INR', 'USD', 'EUR', 'GBP']:
                    if curr in key_upper:
                        column_currency = curr
                        break
                
                amount, detected_currency = self._parse_amount_with_currency(value, key)
                
                if year not in years:
                    years[year] = {
                        'fiscal_year': year,
                        'currency': detected_currency or column_currency,
                        'exchange_rate': self._get_exchange_rate(detected_currency, 'USD')
                    }
                
                # Determine field type
                if 'PLANNED' in key_upper or 'PLAN' in key_upper:
                    years[year]['planned'] = amount
                elif 'APPROVED' in key_upper:
                    years[year]['approved'] = amount
                elif 'ACTUAL' in key_upper:
                    years[year]['actuals_till_date'] = amount
                else:
                    years[year]['planned'] = amount
                
                break
    
    return list(years.values())
```

### 5. Exchange Rate Management

```python
class ExchangeRateService:
    """Service for managing currency exchange rates."""
    
    async def get_rate(self, from_currency: str, to_currency: str, 
                       date: datetime = None) -> Decimal:
        """
        Get exchange rate for currency pair.
        
        Priority:
        1. Database stored rates
        2. External API (if configured)
        3. Default rates
        """
        if from_currency == to_currency:
            return Decimal('1.0')
        
        # Check database
        rate = await self._get_stored_rate(from_currency, to_currency, date)
        if rate:
            return rate
        
        # Use external service
        if self.external_api_configured:
            rate = await self._fetch_external_rate(from_currency, to_currency)
            await self._store_rate(from_currency, to_currency, rate)
            return rate
        
        # Use defaults
        return self._get_default_rate(from_currency, to_currency)
    
    def _get_default_rate(self, from_currency: str, to_currency: str) -> Decimal:
        """Hardcoded rates for testing."""
        rates = {
            ('INR', 'USD'): Decimal('0.012'),  # 1 INR = 0.012 USD
            ('USD', 'INR'): Decimal('83.0'),   # 1 USD = 83 INR
            ('EUR', 'USD'): Decimal('1.08'),   # 1 EUR = 1.08 USD
            ('USD', 'EUR'): Decimal('0.93'),   # 1 USD = 0.93 EUR
            ('GBP', 'USD'): Decimal('1.27'),   # 1 GBP = 1.27 USD
            ('USD', 'GBP'): Decimal('0.79'),   # 1 USD = 0.79 GBP
        }
        return rates.get((from_currency, to_currency), Decimal('1.0'))
```

### 6. API Response with Currency

```json
{
  "project": {
    "id": "uuid",
    "name": "Cloud Migration",
    "total_budget": 2500000.0,
    "display_currency": "USD",
    "base_amount_usd": 2500000.0,
    "years": [
      {
        "fiscal_year": 2025,
        "planned": 1000000.0,
        "approved": 900000.0,
        "currency": "USD",
        "exchange_rate": 1.0,
        "amount_in_currency": 1000000.0
      }
    ]
  }
}

// For INR project
{
  "project": {
    "id": "uuid",
    "name": "Local Infrastructure",
    "total_budget": 10000000.0,
    "display_currency": "INR",
    "base_amount_usd": 120481.93,  // Converted
    "years": [
      {
        "fiscal_year": 2025,
        "planned": 5000000.0,
        "approved": 4500000.0,
        "currency": "INR",
        "exchange_rate": 83.0,
        "amount_in_currency": 5000000.0
      }
    ]
  }
}
```

### 7. Dashboard with Multi-Currency

```json
{
  "total_projects": 26,
  "total_budget_usd": 36200000.0,  // All converted to USD
  "currency_breakdown": {
    "USD": {
      "projects": 15,
      "total": 25000000.0
    },
    "INR": {
      "projects": 8,
      "total": 500000000.0,
      "total_usd": 6024096.39
    },
    "EUR": {
      "projects": 3,
      "total": 4629629.63,
      "total_usd": 5000000.0
    }
  },
  "by_department": [
    {
      "dept_name": "IT Department",
      "project_count": 5,
      "total_budget_usd": 9900000.0,
      "currencies": ["USD", "INR", "EUR"]
    }
  ]
}
```

## Configuration Options

### 1. Account-Level Settings

```python
class AccountSettings:
    default_currency: str = "USD"  # Default for ambiguous amounts
    allowed_currencies: List[str] = ["USD", "INR", "EUR", "GBP"]
    number_format: str = "US"  # US, IN (Indian), EU (European)
    require_explicit_currency: bool = False  # Force currency specification
```

### 2. System-Level Settings

```python
CURRENCY_CONFIG = {
    "default_currency": "USD",
    "exchange_rate_provider": "fixer.io",  # or "manual", "ecb"
    "update_frequency": "daily",
    "fallback_on_error": True,
    "supported_currencies": ["USD", "INR", "EUR", "GBP", "JPY", "CNY"]
}
```

### 3. Upload Options

```python
class UploadOptions:
    currency_detection: str = "auto"  # auto, manual, column
    default_currency: str = None  # Override account default
    exchange_rate_date: date = None  # Historical rates
    normalize_to_usd: bool = True  # Store USD equivalent
```

## Best Practices

### 1. Clear Documentation
Always document expected currency format in:
- Upload templates
- API documentation
- User guides

### 2. Explicit is Better
Encourage users to:
- Include currency column
- Use currency symbols
- Name columns with currency (Cost_INR)

### 3. Validation Feedback
Provide clear messages:
```json
{
  "warnings": [
    "Row 2: Amount '1000000' assumed to be in USD (account default)",
    "Row 5: Currency detected as INR from ₹ symbol",
    "Row 8: Multiple currencies in project years (USD and INR)"
  ]
}
```

### 4. Audit Trail
Log currency decisions:
```json
{
  "upload_metadata": {
    "detected_currencies": ["USD", "INR"],
    "default_used": "USD",
    "exchange_rates": {
      "INR_USD": 0.012,
      "rate_date": "2025-08-06"
    }
  }
}
```

## Implementation Priority

### Phase 1: Basic Detection (Quick Win)
- Detect currency symbols ($, ₹, €, £)
- Store detected currency
- Display with proper formatting

### Phase 2: Account Defaults
- Add default_currency to accounts
- Use for ambiguous amounts
- Allow user preference

### Phase 3: Exchange Rates
- Store rates in database
- Convert to base currency
- Show both original and converted

### Phase 4: Advanced Features
- Multi-currency budgets
- Historical rate tracking
- Currency trend analysis

## Testing Scenarios

### Test Case 1: Mixed Currencies
```csv
Project,Department,Cost
Project A,IT,$1000000
Project B,IT,₹8300000
Project C,IT,€925926
```
All should equal ~$1M USD when converted.

### Test Case 2: Column Headers
```csv
Project,Department,Cost_INR,Cost_USD
Project A,IT,8300000,
Project B,IT,,100000
```

### Test Case 3: No Currency Info
```csv
Project,Department,Cost
Project A,IT,1000000
```
Should use account default or prompt user.

## User Interface Recommendations

### Upload Dialog
```
┌─────────────────────────────────────┐
│ Upload AOP Projects                 │
├─────────────────────────────────────┤
│ File: [projects.xlsx] [Browse]      │
│                                      │
│ Currency Settings:                  │
│ ○ Auto-detect from file             │
│ ● Use account default (USD)         │
│ ○ Specify: [USD ▼]                  │
│                                      │
│ □ Show currency warnings             │
│ □ Convert all to USD                 │
│                                      │
│ [Cancel] [Upload]                   │
└─────────────────────────────────────┘
```

### Validation Results
```
Upload Summary:
✅ 15 projects uploaded successfully

Currency Detection:
- 10 projects in USD (detected from $ symbol)
- 3 projects in INR (detected from ₹ symbol)  
- 2 projects in USD (used account default)

Exchange Rates Applied:
- INR to USD: 0.012 (as of 2025-08-06)
- EUR to USD: 1.08 (as of 2025-08-06)

Total Budget: $36,200,000 USD
```

## Conclusion

Proper currency handling requires:
1. **Detection** from symbols, columns, or defaults
2. **Storage** of original currency and amounts
3. **Conversion** for aggregation and reporting
4. **Display** in user's preferred currency
5. **Audit** of all currency decisions

This ensures accurate financial reporting across global organizations with multi-currency operations.