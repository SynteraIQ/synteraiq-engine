"""
Currency Conversion Service

Handles multi-currency operations, exchange rates, and conversions.
"""

from typing import Dict, Optional, Tuple
from decimal import Decimal
from datetime import datetime, date
import logging

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

logger = logging.getLogger(__name__)


class CurrencyService:
    """Service for handling currency conversions and exchange rates"""
    
    # Default exchange rates (to USD)
    DEFAULT_RATES = {
        ('USD', 'USD'): Decimal('1.0'),
        ('INR', 'USD'): Decimal('0.012'),  # 1 INR = 0.012 USD
        ('USD', 'INR'): Decimal('83.0'),   # 1 USD = 83 INR
        ('EUR', 'USD'): Decimal('1.08'),   # 1 EUR = 1.08 USD
        ('USD', 'EUR'): Decimal('0.93'),   # 1 USD = 0.93 EUR
        ('GBP', 'USD'): Decimal('1.27'),   # 1 GBP = 1.27 USD
        ('USD', 'GBP'): Decimal('0.79'),   # 1 USD = 0.79 GBP
        ('JPY', 'USD'): Decimal('0.0067'), # 1 JPY = 0.0067 USD
        ('USD', 'JPY'): Decimal('149.0'),  # 1 USD = 149 JPY
        ('CNY', 'USD'): Decimal('0.14'),   # 1 CNY = 0.14 USD
        ('USD', 'CNY'): Decimal('7.15'),   # 1 USD = 7.15 CNY
    }
    
    # Currency symbols for display
    CURRENCY_SYMBOLS = {
        'USD': '$',
        'INR': '₹',
        'EUR': '€',
        'GBP': '£',
        'JPY': '¥',
        'CNY': '¥',
        'AUD': 'A$',
        'CAD': 'C$',
        'CHF': 'Fr.',
        'SEK': 'kr'
    }
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def get_exchange_rate(
        self,
        from_currency: str,
        to_currency: str,
        rate_date: Optional[date] = None
    ) -> Decimal:
        """
        Get exchange rate between two currencies.
        
        Args:
            from_currency: Source currency code
            to_currency: Target currency code
            rate_date: Optional date for historical rates
            
        Returns:
            Exchange rate as Decimal
        """
        # Same currency = 1.0
        if from_currency == to_currency:
            return Decimal('1.0')
        
        # Try to get from database (if exchange_rates table exists)
        rate = await self._get_stored_rate(from_currency, to_currency, rate_date)
        if rate:
            return rate
        
        # Fall back to default rates
        return self._get_default_rate(from_currency, to_currency)
    
    def _get_default_rate(self, from_currency: str, to_currency: str) -> Decimal:
        """Get default exchange rate from hardcoded values"""
        # Direct rate
        if (from_currency, to_currency) in self.DEFAULT_RATES:
            return self.DEFAULT_RATES[(from_currency, to_currency)]
        
        # Try inverse
        if (to_currency, from_currency) in self.DEFAULT_RATES:
            return Decimal('1.0') / self.DEFAULT_RATES[(to_currency, from_currency)]
        
        # Try via USD as intermediate
        if from_currency != 'USD' and to_currency != 'USD':
            from_to_usd = self._get_default_rate(from_currency, 'USD')
            usd_to_target = self._get_default_rate('USD', to_currency)
            return from_to_usd * usd_to_target
        
        # Default to 1.0 if no rate found
        logger.warning(f"No exchange rate found for {from_currency} to {to_currency}, using 1.0")
        return Decimal('1.0')
    
    async def _get_stored_rate(
        self,
        from_currency: str,
        to_currency: str,
        rate_date: Optional[date] = None
    ) -> Optional[Decimal]:
        """Get exchange rate from database (placeholder for future implementation)"""
        # TODO: Implement when exchange_rates table is added
        return None
    
    def convert_amount(
        self,
        amount: Decimal,
        from_currency: str,
        to_currency: str,
        exchange_rate: Optional[Decimal] = None
    ) -> Tuple[Decimal, Decimal]:
        """
        Convert amount between currencies.
        
        Args:
            amount: Amount to convert
            from_currency: Source currency
            to_currency: Target currency
            exchange_rate: Optional pre-fetched rate
            
        Returns:
            Tuple of (converted_amount, exchange_rate_used)
        """
        if from_currency == to_currency:
            return amount, Decimal('1.0')
        
        if exchange_rate is None:
            exchange_rate = self._get_default_rate(from_currency, to_currency)
        
        converted = amount * exchange_rate
        return converted, exchange_rate
    
    def format_currency(
        self,
        amount: Decimal,
        currency: str,
        use_symbol: bool = True
    ) -> str:
        """
        Format amount with currency symbol or code.
        
        Args:
            amount: Amount to format
            currency: Currency code
            use_symbol: Use symbol instead of code
            
        Returns:
            Formatted string
        """
        if use_symbol and currency in self.CURRENCY_SYMBOLS:
            symbol = self.CURRENCY_SYMBOLS[currency]
            
            # Special formatting for INR (Indian numbering)
            if currency == 'INR':
                return f"{symbol}{self._format_indian_number(amount)}"
            
            # European style for EUR
            elif currency == 'EUR':
                formatted = f"{amount:,.2f}".replace(',', 'X').replace('.', ',').replace('X', '.')
                return f"{symbol}{formatted}"
            
            # Standard formatting
            else:
                return f"{symbol}{amount:,.2f}"
        else:
            return f"{amount:,.2f} {currency}"
    
    def _format_indian_number(self, amount: Decimal) -> str:
        """Format number in Indian numbering system (lakhs, crores)"""
        amount_str = f"{amount:.2f}"
        integer_part, decimal_part = amount_str.split('.')
        
        # Convert to integer for formatting
        integer_val = int(integer_part)
        
        if integer_val < 1000:
            return amount_str
        
        # Format with Indian grouping
        result = []
        temp = str(integer_val)
        
        # Last 3 digits
        if len(temp) > 3:
            result.append(temp[-3:])
            temp = temp[:-3]
            
            # Groups of 2
            while len(temp) > 2:
                result.append(temp[-2:])
                temp = temp[:-2]
            
            if temp:
                result.append(temp)
            
            formatted = ','.join(reversed(result))
        else:
            formatted = temp
        
        return f"{formatted}.{decimal_part}"
    
    def detect_currency_from_string(self, value: str) -> Tuple[Decimal, str]:
        """
        Detect currency from a string value and parse amount.
        
        Args:
            value: String containing amount and possibly currency symbol
            
        Returns:
            Tuple of (amount, detected_currency)
        """
        original = value
        value = value.strip()
        
        # Check for currency symbols
        for currency, symbol in self.CURRENCY_SYMBOLS.items():
            if symbol in value:
                # Remove symbol and parse
                value = value.replace(symbol, '').strip()
                
                # Handle different number formats
                if currency == 'INR':
                    # Indian format: 10,00,000
                    value = value.replace(',', '')
                elif currency == 'EUR':
                    # European format: 1.000.000,50
                    value = value.replace('.', '').replace(',', '.')
                else:
                    # Standard format: 1,000,000.50
                    value = value.replace(',', '')
                
                try:
                    amount = Decimal(value)
                    return amount, currency
                except:
                    logger.warning(f"Failed to parse amount from {original}")
                    raise ValueError(f"Invalid amount format: {original}")
        
        # Check for currency codes
        for currency in ['USD', 'INR', 'EUR', 'GBP', 'JPY', 'CNY']:
            if currency in value.upper():
                value = value.upper().replace(currency, '').strip()
                value = value.replace(',', '')
                
                try:
                    amount = Decimal(value)
                    return amount, currency
                except:
                    pass
        
        # No currency detected, parse as number
        value = value.replace(',', '')
        try:
            amount = Decimal(value)
            return amount, 'USD'  # Default to USD
        except:
            raise ValueError(f"Cannot parse amount from: {original}")
    
    def validate_currency_conversion(
        self,
        amount_in_currency: Decimal,
        currency: str,
        exchange_rate: Decimal,
        amount_in_base: Decimal,
        base_currency: str = 'USD',
        tolerance: Decimal = Decimal('0.01')
    ) -> bool:
        """
        Validate that currency conversion is correct within tolerance.
        
        Args:
            amount_in_currency: Original amount
            currency: Original currency code
            exchange_rate: Exchange rate used
            amount_in_base: Computed base amount
            base_currency: Base currency code
            tolerance: Acceptable difference
            
        Returns:
            True if valid
            
        Raises:
            ValueError if conversion is incorrect
        """
        if currency == base_currency:
            if exchange_rate != Decimal('1.0'):
                raise ValueError(f"Exchange rate should be 1.0 for same currency {currency}")
            if abs(amount_in_currency - amount_in_base) > tolerance:
                raise ValueError(f"Amounts should match for same currency: {amount_in_currency} != {amount_in_base}")
        else:
            computed = amount_in_currency * exchange_rate
            if abs(computed - amount_in_base) > tolerance:
                raise ValueError(
                    f"Currency conversion mismatch: "
                    f"{amount_in_currency} {currency} * {exchange_rate} = {computed} {base_currency}, "
                    f"but amount_in_base is {amount_in_base} {base_currency}"
                )
        return True


# Singleton instance
_currency_service = None

def get_currency_service(session: AsyncSession) -> CurrencyService:
    """Get or create currency service instance"""
    global _currency_service
    if _currency_service is None:
        _currency_service = CurrencyService(session)
    return _currency_service