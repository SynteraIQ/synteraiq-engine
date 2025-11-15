"""
Base Display Mapper

Provides centralized display formatting utilities for all mappers.
This ensures consistent UI-friendly formatting across all API responses.
"""

from typing import Optional, Dict, Any, List, Union
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID
import re
import pytz

from core_platform.constants import (
    STEP_STATUS_SEMANTIC_MAP,
    STEP_STATUS_STYLE_MAP,
    StepStatusEnum,
    get_currency_symbol,
)


class BaseDisplayMapper:
    """
    Base mapper with standardized display formatting methods.

    This class provides all the formatting utilities needed to transform
    raw entity data into UI-friendly response formats. All mappers should
    inherit from this class to ensure consistency.

    Usage:
        class AOPMapper(BaseDisplayMapper):
            @classmethod
            def to_response(cls, entity, user_lookup=None):
                base_display = cls.get_display_values(entity, user_lookup)
                return AOPResponse(**base_display, ...)
    """

    @staticmethod
    def convert_to_account_timezone(dt: datetime, account_timezone: Optional[str] = None) -> datetime:
        """
        Convert a datetime to the account's timezone.

        Args:
            dt: Datetime to convert (assumed to be in UTC if timezone-naive)
            account_timezone: Account timezone string (e.g., 'Asia/Kolkata', 'America/New_York')
                            If None, returns the original datetime

        Returns:
            Datetime converted to account timezone
        """
        if not dt or not account_timezone:
            return dt

        try:
            # Parse timezone string
            tz = pytz.timezone(account_timezone)

            # Ensure datetime is timezone-aware (assume UTC if naive)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)

            # Convert to account timezone
            return dt.astimezone(tz)

        except Exception:
            # If timezone conversion fails, return original datetime
            return dt

    @staticmethod
    def format_file_size(size_bytes: Optional[int]) -> str:
        """
        Format file size in human-readable format.

        Args:
            size_bytes: Size in bytes

        Returns:
            Human-readable size like "2.5 MB" or "1.2 GB"
        """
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

    @classmethod
    def format_relative_time(cls, dt: Optional[Union[datetime, str]], account_timezone: Optional[str] = None) -> str:
        """
        Format datetime as relative time.

        Args:
            dt: Datetime to format (can be datetime object or ISO string)
            account_timezone: Optional account timezone for display (e.g., 'Asia/Kolkata')

        Returns:
            Relative time string like "2 hours ago" or "Just now"
        """
        if not dt:
            return ""

        # Parse string to datetime if needed
        if isinstance(dt, str):
            try:
                from dateutil import parser
                dt = parser.parse(dt)
            except:
                return ""

        if not isinstance(dt, datetime):
            return str(dt)

        now = datetime.now(timezone.utc)

        # Ensure both datetimes are timezone-aware
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)

        delta = now - dt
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
            # For longer periods, convert to account timezone and show formatted date
            dt_local = cls.convert_to_account_timezone(dt, account_timezone)
            return dt_local.strftime("%b %d, %Y")

    @classmethod
    def format_display_date(cls, dt: Optional[Union[datetime, str]], format_style: str = "indian", account_timezone: Optional[str] = None) -> str:
        """
        Format datetime for display based on locale preference.

        Args:
            dt: Datetime to format (can be datetime object or ISO string)
            format_style: "indian" (DD/MM/YYYY) or "us" (MM/DD/YYYY)
            account_timezone: Optional account timezone for display (e.g., 'Asia/Kolkata')

        Returns:
            Formatted date string in the account's timezone
        """
        if not dt:
            return ""

        # Parse string to datetime if needed
        if isinstance(dt, str):
            try:
                from dateutil import parser
                dt = parser.parse(dt)
            except:
                return str(dt)

        if not isinstance(dt, datetime):
            return str(dt)

        # Convert to account timezone if provided
        dt_local = cls.convert_to_account_timezone(dt, account_timezone)

        if format_style == "indian":
            # Indian format: DD/MM/YYYY at HH:MM
            return dt_local.strftime("%d/%m/%Y at %H:%M")
        elif format_style == "us":
            # US format: Dec 1, 2024 at 10:30 AM
            return dt_local.strftime("%b %d, %Y at %I:%M %p")
        else:
            # ISO format as fallback
            return dt_local.isoformat()

    @classmethod
    def format_date_only(cls, dt: Optional[datetime], format_style: str = "indian", account_timezone: Optional[str] = None) -> str:
        """
        Format date without time.

        Args:
            dt: Datetime to format
            format_style: "indian" (DD/MM/YYYY) or "us" (MM/DD/YYYY)
            account_timezone: Optional account timezone for display (e.g., 'Asia/Kolkata')

        Returns:
            Formatted date string in the account's timezone
        """
        if not dt:
            return ""

        if not isinstance(dt, datetime):
            return str(dt)

        # Convert to account timezone if provided
        dt_local = cls.convert_to_account_timezone(dt, account_timezone)

        if format_style == "indian":
            return dt_local.strftime("%d/%m/%Y")
        elif format_style == "us":
            return dt_local.strftime("%m/%d/%Y")
        else:
            return dt_local.strftime("%Y-%m-%d")

    @staticmethod
    def get_fiscal_year_display(fiscal_year: Optional[str]) -> str:
        """
        Format fiscal year for display.

        Args:
            fiscal_year: Fiscal year string or number

        Returns:
            Display format like "FY 2024-25"
        """
        if not fiscal_year:
            return "FY ----"

        # Handle both integer and string inputs
        try:
            if isinstance(fiscal_year, str):
                # Try to extract year from string like "2024" or "FY2024"
                year_str = fiscal_year.replace("FY", "").strip()
                year = int(year_str)
            else:
                year = int(fiscal_year)

            next_year = (year + 1) % 100  # Get last 2 digits of next year
            return f"FY {year}-{next_year:02d}"

        except (ValueError, TypeError):
            return f"FY {fiscal_year}"

    @staticmethod
    def format_currency(amount: Optional[float], currency: str = "INR", amount_in_lakhs: bool = True) -> str:
        """
        Format currency for display with proper notation based on currency configuration.

        Uses centralized currency formatting that automatically selects appropriate
        units based on the currency code (INR → L/Cr, USD → absolute, etc.)

        Args:
            amount: Amount to format
            currency: Currency code (default: INR)
            amount_in_lakhs: If True, amount is already in Lakhs (legacy behavior for INR).
                           If False, amount is absolute value. Default: True for backward compatibility.

        Returns:
            Formatted currency string (e.g., "₹50L", "$50,000")
        """
        from core_platform.constants.currency import format_amount_with_unit

        if amount is None:
            symbol = get_currency_symbol(currency)
            return f"{symbol}0"

        # Convert to float if it's a Decimal
        if isinstance(amount, Decimal):
            amount = float(amount)
        elif not isinstance(amount, (int, float)):
            symbol = get_currency_symbol(currency)
            return f"{symbol}0"

        # Handle legacy behavior: INR amounts passed as Lakhs
        if amount_in_lakhs and currency == "INR":
            # Convert from Lakhs to absolute value for formatting
            amount = amount * 100000

        # Use centralized formatting function
        return format_amount_with_unit(
            amount,
            currency_code=currency,
            include_symbol=True,
            decimals=1
        )

    @staticmethod
    def format_currency_full(amount: Optional[float], currency: str = "INR", amount_in_lakhs: bool = True) -> str:
        """
        Format currency in full notation without abbreviations.

        Shows absolute values with proper comma formatting.
        For large INR amounts, still shows in L/Cr for readability.

        Args:
            amount: Amount to format
            currency: Currency code (default: INR)
            amount_in_lakhs: If True, amount is in Lakhs (legacy). Default: True.

        Returns:
            Full formatted currency string
        """
        from core_platform.constants.currency import format_amount_with_unit

        if amount is None:
            symbol = get_currency_symbol(currency)
            return f"{symbol}0"

        # Convert to float if it's a Decimal
        if isinstance(amount, Decimal):
            amount = float(amount)
        elif not isinstance(amount, (int, float)):
            symbol = get_currency_symbol(currency)
            return f"{symbol}0"

        # Handle legacy behavior: INR amounts passed as Lakhs
        if amount_in_lakhs and currency == "INR":
            # Convert from Lakhs to absolute value
            amount = amount * 100000

        # Use centralized formatting with more decimals for full notation
        return format_amount_with_unit(
            amount,
            currency_code=currency,
            include_symbol=True,
            decimals=2
        )

    @staticmethod
    def format_processing_time(time_ms: Optional[int]) -> str:
        """
        Format processing time for display.

        Args:
            time_ms: Processing time in milliseconds

        Returns:
            Human-readable time like "2.3s" or "45ms"
        """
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

    @staticmethod
    def get_status_semantic(status: Optional[str],
                           status_mapping: Optional[Dict[str, str]] = None) -> str:
        """
        Map status to semantic UI meaning.

        Args:
            status: Status to map
            status_mapping: Custom mapping dict, or use default

        Returns:
            Semantic status: "success", "warning", "error", "info"
        """
        if not status:
            return "info"

        # Convert to lowercase for consistent comparison
        status_lower = str(status).lower()

        # Use custom mapping if provided (fall back to default map)
        mapping = status_mapping or STEP_STATUS_SEMANTIC_MAP
        if mapping:
            semantic = mapping.get(status_lower)
            if semantic:
                return semantic

        # Default semantic mapping
        if status_lower in ["success", "completed", "approved", "active", "published"]:
            return "success"
        elif status_lower in ["warning", "pending", "partial", "review", "draft"]:
            return "warning"
        elif status_lower in ["error", "failed", "rejected", "cancelled", "deleted"]:
            return "error"
        else:
            return "info"

    @staticmethod
    def get_status_style(status: Optional[str]) -> Dict[str, str]:
        """Return a dictionary of classes/colors for a given status."""

        if not status:
            return STEP_STATUS_STYLE_MAP["default"].copy()

        status_lower = str(status).lower()

        style = STEP_STATUS_STYLE_MAP.get(status_lower)
        if style:
            return style.copy()

        normalized = StepStatusEnum.normalize_for_display(status_lower)
        style = STEP_STATUS_STYLE_MAP.get(normalized)
        if style:
            return style.copy()

        return STEP_STATUS_STYLE_MAP["default"].copy()

    @staticmethod
    def get_status_label(status: Optional[str]) -> str:
        """
        Get user-friendly status label.

        Args:
            status: Raw status

        Returns:
            User-friendly label
        """
        if not status:
            return "Unknown"

        # Common status mappings for better clarity
        status_labels = {
            'pending': 'Not Started',  # Changed from 'Pending' to be clearer
            'pending_approval': 'Awaiting Approval',
            'in_progress': 'In Progress',
            'approved': 'Approved',
            'rejected': 'Rejected',
            'on_hold': 'On Hold',
            'returned': 'Returned for Revision',
            'running': 'Processing',
            'completed': 'Completed',
            'failed': 'Failed',
            'cancelled': 'Cancelled',
            'draft': 'Draft',
            'submitted': 'Submitted',
            'paused': 'Paused',
            'expired': 'Expired',
            'delegated': 'Delegated',
            'escalated': 'Escalated'
        }

        # Check if we have a specific mapping
        status_lower = status.lower()
        if status_lower in status_labels:
            return status_labels[status_lower]

        # Convert snake_case to Title Case
        if "_" in status:
            return " ".join(word.capitalize() for word in status.split("_"))

        # Convert UPPER to Title Case
        if status.isupper():
            return status.title()

        # Convert camelCase to Title Case
        if re.match(r'^[a-z]+([A-Z][a-z]*)*$', status):
            # Insert space before uppercase letters
            formatted = re.sub(r'([a-z])([A-Z])', r'\1 \2', status)
            return formatted.title()

        # Default: just capitalize first letter
        return status.capitalize()

    @staticmethod
    def get_account_display(account: Any) -> Optional[str]:
        """
        Get account display name.

        Args:
            account: Account entity, dict, or account_id with lookup

        Returns:
            Account name for display or None
        """
        if not account:
            return None

        # Handle dict format
        if isinstance(account, dict):
            return account.get("name") or account.get("account_name")

        # Handle entity object
        if hasattr(account, 'name'):
            return account.name
        elif hasattr(account, 'account_name'):
            return account.account_name

        return None

    @staticmethod
    def get_workspace_display(workspace: Any) -> Optional[str]:
        """
        Get workspace display name.

        Args:
            workspace: Workspace entity, dict, or workspace_id with lookup

        Returns:
            Workspace name for display or None
        """
        if not workspace:
            return None

        # Handle dict format
        if isinstance(workspace, dict):
            return workspace.get("name") or workspace.get("workspace_name")

        # Handle entity object
        if hasattr(workspace, 'name'):
            return workspace.name
        elif hasattr(workspace, 'workspace_name'):
            return workspace.workspace_name

        return None

    @classmethod
    def add_standard_display_fields(cls, data: Dict[str, Any], entity: Any = None) -> Dict[str, Any]:
        """
        Add standard display fields to response data.

        This method adds commonly used display fields like timestamps,
        account, and workspace displays to the response data.

        Args:
            data: Base response data dictionary
            entity: Optional entity object for extracting additional data

        Returns:
            Enhanced data dictionary with display fields
        """
        # Add timestamp displays
        if "created_at" in data:
            data["created_at_display"] = cls.format_relative_time(data.get("created_at"))

        if "updated_at" in data:
            data["updated_at_display"] = cls.format_relative_time(data.get("updated_at"))

        if "deleted_at" in data and data.get("deleted_at"):
            data["deleted_at_display"] = cls.format_relative_time(data.get("deleted_at"))

        if "last_login_at" in data:
            data["last_login_at_display"] = cls.format_relative_time(data.get("last_login_at"))

        # Add account display
        if "account_id" in data and data.get("account_id"):
            if entity:
                # Try to get account from entity relationships
                if hasattr(entity, 'account'):
                    data["account_display"] = cls.get_account_display(entity.account)
                elif hasattr(entity, 'account_memberships') and entity.account_memberships:
                    # For users, get from membership (check if account is loaded)
                    try:
                        membership = entity.account_memberships[0]
                        if hasattr(membership, 'account') and membership.account:
                            data["account_display"] = cls.get_account_display(membership.account)
                    except Exception:
                        pass

            # If no display name yet, keep it null (will be populated by service if needed)
            if "account_display" not in data:
                data["account_display"] = None

        # Add workspace display
        if "workspace_id" in data and data.get("workspace_id"):
            if entity:
                # Try to get workspace from entity relationships
                if hasattr(entity, 'workspace'):
                    data["workspace_display"] = cls.get_workspace_display(entity.workspace)
                elif hasattr(entity, 'workspace_memberships') and entity.workspace_memberships:
                    # For users, get from membership (check if workspace is loaded)
                    try:
                        for membership in entity.workspace_memberships:
                            if str(membership.workspace_id) == data.get("workspace_id"):
                                if hasattr(membership, 'workspace') and membership.workspace:
                                    data["workspace_display"] = cls.get_workspace_display(membership.workspace)
                                    break
                    except Exception:
                        pass

            # If no display name yet, keep it null
            if "workspace_display" not in data:
                data["workspace_display"] = None

        return data

    @staticmethod
    def format_percentage(value: Optional[float], decimal_places: int = 1) -> str:
        """
        Format percentage for display.

        Args:
            value: Percentage value (0-100)
            decimal_places: Number of decimal places

        Returns:
            Formatted percentage like "85.5%"
        """
        if value is None:
            return "0%"

        try:
            val = float(value)
            if decimal_places == 0 or val == int(val):
                return f"{int(val)}%"
            else:
                return f"{val:.{decimal_places}f}%"
        except (ValueError, TypeError):
            return "0%"

    @staticmethod
    def format_success_rate(success_rate: Optional[float]) -> str:
        """
        Format success rate for display.

        Args:
            success_rate: Success rate as percentage (0-100)

        Returns:
            Formatted percentage like "85.5%"
        """
        return BaseDisplayMapper.format_percentage(success_rate, 1)

    @staticmethod
    def format_number(value: Optional[float], notation: str = "indian") -> str:
        """
        Format number with proper comma notation and units.

        Uses the same unit selection logic as currency formatting but without
        currency symbols.

        Args:
            value: Number to format
            notation: "indian", "international", or "absolute"

        Returns:
            Formatted number with appropriate units (e.g., "50L", "5Cr", "50,000")
        """
        from core_platform.constants.currency import get_number_format_config

        if value is None:
            return "0"

        try:
            num = float(value)

            # Get format configuration based on notation
            format_config = get_number_format_config(notation)
            units = format_config["units"]

            # Find appropriate unit based on threshold
            for unit in units:
                if abs(num) >= unit["threshold"]:
                    value_in_unit = num / unit["divisor"]
                    suffix = unit["suffix"]

                    if suffix:
                        # Format with unit abbreviation, strip trailing zeros
                        formatted = f"{value_in_unit:.4f}".rstrip('0').rstrip('.')
                        return f"{formatted} {suffix}"
                    else:
                        # No unit, show absolute value with commas
                        return f"{int(num):,}"

            # Fallback
            return f"{int(num):,}"

        except (ValueError, TypeError):
            return str(value)

    @classmethod
    def get_user_display_name(cls, user_id: Optional[str],
                             user_lookup: Optional[Dict[str, str]] = None,
                             fallback: str = "Unknown User") -> str:
        """
        Get display name for a user ID.

        Args:
            user_id: User ID to look up
            user_lookup: Dict mapping user IDs to names
            fallback: Fallback name if user not found

        Returns:
            User display name or fallback
        """
        if not user_id:
            return fallback

        if user_lookup and str(user_id) in user_lookup:
            return user_lookup[str(user_id)]

        return fallback

    @classmethod
    def get_display_values(cls, entity: Any,
                          user_lookup: Optional[Dict[str, str]] = None,
                          **options) -> Dict[str, Any]:
        """
        Generate common display values for an entity.

        This method provides a standardized way to extract display-friendly
        values from any entity using the DisplayFormattingMixin methods.

        Args:
            entity: Entity instance (should have DisplayFormattingMixin)
            user_lookup: Optional user ID to name mapping
            **options: Additional options like currency, status_mapping

        Returns:
            Dictionary with display-friendly values

        Example:
            display_values = cls.get_display_values(
                upload_entity,
                user_lookup,
                currency="USD",
                status_mapping={"active": "success"}
            )
        """
        display_values = {}

        # If entity has the DisplayFormattingMixin, use its to_display_dict method
        if hasattr(entity, 'to_display_dict'):
            display_values.update(entity.to_display_dict(user_lookup=user_lookup, **options))
        else:
            # Fallback: manually extract common fields

            # Timestamp fields
            for field in ["created_at", "updated_at", "processed_at", "uploaded_at"]:
                if hasattr(entity, field):
                    dt_value = getattr(entity, field)
                    display_values[f"{field}_display"] = cls.format_display_date(dt_value)
                    display_values[f"{field}_relative"] = cls.format_relative_time(dt_value)

            # User fields
            for field in ["created_by", "updated_by", "uploaded_by"]:
                if hasattr(entity, field):
                    user_id = getattr(entity, field)
                    display_values[f"{field}_name"] = cls.get_user_display_name(
                        str(user_id) if user_id else None, user_lookup
                    )

            # Status field
            if hasattr(entity, "status"):
                status = getattr(entity, "status")
                status_mapping = options.get("status_mapping")
                display_values["status_semantic"] = cls.get_status_semantic(status, status_mapping)
                display_values["status_label"] = cls.get_status_label(status)

            # File size field
            if hasattr(entity, "file_size"):
                file_size = getattr(entity, "file_size")
                display_values["file_size_display"] = cls.format_file_size(file_size)

            # Currency fields
            currency = options.get("currency", "INR")
            for field in ["amount", "total_budget", "planned", "approved"]:
                if hasattr(entity, field):
                    amount = getattr(entity, field)
                    display_values[f"{field}_display"] = cls.format_currency(amount, currency)

            # Fiscal year field
            if hasattr(entity, "fiscal_year"):
                fiscal_year = getattr(entity, "fiscal_year")
                display_values["fiscal_year_display"] = cls.get_fiscal_year_display(fiscal_year)

            # Processing time field
            if hasattr(entity, "processing_time"):
                processing_time = getattr(entity, "processing_time")
                display_values["processing_time_display"] = cls.format_processing_time(processing_time)

            # Success rate field
            if hasattr(entity, "success_rate"):
                success_rate = getattr(entity, "success_rate")
                display_values["success_rate_display"] = cls.format_success_rate(success_rate)

        return display_values

    @classmethod
    def populate_response_model(cls, response_instance: Any,
                               entity: Any,
                               user_lookup: Optional[Dict[str, str]] = None,
                               **options) -> Any:
        """
        Populate a response model instance with display values.

        This method takes an already-created response model instance and
        populates its display fields using the entity's data.

        Args:
            response_instance: Response model instance to populate
            entity: Source entity with data
            user_lookup: Optional user lookup dict
            **options: Additional formatting options

        Returns:
            Updated response instance

        Example:
            response = AOPUploadHistoryResponse(
                id=str(entity.id),
                filename=entity.filename,
                # ... basic fields
            )
            response = cls.populate_response_model(response, entity, user_lookup)
        """
        display_values = cls.get_display_values(entity, user_lookup, **options)

        # Set all display values that exist on the response model
        for field_name, value in display_values.items():
            if hasattr(response_instance, field_name):
                setattr(response_instance, field_name, value)

        return response_instance
