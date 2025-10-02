"""
Utility functions for LangChain tools - currency and date formatting
"""

from typing import Dict, Any, Optional
from decimal import Decimal
from datetime import datetime
import locale

class CurrencyFormatter:
    """Handle currency formatting based on account/department settings"""
    
    # Currency symbols mapping
    CURRENCY_SYMBOLS = {
        'USD': '$',
        'EUR': '€',
        'GBP': '£',
        'INR': '₹',
        'AED': 'د.إ',
        'SAR': '﷼',
        'QAR': '﷼',
        'OMR': '﷼',
        'KWD': 'د.ك',
        'BHD': '.د.ب',
        # Indian currency units
        'Lacs': 'L',
        'Crores': 'Cr',
        'Lakhs': 'L',
        'Crore': 'Cr'
    }
    
    # Decimal places for currencies
    CURRENCY_DECIMALS = {
        'USD': 2,
        'EUR': 2,
        'GBP': 2,
        'INR': 2,
        'AED': 2,
        'SAR': 2,
        'QAR': 2,
        'OMR': 3,  # Omani Rial has 3 decimal places
        'KWD': 3,  # Kuwaiti Dinar has 3 decimal places
        'BHD': 3,  # Bahraini Dinar has 3 decimal places
        # Indian currency units
        'Lacs': 2,
        'Crores': 2,
        'Lakhs': 2,
        'Crore': 2
    }
    
    @classmethod
    def format_currency(cls, amount: float, currency_code: str = 'USD') -> str:
        """Format amount with appropriate currency symbol and decimal places"""
        if amount is None:
            amount = 0
        
        # Get currency symbol and decimal places
        symbol = cls.CURRENCY_SYMBOLS.get(currency_code.upper(), currency_code)
        decimals = cls.CURRENCY_DECIMALS.get(currency_code.upper(), 2)
        
        # Format with appropriate decimal places
        formatted_amount = f"{amount:,.{decimals}f}"
        
        # Return formatted currency
        return f"{formatted_amount} {symbol}"
    
    @classmethod
    def get_currency_from_account(cls, account_data: Dict[str, Any]) -> str:
        """Extract currency from account data"""
        return account_data.get('currency', 'USD')
    
    @classmethod
    def get_currency_from_department(cls, department_data: Dict[str, Any]) -> str:
        """Extract currency from department data"""
        return department_data.get('currency', 'USD')

class DateFormatter:
    """Handle date formatting based on country/locale settings"""
    
    # Date format mapping by country
    DATE_FORMATS = {
        'USA': '%m/%d/%Y',      # MM/DD/YYYY
        'GBR': '%d/%m/%Y',      # DD/MM/YYYY
        'IND': '%d/%m/%Y',      # DD/MM/YYYY
        'UAE': '%d/%m/%Y',      # DD/MM/YYYY
        'DEFAULT': '%d/%m/%Y'   # DD/MM/YYYY as default
    }
    
    @classmethod
    def format_date(cls, date_obj: datetime, country_code: str = 'DEFAULT') -> str:
        """Format date based on country format"""
        if not date_obj:
            return ""
        
        date_format = cls.DATE_FORMATS.get(country_code.upper(), cls.DATE_FORMATS['DEFAULT'])
        return date_obj.strftime(date_format)
    
    @classmethod
    def get_country_from_account(cls, account_data: Dict[str, Any]) -> str:
        """Extract country from account data"""
        return account_data.get('country', 'DEFAULT')

class LocaleAwareFormatter:
    """Main formatter that combines currency and date formatting"""
    
    def __init__(self, account_data: Optional[Dict[str, Any]] = None, department_data: Optional[Dict[str, Any]] = None):
        self.account_data = account_data or {}
        self.department_data = department_data or {}
        
        # Determine currency priority: department > account > default
        self.currency = (
            CurrencyFormatter.get_currency_from_department(self.department_data) 
            if self.department_data.get('currency') 
            else CurrencyFormatter.get_currency_from_account(self.account_data)
        )
        
        # Get country for date formatting
        self.country = DateFormatter.get_country_from_account(self.account_data)
    
    def format_amount(self, amount: float) -> str:
        """Format amount using determined currency"""
        return CurrencyFormatter.format_currency(amount, self.currency)
    
    def format_date(self, date_obj: datetime) -> str:
        """Format date using determined country format"""
        return DateFormatter.format_date(date_obj, self.country)
    
    def get_currency_info(self) -> Dict[str, str]:
        """Get currency information for logging/debugging"""
        return {
            'currency_code': self.currency,
            'currency_symbol': CurrencyFormatter.CURRENCY_SYMBOLS.get(self.currency, self.currency),
            'country_code': self.country
        }
