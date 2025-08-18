"""
Enhanced Chat Service with Agent-Based Context

Integrates with the hierarchical agent system to provide specialized
responses based on agent capabilities and available context.
"""

import logging
from typing import Dict, Any, List, Optional, Tuple
from uuid import UUID
from datetime import datetime
import json

from sqlalchemy import select, and_, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core_platform.services.base import BaseService
from core_platform.services.chat.agent_registry import (
    AgentRegistry, 
    IQAgentType,
    AgentProfile
)
from core_platform.services.finance.capex.autofill_context_service import AutofillContextService
from core_platform.entities.finance.capex import (
    CapExProposal,
    CapExAttachment,
    AOPProject
)
from core_platform.entities.core import User, Account, Workspace

logger = logging.getLogger(__name__)


class ConversationMemory:
    """Simple in-memory conversation storage per agent"""
    
    def __init__(self, max_messages: int = 10):
        self.conversations: Dict[str, List[Dict]] = {}
        self.max_messages = max_messages
    
    def add_message(self, agent_id: str, role: str, content: str, metadata: Dict = None):
        """Add a message to conversation history"""
        key = agent_id
        if key not in self.conversations:
            self.conversations[key] = []
        
        message = {
            "role": role,
            "content": content,
            "timestamp": datetime.utcnow().isoformat(),
            "metadata": metadata or {}
        }
        
        self.conversations[key].append(message)
        
        # Keep only last N messages
        if len(self.conversations[key]) > self.max_messages:
            self.conversations[key] = self.conversations[key][-self.max_messages:]
    
    def get_history(self, agent_id: str, limit: int = 5) -> List[Dict]:
        """Get conversation history for an agent"""
        key = agent_id
        if key not in self.conversations:
            return []
        return self.conversations[key][-limit:]
    
    def clear_history(self, agent_id: str):
        """Clear conversation history for an agent"""
        key = agent_id
        if key in self.conversations:
            del self.conversations[key]


class ChatContextService(BaseService):
    """
    Service to provide enhanced chat capabilities with agent routing
    and comprehensive context gathering.
    """
    
    def __init__(self, session: AsyncSession):
        super().__init__(session)
        self.agent_registry = AgentRegistry()
        self.context_service = AutofillContextService(session)
        self.memory = ConversationMemory()
    
    async def process_chat_query(
        self,
        query: str,
        user_id: UUID,
        workspace_id: UUID,
        context_hints: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Process a chat query by routing to appropriate agent and gathering context.
        
        Args:
            query: User's question or request
            user_id: Current user ID
            workspace_id: Current workspace ID
            context_hints: Optional hints about available context (proposal_id, etc.)
            
        Returns:
            Response with agent selection, context, and suggested response
        """
        logger.info(f"[CHAT] Processing query: user={user_id}, workspace={workspace_id}")
        logger.info(f"[CHAT] Query: {query[:200]}{'...' if len(query) > 200 else ''}")
        logger.info(f"[CHAT] Context hints: {context_hints}")
        
        # 1. Get user and workspace context
        user_context = await self._get_user_context(user_id, workspace_id)
        logger.info(f"[CHAT] User context gathered: account={user_context.get('account', {}).get('name', 'Unknown')}")
        
        # 2. Select best agent for the query
        agent_type = self.agent_registry.find_best_agent(query, context_hints or {})
        agent = self.agent_registry.get_agent(agent_type)
        
        if not agent:
            logger.error(f"[CHAT] No suitable agent found for query: {query[:100]}")
            return {
                "error": "No suitable agent found",
                "query": query
            }
        
        logger.info(f"[CHAT] ✓ Selected agent: {agent.name} ({agent_type.value}) for query")
        
        # 3. Gather context based on agent requirements
        logger.info(f"[CHAT] Gathering context for agent: {agent.name}")
        agent_context = await self._gather_agent_context(
            agent,
            user_context,
            context_hints or {}
        )
        logger.info(f"[CHAT] ✓ Context gathered from sources: {agent_context.get('sources', [])}")
        
        # 4. Get conversation history
        history = self.memory.get_history(str(agent_type))
        logger.info(f"[CHAT] Conversation history: {len(history)} messages")
        
        # 5. Build complete prompt
        logger.info(f"[CHAT] Building prompt with {len(agent_context.get('sources', []))} context sources")
        prompt = self._build_agent_prompt(
            agent,
            query,
            agent_context,
            history
        )
        logger.info(f"[CHAT] ✓ Prompt built: {len(prompt)} characters")
        
        # 6. Store in conversation memory
        self.memory.add_message(
            str(agent_type),
            "user",
            query,
            {"context_hints": context_hints}
        )
        logger.info(f"[CHAT] ✓ Query stored in {agent_type.value} conversation memory")
        
        # 7. Return structured response
        response = {
            "agent": {
                "type": agent.agent_type.value,
                "name": agent.name,
                "description": agent.description
            },
            "context": {
                "sources": agent_context.get("sources", []),
                "summary": agent_context.get("context_summary", "")
            },
            "prompt": prompt,
            "history_length": len(history),
            "suggested_actions": self._suggest_actions(agent, agent_context),
            "metadata": {
                "timestamp": datetime.utcnow().isoformat(),
                "user_id": str(user_id),
                "workspace_id": str(workspace_id)
            }
        }
        
        logger.info(f"[CHAT] ✓ Query processed successfully: agent={agent_type.value}, context_sources={len(agent_context.get('sources', []))}, actions={len(response['suggested_actions'])}")
        return response
    
    async def _get_user_context(self, user_id: UUID, workspace_id: UUID) -> Dict[str, Any]:
        """Get user and workspace information"""
        try:
            # Get user with account and workspace
            stmt = select(User).options(
                selectinload(User.account),
                selectinload(User.workspace)
            ).where(User.id == user_id)
            
            result = await self.session.execute(stmt)
            user = result.scalar_one_or_none()
            
            if not user:
                return {}
            
            return {
                "user": {
                    "id": str(user.id),
                    "email": user.email,
                    "name": user.full_name or user.username
                },
                "account": {
                    "id": str(user.account.id),
                    "name": user.account.name,
                    "slug": user.account.slug
                } if user.account else None,
                "workspace": {
                    "id": str(workspace_id),
                    "name": user.workspace.name if user.workspace else None
                }
            }
        except Exception as e:
            logger.error(f"Error getting user context: {e}")
            return {}
    
    async def _gather_agent_context(
        self,
        agent: AgentProfile,
        user_context: Dict[str, Any],
        hints: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Gather context specific to the agent's capabilities and requirements.
        """
        context = {
            "user_context": user_context,
            "sources": []
        }
        
        # Get context requirements for this agent
        requirements = agent.get_context_requirements()
        
        # Gather AOP data if needed
        if "aop_data" in requirements and hints.get("aop_project_id"):
            aop_context = await self.context_service._get_aop_context(
                UUID(hints["aop_project_id"])
            )
            if aop_context:
                context["aop_project"] = aop_context
                context["sources"].append("aop_project")
        
        # Gather proposal data if needed
        if "proposal_details" in requirements and hints.get("proposal_id"):
            proposal_context = await self.context_service._get_proposal_context(
                UUID(hints["proposal_id"])
            )
            if proposal_context:
                context["proposal"] = proposal_context
                context["sources"].append("proposal")
        
        # Gather attachment data if needed
        if "attachments" in requirements and hints.get("attachment_ids"):
            attachments_context = await self.context_service._get_attachments_context(
                [UUID(aid) for aid in hints["attachment_ids"]]
            )
            if attachments_context:
                context["attachments"] = attachments_context
                context["sources"].append("attachments")
        
        # Gather workflow data if needed (for Approvals IQ)
        if "workflow_id" in hints or "approval_matrix" in requirements:
            workflow_context = await self._get_workflow_context(hints.get("workflow_id"))
            if workflow_context:
                context["workflow"] = workflow_context
                context["sources"].append("workflow")
        
        # Gather recent proposals for pattern analysis
        if agent.agent_type in [IQAgentType.PROPOSALS_IQ, IQAgentType.APPROVALS_IQ]:
            recent_proposals = await self._get_recent_proposals(
                user_context.get("account", {}).get("id")
            )
            if recent_proposals:
                context["recent_proposals"] = recent_proposals
                context["sources"].append("recent_proposals")
        
        # Generate context summary
        context["context_summary"] = self._generate_agent_context_summary(
            agent,
            context
        )
        
        return context
    
    async def _get_workflow_context(self, workflow_id: Optional[str]) -> Optional[Dict[str, Any]]:
        """Get workflow and approval context"""
        # This would fetch from workflow tables
        # For now, return sample structure
        return {
            "approval_thresholds": {
                "level_1": {"min": 0, "max": 50000, "approvers": ["Manager"]},
                "level_2": {"min": 50001, "max": 200000, "approvers": ["Director"]},
                "level_3": {"min": 200001, "max": None, "approvers": ["VP", "CFO"]}
            },
            "current_stage": "pending_manager_approval",
            "sla": {
                "target_days": 5,
                "elapsed_days": 2
            }
        }
    
    async def _get_recent_proposals(self, account_id: Optional[str], limit: int = 5) -> Optional[List[Dict]]:
        """Get recent proposals for pattern analysis"""
        if not account_id:
            return None
        
        try:
            stmt = select(CapExProposal).where(
                and_(
                    CapExProposal.account_id == UUID(account_id),
                    CapExProposal.deleted_at.is_(None)
                )
            ).order_by(
                desc(CapExProposal.created_at)
            ).limit(limit)
            
            result = await self.session.execute(stmt)
            proposals = result.scalars().all()
            
            return [
                {
                    "id": str(p.id),
                    "name": p.name,
                    "status": p.status,
                    "category": p.category,
                    "budget": float(p.budget_requested) if p.budget_requested else 0,
                    "created_at": p.created_at.isoformat() if p.created_at else None
                }
                for p in proposals
            ]
        except Exception as e:
            logger.error(f"Error getting recent proposals: {e}")
            return None
    
    def _generate_agent_context_summary(
        self,
        agent: AgentProfile,
        context: Dict[str, Any]
    ) -> str:
        """Generate a context summary specific to the agent"""
        summary_parts = [f"Context for {agent.name}:"]
        
        # Add AOP context if available
        if "aop_project" in context:
            aop = context["aop_project"]
            summary_parts.append(
                f"• AOP Project: {aop['name']} "
                f"(Available Budget: ${aop['budget_summary']['total_available']:,.0f})"
            )
        
        # Add proposal context if available
        if "proposal" in context:
            prop = context["proposal"]
            summary_parts.append(
                f"• Proposal: {prop['name']} "
                f"(Status: {prop['status']}, "
                f"Budget: ${prop['financial']['budget_requested']:,.0f})"
            )
        
        # Add workflow context if available
        if "workflow" in context:
            wf = context["workflow"]
            summary_parts.append(
                f"• Workflow: {wf['current_stage']} "
                f"(SLA: {wf['sla']['elapsed_days']}/{wf['sla']['target_days']} days)"
            )
        
        # Add attachment count if available
        if "attachments" in context:
            summary_parts.append(f"• Attachments: {len(context['attachments'])} files")
        
        # Add recent proposals if available
        if "recent_proposals" in context:
            summary_parts.append(f"• Recent Proposals: {len(context['recent_proposals'])} available for reference")
        
        return "\n".join(summary_parts)
    
    def _build_agent_prompt(
        self,
        agent: AgentProfile,
        query: str,
        context: Dict[str, Any],
        history: List[Dict]
    ) -> str:
        """Build the complete prompt for the agent"""
        prompt_parts = [
            agent.system_prompt,
            "",
            "=== CONTEXT ===",
            context.get("context_summary", "No specific context available"),
            ""
        ]
        
        # Add conversation history if available
        if history:
            prompt_parts.append("=== RECENT CONVERSATION ===")
            for msg in history[-3:]:  # Last 3 messages
                role = "User" if msg["role"] == "user" else "Assistant"
                prompt_parts.append(f"{role}: {msg['content'][:200]}...")
            prompt_parts.append("")
        
        # Add specific data based on agent type
        if agent.agent_type == IQAgentType.AOP_IQ and "aop_project" in context:
            aop = context["aop_project"]
            prompt_parts.extend([
                "=== AOP PROJECT DETAILS ===",
                f"Project: {aop['name']} ({aop['project_no']})",
                f"Department: {aop['department']}",
                f"Total Budget: ${aop['budget_summary']['total_approved']:,.0f}",
                f"Available: ${aop['budget_summary']['total_available']:,.0f}",
                f"Utilization: {aop['budget_summary']['utilization_percentage']:.1f}%",
                ""
            ])
        
        elif agent.agent_type == IQAgentType.PROPOSALS_IQ and "proposal" in context:
            prop = context["proposal"]
            prompt_parts.extend([
                "=== PROPOSAL DETAILS ===",
                f"Name: {prop['name']}",
                f"Status: {prop['status']}",
                f"Budget Requested: ${prop['financial']['budget_requested']:,.0f}",
                f"Category: {prop['category']}",
                ""
            ])
            if prop.get("instructions"):
                prompt_parts.extend([
                    "Implementation Instructions:",
                    prop["instructions"],
                    ""
                ])
        
        elif agent.agent_type == IQAgentType.APPROVALS_IQ and "workflow" in context:
            wf = context["workflow"]
            prompt_parts.extend([
                "=== WORKFLOW STATUS ===",
                f"Current Stage: {wf['current_stage']}",
                f"SLA Status: Day {wf['sla']['elapsed_days']} of {wf['sla']['target_days']}",
                "",
                "Approval Thresholds:",
            ])
            for level, info in wf["approval_thresholds"].items():
                max_str = f"${info['max']:,.0f}" if info['max'] else "No limit"
                prompt_parts.append(
                    f"• {level}: ${info['min']:,.0f} - {max_str} "
                    f"(Approvers: {', '.join(info['approvers'])})"
                )
            prompt_parts.append("")
        
        # Add the user query
        prompt_parts.extend([
            "=== USER QUERY ===",
            query,
            "",
            "Please provide a helpful and accurate response based on the context and your expertise."
        ])
        
        return "\n".join(prompt_parts)
    
    def _suggest_actions(self, agent: AgentProfile, context: Dict[str, Any]) -> List[Dict[str, str]]:
        """Suggest relevant actions based on agent and context"""
        actions = []
        
        if agent.agent_type == IQAgentType.AOP_IQ:
            actions.extend([
                {"action": "upload_aop", "label": "Upload AOP Excel", "icon": "upload"},
                {"action": "view_budget", "label": "View Budget Summary", "icon": "chart"},
                {"action": "check_utilization", "label": "Check Budget Utilization", "icon": "percent"}
            ])
        
        elif agent.agent_type == IQAgentType.PROPOSALS_IQ:
            if "proposal" in context and context["proposal"]["status"] == "draft":
                actions.extend([
                    {"action": "submit_proposal", "label": "Submit for Approval", "icon": "send"},
                    {"action": "add_attachment", "label": "Add Attachment", "icon": "paperclip"},
                    {"action": "run_autofill", "label": "Run Autofill", "icon": "magic"}
                ])
            else:
                actions.extend([
                    {"action": "create_proposal", "label": "Create New Proposal", "icon": "plus"},
                    {"action": "view_proposals", "label": "View All Proposals", "icon": "list"}
                ])
        
        elif agent.agent_type == IQAgentType.APPROVALS_IQ:
            actions.extend([
                {"action": "view_pending", "label": "View Pending Approvals", "icon": "clock"},
                {"action": "approve", "label": "Approve", "icon": "check"},
                {"action": "reject", "label": "Reject", "icon": "x"},
                {"action": "request_info", "label": "Request More Info", "icon": "question"}
            ])
        
        elif agent.agent_type == IQAgentType.PROJECTS_IQ:
            actions.extend([
                {"action": "view_timeline", "label": "View Timeline", "icon": "calendar"},
                {"action": "check_milestones", "label": "Check Milestones", "icon": "flag"},
                {"action": "view_performance", "label": "View Performance", "icon": "trending"}
            ])
        
        elif agent.agent_type == IQAgentType.RBAC_IQ:
            actions.extend([
                {"action": "view_permissions", "label": "View Permissions", "icon": "shield"},
                {"action": "manage_roles", "label": "Manage Roles", "icon": "users"},
                {"action": "audit_access", "label": "Audit Access", "icon": "eye"}
            ])
        
        return actions
    
    async def store_agent_response(
        self,
        agent_type: IQAgentType,
        response: str,
        metadata: Optional[Dict] = None
    ):
        """Store agent response in conversation memory"""
        self.memory.add_message(
            str(agent_type),
            "assistant",
            response,
            metadata
        )
    
    async def get_agent_conversation(
        self,
        agent_type: IQAgentType,
        limit: int = 10
    ) -> List[Dict]:
        """Get conversation history for a specific agent"""
        return self.memory.get_history(str(agent_type), limit)
    
    async def clear_agent_conversation(self, agent_type: IQAgentType):
        """Clear conversation history for a specific agent"""
        self.memory.clear_history(str(agent_type))