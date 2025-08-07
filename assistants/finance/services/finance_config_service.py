"""
Finance Configuration Service

Provides centralized access to financial configuration settings,
including account base currency and other finance-related configurations.
"""

from typing import Optional, Dict, Any
from uuid import UUID
from decimal import Decimal
import logging
from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from core_platform.entities.core import Account
from core_platform.data_layer.core_repository import AccountRepository

logger = logging.getLogger(__name__)


class FinanceConfigService:
    """Service for managing financial configuration and settings"""
    
    # Default currency if account not found or no currency set
    DEFAULT_CURRENCY = "USD"
    
    # Supported currencies with their metadata
    SUPPORTED_CURRENCIES = {
        "USD": {"symbol": "$", "name": "US Dollar", "decimal_places": 2},
        "INR": {"symbol": "₹", "name": "Indian Rupee", "decimal_places": 2},
        "EUR": {"symbol": "€", "name": "Euro", "decimal_places": 2},
        "GBP": {"symbol": "£", "name": "British Pound", "decimal_places": 2},
        "JPY": {"symbol": "¥", "name": "Japanese Yen", "decimal_places": 0},
        "CNY": {"symbol": "¥", "name": "Chinese Yuan", "decimal_places": 2},
        "AUD": {"symbol": "A$", "name": "Australian Dollar", "decimal_places": 2},
        "CAD": {"symbol": "C$", "name": "Canadian Dollar", "decimal_places": 2},
        "CHF": {"symbol": "Fr.", "name": "Swiss Franc", "decimal_places": 2},
        "SEK": {"symbol": "kr", "name": "Swedish Krona", "decimal_places": 2},
        "SGD": {"symbol": "S$", "name": "Singapore Dollar", "decimal_places": 2},
        "AED": {"symbol": "د.إ", "name": "UAE Dirham", "decimal_places": 2},
    }
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.account_repo = AccountRepository(session)
        self._cache: Dict[UUID, str] = {}
    
    async def get_base_currency(self, account_id: UUID) -> str:
        """
        Get the base currency for an account.
        
        This is the primary method that should be used throughout the system
        to determine what currency to use for financial calculations and storage.
        
        Args:
            account_id: The account UUID
            
        Returns:
            Currency code (e.g., "USD", "INR", "EUR")
            
        Example:
            >>> service = FinanceConfigService(session)
            >>> currency = await service.get_base_currency(account_id)
            >>> print(currency)  # "INR" (from account.currency field)
        """
        # Check cache first
        if account_id in self._cache:
            return self._cache[account_id]
        
        try:
            # Get account from database
            account = await self.account_repo.get_by_id(account_id)
            
            if account and account.currency:
                currency = account.currency.upper()
                # Validate it's a supported currency
                if currency in self.SUPPORTED_CURRENCIES:
                    self._cache[account_id] = currency
                    return currency
                else:
                    logger.warning(
                        f"Account {account_id} has unsupported currency '{currency}', "
                        f"falling back to {self.DEFAULT_CURRENCY}"
                    )
            else:
                logger.warning(
                    f"Account {account_id} not found or has no currency set, "
                    f"using default {self.DEFAULT_CURRENCY}"
                )
        except Exception as e:
            logger.error(f"Error fetching base currency for account {account_id}: {e}")
        
        # Return default if account not found or error
        return self.DEFAULT_CURRENCY
    
    async def get_currency_config(self, account_id: UUID) -> Dict[str, Any]:
        """
        Get complete currency configuration for an account.
        
        Returns:
            Dictionary with currency details including symbol, name, decimal places
        """
        currency_code = await self.get_base_currency(account_id)
        
        config = self.SUPPORTED_CURRENCIES.get(
            currency_code,
            {
                "symbol": currency_code,
                "name": currency_code,
                "decimal_places": 2
            }
        )
        
        return {
            "code": currency_code,
            **config
        }
    
    async def get_financial_settings(self, account_id: UUID) -> Dict[str, Any]:
        """
        Get all financial settings for an account.
        
        This can be extended to include other financial configurations like:
        - Fiscal year start month
        - Budget approval workflows
        - Expense categories
        - Tax settings
        
        Returns:
            Dictionary with all financial settings
        """
        currency_config = await self.get_currency_config(account_id)
        
        # Get account for additional settings
        account = await self.account_repo.get_by_id(account_id)
        
        settings = {
            "base_currency": currency_config,
            "country": account.country if account else "USA",
            "timezone": account.timezone if account else "UTC",
            "fiscal_year_start_month": 4,  # April (can be made configurable)
            "budget_approval_required": True,  # Can be made configurable
            "multi_currency_enabled": True,
            "supported_currencies": list(self.SUPPORTED_CURRENCIES.keys())
        }
        
        return settings
    
    def clear_cache(self, account_id: Optional[UUID] = None):
        """
        Clear cached currency data.
        
        Args:
            account_id: Clear specific account or all if None
        """
        if account_id:
            self._cache.pop(account_id, None)
        else:
            self._cache.clear()
    
    @classmethod
    def validate_currency_code(cls, currency_code: str) -> bool:
        """
        Validate if a currency code is supported.
        
        Args:
            currency_code: Currency code to validate
            
        Returns:
            True if valid, False otherwise
        """
        return currency_code.upper() in cls.SUPPORTED_CURRENCIES
    
    @classmethod
    def get_currency_symbol(cls, currency_code: str) -> str:
        """
        Get symbol for a currency code.
        
        Args:
            currency_code: Currency code
            
        Returns:
            Currency symbol or code if not found
        """
        currency = cls.SUPPORTED_CURRENCIES.get(currency_code.upper(), {})
        return currency.get("symbol", currency_code)
    
    @classmethod
    def format_amount(
        cls,
        amount: Decimal,
        currency_code: str,
        use_symbol: bool = True
    ) -> str:
        """
        Format an amount with proper currency display.
        
        Args:
            amount: Amount to format
            currency_code: Currency code
            use_symbol: Use symbol instead of code
            
        Returns:
            Formatted string
        """
        currency = cls.SUPPORTED_CURRENCIES.get(currency_code.upper(), {})
        decimal_places = currency.get("decimal_places", 2)
        
        # Format number
        if currency_code == "INR":
            # Indian numbering system
            formatted = cls._format_indian_number(amount, decimal_places)
        else:
            # Standard formatting
            formatted = f"{amount:,.{decimal_places}f}"
        
        # Add currency
        if use_symbol:
            symbol = currency.get("symbol", currency_code)
            return f"{symbol}{formatted}"
        else:
            return f"{formatted} {currency_code}"
    
    @staticmethod
    def _format_indian_number(amount: Decimal, decimal_places: int) -> str:
        """Format number in Indian numbering system (lakhs, crores)"""
        amount_str = f"{amount:.{decimal_places}f}"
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


# Singleton instance management
_service_instances: Dict[int, FinanceConfigService] = {}


def get_finance_config_service(session: AsyncSession) -> FinanceConfigService:
    """
    Get or create finance config service instance for a session.
    
    Args:
        session: Database session
        
    Returns:
        FinanceConfigService instance
    """
    session_id = id(session)
    if session_id not in _service_instances:
        _service_instances[session_id] = FinanceConfigService(session)
    return _service_instances[session_id]