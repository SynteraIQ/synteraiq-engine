"""
Agent Registry Service

Manages the agent registry - the catalog of all available workflow agents
(core, domain-specific, and custom).

This service enables:
- Agent discovery and catalog
- Agent filtering by type/domain
- Input/output schema access
- Custom agent registration
- Agent versioning
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_
from sqlalchemy.orm import selectinload

from core_platform.entities.workflow import AgentRegistry
from core_platform.entities.workflow.agent_registry import AgentTypeEnum
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class AgentNotFoundException(Exception):
    """Raised when agent not found"""
    pass


class AgentRegistryService:
    """
    Service for managing the agent registry.
    
    The agent registry contains all available workflow agents:
    - Core agents (built-in, global) - e.g., approval_agent, notification_agent
    - Domain agents (domain-specific, global) - e.g., budget_check_agent (finance)
    - Custom agents (workspace-specific) - e.g., custom integrations
    
    Features:
    - List all available agents
    - Filter agents by type, domain, workspace
    - Get agent details with input/output schemas
    - Register custom agents
    - Agent version management
    
    Usage:
        service = AgentRegistryService(session)
        
        # List all agents
        agents = await service.list_agents()
        
        # Filter by domain
        finance_agents = await service.list_agents(domain="finance")
        
        # Get agent details
        agent = await service.get_agent("budget_check_agent")
        print(agent["input_schema"])  # See what inputs it needs
        print(agent["output_schema"])  # See what it returns
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def list_agents(
        self,
        agent_type: Optional[str] = None,
        domain: Optional[str] = None,
        workspace_id: Optional[UUID] = None,
        include_inactive: bool = False
    ) -> List[Dict[str, Any]]:
        """
        List all available agents with optional filtering.
        
        Args:
            agent_type: Filter by agent type ('core', 'domain', 'custom')
            domain: Filter by domain (e.g., 'finance', 'hr')
            workspace_id: Filter by workspace (for custom agents)
            include_inactive: Whether to include inactive agents
            
        Returns:
            List of agent dictionaries
            
        Example:
            # Get all agents
            all_agents = await service.list_agents()
            
            # Get core agents only
            core_agents = await service.list_agents(agent_type="core")
            
            # Get finance domain agents
            finance_agents = await service.list_agents(domain="finance")
            
            # Get workspace custom agents
            custom_agents = await service.list_agents(
                agent_type="custom",
                workspace_id=workspace_id
            )
        """
        try:
            # Build query
            stmt = select(AgentRegistry)
            
            conditions = []
            
            # Filter by type
            if agent_type:
                agent_type_enum = AgentTypeEnum(agent_type)
                conditions.append(AgentRegistry.agent_type == agent_type_enum)
            
            # Filter by domain
            if domain:
                conditions.append(AgentRegistry.domain == domain)
            
            # Filter by workspace
            if workspace_id:
                conditions.append(AgentRegistry.workspace_id == workspace_id)
            
            # Filter by active status
            if not include_inactive:
                conditions.append(AgentRegistry.is_active == True)
            
            if conditions:
                stmt = stmt.where(and_(*conditions))
            
            # Order by type (core first), then name
            stmt = stmt.order_by(AgentRegistry.agent_type, AgentRegistry.name)
            
            result = await self.session.execute(stmt)
            agents = result.scalars().all()
            
            agent_list = [
                {
                    "id": str(agent.id),
                    "agent_id": agent.agent_id,
                    "name": agent.name,
                    "description": agent.description,
                    "agent_type": agent.agent_type.value,
                    "domain": agent.domain,
                    "input_schema": agent.input_schema,
                    "output_schema": agent.output_schema,
                    "config_schema": agent.config_schema,
                    "is_active": agent.is_active,
                    "version": agent.version,
                    "workspace_id": str(agent.workspace_id) if agent.workspace_id else None,
                    "created_at": agent.created_at.isoformat() if agent.created_at else None
                }
                for agent in agents
            ]
            
            logger.info(
                f"Listed {len(agent_list)} agents "
                f"(type={agent_type}, domain={domain}, workspace={workspace_id})"
            )
            return agent_list
            
        except Exception as e:
            logger.error(f"Error listing agents: {e}", exc_info=True)
            raise
    
    async def get_agent(
        self,
        agent_id: str,
        workspace_id: Optional[UUID] = None,
        version: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Get agent details.
        
        Args:
            agent_id: Agent identifier (e.g., "approval_agent")
            workspace_id: Optional workspace ID (for custom agents)
            version: Optional version filter
            
        Returns:
            Agent dictionary with full details
            
        Raises:
            AgentNotFoundException: If agent not found
            
        Example:
            agent = await service.get_agent("budget_check_agent")
            # {
            #     "agent_id": "budget_check_agent",
            #     "name": "Budget Check",
            #     "agent_type": "domain",
            #     "domain": "finance",
            #     "input_schema": {
            #         "type": "object",
            #         "required": ["amount", "department_id"],
            #         "properties": {...}
            #     },
            #     "output_schema": {
            #         "type": "object",
            #         "properties": {
            #             "available": {"type": "boolean"},
            #             "current_budget": {"type": "number"}
            #         }
            #     }
            # }
        """
        try:
            stmt = select(AgentRegistry).where(
                AgentRegistry.agent_id == agent_id
            )
            
            if workspace_id:
                stmt = stmt.where(AgentRegistry.workspace_id == workspace_id)
            
            if version:
                stmt = stmt.where(AgentRegistry.version == version)
            else:
                # Get latest version
                stmt = stmt.order_by(AgentRegistry.created_at.desc())
            
            result = await self.session.execute(stmt)
            agent = result.scalars().first()
            
            if not agent:
                raise AgentNotFoundException(
                    f"Agent '{agent_id}' not found"
                )
            
            return {
                "id": str(agent.id),
                "agent_id": agent.agent_id,
                "name": agent.name,
                "description": agent.description,
                "agent_type": agent.agent_type.value,
                "domain": agent.domain,
                "input_schema": agent.input_schema,
                "output_schema": agent.output_schema,
                "config_schema": agent.config_schema,
                "handler_class": agent.handler_class,
                "handler_config": agent.handler_config,
                "is_active": agent.is_active,
                "version": agent.version,
                "workspace_id": str(agent.workspace_id) if agent.workspace_id else None,
                "created_by": str(agent.created_by) if agent.created_by else None,
                "created_at": agent.created_at.isoformat() if agent.created_at else None,
                "updated_at": agent.updated_at.isoformat() if agent.updated_at else None
            }
            
        except AgentNotFoundException:
            raise
        except Exception as e:
            logger.error(f"Error getting agent {agent_id}: {e}", exc_info=True)
            raise
    
    async def get_agents_by_domain(
        self,
        domain: str,
        include_core: bool = True
    ) -> List[Dict[str, Any]]:
        """
        Get all agents available for a domain.
        
        Includes:
        - Core agents (if include_core=True)
        - Domain-specific agents for this domain
        
        Args:
            domain: Domain ID (e.g., "finance")
            include_core: Whether to include core agents
            
        Returns:
            List of agent dictionaries
            
        Example:
            # Get all agents available for finance workflows
            finance_agents = await service.get_agents_by_domain("finance")
            
            # Includes:
            # - Core agents (approval, notification, etc.)
            # - Finance domain agents (budget_check, roi_calculator, etc.)
        """
        try:
            conditions = [AgentRegistry.is_active == True]
            
            if include_core:
                # Include core agents OR domain agents for this domain
                conditions.append(
                    or_(
                        AgentRegistry.agent_type == AgentTypeEnum.CORE,
                        and_(
                            AgentRegistry.agent_type == AgentTypeEnum.DOMAIN,
                            AgentRegistry.domain == domain
                        )
                    )
                )
            else:
                # Only domain agents for this domain
                conditions.append(
                    and_(
                        AgentRegistry.agent_type == AgentTypeEnum.DOMAIN,
                        AgentRegistry.domain == domain
                    )
                )
            
            stmt = select(AgentRegistry).where(and_(*conditions)).order_by(
                AgentRegistry.agent_type,
                AgentRegistry.name
            )
            
            result = await self.session.execute(stmt)
            agents = result.scalars().all()
            
            return [
                {
                    "agent_id": agent.agent_id,
                    "name": agent.name,
                    "description": agent.description,
                    "agent_type": agent.agent_type.value,
                    "domain": agent.domain,
                    "input_schema": agent.input_schema,
                    "output_schema": agent.output_schema,
                    "version": agent.version
                }
                for agent in agents
            ]
            
        except Exception as e:
            logger.error(f"Error getting agents for domain {domain}: {e}", exc_info=True)
            raise
    
    async def search_agents(
        self,
        query: str,
        agent_type: Optional[str] = None,
        domain: Optional[str] = None,
        limit: int = 20
    ) -> List[Dict[str, Any]]:
        """
        Search agents by name or description.
        
        Args:
            query: Search query
            agent_type: Optional agent type filter
            domain: Optional domain filter
            limit: Maximum results
            
        Returns:
            List of matching agents
            
        Example:
            # Search for approval-related agents
            results = await service.search_agents("approval")
            
            # Search in finance domain only
            results = await service.search_agents("check", domain="finance")
        """
        try:
            conditions = [
                AgentRegistry.is_active == True,
                or_(
                    AgentRegistry.name.ilike(f"%{query}%"),
                    AgentRegistry.description.ilike(f"%{query}%"),
                    AgentRegistry.agent_id.ilike(f"%{query}%")
                )
            ]
            
            if agent_type:
                agent_type_enum = AgentTypeEnum(agent_type)
                conditions.append(AgentRegistry.agent_type == agent_type_enum)
            
            if domain:
                conditions.append(AgentRegistry.domain == domain)
            
            stmt = select(AgentRegistry).where(and_(*conditions)).limit(limit)
            
            result = await self.session.execute(stmt)
            agents = result.scalars().all()
            
            return [
                {
                    "agent_id": agent.agent_id,
                    "name": agent.name,
                    "description": agent.description,
                    "agent_type": agent.agent_type.value,
                    "domain": agent.domain,
                    "input_schema": agent.input_schema,
                    "output_schema": agent.output_schema
                }
                for agent in agents
            ]
            
        except Exception as e:
            logger.error(f"Error searching agents: {e}", exc_info=True)
            raise
    
    async def get_agent_statistics(self) -> Dict[str, Any]:
        """
        Get statistics about the agent registry.
        
        Returns:
            Dictionary with agent statistics
            
        Example:
            stats = await service.get_agent_statistics()
            # {
            #     "total_agents": 25,
            #     "core_agents": 8,
            #     "domain_agents": 15,
            #     "custom_agents": 2,
            #     "agents_by_domain": {
            #         "finance": 4,
            #         "hr": 3,
            #         "procurement": 3
            #     }
            # }
        """
        try:
            # Count by type
            type_counts = {}
            for agent_type in AgentTypeEnum:
                stmt = select(func.count(AgentRegistry.id)).where(
                    and_(
                        AgentRegistry.agent_type == agent_type,
                        AgentRegistry.is_active == True
                    )
                )
                result = await self.session.execute(stmt)
                type_counts[agent_type.value] = result.scalar() or 0
            
            # Count by domain
            domain_stmt = select(
                AgentRegistry.domain,
                func.count(AgentRegistry.id).label('count')
            ).where(
                and_(
                    AgentRegistry.domain.isnot(None),
                    AgentRegistry.is_active == True
                )
            ).group_by(AgentRegistry.domain)
            
            domain_result = await self.session.execute(domain_stmt)
            domain_counts = {row.domain: row.count for row in domain_result}
            
            total = sum(type_counts.values())
            
            return {
                "total_agents": total,
                "core_agents": type_counts.get("core", 0),
                "domain_agents": type_counts.get("domain", 0),
                "custom_agents": type_counts.get("custom", 0),
                "agents_by_domain": domain_counts
            }
            
        except Exception as e:
            logger.error(f"Error getting agent statistics: {e}", exc_info=True)
            raise
    
    async def get_agent_types(self) -> List[Dict[str, str]]:
        """
        Get list of agent types.
        
        Returns:
            List of agent type dictionaries
            
        Example:
            types = await service.get_agent_types()
            # [
            #     {"value": "core", "label": "Core Agents"},
            #     {"value": "domain", "label": "Domain Agents"},
            #     {"value": "custom", "label": "Custom Agents"}
            # ]
        """
        return [
            {
                "value": agent_type.value,
                "label": agent_type.value.replace("_", " ").title() + " Agents"
            }
            for agent_type in AgentTypeEnum
        ]

