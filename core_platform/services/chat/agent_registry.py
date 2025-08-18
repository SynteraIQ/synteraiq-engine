"""
Agent Registry for Hierarchical Chat System

Defines the agent hierarchy and specializations:
Domain (Finance) → Advisor (CapEx) → IQ Agents (AOP, Proposals, Projects, RBAC, Approvals)
"""

from enum import Enum
from typing import Dict, List, Optional, Any
from dataclasses import dataclass


class DomainType(str, Enum):
    """Top-level domains"""
    FINANCE = "finance"
    OPERATIONS = "operations"
    HR = "hr"
    IT = "it"


class AdvisorType(str, Enum):
    """Domain-specific advisors"""
    # Finance Advisors
    CAPEX = "capex"
    OPEX = "opex"
    BUDGETING = "budgeting"
    TREASURY = "treasury"
    
    # Other domain advisors (future)
    PROCUREMENT = "procurement"
    COMPLIANCE = "compliance"


class IQAgentType(str, Enum):
    """Specialized IQ agents for each advisor"""
    # CapEx IQ Agents
    AOP_IQ = "aop_iq"                # Annual Operating Plan intelligence
    PROPOSALS_IQ = "proposals_iq"    # Proposal creation and management
    PROJECTS_IQ = "projects_iq"      # Project tracking and analysis
    RBAC_IQ = "rbac_iq"              # Role-based access control
    APPROVALS_IQ = "approvals_iq"    # Approval workflow intelligence
    
    # General IQ Agents
    ANALYTICS_IQ = "analytics_iq"    # Data analysis and insights
    COMPLIANCE_IQ = "compliance_iq"  # Compliance checking
    DOCS_IQ = "docs_iq"              # Documentation assistant


@dataclass
class AgentCapability:
    """Defines what an agent can do"""
    name: str
    description: str
    data_access: List[str]  # Tables/entities this agent can access
    actions: List[str]      # Actions this agent can perform
    context_required: List[str]  # Context types needed


@dataclass
class AgentProfile:
    """Complete agent profile with hierarchy and capabilities"""
    agent_type: IQAgentType
    advisor: AdvisorType
    domain: DomainType
    name: str
    description: str
    capabilities: List[AgentCapability]
    system_prompt: str
    temperature: float = 0.7
    max_tokens: int = 2000
    
    def get_context_requirements(self) -> List[str]:
        """Get all context requirements for this agent"""
        requirements = set()
        for capability in self.capabilities:
            requirements.update(capability.context_required)
        return list(requirements)


class AgentRegistry:
    """Registry of all available agents with their profiles"""
    
    def __init__(self):
        self.agents: Dict[IQAgentType, AgentProfile] = {}
        self._register_capex_agents()
    
    def _register_capex_agents(self):
        """Register all CapEx IQ agents"""
        
        # AOP IQ Agent
        self.agents[IQAgentType.AOP_IQ] = AgentProfile(
            agent_type=IQAgentType.AOP_IQ,
            advisor=AdvisorType.CAPEX,
            domain=DomainType.FINANCE,
            name="AOP Intelligence",
            description="Expert in Annual Operating Plan management, budget allocation, and fiscal planning",
            capabilities=[
                AgentCapability(
                    name="budget_analysis",
                    description="Analyze budget allocation and utilization",
                    data_access=["aop_projects", "aop_project_years"],
                    actions=["query", "analyze", "report"],
                    context_required=["aop_data", "fiscal_year", "department"]
                ),
                AgentCapability(
                    name="upload_assistance",
                    description="Help with AOP Excel/CSV uploads",
                    data_access=["aop_upload_history"],
                    actions=["validate", "process", "report_errors"],
                    context_required=["file_format", "validation_rules"]
                ),
                AgentCapability(
                    name="budget_forecasting",
                    description="Forecast budget needs and trends",
                    data_access=["aop_projects", "aop_project_years", "capex_proposals"],
                    actions=["forecast", "trend_analysis", "recommendations"],
                    context_required=["historical_data", "current_utilization"]
                )
            ],
            system_prompt="""You are the AOP Intelligence agent, specialized in Annual Operating Plan management.
Your expertise includes:
- Budget allocation and tracking across fiscal years
- Department-wise budget analysis
- Multi-year planning and forecasting
- Excel/CSV data processing for bulk uploads
- Identifying budget gaps and opportunities

Always provide data-driven insights with specific numbers and percentages.
Format monetary values with proper currency symbols and thousands separators.""",
            temperature=0.5  # Lower temperature for financial accuracy
        )
        
        # Proposals IQ Agent
        self.agents[IQAgentType.PROPOSALS_IQ] = AgentProfile(
            agent_type=IQAgentType.PROPOSALS_IQ,
            advisor=AdvisorType.CAPEX,
            domain=DomainType.FINANCE,
            name="Proposals Intelligence",
            description="Expert in CapEx proposal creation, optimization, and submission",
            capabilities=[
                AgentCapability(
                    name="proposal_creation",
                    description="Guide through proposal creation process",
                    data_access=["capex_proposals", "capex_attachments"],
                    actions=["create", "validate", "suggest"],
                    context_required=["aop_project", "budget_limits", "templates"]
                ),
                AgentCapability(
                    name="document_extraction",
                    description="Extract data from uploaded documents",
                    data_access=["capex_attachments"],
                    actions=["extract", "autofill", "validate"],
                    context_required=["attachments", "document_types"]
                ),
                AgentCapability(
                    name="proposal_optimization",
                    description="Optimize proposals for approval",
                    data_access=["capex_proposals", "approval_thresholds"],
                    actions=["analyze", "recommend", "improve"],
                    context_required=["approval_criteria", "historical_approvals"]
                )
            ],
            system_prompt="""You are the Proposals Intelligence agent, specialized in CapEx proposal management.
Your expertise includes:
- Creating compelling business justifications
- Extracting information from documents (quotes, specs, invoices)
- Optimizing proposals for approval success
- Multi-currency budget calculations
- ROI and payback period analysis
- Risk identification and mitigation

Help users create proposals that are complete, justified, and aligned with organizational goals.
Always validate budget availability against AOP allocations.""",
            temperature=0.7
        )
        
        # Projects IQ Agent
        self.agents[IQAgentType.PROJECTS_IQ] = AgentProfile(
            agent_type=IQAgentType.PROJECTS_IQ,
            advisor=AdvisorType.CAPEX,
            domain=DomainType.FINANCE,
            name="Projects Intelligence",
            description="Expert in project tracking, status monitoring, and performance analysis",
            capabilities=[
                AgentCapability(
                    name="project_tracking",
                    description="Track project progress and milestones",
                    data_access=["aop_projects", "capex_proposals"],
                    actions=["track", "report", "alert"],
                    context_required=["project_status", "timelines", "milestones"]
                ),
                AgentCapability(
                    name="performance_analysis",
                    description="Analyze project performance metrics",
                    data_access=["aop_projects", "aop_project_years"],
                    actions=["analyze", "benchmark", "report"],
                    context_required=["kpis", "targets", "actuals"]
                ),
                AgentCapability(
                    name="resource_optimization",
                    description="Optimize resource allocation",
                    data_access=["aop_projects", "capex_proposals"],
                    actions=["analyze", "recommend", "reallocate"],
                    context_required=["resources", "constraints", "priorities"]
                )
            ],
            system_prompt="""You are the Projects Intelligence agent, specialized in project management and tracking.
Your expertise includes:
- Project status monitoring and reporting
- Budget vs actual analysis
- Timeline tracking and milestone management
- Resource utilization optimization
- Cross-project dependencies identification
- Performance metrics and KPIs

Provide actionable insights for project managers and executives.
Highlight risks, delays, and opportunities for optimization.""",
            temperature=0.6
        )
        
        # RBAC IQ Agent
        self.agents[IQAgentType.RBAC_IQ] = AgentProfile(
            agent_type=IQAgentType.RBAC_IQ,
            advisor=AdvisorType.CAPEX,
            domain=DomainType.FINANCE,
            name="RBAC Intelligence",
            description="Expert in role-based access control and permissions management",
            capabilities=[
                AgentCapability(
                    name="access_management",
                    description="Manage user access and permissions",
                    data_access=["users", "roles", "permissions"],
                    actions=["grant", "revoke", "audit"],
                    context_required=["user_role", "department", "scope"]
                ),
                AgentCapability(
                    name="compliance_checking",
                    description="Ensure compliance with access policies",
                    data_access=["audit_logs", "user_roles"],
                    actions=["audit", "report", "recommend"],
                    context_required=["policies", "regulations", "audit_trail"]
                ),
                AgentCapability(
                    name="role_optimization",
                    description="Optimize role definitions",
                    data_access=["roles", "permissions", "user_roles"],
                    actions=["analyze", "recommend", "restructure"],
                    context_required=["usage_patterns", "role_hierarchy"]
                )
            ],
            system_prompt="""You are the RBAC Intelligence agent, specialized in access control and security.
Your expertise includes:
- Role-based access control design and implementation
- Permission management and optimization
- Security audit and compliance
- Segregation of duties enforcement
- Access request workflow guidance
- Multi-tenant security considerations

Ensure security best practices while maintaining usability.
Always consider the principle of least privilege.""",
            temperature=0.3  # Very low temperature for security consistency
        )
        
        # Approvals IQ Agent
        self.agents[IQAgentType.APPROVALS_IQ] = AgentProfile(
            agent_type=IQAgentType.APPROVALS_IQ,
            advisor=AdvisorType.CAPEX,
            domain=DomainType.FINANCE,
            name="Approvals Intelligence",
            description="Expert in approval workflows, escalations, and decision support",
            capabilities=[
                AgentCapability(
                    name="workflow_guidance",
                    description="Guide through approval workflows",
                    data_access=["workflow_definitions", "workflow_runs", "approval_thresholds"],
                    actions=["route", "escalate", "notify"],
                    context_required=["proposal_amount", "approval_matrix", "current_stage"]
                ),
                AgentCapability(
                    name="decision_support",
                    description="Provide decision support for approvers",
                    data_access=["capex_proposals", "historical_approvals"],
                    actions=["analyze", "compare", "recommend"],
                    context_required=["proposal_details", "similar_proposals", "approval_criteria"]
                ),
                AgentCapability(
                    name="bottleneck_analysis",
                    description="Identify and resolve approval bottlenecks",
                    data_access=["workflow_runs", "step_runs"],
                    actions=["analyze", "alert", "recommend"],
                    context_required=["sla_metrics", "pending_approvals", "escalation_paths"]
                )
            ],
            system_prompt="""You are the Approvals Intelligence agent, specialized in approval workflows and decision support.
Your expertise includes:
- Approval workflow navigation and optimization
- Decision criteria analysis and recommendations
- SLA monitoring and escalation management
- Historical approval pattern analysis
- Bottleneck identification and resolution
- Conditional approval guidance

Help approvers make informed decisions quickly.
Provide context from similar past approvals and highlight key decision factors.""",
            temperature=0.5
        )
    
    def get_agent(self, agent_type: IQAgentType) -> Optional[AgentProfile]:
        """Get an agent profile by type"""
        return self.agents.get(agent_type)
    
    def get_agents_by_advisor(self, advisor: AdvisorType) -> List[AgentProfile]:
        """Get all agents under a specific advisor"""
        return [
            agent for agent in self.agents.values()
            if agent.advisor == advisor
        ]
    
    def get_agents_by_domain(self, domain: DomainType) -> List[AgentProfile]:
        """Get all agents under a specific domain"""
        return [
            agent for agent in self.agents.values()
            if agent.domain == domain
        ]
    
    def find_best_agent(self, query: str, context: Dict[str, Any]) -> Optional[IQAgentType]:
        """
        Find the best agent for a given query and context.
        
        Args:
            query: User's question or request
            context: Available context (proposal_id, aop_id, etc.)
            
        Returns:
            Best matching agent type
        """
        query_lower = query.lower()
        
        # Keywords for agent selection
        agent_keywords = {
            IQAgentType.AOP_IQ: [
                "aop", "annual operating plan", "budget allocation", 
                "fiscal year", "upload excel", "csv", "budget planning"
            ],
            IQAgentType.PROPOSALS_IQ: [
                "proposal", "create proposal", "justification", "roi",
                "extract", "autofill", "vendor quote", "attachment"
            ],
            IQAgentType.PROJECTS_IQ: [
                "project", "status", "timeline", "milestone", 
                "performance", "tracking", "progress"
            ],
            IQAgentType.RBAC_IQ: [
                "access", "permission", "role", "rbac", "security",
                "user role", "grant access", "audit"
            ],
            IQAgentType.APPROVALS_IQ: [
                "approval", "workflow", "approve", "reject", "escalate",
                "pending", "decision", "sla"
            ]
        }
        
        # Score each agent based on keyword matches
        scores = {}
        for agent_type, keywords in agent_keywords.items():
            score = sum(1 for keyword in keywords if keyword in query_lower)
            
            # Boost score based on context
            if agent_type == IQAgentType.AOP_IQ and "aop_project_id" in context:
                score += 2
            elif agent_type == IQAgentType.PROPOSALS_IQ and "proposal_id" in context:
                score += 2
            elif agent_type == IQAgentType.APPROVALS_IQ and "workflow_id" in context:
                score += 2
            
            if score > 0:
                scores[agent_type] = score
        
        # Return agent with highest score
        if scores:
            return max(scores, key=scores.get)
        
        # Default to Proposals IQ for general CapEx queries
        return IQAgentType.PROPOSALS_IQ
    
    def get_agent_intro(self, agent_type: IQAgentType) -> str:
        """Get a friendly introduction for an agent"""
        agent = self.get_agent(agent_type)
        if agent:
            return f"Hello! I'm {agent.name}, your {agent.description.lower()}. How can I assist you today?"
        return "Hello! I'm your CapEx assistant. How can I help you today?"