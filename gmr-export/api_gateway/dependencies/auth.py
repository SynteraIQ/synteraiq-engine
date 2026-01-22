"""
Authentication dependencies for API Gateway
"""

from typing import Any, List, Optional
from uuid import UUID
from fastapi import Depends, HTTPException, Query, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, field_validator
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from core_platform.services.token_service import decode_token
from core_platform.db.async_session import get_async_session
from core_platform.entities.core.user import User
from core_platform.entities.core.account import Account
from core_platform.entities.core.memberships import AccountMembership, WorkspaceMembership
from core_platform.entities.core.workspace import Workspace


class CurrentUser(BaseModel):
    """Current user context from JWT token."""
    id: UUID
    email: str
    username: Optional[str]
    first_name: str
    last_name: str
    account_id: UUID  # Required - every user must belong to an account
    workspace_id: Optional[UUID] = None  # Optional - account admins may not have workspace membership
    role: Optional[str] = None  # Primary role
    roles: List[str] = []  # All roles assigned to the user
    permissions: List[str] = []  # Aggregated permissions from all roles

    # Account settings for formatting (currency, timezone, locale)
    account_currency: str = "INR"  # From Account.currency
    currency_symbol: str = "₹"  # From currency constants
    account_timezone: str = "Asia/Kolkata"  # From Account.timezone
    locale: str = "en-IN"  # From Account.language

    # Number formatting settings (derived from currency)
    number_format: str = "indian"  # indian | international | absolute (from currency mapping)
    currency_unit: str = "lakhs"  # lakhs | absolute | millions (from currency mapping)

    @field_validator('workspace_id', mode='before')
    @classmethod
    def validate_workspace_id(cls, v):
        """Validate workspace_id and handle string 'None' case."""
        if v is None:
            return None
        # Handle string "None", "null", or "undefined" as actual None
        if isinstance(v, str) and v in ("None", "null", "undefined", ""):
            return None
        # Let Pydantic handle UUID conversion for valid strings
        return v

security = HTTPBearer()

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    session: AsyncSession = Depends(get_async_session)
) -> CurrentUser:
    """
    Get current user from JWT token with workspace information.

    Returns CurrentUser object with user information from token payload
    and default workspace ID from database.
    """
    try:
        token = credentials.credentials
        payload = decode_token(token)

        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Validate required fields
        if not payload.get("account_id"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User must belong to an account",
                headers={"WWW-Authenticate": "Bearer"},
            )

        user_id = UUID(payload.get("sub") or payload.get("user_id"))
        account_id = UUID(payload["account_id"])

        # Get workspace_id - prefer from JWT payload, fallback to database lookup
        workspace_id = None

        # First, check if workspace_id is in the JWT payload
        workspace_id_str = payload.get("workspace_id")
        # Handle string "None" or "null" as actual None
        if workspace_id_str and workspace_id_str not in ("None", "null", "undefined"):
            try:
                workspace_id = UUID(workspace_id_str)
            except (ValueError, TypeError):
                workspace_id = None

        # If not in JWT, get user's default workspace from database
        if not workspace_id:
            try:
                # First, try to get workspace through membership
                stmt = select(WorkspaceMembership.workspace_id).join(
                    Workspace, WorkspaceMembership.workspace_id == Workspace.id
                ).where(
                    WorkspaceMembership.user_id == user_id,
                    Workspace.account_id == account_id
                ).order_by(WorkspaceMembership.created_at).limit(1)

                result = await session.execute(stmt)
                first_result = result.first()
                workspace_id = first_result[0] if first_result else None

                # If no membership, check if user is account admin and get default workspace
                if not workspace_id:
                    roles = payload.get("roles", [])
                    is_account_admin = any(role in ['account-admin', 'super-admin'] for role in roles)

                    if is_account_admin:
                        # Get the default workspace for the account (usually the first/oldest)
                        stmt = select(Workspace.id).where(
                            Workspace.account_id == account_id
                        ).order_by(Workspace.created_at).limit(1)

                        result = await session.execute(stmt)
                        first_result = result.first()
                        workspace_id = first_result[0] if first_result else None

                        # Log warning if account has no workspaces
                        if not workspace_id:
                            from core_platform.utils.logging import get_logger
                            logger = get_logger(__name__)
                            logger.warning(f"Account {account_id} has no workspaces. Consider creating a default workspace during account setup.")

            except Exception as e:
                # If workspace lookup fails, continue without workspace_id
                # This should be rare and might indicate a data integrity issue
                from core_platform.utils.logging import get_logger
                logger = get_logger(__name__)
                logger.error(f"Failed to get workspace for user {user_id}: {str(e)}")
                workspace_id = None

        # Fetch account settings for currency/timezone/locale
        account_currency = "INR"
        currency_symbol = "₹"
        account_timezone = "Asia/Kolkata"
        locale = "en-IN"
        number_format = "indian"
        currency_unit = "lakhs"

        try:
            # Get account entity to fetch settings
            account_stmt = select(Account).where(Account.id == account_id)
            account_result = await session.execute(account_stmt)
            account = account_result.scalar_one_or_none()

            if account:
                # Get currency config from constants module
                from core_platform.constants import (
                    get_currency_symbol,
                    get_currency_locale,
                    get_number_format,
                    get_currency_unit
                )

                account_currency = account.currency or "INR"
                currency_symbol = get_currency_symbol(account_currency)
                account_timezone = account.timezone or "Asia/Kolkata"
                locale = account.language or get_currency_locale(account_currency)
                number_format = get_number_format(account_currency)
                currency_unit = get_currency_unit(account_currency)

        except Exception as e:
            # If account settings fetch fails, continue with defaults
            from core_platform.utils.logging import get_logger
            logger = get_logger(__name__)
            logger.warning(f"Failed to fetch account settings for account {account_id}: {str(e)}. Using defaults.")

        # Convert payload dict to CurrentUser object
        return CurrentUser(
            id=user_id,
            email=payload.get("email", ""),
            username=payload.get("username"),
            first_name=payload.get("first_name", ""),
            last_name=payload.get("last_name", ""),
            account_id=account_id,
            workspace_id=workspace_id,
            role=payload.get("role"),
            roles=payload.get("roles", []),
            permissions=payload.get("permissions", []),
            # Account settings
            account_currency=account_currency,
            currency_symbol=currency_symbol,
            account_timezone=account_timezone,
            locale=locale,
            number_format=number_format,
            currency_unit=currency_unit
        )

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

# Security instance for download endpoints that accept optional auth
download_security = HTTPBearer(auto_error=False)

async def get_current_user_for_download(
    token: Optional[str] = Query(None, description="Bearer token for authentication (optional)"),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(download_security),
    session: AsyncSession = Depends(get_async_session)
) -> CurrentUser:
    """
    Custom auth dependency for download endpoints.
    Accepts token from either Authorization header OR query parameter.

    This is needed for direct browser downloads where Authorization headers
    cannot be set (e.g., window.open() with download URLs).

    Args:
        token: Optional bearer token from query parameter
        credentials: Optional bearer token from Authorization header
        session: Database session

    Returns:
        CurrentUser object with user information

    Raises:
        HTTPException: If authentication fails or token is invalid
    """
    # Try to get token from Authorization header first
    actual_token = None
    if credentials:
        actual_token = credentials.credentials
    # Fall back to query parameter if no Authorization header
    elif token:
        actual_token = token

    if not actual_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_token(actual_token)

        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Validate required fields
        if not payload.get("account_id"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User must belong to an account",
                headers={"WWW-Authenticate": "Bearer"},
            )

        user_id = UUID(payload.get("sub") or payload.get("user_id"))
        account_id = UUID(payload["account_id"])

        # Get workspace_id - prefer from JWT payload, fallback to database lookup
        workspace_id = None

        # First, check if workspace_id is in the JWT payload
        workspace_id_str = payload.get("workspace_id")
        # Handle string "None" or "null" as actual None
        if workspace_id_str and workspace_id_str not in ("None", "null", "undefined"):
            try:
                workspace_id = UUID(workspace_id_str)
            except (ValueError, TypeError):
                workspace_id = None

        # If not in JWT, get user's default workspace from database
        if not workspace_id:
            try:
                # First, try to get workspace through membership
                stmt = select(WorkspaceMembership.workspace_id).join(
                    Workspace, WorkspaceMembership.workspace_id == Workspace.id
                ).where(
                    WorkspaceMembership.user_id == user_id,
                    Workspace.account_id == account_id
                ).order_by(WorkspaceMembership.created_at).limit(1)

                result = await session.execute(stmt)
                first_result = result.first()
                workspace_id = first_result[0] if first_result else None

            except Exception:
                # If workspace lookup fails, continue without workspace_id
                workspace_id = None

        # Fetch account settings for currency/timezone/locale
        account_currency = "INR"
        currency_symbol = "₹"
        account_timezone = "Asia/Kolkata"
        locale = "en-IN"
        number_format = "indian"
        currency_unit = "lakhs"

        try:
            # Get account entity to fetch settings
            account_stmt = select(Account).where(Account.id == account_id)
            account_result = await session.execute(account_stmt)
            account = account_result.scalar_one_or_none()

            if account:
                # Get currency config from constants module
                from core_platform.constants import (
                    get_currency_symbol,
                    get_currency_locale,
                    get_number_format,
                    get_currency_unit
                )

                account_currency = account.currency or "INR"
                currency_symbol = get_currency_symbol(account_currency)
                account_timezone = account.timezone or "Asia/Kolkata"
                locale = account.language or get_currency_locale(account_currency)
                number_format = get_number_format(account_currency)
                currency_unit = get_currency_unit(account_currency)

        except Exception as e:
            # If account settings fetch fails, continue with defaults
            from core_platform.utils.logging import get_logger
            logger = get_logger(__name__)
            logger.warning(f"Failed to fetch account settings for account {account_id}: {str(e)}. Using defaults.")

        # Convert payload dict to CurrentUser object
        return CurrentUser(
            id=user_id,
            email=payload.get("email", ""),
            username=payload.get("username"),
            first_name=payload.get("first_name", ""),
            last_name=payload.get("last_name", ""),
            account_id=account_id,
            workspace_id=workspace_id,
            role=payload.get("role"),
            roles=payload.get("roles", []),
            permissions=payload.get("permissions", []),
            # Account settings
            account_currency=account_currency,
            currency_symbol=currency_symbol,
            account_timezone=account_timezone,
            locale=locale,
            number_format=number_format,
            currency_unit=currency_unit
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

async def get_db_session():
    """
    Get database session.

    Returns:
        AsyncSession instance
    """
    async for session in get_async_session():
        yield session


async def get_current_user_with_db(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    session: AsyncSession = Depends(get_db_session)
) -> CurrentUser:
    """
    Get current user from JWT token with database validation.

    Validates that the user and account exist in the database.

    Args:
        credentials: Bearer token from Authorization header
        session: Database session

    Returns:
        Current user context

    Raises:
        HTTPException: If token is invalid or user/account not found
    """
    try:
        # Decode token
        payload = decode_token(credentials.credentials)
        if not payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials",
                headers={"WWW-Authenticate": "Bearer"}
            )

        user_id = payload.get("sub") or payload.get("user_id")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token format"
            )

        # Get user from database
        stmt = select(User).where(
            User.id == UUID(user_id)
        )
        result = await session.execute(stmt)
        user = result.scalar_one_or_none()

        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found"
            )

        # Get account_id from JWT payload first, fallback to membership lookup
        account_id = None

        # Try to get account_id from the JWT payload
        account_id_str = payload.get("account_id")
        if account_id_str:
            try:
                account_id = UUID(account_id_str)
            except (ValueError, TypeError):
                account_id = None

        # If not in JWT, get user's primary account through membership
        if not account_id:
            membership_stmt = select(AccountMembership).where(
                AccountMembership.user_id == user.id,
                AccountMembership.status == 'active'  # Note: lowercase 'active'
            ).limit(1)
            membership_result = await session.execute(membership_stmt)
            membership = membership_result.scalar_one_or_none()

            if membership:
                account_id = membership.account_id

        # Verify account exists and fetch account settings
        account = None
        if account_id:
            stmt = select(Account).where(Account.id == account_id)
            result = await session.execute(stmt)
            account = result.scalar_one_or_none()

            if not account:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Account not found"
                )

        # Get workspace_id from JWT payload first, fallback to membership lookup
        workspace_id = None

        # Try to get workspace_id from the JWT payload
        workspace_id_str = payload.get("workspace_id")
        if workspace_id_str:
            try:
                workspace_id = UUID(workspace_id_str)
            except (ValueError, TypeError):
                workspace_id = None

        # If not in JWT, get user's default workspace ID
        if not workspace_id:
            try:
                workspace_stmt = select(WorkspaceMembership.workspace_id).where(
                    WorkspaceMembership.user_id == user.id
                ).limit(1)
                workspace_result = await session.execute(workspace_stmt)
                workspace_first_result = workspace_result.first()
                workspace_id = workspace_first_result[0] if workspace_first_result else None
            except Exception:
                # If workspace lookup fails, continue without workspace_id
                workspace_id = None

        # Extract account settings for currency/timezone/locale
        account_currency = "INR"
        currency_symbol = "₹"
        account_timezone = "Asia/Kolkata"
        locale = "en-IN"
        number_format = "indian"
        currency_unit = "lakhs"

        if account:
            # Get currency config from constants module
            from core_platform.constants import (
                get_currency_symbol,
                get_currency_locale,
                get_number_format,
                get_currency_unit
            )

            account_currency = account.currency or "INR"
            currency_symbol = get_currency_symbol(account_currency)
            account_timezone = account.timezone or "Asia/Kolkata"
            locale = account.language or get_currency_locale(account_currency)
            number_format = get_number_format(account_currency)
            currency_unit = get_currency_unit(account_currency)

        return CurrentUser(
            id=user.id,
            email=user.email,
            username=getattr(user, 'username', user.email),  # Use email if username not available
            first_name=user.first_name,
            last_name=user.last_name,
            account_id=account_id,
            workspace_id=workspace_id,
            role=payload.get("role", "User"),
            roles=payload.get("roles", ["User"]),
            permissions=payload.get("permissions", []),
            # Account settings
            account_currency=account_currency,
            currency_symbol=currency_symbol,
            account_timezone=account_timezone,
            locale=locale,
            number_format=number_format,
            currency_unit=currency_unit
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Authentication failed: {str(e)}"
        )


async def get_user_workspaces(
    current_user: CurrentUser,
    session: AsyncSession
) -> List[UUID]:
    """
    Get all workspace IDs that the user has access to.

    Args:
        current_user: Current authenticated user
        session: Database session

    Returns:
        List of workspace UUIDs the user can access
    """
    stmt = select(WorkspaceMembership.workspace_id).where(
        WorkspaceMembership.user_id == current_user.id
    )
    result = await session.execute(stmt)
    return [workspace_id for (workspace_id,) in result.all()]


async def get_user_default_workspace(
    current_user: CurrentUser,
    session: AsyncSession
) -> Optional[UUID]:
    """
    Get user's workspace ID from X-Workspace-Id header.

    No fallback - if no workspace header provided, returns None.
    This allows for account-level operations when workspace is not required.

    Args:
        current_user: Current authenticated user
        session: Database session

    Returns:
        UUID from X-Workspace-Id header, or None if not provided
    """
    from core_platform.utils.logging import get_logger

    logger = get_logger(__name__)

    # Return workspace_id from X-Workspace-Id header (or None if not provided)
    if current_user.workspace_id:
        logger.info(f"get_user_default_workspace for {current_user.email}: using workspace from header {current_user.workspace_id}")
    else:
        logger.info(f"get_user_default_workspace for {current_user.email}: no workspace header provided, returning None")

    return current_user.workspace_id


async def require_workspace_access(
    workspace_id: UUID,
    current_user: CurrentUser,
    session: AsyncSession
) -> bool:
    """
    Verify that the user has access to the specified workspace.

    Args:
        workspace_id: Workspace to check access for
        current_user: Current authenticated user
        session: Database session

    Returns:
        True if user has access, False otherwise

    Raises:
        HTTPException: If user doesn't have access to workspace
    """
    stmt = select(WorkspaceMembership).where(
        WorkspaceMembership.user_id == current_user.id,
        WorkspaceMembership.workspace_id == workspace_id
    )
    result = await session.execute(stmt)
    membership = result.scalar_one_or_none()

    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"User does not have access to workspace {workspace_id}"
        )

    return True


async def require_admin(
    current_user: CurrentUser = Depends(get_current_user)
) -> CurrentUser:
    """
    Require admin role for the current user.

    TODO: Implement proper role checking
    """
    # For now, just return the user
    # In production, check if user has admin role
    return current_user
