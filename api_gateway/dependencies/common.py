"""
Common Dependencies - Reusable FastAPI dependencies for production

Provides standardized pagination, sorting, and other common parameters.
"""

import uuid
from typing import Any, Dict, List, Literal, Optional
from fastapi import Query, Request, HTTPException, status
from api_gateway.constants import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE, MIN_PAGE_SIZE


class PaginationParams:
    """
    Standard pagination parameters for list endpoints.
    
    Usage:
        @router.get("/items")
        async def list_items(pagination: PaginationParams = Depends()):
            items = await service.list_items(
                skip=pagination.skip,
                limit=pagination.page_size
            )
    """
    
    def __init__(
        self,
        page: int = Query(
            1, 
            ge=1, 
            description="Page number (1-indexed)"
        ),
        page_size: int = Query(
            DEFAULT_PAGE_SIZE,
            ge=MIN_PAGE_SIZE,
            le=MAX_PAGE_SIZE,
            description=f"Items per page (min: {MIN_PAGE_SIZE}, max: {MAX_PAGE_SIZE})"
        )
    ):
        self.page = page
        self.page_size = page_size
        self.skip = (page - 1) * page_size
        self.limit = page_size
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for service layer."""
        return {
            "skip": self.skip,
            "limit": self.limit,
            "page": self.page,
            "page_size": self.page_size
        }


class SortParams:
    """
    Standard sorting parameters for list endpoints.
    
    Usage:
        @router.get("/items")
        async def list_items(
            pagination: PaginationParams = Depends(),
            sort: SortParams = Depends()
        ):
    """
    
    def __init__(
        self,
        sort_by: Optional[str] = Query(
            None,
            description="Field to sort by"
        ),
        sort_order: Literal["asc", "desc"] = Query(
            "desc",
            description="Sort order (asc or desc)"
        )
    ):
        self.sort_by = sort_by or "created_at"  # Default sort field
        self.sort_order = sort_order
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for service layer."""
        return {
            "sort_by": self.sort_by,
            "sort_order": self.sort_order
        }


class FilterParams:
    """
    Standard filter parameters for list endpoints.
    
    Usage:
        @router.get("/items")
        async def list_items(filters: FilterParams = Depends()):
    """
    
    def __init__(
        self,
        search: Optional[str] = Query(
            None,
            description="Search query",
            min_length=1,
            max_length=100
        ),
        status: Optional[str] = Query(
            None,
            description="Filter by status"
        ),
        created_after: Optional[str] = Query(
            None,
            description="Filter by creation date (ISO format)"
        ),
        created_before: Optional[str] = Query(
            None,
            description="Filter by creation date (ISO format)"
        )
    ):
        self.search = search
        self.status = status
        self.created_after = created_after
        self.created_before = created_before
    
    def to_dict(self) -> Any:
        """Convert to dictionary for service layer."""
        filters = {}
        if self.search:
            filters["search"] = self.search
        if self.status:
            filters["status"] = self.status
        if self.created_after:
            filters["created_after"] = self.created_after
        if self.created_before:
            filters["created_before"] = self.created_before
        return filters


def get_request_id(request: Request) -> str:
    """
    Get or generate a request ID for tracking.
    
    Usage:
        @router.post("/items")
        async def create_item(
            request_id: str = Depends(get_request_id)
        ):
            logger.info(f"Creating item", extra={"request_id": request_id})
    """
    # Check if request ID exists in headers
    request_id = request.headers.get("X-Request-ID")
    
    if not request_id:
        # Generate a new request ID
        request_id = str(uuid.uuid4())
    
    # Store in request state for access in other places
    request.state.request_id = request_id
    
    return request_id


def get_client_ip(request: Request) -> str:
    """
    Get client IP address, considering proxy headers.
    
    Usage:
        @router.post("/items")
        async def create_item(
            client_ip: str = Depends(get_client_ip)
        ):
            audit_log(f"Item created from IP: {client_ip}")
    """
    # Check for proxy headers first
    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        # Take the first IP in the chain
        return forwarded_for.split(",")[0].strip()
    
    # Check X-Real-IP header
    real_ip = request.headers.get("X-Real-IP")
    if real_ip:
        return real_ip
    
    # Fall back to direct client IP
    if request.client:
        return request.client.host
    
    return "unknown"


def get_user_agent(request: Request) -> str:
    """
    Get user agent string from request headers.
    
    Usage:
        @router.post("/items")
        async def create_item(
            user_agent: str = Depends(get_user_agent)
        ):
    """
    return request.headers.get("User-Agent", "unknown")


class IdempotencyKey:
    """
    Handle idempotency for POST requests to prevent duplicate operations.
    
    Usage:
        @router.post("/items")
        async def create_item(
            idempotency: IdempotencyKey = Depends()
        ):
            if idempotency.key:
                # Check cache for existing result
                cached = await get_cached_result(idempotency.key)
                if cached:
                    return cached
    """
    
    def __init__(
        self,
        request: Request,
        idempotency_key: Optional[str] = Query(
            None,
            alias="Idempotency-Key",
            description="Unique key to prevent duplicate operations"
        )
    ):
        # Try header first, then query parameter
        self.key = request.headers.get("Idempotency-Key") or idempotency_key
        self.is_retry = self.key is not None


class BulkOperationParams:
    """
    Parameters for bulk operations with safety limits.
    
    Usage:
        @router.post("/items/bulk")
        async def bulk_create(
            bulk_params: BulkOperationParams = Depends()
        ):
    """
    
    def __init__(
        self,
        batch_size: int = Query(
            100,
            ge=1,
            le=1000,
            description="Number of items to process in each batch"
        ),
        fail_fast: bool = Query(
            False,
            description="Stop on first error"
        ),
        dry_run: bool = Query(
            False,
            description="Validate without making changes"
        )
    ):
        self.batch_size = batch_size
        self.fail_fast = fail_fast
        self.dry_run = dry_run


def require_confirmed_action(
    confirm: bool = Query(
        False,
        description="Confirm dangerous action"
    )
):
    """
    Require explicit confirmation for dangerous operations.
    
    Usage:
        @router.delete("/items/all")
        async def delete_all(
            confirmed: bool = Depends(require_confirmed_action)
        ):
    """
    if not confirm:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "message": "This action requires confirmation",
                "code": "CONFIRMATION_REQUIRED",
                "hint": "Add ?confirm=true to proceed"
            }
        )
    return True