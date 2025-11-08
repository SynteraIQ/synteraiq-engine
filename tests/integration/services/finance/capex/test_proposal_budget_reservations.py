import pytest
from uuid import uuid4
from decimal import Decimal
from datetime import datetime

from sqlalchemy import select

from core_platform.services.finance.capex.proposal.proposal_service import CapExProposalService
from core_platform.entities.playbook.playbook import Playbook
from core_platform.entities.finance.capex.aop_project import AOPProject, AOPProjectYear
from core_platform.entities.finance.budget_allocation import BudgetAllocation
from core_platform.entities.finance.capex.budget_movement import CapExBudgetMovement


async def _create_aop_fixtures(async_session, account_id, workspace_id, department_id):
    """Helper to seed minimum AOP structures for budget tracking tests."""

    playbook = Playbook(
        id=uuid4(),
        account_id=account_id,
        workspace_id=workspace_id,
        department_id=department_id,
        name="CapEx",
        code=f"CAPEX-{uuid4().hex[:6]}",
        slug=f"capex-{uuid4().hex[:6]}",
        version="1.0.0",
        domain="finance",
        status="active",
        manifest={},
    )
    async_session.add(playbook)

    current_year = datetime.now().year

    project = AOPProject(
        id=uuid4(),
        account_id=account_id,
        workspace_id=workspace_id,
        department_id=department_id,
        playbook_id=playbook.id,
        project_no="PRJ-001",
        name="Data Center Upgrade",
        type="infrastructure",
        nature="new",
        priority="medium",
        category="budgeted",
        location="HQ",
        status="active",
        fiscal_year=current_year,
        currency="INR",
    )
    async_session.add(project)

    project_year = AOPProjectYear(
        id=uuid4(),
        account_id=account_id,
        project_id=project.id,
        fiscal_year=current_year,
        planned=Decimal("20000000"),  # ₹2 Cr
        actuals_till_date=Decimal("0"),
        estimate=Decimal("0"),
        likely=Decimal("0"),
        approved=Decimal("0"),
        allocated_amount=Decimal("0"),
        reserved_amount=Decimal("0"),
        upload_unit="L",
    )
    async_session.add(project_year)

    allocation = BudgetAllocation(
        id=uuid4(),
        account_id=account_id,
        workspace_id=workspace_id,
        department_id=department_id,
        fiscal_year=current_year,
        budget_type="capex",
        category="budgeted",
        total_budget=Decimal("20000000"),
        allocated_amount=Decimal("0"),
        reserved=Decimal("0"),
        committed_amount=Decimal("0"),
        spent_amount=Decimal("0"),
        currency="INR",
        is_active=True,
    )
    async_session.add(allocation)

    await async_session.flush()

    return project, project_year, allocation


@pytest.mark.asyncio
async def test_draft_creation_reserves_budget(
    async_session,
    test_account,
    test_workspace,
    test_department,
    test_user,
):
    service = CapExProposalService(async_session)

    project, project_year, allocation = await _create_aop_fixtures(
        async_session,
        account_id=test_account.id,
        workspace_id=test_workspace.id,
        department_id=test_department.id,
    )

    requested_amount = Decimal("10")  # 10 Lakhs

    result = await service.create_proposal(
        session=async_session,
        name="Edge Firewall",
        description="Replace perimeter firewalls",
        requested_amount=requested_amount,
        category="budgeted",
        priority="medium",
        justification="Security upgrade",
        workspace_id=test_workspace.id,
        created_by=test_user.id,
        account_id=test_account.id,
        aop_project_id=project.id,
        department_id=test_department.id,
        currency="Lacs",
    )

    assert result.success is True
    proposal = result.data
    assert proposal is not None
    assert proposal.status == "draft"

    await async_session.refresh(project_year)
    await async_session.refresh(allocation)

    # 10 Lakhs → 10 * 100000 = ₹1,000,000
    expected_absolute = Decimal("1000000")

    assert project_year.reserved_amount == expected_absolute
    assert allocation.reserved == expected_absolute

    movements = (
        await async_session.execute(
            select(CapExBudgetMovement).where(CapExBudgetMovement.proposal_id == proposal.id)
        )
    ).scalars().all()

    assert any(m.aop_project_year_id == project_year.id and m.movement_type == 'create' for m in movements)


@pytest.mark.asyncio
async def test_deleting_draft_releases_reserved_budget(
    async_session,
    test_account,
    test_workspace,
    test_department,
    test_user,
):
    service = CapExProposalService(async_session)

    project, project_year, allocation = await _create_aop_fixtures(
        async_session,
        account_id=test_account.id,
        workspace_id=test_workspace.id,
        department_id=test_department.id,
    )

    result = await service.create_proposal(
        session=async_session,
        name="Backup Generators",
        description="Increase power redundancy",
        requested_amount=Decimal("5"),  # 5 Lakhs
        category="budgeted",
        priority="medium",
        justification="Uptime requirement",
        workspace_id=test_workspace.id,
        created_by=test_user.id,
        account_id=test_account.id,
        aop_project_id=project.id,
        department_id=test_department.id,
        currency="Lacs",
    )

    proposal = result.data
    await async_session.refresh(project_year)
    await async_session.refresh(allocation)

    assert project_year.reserved_amount == Decimal("500000")
    assert allocation.reserved == Decimal("500000")

    await service._release_budget_on_proposal_deletion(async_session, proposal)
    await async_session.flush()

    await async_session.refresh(project_year)
    await async_session.refresh(allocation)

    assert project_year.reserved_amount == Decimal("0")
    assert allocation.reserved == Decimal("0")

    movements = (
        await async_session.execute(
            select(CapExBudgetMovement).where(CapExBudgetMovement.proposal_id == proposal.id)
        )
    ).scalars().all()

    assert any(m.movement_type == 'release' and m.aop_project_year_id == project_year.id for m in movements)
