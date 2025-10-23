"""
Domain Registry Service

Manages the domain registry - the catalog of all supported business domains
and their associated entity types.

This service enables:
- Dynamic domain discovery
- Entity type catalog
- Multi-domain support
- Custom domain registration
- Domain-based workflow filtering
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_
from sqlalchemy.orm import selectinload

from core_platform.entities.workflow import (
    DomainRegistry,
    EntityTypeRegistry,
    WorkflowDefinition,
    AgentRegistry
)
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class DomainNotFoundException(Exception):
    """Raised when domain not found"""
    pass


class EntityTypeNotFoundException(Exception):
    """Raised when entity type not found"""
    pass


class DomainRegistryService:
    """
    Service for managing the domain registry.
    
    The domain registry is the central catalog of all supported business
    domains (finance, HR, procurement, etc.) and their entity types.
    
    Features:
    - List all available domains
    - Get domain details with entity types
    - Get entity type details with schema
    - Register custom domains (admin)
    - Register custom entity types (admin)
    - Get domain statistics
    
    Usage:
        service = DomainRegistryService(session)
        
        # List all domains
        domains = await service.list_domains()
        
        # Get domain details
        domain = await service.get_domain("finance")
        print(f"Finance domain has {len(domain.entity_types)} entity types")
        
        # Get entity type
        entity_type = await service.get_entity_type("capex_proposal")
        print(entity_type.entity_schema)  # JSON Schema
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def list_domains(
        self,
        include_inactive: bool = False
    ) -> List[Dict[str, Any]]:
        """
        List all available domains.
        
        Args:
            include_inactive: Whether to include inactive domains
            
        Returns:
            List of domain dictionaries with metadata
            
        Example:
            domains = await service.list_domains()
            # [
            #     {
            #         "id": "finance",
            #         "name": "Finance & Accounting",
            #         "description": "...",
            #         "icon": "💰",
            #         "is_active": True,
            #         "entity_type_count": 3,
            #         "agent_count": 4,
            #         "workflow_count": 12
            #     },
            #     ...
            # ]
        """
        try:
            # Build query
            stmt = select(DomainRegistry).options(
                selectinload(DomainRegistry.entity_types)
            )
            
            if not include_inactive:
                stmt = stmt.where(DomainRegistry.is_active == True)
            
            stmt = stmt.order_by(DomainRegistry.sort_order, DomainRegistry.name)
            
            result = await self.session.execute(stmt)
            domains = result.scalars().unique().all()
            
            # Get counts for each domain
            domain_list = []
            for domain in domains:
                # Count entity types
                entity_type_count = len([et for et in domain.entity_types if et.is_active])
                
                # Count agents
                agent_stmt = select(func.count(AgentRegistry.id)).where(
                    and_(
                        AgentRegistry.domain == domain.id,
                        AgentRegistry.is_active == True
                    )
                )
                agent_result = await self.session.execute(agent_stmt)
                agent_count = agent_result.scalar() or 0
                
                # Count workflows
                workflow_stmt = select(func.count(WorkflowDefinition.id)).where(
                    and_(
                        WorkflowDefinition.domain == domain.id,
                        WorkflowDefinition.is_active == True,
                        WorkflowDefinition.deleted_at.is_(None)
                    )
                )
                workflow_result = await self.session.execute(workflow_stmt)
                workflow_count = workflow_result.scalar() or 0
                
                domain_list.append({
                    "id": domain.id,
                    "name": domain.name,
                    "description": domain.description,
                    "icon": domain.icon,
                    "is_active": domain.is_active,
                    "sort_order": domain.sort_order,
                    "entity_type_count": entity_type_count,
                    "agent_count": agent_count,
                    "workflow_count": workflow_count,
                    "created_at": domain.created_at.isoformat() if domain.created_at else None,
                    "updated_at": domain.updated_at.isoformat() if domain.updated_at else None
                })
            
            logger.info(f"Listed {len(domain_list)} domains")
            return domain_list
            
        except Exception as e:
            logger.error(f"Error listing domains: {e}", exc_info=True)
            raise
    
    async def get_domain(
        self,
        domain_id: str,
        include_entity_types: bool = True,
        include_agents: bool = False
    ) -> Dict[str, Any]:
        """
        Get domain details.
        
        Args:
            domain_id: Domain ID (e.g., "finance")
            include_entity_types: Whether to include entity types
            include_agents: Whether to include agents
            
        Returns:
            Domain dictionary with details
            
        Raises:
            DomainNotFoundException: If domain not found
            
        Example:
            domain = await service.get_domain("finance")
            # {
            #     "id": "finance",
            #     "name": "Finance & Accounting",
            #     "entity_types": [
            #         {
            #             "id": "capex_proposal",
            #             "name": "CapEx Proposal",
            #             "entity_schema": {...}
            #         }
            #     ],
            #     "agents": [...]
            # }
        """
        try:
            # Load domain
            stmt = select(DomainRegistry).where(DomainRegistry.id == domain_id)
            
            if include_entity_types:
                stmt = stmt.options(selectinload(DomainRegistry.entity_types))
            
            result = await self.session.execute(stmt)
            domain = result.scalar_one_or_none()
            
            if not domain:
                raise DomainNotFoundException(f"Domain '{domain_id}' not found")
            
            # Build response
            domain_data = {
                "id": domain.id,
                "name": domain.name,
                "description": domain.description,
                "icon": domain.icon,
                "is_active": domain.is_active,
                "sort_order": domain.sort_order,
                "created_at": domain.created_at.isoformat() if domain.created_at else None,
                "updated_at": domain.updated_at.isoformat() if domain.updated_at else None
            }
            
            # Include entity types if requested
            if include_entity_types:
                entity_types = [
                    {
                        "id": et.id,
                        "domain_id": et.domain_id,
                        "name": et.name,
                        "description": et.description,
                        "entity_schema": et.entity_schema,
                        "is_active": et.is_active,
                        "created_at": et.created_at.isoformat() if et.created_at else None
                    }
                    for et in domain.entity_types
                    if et.is_active
                ]
                domain_data["entity_types"] = entity_types
                domain_data["entity_type_count"] = len(entity_types)
            
            # Include agents if requested
            if include_agents:
                agent_stmt = select(AgentRegistry).where(
                    and_(
                        AgentRegistry.domain == domain.id,
                        AgentRegistry.is_active == True
                    )
                )
                agent_result = await self.session.execute(agent_stmt)
                agents = agent_result.scalars().all()
                
                domain_data["agents"] = [
                    {
                        "agent_id": agent.agent_id,
                        "name": agent.name,
                        "description": agent.description,
                        "agent_type": agent.agent_type.value,
                        "input_schema": agent.input_schema,
                        "output_schema": agent.output_schema,
                        "version": agent.version
                    }
                    for agent in agents
                ]
                domain_data["agent_count"] = len(agents)
            
            logger.info(f"Retrieved domain: {domain_id}")
            return domain_data
            
        except DomainNotFoundException:
            raise
        except Exception as e:
            logger.error(f"Error getting domain {domain_id}: {e}", exc_info=True)
            raise
    
    async def list_entity_types(
        self,
        domain_id: Optional[str] = None,
        include_inactive: bool = False
    ) -> List[Dict[str, Any]]:
        """
        List entity types, optionally filtered by domain.
        
        Args:
            domain_id: Optional domain filter
            include_inactive: Whether to include inactive entity types
            
        Returns:
            List of entity type dictionaries
            
        Example:
            # Get all entity types
            entity_types = await service.list_entity_types()
            
            # Get entity types for finance domain
            finance_types = await service.list_entity_types(domain_id="finance")
        """
        try:
            stmt = select(EntityTypeRegistry)
            
            if domain_id:
                stmt = stmt.where(EntityTypeRegistry.domain_id == domain_id)
            
            if not include_inactive:
                stmt = stmt.where(EntityTypeRegistry.is_active == True)
            
            stmt = stmt.order_by(EntityTypeRegistry.name)
            
            result = await self.session.execute(stmt)
            entity_types = result.scalars().all()
            
            entity_type_list = [
                {
                    "id": et.id,
                    "domain_id": et.domain_id,
                    "name": et.name,
                    "description": et.description,
                    "entity_schema": et.entity_schema,
                    "is_active": et.is_active,
                    "created_at": et.created_at.isoformat() if et.created_at else None,
                    "updated_at": et.updated_at.isoformat() if et.updated_at else None
                }
                for et in entity_types
            ]
            
            logger.info(f"Listed {len(entity_type_list)} entity types")
            return entity_type_list
            
        except Exception as e:
            logger.error(f"Error listing entity types: {e}", exc_info=True)
            raise
    
    async def get_entity_type(
        self,
        entity_type_id: str,
        domain_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Get entity type details.
        
        Args:
            entity_type_id: Entity type ID
            domain_id: Optional domain filter
            
        Returns:
            Entity type dictionary
            
        Raises:
            EntityTypeNotFoundException: If entity type not found
            
        Example:
            entity_type = await service.get_entity_type("capex_proposal")
            print(entity_type["entity_schema"])  # JSON Schema
        """
        try:
            stmt = select(EntityTypeRegistry).where(
                EntityTypeRegistry.id == entity_type_id
            )
            
            if domain_id:
                stmt = stmt.where(EntityTypeRegistry.domain_id == domain_id)
            
            result = await self.session.execute(stmt)
            entity_type = result.scalar_one_or_none()
            
            if not entity_type:
                raise EntityTypeNotFoundException(
                    f"Entity type '{entity_type_id}' not found"
                )
            
            return {
                "id": entity_type.id,
                "domain_id": entity_type.domain_id,
                "name": entity_type.name,
                "description": entity_type.description,
                "entity_schema": entity_type.entity_schema,
                "is_active": entity_type.is_active,
                "created_at": entity_type.created_at.isoformat() if entity_type.created_at else None,
                "updated_at": entity_type.updated_at.isoformat() if entity_type.updated_at else None
            }
            
        except EntityTypeNotFoundException:
            raise
        except Exception as e:
            logger.error(f"Error getting entity type {entity_type_id}: {e}", exc_info=True)
            raise
    
    async def get_domain_statistics(
        self,
        domain_id: str
    ) -> Dict[str, Any]:
        """
        Get statistics for a domain.
        
        Args:
            domain_id: Domain ID
            
        Returns:
            Dictionary with domain statistics
            
        Example:
            stats = await service.get_domain_statistics("finance")
            # {
            #     "domain_id": "finance",
            #     "entity_type_count": 3,
            #     "agent_count": 4,
            #     "workflow_count": 12,
            #     "active_workflow_runs": 5
            # }
        """
        try:
            # Verify domain exists
            domain = await self.get_domain(domain_id, include_entity_types=False)
            
            # Count entity types
            entity_type_stmt = select(func.count(EntityTypeRegistry.id)).where(
                and_(
                    EntityTypeRegistry.domain_id == domain_id,
                    EntityTypeRegistry.is_active == True
                )
            )
            entity_type_result = await self.session.execute(entity_type_stmt)
            entity_type_count = entity_type_result.scalar() or 0
            
            # Count agents
            agent_stmt = select(func.count(AgentRegistry.id)).where(
                and_(
                    AgentRegistry.domain == domain_id,
                    AgentRegistry.is_active == True
                )
            )
            agent_result = await self.session.execute(agent_stmt)
            agent_count = agent_result.scalar() or 0
            
            # Count workflows
            workflow_stmt = select(func.count(WorkflowDefinition.id)).where(
                and_(
                    WorkflowDefinition.domain == domain_id,
                    WorkflowDefinition.is_active == True,
                    WorkflowDefinition.deleted_at.is_(None)
                )
            )
            workflow_result = await self.session.execute(workflow_stmt)
            workflow_count = workflow_result.scalar() or 0
            
            # Count active workflow runs
            from core_platform.entities.workflow import WorkflowRun
            from core_platform.constants import RUN_STATUS_RUNNING, RUN_STATUS_PENDING
            
            run_stmt = select(func.count(WorkflowRun.id)).join(
                WorkflowDefinition,
                WorkflowRun.workflow_definition_id == WorkflowDefinition.id
            ).where(
                and_(
                    WorkflowDefinition.domain == domain_id,
                    WorkflowRun.status.in_([RUN_STATUS_RUNNING, RUN_STATUS_PENDING])
                )
            )
            run_result = await self.session.execute(run_stmt)
            active_run_count = run_result.scalar() or 0
            
            return {
                "domain_id": domain_id,
                "domain_name": domain["name"],
                "entity_type_count": entity_type_count,
                "agent_count": agent_count,
                "workflow_count": workflow_count,
                "active_workflow_runs": active_run_count
            }
            
        except Exception as e:
            logger.error(f"Error getting domain statistics for {domain_id}: {e}", exc_info=True)
            raise
    
    async def search_entity_types(
        self,
        query: str,
        domain_id: Optional[str] = None,
        limit: int = 20
    ) -> List[Dict[str, Any]]:
        """
        Search entity types by name or description.
        
        Args:
            query: Search query
            domain_id: Optional domain filter
            limit: Maximum results
            
        Returns:
            List of matching entity types
            
        Example:
            results = await service.search_entity_types("proposal")
            # Returns entity types matching "proposal"
        """
        try:
            stmt = select(EntityTypeRegistry).where(
                and_(
                    EntityTypeRegistry.is_active == True,
                    or_(
                        EntityTypeRegistry.name.ilike(f"%{query}%"),
                        EntityTypeRegistry.description.ilike(f"%{query}%")
                    )
                )
            )
            
            if domain_id:
                stmt = stmt.where(EntityTypeRegistry.domain_id == domain_id)
            
            stmt = stmt.limit(limit)
            
            result = await self.session.execute(stmt)
            entity_types = result.scalars().all()
            
            return [
                {
                    "id": et.id,
                    "domain_id": et.domain_id,
                    "name": et.name,
                    "description": et.description,
                    "entity_schema": et.entity_schema
                }
                for et in entity_types
            ]
            
        except Exception as e:
            logger.error(f"Error searching entity types: {e}", exc_info=True)
            raise

