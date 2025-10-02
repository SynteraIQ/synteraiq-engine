"""
Fiscal Year Service

Manages fiscal year configuration and calculations for budget operations.
"""

from typing import Dict, Any, Optional, List, Union
from uuid import UUID
from datetime import date, datetime, timedelta
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from core_platform.entities.core.account import Account


class FiscalYearService:
    """Service for managing fiscal year operations."""
    
    # Common fiscal year configurations by region
    FISCAL_YEAR_CONFIGS = {
        "IND": {  # India
            "start_month": 4,  # April
            "start_day": 1,
            "format": "YYYY-YYYY+1"  # e.g., 2024-2025
        },
        "USA": {  # United States (Federal)
            "start_month": 10,  # October
            "start_day": 1,
            "format": "YYYY"
        },
        "GBR": {  # United Kingdom
            "start_month": 4,  # April
            "start_day": 6,
            "format": "YYYY-YY+1"  # e.g., 2024-25
        },
        "CALENDAR": {  # Calendar year
            "start_month": 1,  # January
            "start_day": 1,
            "format": "YYYY"
        }
    }
    
    def __init__(self, session: AsyncSession):
        """Initialize fiscal year service."""
        self.session = session
    
    async def get_current_fiscal_year(self, account_id: UUID) -> str:
        """
        Get current fiscal year for an account.
        """
        # Get account configuration
        config = await self._get_fiscal_config(account_id)
        
        today = date.today()
        fy_start = self._calculate_fy_start(today, config)
        
        return self._format_fiscal_year(fy_start, config)
    
    async def get_fiscal_year_details(
        self,
        account_id: UUID,
        fiscal_year: Union[str, int]
    ) -> Dict[str, Any]:
        """
        Get detailed information about a fiscal year.
        """
        config = await self._get_fiscal_config(account_id)

        # Handle both string and integer fiscal year
        if isinstance(fiscal_year, int):
            start_year = fiscal_year
        else:
            # Parse fiscal year string
            start_year = self._parse_fiscal_year(fiscal_year, config)
        
        # Calculate start and end dates
        start_date = date(start_year, config["start_month"], config["start_day"])
        end_date = self._calculate_fy_end(start_date)
        
        # Calculate quarter dates
        quarters = self._calculate_quarters(start_date, end_date)
        
        # Determine current period
        today = date.today()
        is_current = start_date <= today <= end_date
        
        if is_current:
            current_quarter = self._get_current_quarter(today, quarters)
            days_remaining = (end_date - today).days
            progress_percentage = ((today - start_date).days / (end_date - start_date).days) * 100
        else:
            current_quarter = None
            days_remaining = 0
            progress_percentage = 100 if today > end_date else 0
        
        return {
            "fiscal_year": fiscal_year,
            "start_date": start_date,
            "end_date": end_date,
            "is_current": is_current,
            "quarters": quarters,
            "current_quarter": current_quarter,
            "days_remaining": days_remaining,
            "progress_percentage": round(progress_percentage, 2),
            "total_days": (end_date - start_date).days + 1
        }
    
    async def list_fiscal_years(
        self,
        account_id: UUID,
        count: int = 5,
        include_future: bool = True
    ) -> List[Dict[str, Any]]:
        """
        Get list of fiscal years (past, current, and optionally future).
        """
        config = await self._get_fiscal_config(account_id)
        current_fy = await self.get_current_fiscal_year(account_id)
        
        fiscal_years = []
        today = date.today()
        
        # Get past fiscal years
        for i in range(count - 1, 0, -1):
            fy_start = date(
                today.year - i,
                config["start_month"],
                config["start_day"]
            )
            fy_string = self._format_fiscal_year(fy_start, config)
            fiscal_years.append({
                "fiscal_year": fy_string,
                "is_current": False,
                "is_past": True,
                "is_future": False
            })
        
        # Add current fiscal year
        fiscal_years.append({
            "fiscal_year": current_fy,
            "is_current": True,
            "is_past": False,
            "is_future": False
        })
        
        # Add future fiscal years if requested
        if include_future:
            for i in range(1, 3):  # Next 2 fiscal years
                fy_start = date(
                    today.year + i,
                    config["start_month"],
                    config["start_day"]
                )
                fy_string = self._format_fiscal_year(fy_start, config)
                fiscal_years.append({
                    "fiscal_year": fy_string,
                    "is_current": False,
                    "is_past": False,
                    "is_future": True
                })
        
        return fiscal_years
    
    async def get_fiscal_period(
        self,
        account_id: UUID,
        date_value: date
    ) -> Dict[str, Any]:
        """
        Get fiscal period information for a specific date.
        """
        config = await self._get_fiscal_config(account_id)
        
        # Calculate which fiscal year this date belongs to
        fy_start = self._calculate_fy_start(date_value, config)
        fy_string = self._format_fiscal_year(fy_start, config)
        
        # Get fiscal year details
        fy_details = await self.get_fiscal_year_details(account_id, fy_string)
        
        # Calculate month and quarter within fiscal year
        months_from_start = (
            (date_value.year - fy_start.year) * 12 +
            date_value.month - fy_start.month
        )
        
        fiscal_month = months_from_start + 1
        fiscal_quarter = ((fiscal_month - 1) // 3) + 1
        
        return {
            "date": date_value.isoformat(),
            "fiscal_year": fy_string,
            "fiscal_month": fiscal_month,
            "fiscal_quarter": f"Q{fiscal_quarter}",
            "calendar_month": date_value.month,
            "calendar_year": date_value.year
        }
    
    # Private helper methods
    
    async def _get_fiscal_config(self, account_id: UUID) -> Dict[str, Any]:
        """Get fiscal year configuration for an account."""
        
        # Get account settings
        stmt = select(Account).where(Account.id == account_id)
        result = await self.session.execute(stmt)
        account = result.scalar_one_or_none()
        
        # Determine fiscal year config based on country
        if account and account.country:
            country = account.country
        else:
            country = "IND"  # Default to India
        
        return self.FISCAL_YEAR_CONFIGS.get(
            country,
            self.FISCAL_YEAR_CONFIGS["IND"]
        )
    
    def _calculate_fy_start(self, date_value: date, config: Dict[str, Any]) -> date:
        """Calculate fiscal year start date for a given date."""
        
        # Determine fiscal year start
        if date_value.month >= config["start_month"]:
            fy_start = date(
                date_value.year,
                config["start_month"],
                config["start_day"]
            )
        else:
            fy_start = date(
                date_value.year - 1,
                config["start_month"],
                config["start_day"]
            )
        
        return fy_start
    
    def _calculate_fy_end(self, fy_start: date) -> date:
        """Calculate fiscal year end date from start date."""
        
        # End date is day before next fiscal year starts
        next_fy_start = date(
            fy_start.year + 1,
            fy_start.month,
            fy_start.day
        )
        
        return next_fy_start - timedelta(days=1)
    
    def _format_fiscal_year(self, fy_start: date, config: Dict[str, Any]) -> str:
        """Format fiscal year string according to configuration."""
        
        format_type = config.get("format", "YYYY-YYYY+1")
        
        if format_type == "YYYY-YYYY+1":
            # e.g., 2024-2025
            return f"{fy_start.year}-{fy_start.year + 1}"
        elif format_type == "YYYY-YY+1":
            # e.g., 2024-25
            next_year = str(fy_start.year + 1)[-2:]
            return f"{fy_start.year}-{next_year}"
        else:
            # e.g., 2024
            return str(fy_start.year)
    
    def _parse_fiscal_year(self, fy_string: str, config: Dict[str, Any]) -> int:
        """Parse fiscal year string to get start year."""
        
        format_type = config.get("format", "YYYY-YYYY+1")
        
        if "-" in fy_string:
            # Format includes hyphen (e.g., 2024-2025 or 2024-25)
            return int(fy_string.split("-")[0])
        else:
            # Simple year format
            return int(fy_string)
    
    def _calculate_quarters(self, start_date: date, end_date: date) -> List[Dict[str, Any]]:
        """Calculate quarter dates for a fiscal year."""
        
        total_days = (end_date - start_date).days + 1
        quarter_days = total_days // 4
        
        quarters = []
        current_start = start_date
        
        for i in range(4):
            if i < 3:
                current_end = current_start + timedelta(days=quarter_days - 1)
            else:
                # Last quarter gets any remaining days
                current_end = end_date
            
            quarters.append({
                f"Q{i + 1}": {
                    "start_date": current_start.isoformat(),
                    "end_date": current_end.isoformat(),
                    "days": (current_end - current_start).days + 1
                }
            })
            
            current_start = current_end + timedelta(days=1)
        
        return quarters
    
    def _get_current_quarter(self, today: date, quarters: List[Dict[str, Any]]) -> str:
        """Determine which quarter a date falls in."""
        
        for i, quarter_dict in enumerate(quarters):
            quarter_key = f"Q{i + 1}"
            quarter = quarter_dict[quarter_key]
            
            start = date.fromisoformat(quarter["start_date"])
            end = date.fromisoformat(quarter["end_date"])
            
            if start <= today <= end:
                return quarter_key
        
        return None