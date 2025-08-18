"""
End-to-End Test: AOP Upload with Department Creation

Tests the complete flow of uploading AOP data and automatic department creation.
"""

import pytest
from uuid import UUID
from io import BytesIO

from core_platform.services.finance.capex.aop_upload_service import AOPUploadService
from core_platform.services.core.department_service import DepartmentService
from core_platform.entities.finance.capex import AOPProject
from core_platform.entities.core.department import Department


@pytest.mark.asyncio
async def test_aop_upload_creates_departments(
    session, test_account, test_workspace, test_user, sample_excel_content
):
    """Test that AOP upload automatically creates departments"""
    
    # Initialize services
    upload_service = AOPUploadService(session)
    dept_service = DepartmentService(session)
    
    # Process upload
    file_obj = BytesIO(sample_excel_content)
    result = await upload_service.process_upload(
        file=file_obj,
        filename="test_aop.xlsx",
        account_id=test_account.id,
        user_id=test_user.id,
        fiscal_year=2025,
        validate_only=False
    )
    
    await session.commit()
    
    # Verify upload success
    assert result.success is True
    assert result.projects_created == 3
    assert len(result.validation_errors) == 0
    
    # Verify departments were created
    departments = await dept_service.list_departments(test_account.id)
    assert len(departments) >= 3
    
    # Check specific departments
    it_dept = await dept_service.get_department_by_code(test_account.id, "IT")
    assert it_dept is not None
    assert it_dept.name == "IT"
    
    finance_dept = await dept_service.get_department_by_code(test_account.id, "FINANCE")
    assert finance_dept is not None
    assert finance_dept.name == "Finance"
    
    ops_dept = await dept_service.get_department_by_code(test_account.id, "OPERATIONS")
    assert ops_dept is not None
    assert ops_dept.name == "Operations"


@pytest.mark.asyncio
async def test_aop_projects_linked_to_departments(
    session, test_account, test_workspace, test_user, sample_excel_content
):
    """Test that AOP projects are properly linked to departments"""
    
    # Initialize service
    upload_service = AOPUploadService(session)
    
    # Process upload
    file_obj = BytesIO(sample_excel_content)
    result = await upload_service.process_upload(
        file=file_obj,
        filename="test_aop.xlsx",
        account_id=test_account.id,
        user_id=test_user.id,
        fiscal_year=2025,
        validate_only=False
    )
    
    await session.commit()
    
    # Query AOP projects
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload
    
    stmt = select(AOPProject).options(
        selectinload(AOPProject.department_entity)
    ).where(AOPProject.account_id == test_account.id)
    
    result = await session.execute(stmt)
    projects = result.scalars().all()
    
    # Verify projects have department links
    assert len(projects) == 3
    
    for project in projects:
        assert project.department is not None  # Text field preserved
        assert project.department_id is not None  # Department entity linked
        assert project.department_entity is not None  # Relationship loaded
        
        # Verify department code matches
        expected_code = project.department.upper()[:50]
        assert project.department_entity.code == expected_code


@pytest.mark.asyncio
async def test_department_workspace_matching(
    session, test_account, test_user
):
    """Test that departments match to appropriate workspaces"""
    
    # Create workspace with department-like name
    from core_platform.entities.core import Workspace
    
    it_workspace = Workspace(
        account_id=test_account.id,
        name="IT Department",
        slug="it-dept",
        type="department",
        is_active=True
    )
    session.add(it_workspace)
    await session.flush()
    
    # Initialize service
    dept_service = DepartmentService(session)
    
    # Create department - should match workspace
    department = await dept_service.find_or_create_department(
        account_id=test_account.id,
        department_code="IT",
        department_name="Information Technology",
        check_workspace=True
    )
    
    await session.commit()
    
    # Verify workspace was matched
    assert department.workspace_id == it_workspace.id
    
    # Load with workspace
    dept_with_workspace = await dept_service.get_department_with_workspace(department.id)
    assert dept_with_workspace.workspace is not None
    assert dept_with_workspace.workspace.name == "IT Department"


@pytest.mark.asyncio
async def test_aop_upload_uses_department_workspace(
    session, test_account, test_user
):
    """Test that AOP projects use department workspace when available"""
    
    # Create IT workspace
    from core_platform.entities.core import Workspace
    
    it_workspace = Workspace(
        account_id=test_account.id,
        name="Information Technology",
        slug="it",
        type="department",
        is_active=True
    )
    session.add(it_workspace)
    await session.flush()
    
    # Create AOP data with IT department
    import pandas as pd
    import io
    
    data = {
        "Department": ["Information Technology"],
        "Project Name": ["Cloud Migration"],
        "Type": ["STRATEGIC"],
        "Budget": [1000000],
        "FY2025": [1000000]
    }
    
    df = pd.DataFrame(data)
    buffer = io.BytesIO()
    df.to_excel(buffer, index=False)
    excel_content = buffer.getvalue()
    
    # Process upload
    upload_service = AOPUploadService(session)
    file_obj = BytesIO(excel_content)
    
    result = await upload_service.process_upload(
        file=file_obj,
        filename="test_it.xlsx",
        account_id=test_account.id,
        user_id=test_user.id,
        fiscal_year=2025,
        validate_only=False
    )
    
    await session.commit()
    
    # Query the created project
    from sqlalchemy import select
    stmt = select(AOPProject).where(
        AOPProject.account_id == test_account.id,
        AOPProject.name == "Cloud Migration"
    )
    
    result = await session.execute(stmt)
    project = result.scalar_one()
    
    # Verify project uses IT workspace
    assert project.workspace_id == it_workspace.id
    assert project.department == "Information Technology"
    assert project.department_id is not None


@pytest.mark.asyncio
async def test_department_hierarchy(
    session, test_account
):
    """Test department hierarchical structure"""
    
    dept_service = DepartmentService(session)
    
    # Create parent department
    it_dept = await dept_service.find_or_create_department(
        account_id=test_account.id,
        department_code="IT",
        department_name="Information Technology"
    )
    
    # Create sub-departments
    infra_dept = Department(
        account_id=test_account.id,
        code="IT-INFRA",
        name="IT Infrastructure",
        parent_department_id=it_dept.id,
        is_active=True
    )
    
    app_dept = Department(
        account_id=test_account.id,
        code="IT-APP",
        name="IT Applications",
        parent_department_id=it_dept.id,
        is_active=True
    )
    
    session.add_all([infra_dept, app_dept])
    await session.commit()
    
    # Query with relationships
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload
    
    stmt = select(Department).options(
        selectinload(Department.sub_departments)
    ).where(
        Department.account_id == test_account.id,
        Department.code == "IT"
    )
    
    result = await session.execute(stmt)
    parent = result.scalar_one()
    
    # Verify hierarchy
    assert len(parent.sub_departments) == 2
    sub_codes = {d.code for d in parent.sub_departments}
    assert "IT-INFRA" in sub_codes
    assert "IT-APP" in sub_codes


@pytest.mark.asyncio
async def test_department_financial_metadata(
    session, test_account
):
    """Test department financial metadata"""
    
    dept_service = DepartmentService(session)
    
    # Create department with financial info
    dept = await dept_service.find_or_create_department(
        account_id=test_account.id,
        department_code="FIN",
        department_name="Finance"
    )
    
    # Update with financial metadata
    updated = await dept_service.update_department(
        department_id=dept.id,
        updates={
            "cost_center": "CC-1000",
            "budget_owner_email": "cfo@test.com",
            "budget_approver_email": "ceo@test.com",
            "max_auto_approval_amount": 50000
        }
    )
    
    await session.commit()
    
    # Verify updates
    assert updated.cost_center == "CC-1000"
    assert updated.budget_owner_email == "cfo@test.com"
    assert updated.budget_approver_email == "ceo@test.com"
    assert updated.max_auto_approval_amount == 50000


@pytest.mark.asyncio
async def test_duplicate_department_handling(
    session, test_account, test_user
):
    """Test that duplicate departments are not created during uploads"""
    
    # First upload
    import pandas as pd
    import io
    
    data = {
        "Department": ["IT", "IT", "IT"],  # Same department
        "Project Name": ["Project 1", "Project 2", "Project 3"],
        "Type": ["GROWTH", "MAINTENANCE", "STRATEGIC"],
        "Budget": [100000, 200000, 300000],
        "FY2025": [100000, 200000, 300000]
    }
    
    df = pd.DataFrame(data)
    buffer = io.BytesIO()
    df.to_excel(buffer, index=False)
    excel_content = buffer.getvalue()
    
    # Process upload
    upload_service = AOPUploadService(session)
    file_obj = BytesIO(excel_content)
    
    result = await upload_service.process_upload(
        file=file_obj,
        filename="test_duplicate.xlsx",
        account_id=test_account.id,
        user_id=test_user.id,
        fiscal_year=2025,
        validate_only=False
    )
    
    await session.commit()
    
    # Verify only one IT department exists
    dept_service = DepartmentService(session)
    departments = await dept_service.list_departments(test_account.id)
    
    it_depts = [d for d in departments if d.code == "IT"]
    assert len(it_depts) == 1
    
    # Verify all projects linked to same department
    from sqlalchemy import select
    stmt = select(AOPProject).where(
        AOPProject.account_id == test_account.id,
        AOPProject.department == "IT"
    )
    
    result = await session.execute(stmt)
    projects = result.scalars().all()
    
    assert len(projects) == 3
    dept_ids = {p.department_id for p in projects}
    assert len(dept_ids) == 1  # All projects point to same department