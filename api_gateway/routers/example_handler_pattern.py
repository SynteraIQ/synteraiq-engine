"""
Example Router Using RouteHandler Pattern

This file demonstrates how to use the unified RouteHandler for clean, consistent API endpoints.
The RouteHandler provides:
- Automatic error handling
- Consistent logging
- ServiceResult transformation
- User context management
- Validation error helpers
"""

from typing import Dict, Any, List, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, Query, Body
from api_gateway.dependencies.handlers import RouteHandler
from api_gateway.middleware.authorization import PermissionChecker

# Import your service and validator
from core_platform.services.your_service import YourService
from api_gateway.validators.your_validator import YourValidator
from api_gateway.mappers.your_mapper import YourMapper

router = APIRouter(prefix="/example", tags=["Example"])


# ============================================================================
# Example 1: Simple GET endpoint (list items)
# ============================================================================
@router.get("/items")
async def list_items(
    # Query parameters
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    filter_status: Optional[str] = Query(None),
    
    # Authorization
    _: bool = Depends(PermissionChecker("items.read")),
    
    # RouteHandler provides all common dependencies
    handler: RouteHandler = Depends()
) -> Dict[str, Any]:
    """List items with pagination and filters."""
    
    # Execute service method with automatic error handling
    result = await handler.execute(
        operation_name="list_items",
        service_method=handler.get_service(YourService).list_items,
        account_id=handler.current_user.account_id,
        workspace_id=handler.current_user.workspace_id,
        status=filter_status,
        limit=page_size,
        offset=(page - 1) * page_size
    )
    
    # Transform results using mapper if needed
    items = [YourMapper.to_response_dict(item) for item in result]
    
    return {
        "items": items,
        "total": len(items),
        "page": page,
        "page_size": page_size
    }


# ============================================================================
# Example 2: GET by ID endpoint
# ============================================================================
@router.get("/items/{item_id}")
async def get_item(
    item_id: UUID,
    _: bool = Depends(PermissionChecker("items.read")),
    handler: RouteHandler = Depends()
) -> Dict[str, Any]:
    """Get a single item by ID."""
    
    # Execute with automatic error handling
    item = await handler.execute(
        operation_name="get_item",
        service_method=handler.get_service(YourService).get_item,
        item_id=item_id,
        account_id=handler.current_user.account_id
    )
    
    # Service will raise ResourceNotFoundException if not found
    # RouteHandler automatically converts it to 404
    
    return YourMapper.to_detail_response(item)


# ============================================================================
# Example 3: POST endpoint (create resource)
# ============================================================================
@router.post("/items")
async def create_item(
    request_body: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("items.create")),
    handler: RouteHandler = Depends()
) -> Dict[str, Any]:
    """Create a new item."""
    
    # Validate input
    is_valid, validated_data, error_msg = YourValidator.validate_create(request_body)
    if not is_valid:
        handler.validation_error(error_msg)  # Raises 422 with proper format
    
    # Create through service
    result = await handler.execute(
        operation_name="create_item",
        service_method=handler.get_service(YourService).create_item,
        account_id=handler.current_user.account_id,
        workspace_id=handler.current_user.workspace_id,
        created_by=handler.current_user.id,
        **validated_data  # Spread validated fields
    )
    
    return {
        "success": True,
        "message": "Item created successfully",
        "data": YourMapper.to_response_dict(result)
    }


# ============================================================================
# Example 4: PUT/PATCH endpoint (update resource)
# ============================================================================
@router.patch("/items/{item_id}")
async def update_item(
    item_id: UUID,
    request_body: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("items.update")),
    handler: RouteHandler = Depends()
) -> Dict[str, Any]:
    """Update an existing item."""
    
    # Validate update data
    is_valid, validated_data, error_msg = YourValidator.validate_update(request_body)
    if not is_valid:
        handler.validation_error(error_msg, field=validated_data.get("field"))
    
    # Update through service
    result = await handler.execute(
        operation_name="update_item",
        service_method=handler.get_service(YourService).update_item,
        item_id=item_id,
        account_id=handler.current_user.account_id,
        updated_by=handler.current_user.id,
        **validated_data
    )
    
    return {
        "success": True,
        "message": "Item updated successfully",
        "data": YourMapper.to_response_dict(result)
    }


# ============================================================================
# Example 5: DELETE endpoint
# ============================================================================
@router.delete("/items/{item_id}")
async def delete_item(
    item_id: UUID,
    _: bool = Depends(PermissionChecker("items.delete")),
    handler: RouteHandler = Depends()
) -> Dict[str, Any]:
    """Delete an item (soft delete)."""
    
    await handler.execute(
        operation_name="delete_item",
        service_method=handler.get_service(YourService).delete_item,
        item_id=item_id,
        account_id=handler.current_user.account_id,
        deleted_by=handler.current_user.id
    )
    
    return handler.success(message="Item deleted successfully")


# ============================================================================
# Example 6: Action endpoint (like approve/reject)
# ============================================================================
@router.post("/items/{item_id}/approve")
async def approve_item(
    item_id: UUID,
    request_body: Dict[str, Any] = Body(default={}),
    _: bool = Depends(PermissionChecker("items.approve")),
    handler: RouteHandler = Depends()
) -> Dict[str, Any]:
    """Approve an item."""
    
    # Validate action data
    is_valid, validated_data, error_msg = YourValidator.validate_approval(request_body)
    if not is_valid:
        handler.validation_error(error_msg)
    
    # Execute action with ServiceResult handling
    result = await handler.execute(
        operation_name="approve_item",
        service_method=handler.get_service(YourService).approve_item,
        item_id=item_id,
        user_id=handler.current_user.id,
        reason=validated_data.get("reason", "Approved"),
        metadata=validated_data.get("metadata", {}),
        extract_data=False  # Keep full ServiceResult structure
    )
    
    # Return structured response
    return {
        "success": result.get("success", True),
        "message": result.get("message", "Item approved successfully"),
        "data": result.get("data"),
        "metadata": result.get("metadata")
    }


# ============================================================================
# Example 7: Complex operation with multiple services
# ============================================================================
@router.post("/items/{item_id}/process")
async def process_item(
    item_id: UUID,
    request_body: Dict[str, Any] = Body(...),
    _: bool = Depends(PermissionChecker("items.process")),
    handler: RouteHandler = Depends()
) -> Dict[str, Any]:
    """Process an item through multiple services."""
    
    # Validate request
    is_valid, validated_data, error_msg = YourValidator.validate_process(request_body)
    if not is_valid:
        handler.validation_error(error_msg)
    
    # Step 1: Get the item
    item = await handler.execute(
        operation_name="get_item_for_processing",
        service_method=handler.get_service(YourService).get_item,
        item_id=item_id,
        account_id=handler.current_user.account_id
    )
    
    # Step 2: Process through workflow service
    workflow_result = await handler.execute(
        operation_name="submit_to_workflow",
        service_method=handler.get_service(WorkflowService).submit_item,
        item=item,
        workflow_type=validated_data.get("workflow_type"),
        user_id=handler.current_user.id
    )
    
    # Step 3: Update item status
    updated_item = await handler.execute(
        operation_name="update_item_status",
        service_method=handler.get_service(YourService).update_status,
        item_id=item_id,
        status="processing",
        workflow_id=workflow_result.get("workflow_id")
    )
    
    return {
        "success": True,
        "message": "Item submitted for processing",
        "data": {
            "item": YourMapper.to_response_dict(updated_item),
            "workflow": workflow_result
        }
    }


# ============================================================================
# Example 8: Using RouteHandler helper methods
# ============================================================================
@router.get("/items/{item_id}/check-access")
async def check_item_access(
    item_id: UUID,
    handler: RouteHandler = Depends()
) -> Dict[str, Any]:
    """Check if user has access to an item."""
    
    # Get item
    item = await handler.execute(
        operation_name="get_item",
        service_method=handler.get_service(YourService).get_item,
        item_id=item_id,
        account_id=handler.current_user.account_id
    )
    
    # Check ownership or permissions
    if item.get("owner_id") != handler.current_user.id:
        # Use RouteHandler's forbidden helper
        handler.forbidden("access", f"item {item_id}")
    
    # Check if item exists
    if not item:
        # Use RouteHandler's not_found helper
        handler.not_found("Item", str(item_id))
    
    # Return success using helper
    return handler.success(
        data={"has_access": True, "item_id": str(item_id)},
        message="Access granted",
        metadata={"checked_at": "2024-01-01T00:00:00Z"}
    )


"""
KEY BENEFITS OF USING RouteHandler:

1. AUTOMATIC ERROR HANDLING:
   - Business exceptions are converted to appropriate HTTP errors
   - ServiceResult failures are handled consistently
   - Unexpected errors are logged with full context

2. CONSISTENT LOGGING:
   - Every operation is logged with user context
   - Request IDs are tracked throughout
   - Success/failure is logged automatically

3. CLEANER CODE:
   - No try/except blocks needed in routers
   - No manual ServiceResult checking
   - No manual logging setup

4. USER CONTEXT:
   - handler.current_user provides user info
   - handler.context has all request metadata
   - handler.request_id for tracing

5. SERVICE ACCESS:
   - handler.get_service(ServiceClass) creates instances
   - Session is managed automatically
   - No manual dependency injection

6. VALIDATION HELPERS:
   - handler.validation_error() for 422 errors
   - handler.not_found() for 404 errors
   - handler.forbidden() for 403 errors
   - handler.success() for successful responses

MIGRATION GUIDE:

OLD PATTERN:
```python
@router.get("/items")
async def list_items(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
):
    try:
        service = YourService(session)
        result = await service.list_items(...)
        if not result.success:
            raise HTTPException(400, detail=result.message)
        return {"items": result.data}
    except Exception as e:
        logger.error(f"Error: {e}")
        raise HTTPException(500, detail="Internal error")
```

NEW PATTERN:
```python
@router.get("/items")
async def list_items(
    handler: RouteHandler = Depends()
):
    result = await handler.execute(
        service_method=handler.get_service(YourService).list_items,
        ...
    )
    return {"items": result}
```

The new pattern is:
- 70% less code
- Automatic error handling
- Consistent logging
- Better error messages
- Request tracing
"""