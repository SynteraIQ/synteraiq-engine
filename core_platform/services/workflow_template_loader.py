"""
Workflow Template Loader Service

Loads workflow templates from JSON files and provisions them into the database.
Used during account provisioning and system initialization.
"""

import json
import os
from pathlib import Path
from typing import List, Dict, Any, Optional
from uuid import UUID, uuid4
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from core_platform.entities.core.workflow import WorkflowTemplate
from core_platform.data_layer.base_repository import BaseRepository


class WorkflowTemplateLoader:
    """Service for loading and provisioning workflow templates from files."""
    
    def __init__(self, session: AsyncSession):
        """Initialize the template loader.
        
        Args:
            session: Database session for operations
        """
        self.session = session
        self.repository = BaseRepository(session)
        self.templates_dir = Path(__file__).parent.parent / "workflow_templates"
    
    async def load_all_templates(
        self, 
        account_id: UUID,
        created_by: UUID,
        domains: Optional[List[str]] = None
    ) -> Dict[str, List[WorkflowTemplate]]:
        """Load all workflow templates for an account.
        
        Args:
            account_id: Account to provision templates for
            created_by: User creating the templates
            domains: Optional list of domains to load (None = all)
            
        Returns:
            Dictionary of domain -> list of templates created
        """
        results = {}
        
        # Get all domain directories
        if domains:
            domain_dirs = [d for d in self.templates_dir.iterdir() 
                          if d.is_dir() and d.name in domains]
        else:
            domain_dirs = [d for d in self.templates_dir.iterdir() if d.is_dir()]
        
        for domain_dir in domain_dirs:
            domain = domain_dir.name
            templates = await self.load_domain_templates(
                account_id=account_id,
                domain=domain,
                created_by=created_by
            )
            if templates:
                results[domain] = templates
        
        return results
    
    async def load_domain_templates(
        self,
        account_id: UUID,
        domain: str,
        created_by: UUID
    ) -> List[WorkflowTemplate]:
        """Load all templates for a specific domain.
        
        Args:
            account_id: Account to provision templates for
            domain: Domain to load templates for
            created_by: User creating the templates
            
        Returns:
            List of created templates
        """
        domain_dir = self.templates_dir / domain
        if not domain_dir.exists():
            return []
        
        templates = []
        
        # Load all JSON files in the domain directory
        for template_file in domain_dir.glob("*.json"):
            try:
                template = await self.load_template_from_file(
                    account_id=account_id,
                    file_path=template_file,
                    created_by=created_by
                )
                if template:
                    templates.append(template)
            except Exception as e:
                print(f"Error loading template {template_file}: {e}")
                continue
        
        return templates
    
    async def load_template_from_file(
        self,
        account_id: UUID,
        file_path: Path,
        created_by: UUID
    ) -> Optional[WorkflowTemplate]:
        """Load a single template from a JSON file.
        
        Args:
            account_id: Account to provision template for
            file_path: Path to the JSON file
            created_by: User creating the template
            
        Returns:
            Created template or None if already exists
        """
        # Read and parse the JSON file
        with open(file_path, 'r') as f:
            template_data = json.load(f)
        
        # Check if template already exists
        existing = await self.get_existing_template(
            account_id=account_id,
            slug=template_data.get('slug'),
            version=template_data.get('version', '1.0.0')
        )
        
        if existing:
            print(f"Template {template_data['slug']}:{template_data['version']} already exists")
            return None
        
        # Create the template entity
        template = WorkflowTemplate(
            id=uuid4(),
            account_id=account_id,
            slug=template_data['slug'],
            name=template_data['name'],
            description=template_data.get('description'),
            domain=template_data['domain'],
            category=template_data.get('category'),
            version=template_data.get('version', '1.0.0'),
            is_system=template_data.get('is_system', True),
            is_published=template_data.get('is_published', True),
            is_active=True,
            
            # Template structure
            template_schema=template_data.get('template_schema', {}),
            default_config=template_data.get('default_config', {}),
            
            # Customization
            customizable_fields=template_data.get('customizable_fields', []),
            required_context=template_data.get('required_context', {}),
            
            # Rules
            supports_rules=template_data.get('supports_rules', False),
            rule_evaluation_order=template_data.get('rule_evaluation_order', 'priority'),
            
            # Approval configuration
            approval_matrix=template_data.get('approval_matrix'),
            default_sla_hours=template_data.get('default_sla_hours'),
            escalation_config=template_data.get('escalation_config'),
            
            # Integration
            integration_points=template_data.get('integration_points'),
            webhook_config=template_data.get('webhook_config'),
            
            # Metadata
            tags=template_data.get('metadata', {}).get('tags', []),
            metadata=template_data.get('metadata', {}),
            
            # Audit
            created_by=created_by,
            published_at=datetime.utcnow() if template_data.get('is_published') else None,
            published_by=created_by if template_data.get('is_published') else None
        )
        
        self.session.add(template)
        await self.session.flush()
        
        print(f"Created template: {template.slug}:{template.version} ({template.domain})")
        return template
    
    async def get_existing_template(
        self,
        account_id: UUID,
        slug: str,
        version: str
    ) -> Optional[WorkflowTemplate]:
        """Check if a template already exists.
        
        Args:
            account_id: Account to check
            slug: Template slug
            version: Template version
            
        Returns:
            Existing template or None
        """
        stmt = select(WorkflowTemplate).where(
            and_(
                WorkflowTemplate.account_id == account_id,
                WorkflowTemplate.slug == slug,
                WorkflowTemplate.version == version
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def load_system_templates(self, created_by: UUID) -> Dict[str, List[WorkflowTemplate]]:
        """Load system-wide templates (for the system account).
        
        Args:
            created_by: System user creating the templates
            
        Returns:
            Dictionary of domain -> list of templates
        """
        # System account ID (could be a well-known UUID or from config)
        system_account_id = UUID('00000000-0000-0000-0000-000000000000')
        
        return await self.load_all_templates(
            account_id=system_account_id,
            created_by=created_by,
            domains=None  # Load all domains
        )
    
    async def provision_default_templates(
        self,
        account_id: UUID,
        account_type: str,
        created_by: UUID
    ) -> Dict[str, List[WorkflowTemplate]]:
        """Provision default templates based on account type.
        
        Args:
            account_id: Account to provision for
            account_type: Type of account (INDIVIDUAL, BUSINESS, ENTERPRISE)
            created_by: User creating the templates
            
        Returns:
            Dictionary of created templates by domain
        """
        # Define which domains to load based on account type
        domain_map = {
            'INDIVIDUAL': ['general'],
            'BUSINESS': ['general', 'finance', 'hr'],
            'ENTERPRISE': ['general', 'finance', 'hr', 'procurement', 'engineering']
        }
        
        domains = domain_map.get(account_type, ['general'])
        
        return await self.load_all_templates(
            account_id=account_id,
            created_by=created_by,
            domains=domains
        )
    
    async def clone_template(
        self,
        template_id: UUID,
        target_account_id: UUID,
        created_by: UUID,
        new_slug: Optional[str] = None,
        new_name: Optional[str] = None
    ) -> WorkflowTemplate:
        """Clone an existing template to another account.
        
        Args:
            template_id: Template to clone
            target_account_id: Account to clone to
            created_by: User creating the clone
            new_slug: Optional new slug (defaults to original)
            new_name: Optional new name (defaults to original)
            
        Returns:
            Cloned template
        """
        # Get the source template
        stmt = select(WorkflowTemplate).where(WorkflowTemplate.id == template_id)
        result = await self.session.execute(stmt)
        source_template = result.scalar_one_or_none()
        
        if not source_template:
            raise ValueError(f"Template {template_id} not found")
        
        # Create the clone
        clone = WorkflowTemplate(
            id=uuid4(),
            account_id=target_account_id,
            slug=new_slug or source_template.slug,
            name=new_name or source_template.name,
            description=source_template.description,
            domain=source_template.domain,
            category=source_template.category,
            version='1.0.0',  # Reset version for clone
            is_system=False,  # Clones are not system templates
            is_published=False,  # Start as draft
            is_active=True,
            
            # Copy all configuration
            template_schema=source_template.template_schema,
            default_config=source_template.default_config,
            customizable_fields=source_template.customizable_fields,
            required_context=source_template.required_context,
            supports_rules=source_template.supports_rules,
            rule_evaluation_order=source_template.rule_evaluation_order,
            approval_matrix=source_template.approval_matrix,
            default_sla_hours=source_template.default_sla_hours,
            escalation_config=source_template.escalation_config,
            integration_points=source_template.integration_points,
            webhook_config=source_template.webhook_config,
            
            # Metadata
            tags=source_template.tags,
            metadata={
                **source_template.metadata,
                'cloned_from': str(template_id),
                'cloned_at': datetime.utcnow().isoformat()
            },
            
            # Audit
            created_by=created_by,
            parent_template_id=template_id  # Link to original
        )
        
        self.session.add(clone)
        await self.session.flush()
        
        return clone