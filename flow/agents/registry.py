"""
Universal Agent Registry

Central registry for all workflow agents:
- Core agents (built-in, global)
- Domain agents (domain-specific, global)
- Custom agents (workspace-specific)

The registry provides dynamic agent resolution with fallback logic.
"""

from typing import Dict, Type, Optional, List
from uuid import UUID
import logging
from dataclasses import dataclass

from flow.agents.base_agent import BaseAgent, AgentNotFoundError

logger = logging.getLogger(__name__)


@dataclass
class AgentInfo:
    """Information about a registered agent"""
    agent_id: str
    name: str
    description: str
    agent_type: str  # 'core', 'domain', 'custom'
    domain: Optional[str] = None
    workspace_id: Optional[UUID] = None
    version: str = "1.0.0"
    input_schema: Optional[Dict] = None
    output_schema: Optional[Dict] = None
    config_schema: Optional[Dict] = None


class AgentRegistry:
    """
    Universal agent registry.

    Resolution order:
    1. Workspace custom agents (if workspace_id provided)
    2. Domain agents
    3. Core agents
    4. Raise AgentNotFoundError

    Example:
        # Get registry
        registry = AgentRegistry()

        # Resolve agent
        agent = await registry.resolve(
            agent_type="budget_check_agent",
            workspace_id=workspace_id
        )

        # Execute agent
        result = await agent.execute(input)
    """

    def __init__(self):
        """Initialize empty registry"""
        # Core agents: agent_id -> agent_class
        self._core_agents: Dict[str, Type[BaseAgent]] = {}

        # Domain agents: agent_id -> agent_class
        self._domain_agents: Dict[str, Type[BaseAgent]] = {}

        # Custom agents: workspace_id -> {agent_id -> agent_class}
        self._custom_agents: Dict[UUID, Dict[str, Type[BaseAgent]]] = {}

        # Initialize built-in agents
        self._initialize_core_agents()
        self._initialize_domain_agents()

        logger.info(
            f"Agent registry initialized",
            extra={
                "core_agents": len(self._core_agents),
                "domain_agents": len(self._domain_agents)
            }
        )

    def _initialize_core_agents(self):
        """Register core agents (built-in, available to all)"""
        # Import core agents
        from flow.agents.core.start_agent import StartAgent
        from flow.agents.core.end_agent import EndAgent
        from flow.agents.core.approval_agent import ApprovalAgent
        from flow.agents.core.resolve_approvers import ResolveApproversAgent

        # NEW: Minimal autonomous agents (universal, works with any entity/playbook)
        from flow.agents.core.entity_agent import EntityAgent
        from flow.agents.core.workflow_agent import WorkflowAgent
        from flow.agents.core.data_agent import DataAgent
        from flow.agents.core.notification_agent import NotificationAgent

        self.register_core("start", StartAgent)
        self.register_core("end", EndAgent)
        self.register_core("approval", ApprovalAgent)
        self.register_core("resolve_approvers_agent", ResolveApproversAgent)

        # NEW: Register autonomous agents
        self.register_core("entity_agent", EntityAgent)
        self.register_core("workflow_agent", WorkflowAgent)
        self.register_core("data_agent", DataAgent)
        self.register_core("notification_agent", NotificationAgent)

        logger.info(f"Registered {len(self._core_agents)} core agents")

    def _initialize_domain_agents(self):
        """Register domain-specific agents"""
        # Finance domain
        from flow.agents.domain.finance.budget_check import BudgetCheckAgent
        from flow.agents.domain.finance.roi_calculator import RoicalculatorAgent
        from flow.agents.domain.finance.three_way_match import ThreewaymatchAgent
        from flow.agents.domain.finance.gl_posting import GlpostingAgent
        from flow.agents.domain.finance.budget_transfer import BudgetTransferAgent
        from flow.agents.domain.finance.cross_utilization import CrossUtilizationAgent

        self.register_domain("budget_check_agent", BudgetCheckAgent)
        self.register_domain("budget_transfer_agent", BudgetTransferAgent)
        self.register_domain("cross_utilization_agent", CrossUtilizationAgent)
        self.register_domain("roi_calculator_agent", RoicalculatorAgent)
        self.register_domain("three_way_match_agent", ThreewaymatchAgent)
        self.register_domain("gl_posting_agent", GlpostingAgent)

        # HR domain
        from flow.agents.domain.hr.background_check import BackgroundcheckAgent
        from flow.agents.domain.hr.offer_generator import OffergeneratorAgent

        self.register_domain("background_check_agent", BackgroundcheckAgent)
        self.register_domain("offer_generator_agent", OffergeneratorAgent)

        # Procurement domain
        from flow.agents.domain.procurement.vendor_verification import VendorverificationAgent
        from flow.agents.domain.procurement.price_comparison import PricecomparisonAgent

        self.register_domain("vendor_verification_agent", VendorverificationAgent)
        self.register_domain("price_comparison_agent", PricecomparisonAgent)

        logger.info(f"Registered {len(self._domain_agents)} domain agents")

    def register_core(
        self,
        agent_id: str,
        agent_class: Type[BaseAgent]
    ) -> None:
        """
        Register a core agent.

        Args:
            agent_id: Unique agent identifier
            agent_class: Agent class (must inherit from BaseAgent)
        """
        if not issubclass(agent_class, BaseAgent):
            raise TypeError(f"{agent_class} must inherit from BaseAgent")

        self._core_agents[agent_id] = agent_class

        logger.debug(
            f"Registered core agent",
            extra={"agent_id": agent_id, "agent_class": agent_class.__name__}
        )

    def register_domain(
        self,
        agent_id: str,
        agent_class: Type[BaseAgent]
    ) -> None:
        """
        Register a domain-specific agent.

        Args:
            agent_id: Unique agent identifier
            agent_class: Agent class (must inherit from BaseAgent)
        """
        if not issubclass(agent_class, BaseAgent):
            raise TypeError(f"{agent_class} must inherit from BaseAgent")

        self._domain_agents[agent_id] = agent_class

        logger.debug(
            f"Registered domain agent",
            extra={"agent_id": agent_id, "agent_class": agent_class.__name__}
        )

    def register_custom(
        self,
        workspace_id: UUID,
        agent_id: str,
        agent_class: Type[BaseAgent]
    ) -> None:
        """
        Register a custom workspace-specific agent.

        Args:
            workspace_id: Workspace identifier
            agent_id: Unique agent identifier
            agent_class: Agent class (must inherit from BaseAgent)
        """
        if not issubclass(agent_class, BaseAgent):
            raise TypeError(f"{agent_class} must inherit from BaseAgent")

        if workspace_id not in self._custom_agents:
            self._custom_agents[workspace_id] = {}

        self._custom_agents[workspace_id][agent_id] = agent_class

        logger.info(
            f"Registered custom agent",
            extra={
                "agent_id": agent_id,
                "workspace_id": str(workspace_id),
                "agent_class": agent_class.__name__
            }
        )

    def get_agent(
        self,
        agent_type: str,
        workspace_id: Optional[UUID] = None
    ) -> BaseAgent:
        """
        Get agent instance by type (synchronous version of resolve).

        Resolution order:
        1. Check workspace custom agents (if workspace_id provided)
        2. Check domain agents
        3. Check core agents
        4. Raise AgentNotFoundError

        Args:
            agent_type: Agent type to resolve
            workspace_id: Workspace identifier (optional)

        Returns:
            Agent instance

        Raises:
            AgentNotFoundError: If agent not found
        """
        # 1. Try workspace custom agents
        if workspace_id and workspace_id in self._custom_agents:
            if agent_type in self._custom_agents[workspace_id]:
                agent_class = self._custom_agents[workspace_id][agent_type]
                logger.debug(
                    f"Resolved custom agent",
                    extra={
                        "agent_type": agent_type,
                        "workspace_id": str(workspace_id)
                    }
                )
                return agent_class()

        # 2. Try domain agents
        if agent_type in self._domain_agents:
            agent_class = self._domain_agents[agent_type]
            logger.debug(
                f"Resolved domain agent",
                extra={"agent_type": agent_type}
            )
            return agent_class()

        # 3. Try core agents
        if agent_type in self._core_agents:
            agent_class = self._core_agents[agent_type]
            logger.debug(
                f"Resolved core agent",
                extra={"agent_type": agent_type}
            )
            return agent_class()

        # 4. Not found
        available_agents = self.list_available_agents(workspace_id)
        available_ids = [agent.agent_id for agent in available_agents]
        raise AgentNotFoundError(
            f"Agent '{agent_type}' not found. "
            f"Available agents: {', '.join(available_ids)}"
        )

    async def resolve(
        self,
        agent_type: str,
        workspace_id: Optional[UUID] = None
    ) -> BaseAgent:
        """
        Resolve agent by type with fallback logic (async version for compatibility).

        Resolution order:
        1. Check workspace custom agents (if workspace_id provided)
        2. Check domain agents
        3. Check core agents
        4. Raise AgentNotFoundError

        Args:
            agent_type: Agent type to resolve
            workspace_id: Workspace identifier (optional)

        Returns:
            Agent instance

        Raises:
            AgentNotFoundError: If agent not found
        """
        # Delegate to synchronous version
        return self.get_agent(agent_type, workspace_id)

    def list_available_agents(
        self,
        workspace_id: Optional[UUID] = None,
        domain: Optional[str] = None
    ) -> List[AgentInfo]:
        """
        List all available agents for a workspace.

        Args:
            workspace_id: Workspace identifier (optional)
            domain: Filter by domain (optional)

        Returns:
            List of agent information
        """
        agents = []

        # Core agents
        for agent_id, agent_class in self._core_agents.items():
            instance = agent_class()

            # Filter by domain if specified
            if domain and instance.domain != domain:
                continue

            agents.append(AgentInfo(
                agent_id=agent_id,
                name=instance.name,
                description=instance.description,
                agent_type="core",
                domain=instance.domain,
                version=instance.version,
                input_schema=instance.input_schema,
                output_schema=instance.output_schema,
                config_schema=instance.config_schema
            ))

        # Domain agents
        for agent_id, agent_class in self._domain_agents.items():
            instance = agent_class()

            # Filter by domain if specified
            if domain and instance.domain != domain:
                continue

            agents.append(AgentInfo(
                agent_id=agent_id,
                name=instance.name,
                description=instance.description,
                agent_type="domain",
                domain=instance.domain,
                version=instance.version,
                input_schema=instance.input_schema,
                output_schema=instance.output_schema,
                config_schema=instance.config_schema
            ))

        # Custom agents (workspace-specific)
        if workspace_id and workspace_id in self._custom_agents:
            for agent_id, agent_class in self._custom_agents[workspace_id].items():
                instance = agent_class()

                # Filter by domain if specified
                if domain and instance.domain != domain:
                    continue

                agents.append(AgentInfo(
                    agent_id=agent_id,
                    name=instance.name,
                    description=instance.description,
                    agent_type="custom",
                    domain=instance.domain,
                    workspace_id=workspace_id,
                    version=instance.version,
                    input_schema=instance.input_schema,
                    output_schema=instance.output_schema,
                    config_schema=instance.config_schema
                ))

        return agents

    def get_agent_info(
        self,
        agent_id: str,
        workspace_id: Optional[UUID] = None
    ) -> AgentInfo:
        """
        Get information about a specific agent.

        Args:
            agent_id: Agent identifier
            workspace_id: Workspace identifier (optional)

        Returns:
            Agent information

        Raises:
            AgentNotFoundError: If agent not found
        """
        # Try to resolve the agent
        agent_class = None
        agent_type = None

        # Check custom agents
        if workspace_id and workspace_id in self._custom_agents:
            if agent_id in self._custom_agents[workspace_id]:
                agent_class = self._custom_agents[workspace_id][agent_id]
                agent_type = "custom"

        # Check domain agents
        if not agent_class and agent_id in self._domain_agents:
            agent_class = self._domain_agents[agent_id]
            agent_type = "domain"

        # Check core agents
        if not agent_class and agent_id in self._core_agents:
            agent_class = self._core_agents[agent_id]
            agent_type = "core"

        if not agent_class or not agent_type:
            raise AgentNotFoundError(f"Agent '{agent_id}' not found")

        instance = agent_class()

        return AgentInfo(
            agent_id=agent_id,
            name=instance.name,
            description=instance.description,
            agent_type=agent_type,
            domain=instance.domain,
            workspace_id=workspace_id if agent_type == "custom" else None,
            version=instance.version,
            input_schema=instance.input_schema,
            output_schema=instance.output_schema,
            config_schema=instance.config_schema
        )


# Global agent registry instance
agent_registry = AgentRegistry()


__all__ = [
    "AgentRegistry",
    "AgentInfo",
    "agent_registry"
]
