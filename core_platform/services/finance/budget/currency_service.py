"""
Currency Service

Handles currency configuration and conversion for budget operations.
"""

from typing import Dict, Any, Optional, List
from uuid import UUID
from datetime import datetime
from decimal import Decimal
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from core_platform.entities.core.account import Account


class CurrencyService:
    """Service for managing currency operations."""
    
    # Default currency configurations
    CURRENCY_CONFIGS = {
        "INR": {
            "code": "INR",
            "symbol": "₹",
            "name": "Indian Rupee",
            "locale": "en-IN",
            "decimal_places": 2,
            "position": "prefix",
            "thousand_separator": ",",
            "decimal_separator": ".",
            "format_pattern": "₹ #,##,##0.00"
        },
        "USD": {
            "code": "USD",
            "symbol": "$",
            "name": "US Dollar",
            "locale": "en-US",
            "decimal_places": 2,
            "position": "prefix",
            "thousand_separator": ",",
            "decimal_separator": ".",
            "format_pattern": "$ #,###,##0.00"
        },
        "EUR": {
            "code": "EUR",
            "symbol": "€",
            "name": "Euro",
            "locale": "en-EU",
            "decimal_places": 2,
            "position": "prefix",
            "thousand_separator": ".",
            "decimal_separator": ",",
            "format_pattern": "€ #.###.##0,00"
        },
        "GBP": {
            "code": "GBP",
            "symbol": "£",
            "name": "British Pound",
            "locale": "en-GB",
            "decimal_places": 2,
            "position": "prefix",
            "thousand_separator": ",",
            "decimal_separator": ".",
            "format_pattern": "£ #,###,##0.00"
        }
    }
    
    def __init__(self, session: AsyncSession):
        """Initialize currency service."""
        self.session = session
    
    async def get_account_currency(self, account_id: UUID) -> Dict[str, Any]:
        """
        Get currency configuration for an account.
        """
        # Get account settings
        stmt = select(Account).where(Account.id == account_id)
        result = await self.session.execute(stmt)
        account = result.scalar_one_or_none()
        
        if account and account.currency:
            currency_code = account.currency
        else:
            currency_code = "INR"  # Default to INR
        
        return self.get_currency_config(currency_code)
    
    def get_currency_config(self, currency_code: str) -> Dict[str, Any]:
        """
        Get currency configuration by code.
        """
        config = self.CURRENCY_CONFIGS.get(currency_code, self.CURRENCY_CONFIGS["INR"])
        return {
            "code": config["code"],
            "symbol": config["symbol"],
            "locale": config["locale"],
            "decimal_places": config["decimal_places"]
        }
    
    def get_full_currency_config(self, currency_code: str) -> Dict[str, Any]:
        """
        Get full currency configuration including formatting details.
        """
        return self.CURRENCY_CONFIGS.get(currency_code, self.CURRENCY_CONFIGS["INR"])
    
    def get_supported_currencies(self) -> List[Dict[str, str]]:
        """
        Get list of supported currencies.
        """
        return [
            {
                "code": config["code"],
                "symbol": config["symbol"],
                "name": config["name"]
            }
            for config in self.CURRENCY_CONFIGS.values()
        ]
    
    def format_amount(
        self,
        amount: Decimal,
        currency_code: str,
        include_symbol: bool = True
    ) -> str:
        """
        Format amount according to currency configuration.
        """
        config = self.CURRENCY_CONFIGS.get(currency_code, self.CURRENCY_CONFIGS["INR"])
        
        # Convert to float for formatting
        amount_float = float(amount)
        
        # Basic formatting - this would be more sophisticated in production
        if currency_code == "INR":
            # Indian numbering system
            formatted = self._format_indian_number(amount_float)
        else:
            # Standard international formatting
            formatted = f"{amount_float:,.2f}"
        
        if include_symbol:
            if config["position"] == "prefix":
                return f"{config['symbol']} {formatted}"
            else:
                return f"{formatted} {config['symbol']}"
        
        return formatted
    
    def _format_indian_number(self, amount: float) -> str:
        """
        Format number according to Indian numbering system.
        """
        # Simple Indian number formatting
        # In production, use proper locale formatting
        s = f"{amount:.2f}"
        
        # Split into integer and decimal parts
        parts = s.split('.')
        integer_part = parts[0]
        decimal_part = parts[1] if len(parts) > 1 else "00"
        
        # Format integer part with Indian comma placement
        if len(integer_part) > 3:
            # Add commas for lakhs and crores
            result = integer_part[-3:]
            integer_part = integer_part[:-3]
            
            while len(integer_part) > 2:
                result = integer_part[-2:] + ',' + result
                integer_part = integer_part[:-2]
            
            if integer_part:
                result = integer_part + ',' + result
            
            return f"{result}.{decimal_part}"
        
        return s
    
    async def get_exchange_rates(self, base_currency: str = "INR") -> Dict[str, Any]:
        """
        Get exchange rates for currency conversion.
        
        Note: In production, this would fetch from an external API or database.
        """
        # Mock exchange rates
        rates = {
            "INR": {
                "USD": 0.012,
                "EUR": 0.011,
                "GBP": 0.0095
            },
            "USD": {
                "INR": 83.33,
                "EUR": 0.92,
                "GBP": 0.79
            },
            "EUR": {
                "INR": 90.91,
                "USD": 1.09,
                "GBP": 0.86
            },
            "GBP": {
                "INR": 105.26,
                "USD": 1.27,
                "EUR": 1.16
            }
        }
        
        return {
            "base": base_currency,
            "rates": rates.get(base_currency, rates["INR"]),
            "last_updated": datetime.utcnow().isoformat() + "Z"
        }
    
    def convert_currency(
        self,
        amount: Decimal,
        from_currency: str,
        to_currency: str,
        exchange_rate: Optional[Decimal] = None
    ) -> Decimal:
        """
        Convert amount from one currency to another.
        """
        if from_currency == to_currency:
            return amount
        
        if not exchange_rate:
            # In production, fetch real exchange rate
            # For now, use mock rates
            rates = {
                ("INR", "USD"): Decimal("0.012"),
                ("USD", "INR"): Decimal("83.33"),
                ("INR", "EUR"): Decimal("0.011"),
                ("EUR", "INR"): Decimal("90.91"),
                ("USD", "EUR"): Decimal("0.92"),
                ("EUR", "USD"): Decimal("1.09")
            }
            exchange_rate = rates.get((from_currency, to_currency), Decimal("1"))
        
        return amount * exchange_rate
    
    def to_smallest_unit(self, amount: Decimal, currency_code: str) -> int:
        """
        Convert amount to smallest currency unit (e.g., paise for INR, cents for USD).
        """
        config = self.CURRENCY_CONFIGS.get(currency_code, self.CURRENCY_CONFIGS["INR"])
        multiplier = 10 ** config["decimal_places"]
        return int(amount * multiplier)
    
    def from_smallest_unit(self, amount: int, currency_code: str) -> Decimal:
        """
        Convert from smallest currency unit to main unit.
        """
        config = self.CURRENCY_CONFIGS.get(currency_code, self.CURRENCY_CONFIGS["INR"])
        divisor = 10 ** config["decimal_places"]
        return Decimal(amount) / Decimal(divisor)