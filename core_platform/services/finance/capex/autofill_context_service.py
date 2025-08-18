"""
Enhanced Autofill Service with Full Context

Provides rich context to LLM including AOP data, instructions, and attachments
for more accurate and intelligent extraction.
"""

import logging
from typing import Dict, Any, List, Optional
from uuid import UUID
from decimal import Decimal
from datetime import datetime

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core_platform.entities.finance.capex import (
    CapExProposal, 
    CapExAttachment,
    AOPProject,
    AOPProjectYear
)
from core_platform.services.base import BaseService

logger = logging.getLogger(__name__)


class AutofillContextService(BaseService):
    """
    Service to gather comprehensive context for LLM-based autofill.
    Aggregates data from multiple sources to provide rich context.
    """
    
    async def gather_full_context(
        self,
        user_context: Dict[str, Any],
        aop_project_id: Optional[UUID] = None,
        proposal_id: Optional[UUID] = None,
        attachment_ids: Optional[List[UUID]] = None,
        additional_instructions: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Gather comprehensive context from all available sources.
        
        Args:
            user_context: User and account information
            aop_project_id: AOP project to include in context
            proposal_id: Existing proposal to enhance
            attachment_ids: Specific attachments to process
            additional_instructions: User-provided instructions
            
        Returns:
            Structured context dictionary for LLM
        """
        logger.info(f"[AUTOFILL] Gathering context: aop={aop_project_id}, proposal={proposal_id}, attachments={len(attachment_ids) if attachment_ids else 0}")
        
        context = {
            "user_context": user_context,
            "timestamp": datetime.utcnow().isoformat(),
            "sources": []
        }
        
        # 1. Fetch AOP Project Context
        if aop_project_id:
            logger.info(f"[AUTOFILL] Fetching AOP context: {aop_project_id}")
            aop_context = await self._get_aop_context(aop_project_id)
            if aop_context:
                context["aop_project"] = aop_context
                context["sources"].append("aop_project")
                budget_available = aop_context["budget_summary"]["total_available"]
                logger.info(f"[AUTOFILL] ✓ AOP context added: {aop_context['name']}, budget_available=${budget_available:,.0f}")
            else:
                logger.warning(f"[AUTOFILL] AOP project not found: {aop_project_id}")
        
        # 2. Fetch Existing Proposal Context
        if proposal_id:
            logger.info(f"[AUTOFILL] Fetching proposal context: {proposal_id}")
            proposal_context = await self._get_proposal_context(proposal_id)
            if proposal_context:
                context["existing_proposal"] = proposal_context
                context["sources"].append("existing_proposal")
                logger.info(f"[AUTOFILL] ✓ Proposal context added: {proposal_context['name']}, budget=${proposal_context['financial']['budget_requested']:,.0f}")
            else:
                logger.warning(f"[AUTOFILL] Proposal not found: {proposal_id}")
        
        # 3. Fetch Attachment Context
        if attachment_ids:
            logger.info(f"[AUTOFILL] Fetching attachments context: {len(attachment_ids)} files")
            attachments_context = await self._get_attachments_context(attachment_ids)
            if attachments_context:
                context["attachments"] = attachments_context
                context["sources"].append("attachments")
                file_types = [a["file_type"] for a in attachments_context]
                logger.info(f"[AUTOFILL] ✓ Attachments context added: {len(attachments_context)} files, types={set(file_types)}")
            else:
                logger.warning(f"[AUTOFILL] No attachments found from {len(attachment_ids)} IDs")
        
        # 4. Add Additional Instructions
        if additional_instructions:
            context["user_instructions"] = additional_instructions
            context["sources"].append("user_instructions")
            logger.info(f"[AUTOFILL] ✓ User instructions added: {additional_instructions[:100]}{'...' if len(additional_instructions) > 100 else ''}")
        
        # 5. Generate Context Summary for LLM
        context["context_summary"] = self._generate_context_summary(context)
        logger.info(f"[AUTOFILL] ✓ Context gathered from {len(context['sources'])} sources: {context['sources']}")
        
        return context
    
    async def _get_aop_context(self, aop_project_id: UUID) -> Optional[Dict[str, Any]]:
        """
        Fetch AOP project details with year allocations.
        
        Args:
            aop_project_id: AOP project ID
            
        Returns:
            AOP project context dictionary
        """
        try:
            # Fetch AOP project with years
            stmt = select(AOPProject).options(
                selectinload(AOPProject.years)
            ).where(
                and_(
                    AOPProject.id == aop_project_id,
                    AOPProject.deleted_at.is_(None)
                )
            )
            
            result = await self.session.execute(stmt)
            aop_project = result.scalar_one_or_none()
            
            if not aop_project:
                return None
            
            # Structure AOP context
            aop_context = {
                "project_no": aop_project.project_no,
                "name": aop_project.name,
                "description": aop_project.description,
                "department": aop_project.department,
                "type": aop_project.type,
                "nature": aop_project.nature,
                "priority": aop_project.priority,
                "status": aop_project.status,
                "wbs_number": aop_project.wbs_number,
                "budget_summary": {},
                "yearly_allocations": []
            }
            
            # Add year allocations
            total_planned = Decimal(0)
            total_approved = Decimal(0)
            total_spent = Decimal(0)
            
            for year in aop_project.years:
                year_data = {
                    "fiscal_year": year.fiscal_year,
                    "currency": year.currency,
                    "planned": float(year.planned) if year.planned else 0,
                    "approved": float(year.approved) if year.approved else 0,
                    "actuals": float(year.actuals_till_date) if year.actuals_till_date else 0,
                    "estimate": float(year.estimate) if year.estimate else 0,
                    "balance": float(year.balance) if hasattr(year, 'balance') else 0
                }
                aop_context["yearly_allocations"].append(year_data)
                
                total_planned += year.planned or 0
                total_approved += year.approved or 0
                total_spent += year.actuals_till_date or 0
            
            # Add budget summary
            aop_context["budget_summary"] = {
                "total_planned": float(total_planned),
                "total_approved": float(total_approved),
                "total_spent": float(total_spent),
                "total_available": float(total_approved - total_spent),
                "utilization_percentage": float((total_spent / total_approved * 100) if total_approved > 0 else 0)
            }
            
            return aop_context
            
        except Exception as e:
            logger.error(f"Error fetching AOP context: {e}")
            return None
    
    async def _get_proposal_context(self, proposal_id: UUID) -> Optional[Dict[str, Any]]:
        """
        Fetch existing proposal details including instructions.
        
        Args:
            proposal_id: Proposal ID
            
        Returns:
            Proposal context dictionary
        """
        try:
            # Fetch proposal with relationships
            stmt = select(CapExProposal).options(
                selectinload(CapExProposal.attachments),
                selectinload(CapExProposal.aop_project)
            ).where(
                and_(
                    CapExProposal.id == proposal_id,
                    CapExProposal.deleted_at.is_(None)
                )
            )
            
            result = await self.session.execute(stmt)
            proposal = result.scalar_one_or_none()
            
            if not proposal:
                return None
            
            # Structure proposal context
            proposal_context = {
                "proposal_no": proposal.proposal_no,
                "name": proposal.name,
                "description": proposal.description,
                "justification": proposal.justification,
                "instructions": proposal.instructions,  # Include instructions!
                "status": proposal.status,
                "category": proposal.category,
                "priority": proposal.priority,
                "financial": {
                    "currency": proposal.currency,
                    "budget_requested": float(proposal.budget_requested) if proposal.budget_requested else 0,
                    "exchange_rate": float(proposal.exchange_rate) if proposal.exchange_rate else 1,
                    "budget_base": float(proposal.budget_base) if proposal.budget_base else 0,
                    "cost_breakdown": proposal.cost_breakdown
                },
                "vendor_details": proposal.vendor_details,
                "expected_completion": proposal.expected_completion_date.isoformat() if proposal.expected_completion_date else None,
                "attachment_count": len(proposal.attachments) if proposal.attachments else 0
            }
            
            # Add linked AOP project name if available
            if proposal.aop_project:
                proposal_context["linked_aop"] = {
                    "project_no": proposal.aop_project.project_no,
                    "name": proposal.aop_project.name
                }
            
            return proposal_context
            
        except Exception as e:
            logger.error(f"Error fetching proposal context: {e}")
            return None
    
    async def _get_attachments_context(self, attachment_ids: List[UUID]) -> Optional[List[Dict[str, Any]]]:
        """
        Fetch attachment metadata for context.
        
        Args:
            attachment_ids: List of attachment IDs
            
        Returns:
            List of attachment context dictionaries
        """
        try:
            attachments_context = []
            
            for att_id in attachment_ids:
                stmt = select(CapExAttachment).where(
                    and_(
                        CapExAttachment.id == att_id,
                        CapExAttachment.deleted_at.is_(None)
                    )
                )
                
                result = await self.session.execute(stmt)
                attachment = result.scalar_one_or_none()
                
                if attachment:
                    att_context = {
                        "file_name": attachment.file_name,
                        "file_type": attachment.attachment_type,
                        "file_extension": attachment.file_extension,
                        "file_size_mb": round(attachment.file_size / 1024 / 1024, 2),
                        "description": attachment.description,
                        "uploaded_at": attachment.uploaded_at.isoformat() if attachment.uploaded_at else None
                    }
                    attachments_context.append(att_context)
            
            return attachments_context if attachments_context else None
            
        except Exception as e:
            logger.error(f"Error fetching attachments context: {e}")
            return None
    
    def _generate_context_summary(self, context: Dict[str, Any]) -> str:
        """
        Generate a summary of available context for LLM.
        
        Args:
            context: Full context dictionary
            
        Returns:
            Human-readable context summary
        """
        summary_parts = []
        
        # Summarize AOP Project
        if "aop_project" in context:
            aop = context["aop_project"]
            summary_parts.append(
                f"AOP Project: {aop['name']} ({aop['project_no']}) - "
                f"Department: {aop['department']}, "
                f"Total Budget: ${aop['budget_summary']['total_approved']:,.2f}, "
                f"Available: ${aop['budget_summary']['total_available']:,.2f}"
            )
        
        # Summarize Existing Proposal
        if "existing_proposal" in context:
            prop = context["existing_proposal"]
            summary_parts.append(
                f"Existing Proposal: {prop['name']} - "
                f"Status: {prop['status']}, "
                f"Budget: {prop['financial']['currency']} {prop['financial']['budget_requested']:,.2f}"
            )
            if prop.get("instructions"):
                summary_parts.append(f"Instructions: {prop['instructions'][:200]}...")
        
        # Summarize Attachments
        if "attachments" in context:
            att_count = len(context["attachments"])
            att_types = set(a["file_type"] for a in context["attachments"])
            summary_parts.append(
                f"Attachments: {att_count} files ({', '.join(att_types)})"
            )
        
        # Add User Instructions
        if "user_instructions" in context:
            summary_parts.append(f"User Instructions: {context['user_instructions']}")
        
        return "\n".join(summary_parts)
    
    def format_context_for_llm(self, context: Dict[str, Any]) -> str:
        """
        Format the complete context into a structured prompt for LLM.
        
        Args:
            context: Full context dictionary
            
        Returns:
            Formatted string for LLM prompt
        """
        prompt_parts = [
            "=== CONTEXT FOR CAPEX PROPOSAL EXTRACTION ===",
            "",
            "You are analyzing documents and data for a Capital Expenditure (CapEx) proposal.",
            "Use the following context to extract and generate accurate proposal data.",
            "",
            "=== AVAILABLE CONTEXT ==="
        ]
        
        # Add AOP Project Context
        if "aop_project" in context:
            aop = context["aop_project"]
            prompt_parts.extend([
                "",
                "**AOP PROJECT INFORMATION:**",
                f"- Project: {aop['name']} ({aop['project_no']})",
                f"- Department: {aop['department']}",
                f"- Type/Nature: {aop['type']} / {aop['nature']}",
                f"- Priority: {aop['priority']}",
                f"- Total Approved Budget: ${aop['budget_summary']['total_approved']:,.2f}",
                f"- Available Budget: ${aop['budget_summary']['total_available']:,.2f}",
                f"- Budget Utilization: {aop['budget_summary']['utilization_percentage']:.1f}%",
                ""
            ])
            
            if aop["yearly_allocations"]:
                prompt_parts.append("**Yearly Budget Allocations:**")
                for year in aop["yearly_allocations"]:
                    prompt_parts.append(
                        f"- FY{year['fiscal_year']}: "
                        f"Planned ${year['planned']:,.0f}, "
                        f"Approved ${year['approved']:,.0f}, "
                        f"Spent ${year['actuals']:,.0f}"
                    )
                prompt_parts.append("")
        
        # Add Existing Proposal Context
        if "existing_proposal" in context:
            prop = context["existing_proposal"]
            prompt_parts.extend([
                "",
                "**EXISTING PROPOSAL INFORMATION:**",
                f"- Name: {prop['name']}",
                f"- Status: {prop['status']}",
                f"- Budget Requested: {prop['financial']['currency']} {prop['financial']['budget_requested']:,.2f}",
            ])
            
            if prop.get("instructions"):
                prompt_parts.extend([
                    "",
                    "**Implementation Instructions:**",
                    prop["instructions"]
                ])
            
            if prop.get("justification"):
                prompt_parts.extend([
                    "",
                    "**Business Justification:**",
                    prop["justification"][:500] + "..." if len(prop["justification"]) > 500 else prop["justification"]
                ])
            prompt_parts.append("")
        
        # Add User Instructions
        if "user_instructions" in context:
            prompt_parts.extend([
                "",
                "**SPECIFIC EXTRACTION INSTRUCTIONS:**",
                context["user_instructions"],
                ""
            ])
        
        # Add Extraction Guidelines
        prompt_parts.extend([
            "",
            "=== EXTRACTION GUIDELINES ===",
            "1. Prioritize information from uploaded documents",
            "2. Use AOP budget data to validate financial amounts",
            "3. Ensure requested budget doesn't exceed available AOP budget",
            "4. Extract vendor information, timelines, and cost breakdowns",
            "5. Identify risks and dependencies",
            "6. Calculate ROI if data is available",
            "",
            "=== BEGIN DOCUMENT ANALYSIS ==="
        ])
        
        return "\n".join(prompt_parts)