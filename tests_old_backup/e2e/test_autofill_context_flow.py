"""
End-to-End Test: Autofill with Enhanced Context

Tests the complete flow of autofill with AOP, proposal, and attachment context.
"""

import pytest
from uuid import uuid4
from decimal import Decimal

from core_platform.services.finance.capex.proposal_service import ProposalService
from core_platform.services.finance.capex.attachment_service import AttachmentService
from core_platform.services.finance.capex.autofill_context_service import AutofillContextService
from core_platform.entities.finance.capex import AOPProject, AOPProjectYear


@pytest.mark.asyncio
async def test_autofill_context_with_aop(
    session, test_account, test_workspace, test_user
):
    """Test autofill context gathering with AOP project data"""
    
    # Create AOP project
    aop_project = AOPProject(
        id=uuid4(),
        account_id=test_account.id,
        workspace_id=test_workspace.id,
        department="IT",
        project_no="AOP-2025-001",
        name="Infrastructure Modernization",
        description="Complete infrastructure upgrade",
        type="GROWTH",
        nature="INFRASTRUCTURE",
        priority="high",
        status="approved"
    )
    session.add(aop_project)
    await session.flush()
    
    # Add year allocations
    for year in [2025, 2026]:
        year_data = AOPProjectYear(
            id=uuid4(),
            project_id=aop_project.id,
            account_id=test_account.id,
            fiscal_year=year,
            currency="USD",
            planned=Decimal(1000000),
            approved=Decimal(1000000),
            actuals_till_date=Decimal(200000) if year == 2025 else Decimal(0),
            estimate=Decimal(1000000)
        )
        session.add(year_data)
    
    await session.commit()
    
    # Initialize context service
    context_service = AutofillContextService(session)
    
    # Gather context
    user_context = {
        "user_id": str(test_user.id),
        "account_id": str(test_account.id),
        "workspace_id": str(test_workspace.id)
    }
    
    context = await context_service.gather_full_context(
        user_context=user_context,
        aop_project_id=aop_project.id,
        additional_instructions="Focus on infrastructure components"
    )
    
    # Verify AOP context included
    assert "aop_project" in context
    assert context["aop_project"]["project_no"] == "AOP-2025-001"
    assert context["aop_project"]["name"] == "Infrastructure Modernization"
    
    # Verify budget summary
    budget_summary = context["aop_project"]["budget_summary"]
    assert budget_summary["total_approved"] == 2000000.0
    assert budget_summary["total_spent"] == 200000.0
    assert budget_summary["total_available"] == 1800000.0
    assert budget_summary["utilization_percentage"] == 10.0
    
    # Verify yearly allocations
    assert len(context["aop_project"]["yearly_allocations"]) == 2
    
    # Verify context summary generated
    assert "context_summary" in context
    assert "AOP Project: Infrastructure Modernization" in context["context_summary"]
    assert "Available: $1,800,000.00" in context["context_summary"]


@pytest.mark.asyncio
async def test_autofill_context_with_proposal_instructions(
    session, test_account, test_workspace, test_user
):
    """Test autofill context with existing proposal and instructions"""
    
    # Create proposal with instructions
    proposal_service = ProposalService(session)
    proposal = await proposal_service.create_proposal(
        account_id=test_account.id,
        workspace_id=test_workspace.id,
        user_id=test_user.id,
        name="Data Center Expansion",
        description="Expand capacity by 50%",
        justification="Current utilization at 85%",
        instructions="Priority implementation Q2 2025. Coordinate with facilities and security teams.",
        category="budgeted",
        currency="USD",
        budget_requested=750000,
        priority="high"
    )
    await session.commit()
    
    # Initialize context service
    context_service = AutofillContextService(session)
    
    # Gather context
    user_context = {
        "user_id": str(test_user.id),
        "account_id": str(test_account.id)
    }
    
    context = await context_service.gather_full_context(
        user_context=user_context,
        proposal_id=proposal.id
    )
    
    # Verify proposal context included
    assert "existing_proposal" in context
    assert context["existing_proposal"]["name"] == "Data Center Expansion"
    assert context["existing_proposal"]["instructions"] == proposal.instructions
    
    # Verify financial info
    financial = context["existing_proposal"]["financial"]
    assert financial["budget_requested"] == 750000.0
    assert financial["currency"] == "USD"
    
    # Verify instructions in summary
    assert "Instructions:" in context["context_summary"]


@pytest.mark.asyncio
async def test_autofill_context_with_attachments(
    session, test_account, test_workspace, test_user
):
    """Test autofill context with attachment metadata"""
    
    # Create proposal
    proposal_service = ProposalService(session)
    proposal = await proposal_service.create_proposal(
        account_id=test_account.id,
        workspace_id=test_workspace.id,
        user_id=test_user.id,
        name="Server Procurement",
        category="budgeted",
        budget_requested=500000
    )
    await session.flush()
    
    # Create attachments
    attachment_service = AttachmentService(session)
    
    attachments = []
    attachment_data = [
        ("vendor_quote.pdf", "quotation", "Dell server quote"),
        ("technical_specs.docx", "specification", "Server specifications"),
        ("budget_breakdown.xlsx", "budget", "Detailed cost breakdown")
    ]
    
    for file_name, att_type, description in attachment_data:
        att = await attachment_service.upload_attachment(
            proposal_id=proposal.id,
            file_content=b"content",
            file_name=file_name,
            file_size=1000,
            mime_type="application/octet-stream",
            attachment_type=att_type,
            description=description,
            uploaded_by=test_user.id
        )
        attachments.append(att)
    
    await session.commit()
    
    # Initialize context service
    context_service = AutofillContextService(session)
    
    # Gather context with attachments
    attachment_ids = [att.id for att in attachments]
    
    context = await context_service.gather_full_context(
        user_context={"user_id": str(test_user.id)},
        proposal_id=proposal.id,
        attachment_ids=attachment_ids
    )
    
    # Verify attachments context
    assert "attachments" in context
    assert len(context["attachments"]) == 3
    
    # Verify attachment details
    att_types = {a["file_type"] for a in context["attachments"]}
    assert "quotation" in att_types
    assert "specification" in att_types
    assert "budget" in att_types
    
    # Verify attachment info in summary
    assert "Attachments: 3 files" in context["context_summary"]
    
    # Clean up files
    for att in attachments:
        import os
        if os.path.exists(att.storage_path):
            os.remove(att.storage_path)


@pytest.mark.asyncio
async def test_autofill_llm_prompt_generation(
    session, test_account, test_workspace, test_user
):
    """Test LLM prompt generation with full context"""
    
    # Create AOP project
    aop_project = AOPProject(
        id=uuid4(),
        account_id=test_account.id,
        workspace_id=test_workspace.id,
        department="Finance",
        project_no="AOP-2025-FIN-001",
        name="ERP System Upgrade",
        type="STRATEGIC",
        nature="SOFTWARE",
        priority="high",
        status="approved"
    )
    session.add(aop_project)
    
    # Add year allocation
    year_data = AOPProjectYear(
        id=uuid4(),
        project_id=aop_project.id,
        account_id=test_account.id,
        fiscal_year=2025,
        currency="USD",
        planned=Decimal(500000),
        approved=Decimal(500000),
        actuals_till_date=Decimal(50000),
        estimate=Decimal(500000)
    )
    session.add(year_data)
    await session.commit()
    
    # Initialize context service
    context_service = AutofillContextService(session)
    
    # Gather context
    context = await context_service.gather_full_context(
        user_context={"user_id": str(test_user.id)},
        aop_project_id=aop_project.id,
        additional_instructions="Extract vendor payment terms and implementation timeline"
    )
    
    # Generate LLM prompt
    prompt = context_service.format_context_for_llm(context)
    
    # Verify prompt structure
    assert "=== CONTEXT FOR CAPEX PROPOSAL EXTRACTION ===" in prompt
    assert "=== AVAILABLE CONTEXT ===" in prompt
    assert "=== EXTRACTION GUIDELINES ===" in prompt
    
    # Verify AOP information in prompt
    assert "AOP PROJECT INFORMATION:" in prompt
    assert "ERP System Upgrade" in prompt
    assert "Total Approved Budget: $500,000.00" in prompt
    assert "Available Budget: $450,000.00" in prompt
    
    # Verify instructions in prompt
    assert "SPECIFIC EXTRACTION INSTRUCTIONS:" in prompt
    assert "Extract vendor payment terms and implementation timeline" in prompt
    
    # Verify guidelines
    assert "Ensure requested budget doesn't exceed available AOP budget" in prompt
    assert "Extract vendor information, timelines, and cost breakdowns" in prompt


@pytest.mark.asyncio
async def test_complete_autofill_flow(
    session, test_account, test_workspace, test_user
):
    """Test complete autofill flow with all context sources"""
    
    # 1. Create AOP project
    aop_project = AOPProject(
        id=uuid4(),
        account_id=test_account.id,
        workspace_id=test_workspace.id,
        department="IT",
        project_no="AOP-2025-IT-001",
        name="Cloud Infrastructure",
        type="STRATEGIC",
        priority="high",
        status="approved"
    )
    session.add(aop_project)
    
    year_data = AOPProjectYear(
        id=uuid4(),
        project_id=aop_project.id,
        account_id=test_account.id,
        fiscal_year=2025,
        currency="USD",
        planned=Decimal(2000000),
        approved=Decimal(2000000),
        actuals_till_date=Decimal(0),
        estimate=Decimal(2000000)
    )
    session.add(year_data)
    
    # 2. Create proposal with instructions
    proposal_service = ProposalService(session)
    proposal = await proposal_service.create_proposal(
        account_id=test_account.id,
        workspace_id=test_workspace.id,
        user_id=test_user.id,
        aop_project_id=aop_project.id,
        name="AWS Migration Phase 1",
        description="Migrate critical workloads to AWS",
        justification="Reduce infrastructure costs by 30%",
        instructions="Complete migration before Q3 2025. Ensure zero downtime.",
        category="budgeted",
        currency="USD",
        budget_requested=750000
    )
    
    # 3. Create attachments
    attachment_service = AttachmentService(session)
    attachment = await attachment_service.upload_attachment(
        proposal_id=proposal.id,
        file_content=b"AWS quote details",
        file_name="aws_quote.pdf",
        file_size=100,
        mime_type="application/pdf",
        attachment_type="quotation",
        description="AWS services quote",
        uploaded_by=test_user.id
    )
    
    await session.commit()
    
    # 4. Gather complete context
    context_service = AutofillContextService(session)
    
    full_context = await context_service.gather_full_context(
        user_context={
            "user_id": str(test_user.id),
            "account_id": str(test_account.id),
            "workspace_id": str(test_workspace.id)
        },
        aop_project_id=aop_project.id,
        proposal_id=proposal.id,
        attachment_ids=[attachment.id],
        additional_instructions="Focus on cloud migration timeline and cost savings"
    )
    
    # Verify all context sources present
    assert "aop_project" in full_context
    assert "existing_proposal" in full_context
    assert "attachments" in full_context
    assert "user_instructions" in full_context
    
    # Verify sources tracked
    assert set(full_context["sources"]) == {
        "aop_project",
        "existing_proposal", 
        "attachments",
        "user_instructions"
    }
    
    # Verify context used properly
    assert full_context["aop_project"]["name"] == "Cloud Infrastructure"
    assert full_context["existing_proposal"]["name"] == "AWS Migration Phase 1"
    assert full_context["existing_proposal"]["instructions"] == "Complete migration before Q3 2025. Ensure zero downtime."
    assert len(full_context["attachments"]) == 1
    assert full_context["user_instructions"] == "Focus on cloud migration timeline and cost savings"
    
    # Clean up
    import os
    if os.path.exists(attachment.storage_path):
        os.remove(attachment.storage_path)