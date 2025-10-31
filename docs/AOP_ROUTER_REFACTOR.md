# AOP Router Refactoring Plan

**Current:** 1,330 lines, 19 endpoints
**Target:** ~400 lines, 6 endpoints
**Reduction:** 70% cleanup!

---

## Endpoints Analysis

### ✅ KEEP (Actually Used in Frontend)

#### 1. List Projects
```python
GET /playbooks/{playbook_slug}/aop/projects
```
**Used by:** `useFetchAOPProjects.ts`
**Purpose:** Main projects list page
**Keep:** YES

#### 2. Search Projects
```python
GET /playbooks/{playbook_slug}/aop/projects/search
```
**Used by:** `useFetchProjects.ts`
**Purpose:** Advanced search with filters
**Keep:** YES (but consider merging with list)

#### 3. Get Project Details
```python
GET /playbooks/{playbook_slug}/aop/projects/{project_id}
```
**Used by:** `useFetchAOPProjectDetail.ts`
**Purpose:** Project sidebar details
**Keep:** YES

#### 4. Get Projects With Budget
```python
GET /playbooks/{playbook_slug}/aop/projects/with-budget
```
**Used by:** `useFetchProjectsWithBudget.ts`
**Purpose:** Cross-utilization project selection
**Action:** MOVE to Budget Router as `GET /budget/projects/available` ✅

#### 5. Upload AOP
```python
POST /playbooks/{playbook_slug}/aop/upload
```
**Used by:** `useMutateUploadAopProject.ts`
**Purpose:** Excel upload
**Keep:** YES

#### 6. Upload History
```python
POST /playbooks/{playbook_slug}/aop/uploads/search
GET /playbooks/{playbook_slug}/aop/uploads
```
**Used by:** `useFetchAOPUploadHistory.ts`
**Purpose:** Upload history list
**Keep:** Both (or merge)

---

### ❌ REMOVE (Not Used)

#### Search Metadata Endpoints
```python
❌ GET /projects/search/metadata
❌ GET /uploads/metadata
❌ GET /uploads/search/metadata
```
**Reason:** Generated types show these but no actual hooks use them

#### Manual CRUD
```python
❌ POST /projects  # Manual create
❌ PUT /projects/{project_id}  # Manual update
❌ DELETE /projects/{project_id}  # Manual delete
```
**Reason:** AOP projects only via Excel upload

#### Advanced Features (Not Implemented)
```python
❌ POST /import  # Duplicate of upload?
❌ GET /export  # Not used yet
❌ POST /bulk-update  # Not implemented
❌ GET /statistics  # Not used in UI
```

---

## Refactored Router Structure

```python
"""
AOP Router - Streamlined

Essential AOP operations only:
1. List/search projects
2. Get project details
3. Upload AOP file
4. View upload history
"""

from typing import Optional, Dict, Any
from uuid import UUID
from fastapi import APIRouter, Query, File, UploadFile, Form, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.service_handler import ServiceHandler
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from api_gateway.dependencies.context_resolver import ResolvedContext, resolve_context
from core_platform.db.async_session import get_async_session
from api_gateway.middleware.authorization import PermissionChecker
from core_platform.services.finance.capex import AOPProjectService, AOPUploadService
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/playbooks/{playbook_slug}/aop", tags=["AOP"])


# ========== Projects ==========

@router.get("/projects")
async def list_projects(
    playbook_slug: str,
    ctx: ResolvedContext = Depends(resolve_context),
    fiscal_year: Optional[int] = Query(None),
    department_id: Optional[UUID] = Query(None),
    status: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search_term: Optional[str] = Query(None),
    _: bool = Depends(PermissionChecker("capex.aop.read")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    List AOP projects with filters and search.

    Combines list + search functionality in one endpoint.
    """
    handler = ServiceHandler(session, current_user)

    # Use search service for flexibility
    from core_platform.services.finance.capex.aop_project_search_service import AOPProjectSearchService
    from core_platform.services.base_search_service import SearchRequest

    search_req = SearchRequest(
        account_id=current_user.account_id,
        workspace_id=ctx.workspace_id,
        search_term=search_term or "",
        filters={
            "fiscal_year": fiscal_year,
            "department_id": str(department_id) if department_id else None,
            "status": status
        },
        page=page,
        page_size=page_size
    )

    result = await handler.execute_service(
        service_class=AOPProjectSearchService,
        method_name="search",
        search_request=search_req
    )

    if not result.success:
        return handler.error_response(message=result.message)

    return handler.success_response(data=result.data)


@router.get("/projects/{project_id}")
async def get_project_details(
    playbook_slug: str,
    project_id: UUID,
    include_budget_summary: bool = Query(True),
    include_linked_proposals: bool = Query(True),
    _: bool = Depends(PermissionChecker("capex.aop.read")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get complete project details with budget summary and linked proposals.
    """
    handler = ServiceHandler(session, current_user)

    result = await handler.execute_service(
        service_class=AOPProjectService,
        method_name="get_project_with_details",
        project_id=project_id,
        account_id=current_user.account_id,
        include_budget_summary=include_budget_summary,
        include_linked_proposals=include_linked_proposals
    )

    if not result.success:
        return handler.error_response(message=result.message)

    return handler.success_response(data=result.data)


@router.get("/projects/with-budget")
async def get_projects_with_budget(
    playbook_slug: str,
    fiscal_year: int = Query(...),
    department_id: Optional[UUID] = Query(None),
    min_available: float = Query(0),
    _: bool = Depends(PermissionChecker("capex.aop.read")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get projects with available budget (for cross-utilization).
    """
    handler = ServiceHandler(session, current_user)

    result = await handler.execute_service(
        service_class=AOPProjectService,
        method_name="get_projects_with_budget",
        workspace_id=current_user.default_workspace_id,
        fiscal_year=fiscal_year,
        department_id=department_id,
        min_available=min_available
    )

    if not result.success:
        return handler.error_response(message=result.message)

    return handler.success_response(data=result.data)


# ========== Upload ==========

@router.post("/upload")
async def upload_aop_file(
    playbook_slug: str,
    ctx: ResolvedContext = Depends(resolve_context),
    file: UploadFile = File(...),
    fiscal_year: Optional[int] = Form(None),
    version_note: Optional[str] = Form(None),
    _: bool = Depends(PermissionChecker("capex.aop.upload")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Upload AOP Excel file.

    Processes file in batches, creates projects and budget allocations.
    """
    handler = ServiceHandler(session, current_user)

    # Read file content
    file_content = await file.read()

    # Get playbook_id from context
    from core_platform.repositories.playbook import PlaybookRepository
    playbook_repo = PlaybookRepository(session)
    playbook = await playbook_repo.find_by_slug(playbook_slug, current_user.account_id)

    if not playbook:
        return handler.error_response(
            message=f"Playbook '{playbook_slug}' not found",
            code="PLAYBOOK_NOT_FOUND"
        )

    result = await handler.execute_service(
        service_class=AOPUploadService,
        method_name="upload_aop",
        file=file_content,
        filename=file.filename,
        account_id=current_user.account_id,
        user_id=current_user.id,
        playbook_id=playbook.id,
        fiscal_year=fiscal_year,
        version_note=version_note,
        workspace_id=ctx.workspace_id
    )

    if not result.success:
        return handler.error_response(message=result.message)

    return handler.success_response(
        data=result.data,
        message="AOP upload completed successfully"
    )


@router.get("/uploads")
async def list_upload_history(
    playbook_slug: str,
    ctx: ResolvedContext = Depends(resolve_context),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    fiscal_year: Optional[int] = Query(None),
    status: Optional[str] = Query(None),
    _: bool = Depends(PermissionChecker("capex.aop.read")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get AOP upload history with filters.
    """
    handler = ServiceHandler(session, current_user)

    from core_platform.services.finance.capex.aop_upload_search_service import AOPUploadHistorySearchService
    from core_platform.services.base_search_service import SearchRequest

    search_req = SearchRequest(
        account_id=current_user.account_id,
        workspace_id=ctx.workspace_id,
        search_term="",
        filters={
            "fiscal_year": fiscal_year,
            "status": status
        },
        page=page,
        page_size=page_size,
        sort_by="uploaded_at",
        sort_order="desc"
    )

    result = await handler.execute_service(
        service_class=AOPUploadHistorySearchService,
        method_name="search",
        search_request=search_req
    )

    if not result.success:
        return handler.error_response(message=result.message)

    return handler.success_response(data=result.data)


# End of streamlined AOP router
```

**Total:** ~250 lines vs 1,330 lines (81% reduction!)

---

## Benefits

1. **Simplicity:** 6 endpoints vs 19
2. **Clarity:** Each endpoint has one clear purpose
3. **Maintainability:** Less code to test and debug
4. **Performance:** Removed unused code paths
5. **Security:** Smaller attack surface

---

## Migration Notes

**Removed Endpoints:**
- Search metadata → Use list with filters
- Manual CRUD → AOP only via upload
- Import → Same as upload
- Export → Can add back if needed
- Bulk operations → Not implemented
- Statistics → Can add back if needed

**Search Consolidation:**
- `GET /projects/search` → Can merge into `GET /projects` with search_term param
- Both use same search service underneath
- Simplified API for frontend

---

## Implementation Steps

1. **Create new file:** `aop_clean.py` with streamlined code
2. **Test:** Verify all UI functionality works
3. **Swap:** Rename `aop.py` → `aop_old.py`, `aop_clean.py` → `aop.py`
4. **Test:** Full regression testing
5. **Delete:** Remove `aop_old.py` after 1 week

---

Ready to implement?

