"""
Display Formatting Mixin for UI-Friendly Entity Methods

Provides standardized display formatting methods that can be used by all entities
to generate UI-friendly representations without requiring frontend business logic.
"""

from __future__ import annotations
from typing import Optional, Dict, Any, TYPE_CHECKING
from datetime import datetime, timezone
from decimal import Decimal

if TYPE_CHECKING:
    from uuid import UUID


class DisplayFormattingMixin:
    """
    Mixin that provides display formatting methods for entities.
    
    This mixin standardizes the way entities provide UI-friendly data,
    eliminating the need for frontend business logic for common formatting tasks.
    
    Usage:
        class MyEntity(BaseEntity, StandardEntityMixin, DisplayFormattingMixin):
            pass
    
    Features:
    - Date/time formatting (display, relative)
    - Currency formatting
    - File size formatting
    - Status semantic mapping
    - User name resolution
    - Fiscal year display
    """
    
    def format_datetime_display(self, dt_field_name: str) -> str:
        """
        Format a datetime field for display.
        
        Args:
            dt_field_name: Name of the datetime attribute
            
        Returns:
            Formatted string like "Dec 1, 2024 at 10:30 AM"
        """
        if not hasattr(self, dt_field_name):
            return ""
            
        dt_value = getattr(self, dt_field_name)
        if not dt_value:
            return ""
            
        if not isinstance(dt_value, datetime):
            return str(dt_value)
            
        # Format as "Dec 1, 2024 at 10:30 AM"
        return dt_value.strftime("%b %d, %Y at %I:%M %p")
    
    def format_datetime_relative(self, dt_field_name: str) -> str:
        """
        Format a datetime field as relative time.
        
        Args:
            dt_field_name: Name of the datetime attribute
            
        Returns:
            Relative time string like "2 hours ago" or "Just now"
        """
        if not hasattr(self, dt_field_name):
            return ""
            
        dt_value = getattr(self, dt_field_name)
        if not dt_value:
            return ""
            
        if not isinstance(dt_value, datetime):
            return str(dt_value)
        
        now = datetime.now(timezone.utc)
        
        # Ensure both datetimes are timezone-aware
        if dt_value.tzinfo is None:
            dt_value = dt_value.replace(tzinfo=timezone.utc)
            
        delta = now - dt_value
        total_seconds = int(delta.total_seconds())
        
        if total_seconds < 60:
            return "Just now"
        elif total_seconds < 3600:  # Less than 1 hour
            minutes = total_seconds // 60
            return f"{minutes} minute{'s' if minutes != 1 else ''} ago"
        elif total_seconds < 86400:  # Less than 1 day
            hours = total_seconds // 3600
            return f"{hours} hour{'s' if hours != 1 else ''} ago"
        elif total_seconds < 2592000:  # Less than 30 days
            days = total_seconds // 86400
            return f"{days} day{'s' if days != 1 else ''} ago"
        else:
            # For longer periods, just show the formatted date
            return dt_value.strftime("%b %d, %Y")
    
    def format_file_size(self, size_field_name: str) -> str:
        """
        Format a file size field for display.
        
        Args:
            size_field_name: Name of the size attribute (in bytes)
            
        Returns:
            Human-readable size like "2.5 MB" or "1.2 GB"
        """
        if not hasattr(self, size_field_name):
            return "0 B"
            
        size_bytes = getattr(self, size_field_name)
        if not size_bytes or size_bytes == 0:
            return "0 B"
            
        # Convert to appropriate unit
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size_bytes < 1024.0:
                if unit == 'B':
                    return f"{int(size_bytes)} {unit}"
                else:
                    return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.1f} PB"
    
    def format_currency_display(self, amount_field_name: str, currency: str = "INR") -> str:
        """
        Format a currency field for display using currency-aware formatting.

        Automatically formats based on currency code:
        - INR: ₹50L, ₹5Cr (Indian notation with units)
        - USD: $50,000 (absolute with commas)
        - EUR: €50,000 (absolute with commas)
        - GBP: £50,000 (absolute with commas)

        Args:
            amount_field_name: Name of the amount attribute (absolute value)
            currency: Currency code (default: INR)

        Returns:
            Formatted currency like "₹50L", "$50,000", etc.
        """
        from core_platform.constants.currency import format_amount_with_unit, get_currency_symbol

        if not hasattr(self, amount_field_name):
            symbol = get_currency_symbol(currency)
            return f"{symbol}0"

        amount = getattr(self, amount_field_name)
        if amount is None:
            symbol = get_currency_symbol(currency)
            return f"{symbol}0"

        # Convert to float if it's a Decimal
        if isinstance(amount, Decimal):
            amount = float(amount)
        elif not isinstance(amount, (int, float)):
            symbol = get_currency_symbol(currency)
            return f"{symbol}0"

        # Use centralized currency formatting
        return format_amount_with_unit(
            amount,
            currency_code=currency,
            include_symbol=True,
            decimals=2
        )
    
    def get_fiscal_year_display(self, year_field_name: str) -> str:
        """
        Format a fiscal year field for display.
        
        Args:
            year_field_name: Name of the fiscal year attribute
            
        Returns:
            Display format like "FY 2024-25"
        """
        if not hasattr(self, year_field_name):
            return "FY ----"
            
        year_value = getattr(self, year_field_name)
        if not year_value:
            return "FY ----"
            
        # Handle both integer and string inputs
        try:
            if isinstance(year_value, str):
                # Try to extract year from string like "2024" or "FY2024"
                year_str = year_value.replace("FY", "").strip()
                year = int(year_str)
            else:
                year = int(year_value)
                
            next_year = (year + 1) % 100  # Get last 2 digits of next year
            return f"FY {year}-{next_year:02d}"
            
        except (ValueError, TypeError):
            return f"FY {year_value}"
    
    def get_status_semantic(self, status_field_name: str, 
                          status_mapping: Optional[Dict[str, str]] = None) -> str:
        """
        Map a status field to semantic UI meaning.
        
        Args:
            status_field_name: Name of the status attribute
            status_mapping: Custom mapping dict, or use default
            
        Returns:
            Semantic status: "success", "warning", "error", "info"
        """
        if not hasattr(self, status_field_name):
            return "info"
            
        status = getattr(self, status_field_name)
        if not status:
            return "info"
            
        # Convert to lowercase for consistent comparison
        status_lower = str(status).lower()
        
        # Use custom mapping if provided
        if status_mapping:
            return status_mapping.get(status_lower, "info")
        
        # Default semantic mapping
        if status_lower in ["success", "completed", "approved", "active", "published"]:
            return "success"
        elif status_lower in ["warning", "pending", "partial", "review", "draft"]:
            return "warning"
        elif status_lower in ["error", "failed", "rejected", "cancelled", "deleted"]:
            return "error"
        else:
            return "info"
    
    def get_display_name(self, user_id_field_name: str, 
                        user_lookup: Optional[Dict[str, str]] = None,
                        fallback: str = "Unknown User") -> str:
        """
        Get display name for a user ID field.
        
        Args:
            user_id_field_name: Name of the user ID attribute
            user_lookup: Dict mapping user IDs to names
            fallback: Fallback name if user not found
            
        Returns:
            User display name or fallback
        """
        if not hasattr(self, user_id_field_name):
            return fallback
            
        user_id = getattr(self, user_id_field_name)
        if not user_id:
            return fallback
            
        if user_lookup and str(user_id) in user_lookup:
            return user_lookup[str(user_id)]
            
        return fallback
    
    def get_processing_time_display(self, time_field_name: str) -> str:
        """
        Format a processing time field for display.
        
        Args:
            time_field_name: Name of the processing time attribute (in milliseconds)
            
        Returns:
            Human-readable time like "2.3s" or "45ms"
        """
        if not hasattr(self, time_field_name):
            return "0ms"
            
        time_ms = getattr(self, time_field_name)
        if not time_ms:
            return "0ms"
            
        try:
            time_ms = int(time_ms)
            if time_ms < 1000:
                return f"{time_ms}ms"
            elif time_ms < 60000:  # Less than 1 minute
                seconds = time_ms / 1000
                return f"{seconds:.1f}s"
            else:  # 1 minute or more
                minutes = time_ms // 60000
                seconds = (time_ms % 60000) // 1000
                return f"{minutes}m {seconds}s"
        except (ValueError, TypeError):
            return str(time_ms)
    
    def to_display_dict(self, 
                       user_lookup: Optional[Dict[str, str]] = None,
                       **field_mappings) -> Dict[str, Any]:
        """
        Generate a dictionary of display-friendly values.
        
        This method provides a convenient way to get all display values
        for an entity in a single call.
        
        Args:
            user_lookup: Optional user ID to name mapping
            **field_mappings: Custom field mappings and options
            
        Returns:
            Dictionary with display-friendly values
            
        Example:
            entity.to_display_dict(
                user_lookup={"123": "John Doe"},
                currency="USD",
                status_mapping={"active": "success"}
            )
        """
        display_dict = {}
        
        # Common timestamp fields
        for field in ["created_at", "updated_at", "processed_at", "uploaded_at"]:
            if hasattr(self, field):
                display_dict[f"{field}_display"] = self.format_datetime_display(field)
                display_dict[f"{field}_relative"] = self.format_datetime_relative(field)
        
        # Common user fields
        for field in ["created_by", "updated_by", "uploaded_by"]:
            if hasattr(self, field):
                display_dict[f"{field}_name"] = self.get_display_name(field, user_lookup)
        
        # Common status field
        if hasattr(self, "status"):
            status_mapping = field_mappings.get("status_mapping")
            display_dict["status_semantic"] = self.get_status_semantic("status", status_mapping)
        
        # Common file size field
        if hasattr(self, "file_size"):
            display_dict["file_size_display"] = self.format_file_size("file_size")
        
        # Common currency fields
        currency = field_mappings.get("currency", "INR")
        for field in ["amount", "total_budget", "planned", "approved"]:
            if hasattr(self, field):
                display_dict[f"{field}_display"] = self.format_currency_display(field, currency)
        
        # Common fiscal year field
        if hasattr(self, "fiscal_year"):
            display_dict["fiscal_year_display"] = self.get_fiscal_year_display("fiscal_year")
        
        # Common processing time field
        if hasattr(self, "processing_time"):
            display_dict["processing_time_display"] = self.get_processing_time_display("processing_time")
        
        return display_dict