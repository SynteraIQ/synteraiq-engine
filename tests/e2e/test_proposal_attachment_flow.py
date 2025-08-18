"""
End-to-End Test: Proposal Creation with Attachments

Tests the complete flow of creating proposals with file attachments.
"""

import pytest
from uuid import UUID, uuid4
from io import BytesIO
import os
import tempfile
from pathlib import Path

from core_platform.services.finance.capex.proposal_service import ProposalService
from core_platform.services.finance.capex.attachment_service import AttachmentService
from core_platform.entities.finance.capex import CapExProposal, CapExAttachment


@pytest.mark.asyncio
async def test_create_proposal_with_instructions(
    session, test_account, test_workspace, test_user, sample_proposal_data
):
    """Test creating a proposal with implementation instructions"""
    
    # Initialize service
    proposal_service = ProposalService(session)
    
    # Create proposal with instructions
    proposal_data = sample_proposal_data.copy()
    proposal_data["instructions"] = "Priority implementation for Q2 2025. Coordinate with facilities team."
    
    proposal = await proposal_service.create_proposal(
        account_id=test_account.id,
        workspace_id=test_workspace.id,
        user_id=test_user.id,
        **proposal_data
    )
    
    await session.commit()
    
    # Verify proposal created with instructions
    assert proposal.id is not None
    assert proposal.proposal_no is not None
    assert proposal.instructions == proposal_data["instructions"]
    assert proposal.status == "draft"
    
    # Verify to_dict includes instructions
    proposal_dict = proposal.to_dict()
    assert "instructions" in proposal_dict
    assert proposal_dict["instructions"] == proposal_data["instructions"]
    assert "attachment_count" in proposal_dict
    assert proposal_dict["attachment_count"] == 0


@pytest.mark.asyncio
async def test_upload_attachment_to_proposal(
    session, test_account, test_workspace, test_user, sample_proposal_data, sample_pdf_content
):
    """Test uploading attachments to a proposal"""
    
    # Create proposal
    proposal_service = ProposalService(session)
    proposal = await proposal_service.create_proposal(
        account_id=test_account.id,
        workspace_id=test_workspace.id,
        user_id=test_user.id,
        **sample_proposal_data
    )
    await session.flush()
    
    # Initialize attachment service
    attachment_service = AttachmentService(session)
    
    # Upload attachment
    attachment = await attachment_service.upload_attachment(
        proposal_id=proposal.id,
        file_content=sample_pdf_content,
        file_name="vendor_quote.pdf",
        file_size=len(sample_pdf_content),
        mime_type="application/pdf",
        attachment_type="quotation",
        description="Primary vendor quotation",
        uploaded_by=test_user.id
    )
    
    await session.commit()
    
    # Verify attachment created
    assert attachment.id is not None
    assert attachment.proposal_id == proposal.id
    assert attachment.file_name == "vendor_quote.pdf"
    assert attachment.attachment_type == "quotation"
    assert attachment.storage_path is not None
    assert attachment.checksum is not None
    assert attachment.status == "available"
    
    # Verify file exists on disk
    assert os.path.exists(attachment.storage_path)
    
    # Clean up file
    os.remove(attachment.storage_path)


@pytest.mark.asyncio
async def test_list_proposal_attachments(
    session, test_account, test_workspace, test_user, sample_proposal_data
):
    """Test listing attachments for a proposal"""
    
    # Create proposal
    proposal_service = ProposalService(session)
    proposal = await proposal_service.create_proposal(
        account_id=test_account.id,
        workspace_id=test_workspace.id,
        user_id=test_user.id,
        **sample_proposal_data
    )
    await session.flush()
    
    # Upload multiple attachments
    attachment_service = AttachmentService(session)
    
    attachments_data = [
        ("quote.pdf", b"PDF content 1", "quotation", "Vendor quote"),
        ("specs.docx", b"DOCX content", "specification", "Technical specs"),
        ("invoice.pdf", b"PDF content 2", "invoice", "Previous invoice")
    ]
    
    created_attachments = []
    for file_name, content, att_type, description in attachments_data:
        att = await attachment_service.upload_attachment(
            proposal_id=proposal.id,
            file_content=content,
            file_name=file_name,
            file_size=len(content),
            mime_type="application/octet-stream",
            attachment_type=att_type,
            description=description,
            uploaded_by=test_user.id
        )
        created_attachments.append(att)
    
    await session.commit()
    
    # List attachments
    attachments = await attachment_service.list_attachments(proposal.id)
    
    # Verify all attachments returned
    assert len(attachments) == 3
    
    # Verify attachment types
    attachment_types = {a.attachment_type for a in attachments}
    assert "quotation" in attachment_types
    assert "specification" in attachment_types
    assert "invoice" in attachment_types
    
    # Clean up files
    for att in created_attachments:
        if os.path.exists(att.storage_path):
            os.remove(att.storage_path)


@pytest.mark.asyncio
async def test_attachment_file_size_limits(
    session, test_account, test_workspace, test_user, sample_proposal_data
):
    """Test attachment file size limits"""
    
    # Create proposal
    proposal_service = ProposalService(session)
    proposal = await proposal_service.create_proposal(
        account_id=test_account.id,
        workspace_id=test_workspace.id,
        user_id=test_user.id,
        **sample_proposal_data
    )
    await session.flush()
    
    # Initialize attachment service
    attachment_service = AttachmentService(session)
    
    # Try to upload file exceeding size limit
    large_content = b"X" * (11 * 1024 * 1024)  # 11MB (exceeds 10MB limit)
    
    with pytest.raises(ValueError, match="exceeds maximum size"):
        await attachment_service.upload_attachment(
            proposal_id=proposal.id,
            file_content=large_content,
            file_name="large_file.bin",
            file_size=len(large_content),
            mime_type="application/octet-stream",
            attachment_type="other",
            uploaded_by=test_user.id
        )


@pytest.mark.asyncio
async def test_attachment_type_detection(
    session, test_account, test_workspace, test_user, sample_proposal_data
):
    """Test automatic attachment type detection based on filename"""
    
    # Create proposal
    proposal_service = ProposalService(session)
    proposal = await proposal_service.create_proposal(
        account_id=test_account.id,
        workspace_id=test_workspace.id,
        user_id=test_user.id,
        **sample_proposal_data
    )
    await session.flush()
    
    # Initialize attachment service
    attachment_service = AttachmentService(session)
    
    # Test various filename patterns
    test_cases = [
        ("vendor_quote_2025.pdf", "quotation"),
        ("technical_specification.docx", "specification"),
        ("invoice_12345.pdf", "invoice"),
        ("project_budget.xlsx", "budget"),
        ("approval_document.pdf", "approval"),
        ("random_file.txt", "other")
    ]
    
    created_attachments = []
    for file_name, expected_type in test_cases:
        att = await attachment_service.upload_attachment(
            proposal_id=proposal.id,
            file_content=b"test content",
            file_name=file_name,
            file_size=12,
            mime_type="application/octet-stream",
            attachment_type=None,  # Let it auto-detect
            uploaded_by=test_user.id
        )
        created_attachments.append(att)
        
        # Verify detected type
        assert att.attachment_type == expected_type
    
    await session.commit()
    
    # Clean up files
    for att in created_attachments:
        if os.path.exists(att.storage_path):
            os.remove(att.storage_path)


@pytest.mark.asyncio
async def test_attachment_soft_delete(
    session, test_account, test_workspace, test_user, sample_proposal_data
):
    """Test soft deletion of attachments"""
    
    # Create proposal and attachment
    proposal_service = ProposalService(session)
    proposal = await proposal_service.create_proposal(
        account_id=test_account.id,
        workspace_id=test_workspace.id,
        user_id=test_user.id,
        **sample_proposal_data
    )
    await session.flush()
    
    attachment_service = AttachmentService(session)
    attachment = await attachment_service.upload_attachment(
        proposal_id=proposal.id,
        file_content=b"test content",
        file_name="test.pdf",
        file_size=12,
        mime_type="application/pdf",
        attachment_type="other",
        uploaded_by=test_user.id
    )
    
    await session.commit()
    
    # Delete attachment
    await attachment_service.delete_attachment(attachment.id, deleted_by=test_user.id)
    await session.commit()
    
    # Verify soft deleted
    from sqlalchemy import select
    stmt = select(CapExAttachment).where(CapExAttachment.id == attachment.id)
    result = await session.execute(stmt)
    deleted_att = result.scalar_one()
    
    assert deleted_att.deleted_at is not None
    assert deleted_att.deleted_by == test_user.id
    assert deleted_att.status == "deleted"
    
    # Verify file removed from disk
    assert not os.path.exists(attachment.storage_path)
    
    # Verify not in list
    attachments = await attachment_service.list_attachments(proposal.id)
    assert len(attachments) == 0


@pytest.mark.asyncio
async def test_attachment_checksum_verification(
    session, test_account, test_workspace, test_user, sample_proposal_data
):
    """Test file integrity with checksum verification"""
    
    # Create proposal
    proposal_service = ProposalService(session)
    proposal = await proposal_service.create_proposal(
        account_id=test_account.id,
        workspace_id=test_workspace.id,
        user_id=test_user.id,
        **sample_proposal_data
    )
    await session.flush()
    
    # Upload attachment
    attachment_service = AttachmentService(session)
    original_content = b"Important document content"
    
    attachment = await attachment_service.upload_attachment(
        proposal_id=proposal.id,
        file_content=original_content,
        file_name="important.pdf",
        file_size=len(original_content),
        mime_type="application/pdf",
        attachment_type="contract",
        uploaded_by=test_user.id
    )
    
    await session.commit()
    
    # Download and verify checksum
    downloaded_content = await attachment_service.download_attachment(attachment.id)
    
    # Verify content matches
    assert downloaded_content == original_content
    
    # Verify checksum stored
    assert attachment.checksum is not None
    assert len(attachment.checksum) == 64  # SHA-256 hex string
    
    # Clean up
    if os.path.exists(attachment.storage_path):
        os.remove(attachment.storage_path)


@pytest.mark.asyncio
async def test_proposal_with_attachments_cascade_delete(
    session, test_account, test_workspace, test_user, sample_proposal_data
):
    """Test that attachments are deleted when proposal is deleted"""
    
    # Create proposal with attachments
    proposal_service = ProposalService(session)
    proposal = await proposal_service.create_proposal(
        account_id=test_account.id,
        workspace_id=test_workspace.id,
        user_id=test_user.id,
        **sample_proposal_data
    )
    await session.flush()
    
    attachment_service = AttachmentService(session)
    
    # Create multiple attachments
    attachment_ids = []
    file_paths = []
    for i in range(3):
        att = await attachment_service.upload_attachment(
            proposal_id=proposal.id,
            file_content=f"content {i}".encode(),
            file_name=f"file_{i}.pdf",
            file_size=10,
            mime_type="application/pdf",
            attachment_type="other",
            uploaded_by=test_user.id
        )
        attachment_ids.append(att.id)
        file_paths.append(att.storage_path)
    
    await session.commit()
    
    # Delete proposal
    from sqlalchemy import delete
    stmt = delete(CapExProposal).where(CapExProposal.id == proposal.id)
    await session.execute(stmt)
    await session.commit()
    
    # Verify attachments also deleted
    from sqlalchemy import select
    stmt = select(CapExAttachment).where(
        CapExAttachment.id.in_(attachment_ids)
    )
    result = await session.execute(stmt)
    remaining = result.scalars().all()
    
    assert len(remaining) == 0
    
    # Clean up any remaining files
    for path in file_paths:
        if os.path.exists(path):
            os.remove(path)