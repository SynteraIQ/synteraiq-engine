"""
Playbook Service

Business logic for playbook management
"""

import logging
from typing import Optional, List, Dict, Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.playbook import Playbook
from core_platform.repositories.playbook_repository import PlaybookRepository
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.services.audit import audit_event
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class PlaybookService:
    """Service for playbook business logic"""

    def __init__(self, session: AsyncSession):
        self.session = session
        self._repo = PlaybookRepository(session)
        self.logger = logger

    async def list_playbooks(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        department_id: Optional[UUID] = None,
        domain: Optional[str] = None,
        status: Optional[str] = None,
        is_custom: Optional[bool] = None
    ) -> ServiceResult[List[Playbook]]:
        """
        List playbooks for an account

        Args:
            account_id: Account ID
            workspace_id: Optional workspace filter
            department_id: Optional department filter
            domain: Optional domain filter
            status: Optional status filter
            is_custom: Optional custom filter

        Returns:
            ServiceResult with list of playbooks
        """
        try:
            playbooks = await self._repo.list_by_account(
                account_id=account_id,
                workspace_id=workspace_id,
                department_id=department_id,
                domain=domain,
                status=status,
                is_custom=is_custom
            )

            return ServiceResult.success_result(
                message=f"Retrieved {len(playbooks)} playbooks",
                data=playbooks
            )
        except Exception as e:
            self.logger.error(f"Error listing playbooks: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to list playbooks: {str(e)}",
                errors=["LIST_ERROR"]
            )

    async def get_playbook(
        self,
        playbook_id: UUID,
        account_id: UUID
    ) -> ServiceResult[Optional[Playbook]]:
        """
        Get a single playbook by ID

        Args:
            playbook_id: Playbook ID
            account_id: Account ID

        Returns:
            ServiceResult with playbook or None
        """
        try:
            playbook = await self._repo.get_by_id(playbook_id, account_id)

            if not playbook:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.NOT_FOUND,
                    message="Playbook not found",
                    data=None
                )

            return ServiceResult.success_result(
                message="Playbook retrieved successfully",
                data=playbook
            )
        except Exception as e:
            self.logger.error(f"Error getting playbook {playbook_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to get playbook: {str(e)}",
                errors=["GET_ERROR"]
            )

    async def get_playbook_by_code(
        self,
        code: str,
        account_id: UUID
    ) -> ServiceResult[Optional[Playbook]]:
        """
        Get playbook by code

        Args:
            code: Playbook code
            account_id: Account ID

        Returns:
            ServiceResult with playbook or None
        """
        try:
            playbook = await self._repo.get_by_code(code, account_id)

            if not playbook:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.NOT_FOUND,
                    message=f"Playbook with code '{code}' not found",
                    data=None
                )

            return ServiceResult.success_result(
                message="Playbook retrieved successfully",
                data=playbook
            )
        except Exception as e:
            self.logger.error(f"Error getting playbook by code '{code}': {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to get playbook: {str(e)}",
                errors=["GET_ERROR"]
            )

    async def get_playbook_by_slug(
        self,
        slug: str,
        account_id: UUID,
        workspace_id: Optional[UUID] = None
    ) -> ServiceResult[Optional[Playbook]]:
        """
        Get playbook by slug with optional workspace scoping

        Args:
            slug: Playbook slug (e.g., 'capex', 'capex-general', 'capex-realestate')
            account_id: Account ID
            workspace_id: Optional workspace ID for scoping
                         - None: Look for account-level playbooks
                         - UUID: Look for workspace-specific playbooks

        Returns:
            ServiceResult with playbook or None
        """
        try:
            playbook = await self._repo.get_by_slug(slug, account_id, workspace_id)

            if not playbook:
                workspace_context = f" in workspace {workspace_id}" if workspace_id else " (account-level)"
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.NOT_FOUND,
                    message=f"Playbook with slug '{slug}' not found{workspace_context}",
                    data=None
                )

            return ServiceResult.success_result(
                message="Playbook retrieved successfully",
                data=playbook
            )
        except Exception as e:
            self.logger.error(f"Error getting playbook by slug '{slug}': {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to get playbook: {str(e)}",
                errors=["GET_ERROR"]
            )

    @audit_event(
        event_type="playbook.created",
        entity_type="playbook",
        extract_entity_id=lambda result: result.data.id,
        extract_payload=lambda args, kwargs, result: {
            "code": result.data.code,
            "name": result.data.name,
            "version": result.data.version,
            "domain": result.data.domain,
            "is_custom": result.data.is_custom,
            "status": result.data.status
        },
        extract_actor_id=lambda args, kwargs: kwargs.get("user_id")
    )
    async def create_playbook(
        self,
        account_id: UUID,
        code: str,
        name: str,
        version: str,
        domain: Optional[str],
        description: Optional[str],
        manifest: Dict[str, Any],
        workspace_id: Optional[UUID] = None,
        department_id: Optional[UUID] = None,
        is_custom: bool = True,
        status: str = "draft",
        user_id: Optional[UUID] = None
    ) -> ServiceResult[Playbook]:
        """
        Create a new playbook

        Args:
            account_id: Account ID
            code: Unique playbook code
            name: Playbook name
            version: Version string
            domain: Domain (finance, operations, etc.)
            description: Description
            manifest: Playbook configuration
            workspace_id: Optional workspace
            department_id: Optional department
            is_custom: Custom flag
            status: Status
            user_id: Creating user

        Returns:
            ServiceResult with created playbook
        """
        try:
            self.logger.info(f"Creating playbook '{code}' for account {account_id}")

            # Check if code already exists
            existing = await self._repo.get_by_code(code, account_id)
            if existing:
                self.logger.warning(f"Duplicate playbook code '{code}' for account {account_id}")
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.ALREADY_EXISTS,
                    message=f"Playbook with code '{code}' already exists",
                    data=None,
                    errors=["DUPLICATE_CODE"]
                )

            # Generate slug from code (default behavior)
            # For custom playbooks or multi-instance support, users can append suffixes
            # e.g., 'capex' -> 'capex', 'capex-general', 'capex-realestate'
            slug = code

            # Create playbook
            playbook = Playbook(
                account_id=account_id,
                workspace_id=workspace_id,
                department_id=department_id,
                code=code,
                slug=slug,
                name=name,
                version=version,
                domain=domain,
                description=description,
                is_custom=is_custom,
                status=status,
                manifest=manifest,
                created_by=user_id,
                updated_by=user_id
            )

            self.session.add(playbook)
            await self.session.flush()

            # Store entity reference for audit decorator
            self._last_entity = playbook

            self.logger.info(f"Created playbook '{code}' (ID: {playbook.id}) for account {account_id}")
            return ServiceResult.success_result(
                message="Playbook created successfully",
                data=playbook
            )

        except Exception as e:
            self.logger.error(f"Error creating playbook '{code}': {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to create playbook: {str(e)}",
                errors=["CREATE_ERROR"]
            )

    @audit_event(
        event_type="playbook.updated",
        entity_type="playbook",
        extract_entity_id=lambda result: result.data.id,
        extract_payload=lambda args, kwargs, result: {
            "code": result.data.code,
            "name": result.data.name,
            "version": result.data.version,
            "domain": result.data.domain,
            "status": result.data.status
        },
        extract_actor_id=lambda args, kwargs: kwargs.get("user_id")
    )
    async def update_playbook(
        self,
        playbook_id: UUID,
        account_id: UUID,
        user_id: UUID,
        name: Optional[str] = None,
        version: Optional[str] = None,
        domain: Optional[str] = None,
        description: Optional[str] = None,
        manifest: Optional[Dict[str, Any]] = None,
        status: Optional[str] = None
    ) -> ServiceResult[Playbook]:
        """
        Update a playbook

        Args:
            playbook_id: Playbook ID
            account_id: Account ID
            user_id: Updating user
            name: New name (optional)
            version: New version (optional)
            domain: New domain (optional)
            description: New description (optional)
            manifest: New manifest (optional)
            status: New status (optional)

        Returns:
            ServiceResult with updated playbook
        """
        try:
            playbook = await self._repo.get_by_id(playbook_id, account_id)
            if not playbook:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.NOT_FOUND,
                    message="Playbook not found",
                    data=None
                )

            # Update fields
            if name is not None:
                playbook.name = name
            if version is not None:
                playbook.version = version
            if domain is not None:
                playbook.domain = domain
            if description is not None:
                playbook.description = description
            if manifest is not None:
                playbook.manifest = manifest
            if status is not None:
                playbook.status = status

            playbook.updated_by = user_id
            await self.session.flush()

            # Store entity reference for audit decorator
            self._last_entity = playbook

            return ServiceResult.success_result(
                message="Playbook updated successfully",
                data=playbook
            )

        except Exception as e:
            self.logger.error(f"Error updating playbook {playbook_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to update playbook: {str(e)}",
                errors=["UPDATE_ERROR"]
            )

    @audit_event(
        event_type="playbook.deleted",
        entity_type="playbook",
        extract_entity_id=lambda result: result.metadata.get("playbook_id"),
        extract_payload=lambda args, kwargs, result: {
            "reason": kwargs.get("reason"),
            "playbook_id": str(kwargs.get("playbook_id"))
        },
        extract_actor_id=lambda args, kwargs: kwargs.get("user_id")
    )
    async def delete_playbook(
        self,
        playbook_id: UUID,
        account_id: UUID,
        user_id: UUID,
        reason: Optional[str] = None
    ) -> ServiceResult[bool]:
        """
        Soft delete a playbook

        Args:
            playbook_id: Playbook ID
            account_id: Account ID
            user_id: Deleting user
            reason: Optional deletion reason

        Returns:
            ServiceResult with success boolean
        """
        try:
            deleted = await self._repo.soft_delete_playbook(
                playbook_id=playbook_id,
                account_id=account_id,
                user_id=user_id,
                reason=reason
            )

            if not deleted:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.NOT_FOUND,
                    message="Playbook not found",
                    data=None
                )

            return ServiceResult.success_result(
                message="Playbook deleted successfully",
                data=True,
                metadata={"playbook_id": playbook_id}
            )

        except Exception as e:
            self.logger.error(f"Error deleting playbook {playbook_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to delete playbook: {str(e)}",
                errors=["DELETE_ERROR"]
            )

    @audit_event(
        event_type="playbook.seeded",
        entity_type="playbook",
        extract_entity_id=lambda result: None,  # Bulk operation, no single entity
        extract_payload=lambda args, kwargs, result: result.data.get("summary"),
        extract_actor_id=lambda args, kwargs: kwargs.get("user_id")
    )
    async def seed_native_playbooks(
        self,
        account_id: UUID,
        user_id: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Seed native playbooks for an account (idempotent)

        Args:
            account_id: Account ID
            user_id: Seeding user

        Returns:
            ServiceResult with seeding summary
        """
        try:
            self.logger.info(f"Seeding native playbooks for account {account_id}")
            native_playbooks = self._get_native_playbook_definitions()

            created = []
            updated = []
            skipped = []

            for pb_data in native_playbooks:
                code = pb_data["code"]

                # Check if exists
                existing = await self._repo.get_by_code(code, account_id)

                if existing:
                    # Always update to ensure manifest is current (not just on version change)
                    existing.name = pb_data["name"]
                    existing.version = pb_data["version"]
                    existing.domain = pb_data["domain"]
                    existing.description = pb_data["description"]
                    existing.manifest = pb_data["manifest"]  # Always update manifest
                    existing.updated_by = user_id

                    # Update slug if not set (for migration support)
                    if not existing.slug:
                        existing.slug = pb_data.get("manifest", {}).get("navigation", {}).get("slug", code)
                        self.logger.info(f"Added slug '{existing.slug}' to existing playbook '{code}'")

                    updated.append({"code": code, "version": pb_data["version"]})
                    self.logger.info(f"Updated native playbook '{code}' (version {pb_data['version']}, manifest refreshed)")
                else:
                    # Create new
                    # Generate slug from code (default to code, can be customized in manifest)
                    slug = pb_data.get("manifest", {}).get("navigation", {}).get("slug", code)

                    playbook = Playbook(
                        account_id=account_id,
                        workspace_id=None,
                        department_id=None,
                        code=code,
                        slug=slug,
                        name=pb_data["name"],
                        version=pb_data["version"],
                        domain=pb_data["domain"],
                        description=pb_data["description"],
                        is_custom=False,
                        status="active",
                        manifest=pb_data["manifest"],
                        created_by=user_id,
                        updated_by=user_id
                    )
                    self.session.add(playbook)
                    created.append({"code": code, "version": pb_data["version"]})
                    self.logger.info(f"Created native playbook '{code}' version {pb_data['version']}")

            try:
                await self.session.flush()
            except Exception as flush_error:
                # Handle IntegrityError (duplicate key) gracefully
                # This can happen if playbook was created outside of seeding or in a race condition
                error_msg = str(flush_error)
                if "UniqueViolationError" in error_msg or "duplicate key" in error_msg:
                    self.logger.warning(
                        f"Integrity error during playbook seeding for account {account_id}. "
                        f"Playbooks may already exist. Rolling back and retrying with updates only. Error: {error_msg}"
                    )
                    await self.session.rollback()

                    # Retry by only updating existing playbooks
                    updated_retry = []
                    for pb_data in native_playbooks:
                        code = pb_data["code"]
                        existing = await self._repo.get_by_code(code, account_id)
                        if existing:
                            existing.name = pb_data["name"]
                            existing.version = pb_data["version"]
                            existing.domain = pb_data["domain"]
                            existing.description = pb_data["description"]
                            existing.manifest = pb_data["manifest"]
                            existing.updated_by = user_id
                            if not existing.slug:
                                existing.slug = pb_data.get("manifest", {}).get("navigation", {}).get("slug", code)
                            updated_retry.append({"code": code, "version": pb_data["version"]})

                    await self.session.flush()

                    self.logger.info(
                        f"Seeding recovered for account {account_id}: "
                        f"0 created, {len(updated_retry)} updated (retry), 0 skipped"
                    )

                    return ServiceResult.success_result(
                        message="Native playbooks updated (already existed)",
                        data={
                            "created": [],
                            "updated": updated_retry,
                            "skipped": [],
                            "summary": {
                                "created_count": 0,
                                "updated_count": len(updated_retry),
                                "skipped_count": 0,
                                "total": len(native_playbooks)
                            }
                        }
                    )
                else:
                    raise

            self.logger.info(
                f"Seeding completed for account {account_id}: "
                f"{len(created)} created, {len(updated)} updated, {len(skipped)} skipped"
            )

            return ServiceResult.success_result(
                message="Native playbooks seeded successfully",
                data={
                    "created": created,
                    "updated": updated,
                    "skipped": skipped,
                    "summary": {
                        "created_count": len(created),
                        "updated_count": len(updated),
                        "skipped_count": len(skipped),
                        "total": len(native_playbooks)
                    }
                }
            )

        except Exception as e:
            self.logger.error(f"Error seeding native playbooks for account {account_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to seed playbooks: {str(e)}",
                errors=["SEED_ERROR"]
            )

    def _get_native_playbook_definitions(self) -> List[Dict[str, Any]]:
        """Get native playbook definitions"""
        return [
            {
                "code": "capex-iq",  # Changed to match navigation structure
                "name": "CapEx Intelligence",
                "domain": "finance",
                "version": "1.0.0",
                "description": "AI-powered capital expenditure proposal management with intelligent approvals, cross-utilization, and budget tracking",
                "manifest": self._get_capex_manifest()
            },
            {
                "code": "knowledge-iq",
                "name": "Knowledge Assistant",
                "domain": "knowledge",
                "version": "1.0.0",
                "description": "AI-governed organizational knowledge base and document intelligence with semantic search, Q&A, and document management",
                "manifest": self._get_knowledge_manifest()
            }
        ]

    def _get_capex_manifest(self) -> Dict[str, Any]:
        """
        Get CapEx playbook manifest.

        Comprehensive configuration for CapExIQ playbook including:
        - Navigation structure
        - Workflow definitions
        - Business roles
        - Entities
        - Approval matrix config
        """
        return {
            # Navigation Configuration
            "navigation": {
                "route_base": "finance/capex",
                "icon": "trending-up",  # Changed from briefcase to match UI expectation
                "slug": "capex",
                "color": "#8B5CF6",  # Purple
                "tabs": [
                    {"id": "proposals", "label": "Proposals", "route": "proposals"},
                    {"id": "approvals", "label": "Approvals", "route": "approvals"},
                    {"id": "projects", "label": "Projects", "route": "projects"},
                    {"id": "aop", "label": "AOP Upload", "route": "aop"},
                    {"id": "cross-utilization", "label": "Cross-Utilization", "route": "cross-utilization"},
                    {"id": "configuration", "label": "Configuration", "type": "dropdown", "items": [
                        {"id": "approval-thresholds", "label": "Approval Thresholds", "route": "approval-thresholds"},
                        {"id": "approval-chains", "label": "Approval Chains", "route": "approval-chains"},
                        {"id": "business-roles", "label": "Business Roles", "route": "business-roles"},
                        {"id": "role-mappings", "label": "Role Assignments", "route": "role-mappings"}
                    ]}
                ]
            },

            # Workflow Definitions (references to workflow_definitions table)
            "workflows": [
                {
                    "code": "capex_standard_approval",
                    "name": "Standard Approval",
                    "version": "1.0.0",
                    "is_default": True,  # Python boolean
                    "triggers": ["proposal.submitted:budgeted:sufficient_budget"],
                    "description": "Standard multi-level approval for budgeted proposals with sufficient budget"
                },
                {
                    "code": "capex_internal_crossutil",
                    "name": "Internal Cross-Utilization",
                    "version": "1.0.0",
                    "triggers": ["proposal.submitted:budgeted:insufficient_budget:internal"],
                    "description": "Workflow for internal budget reallocation within same department"
                },
                {
                    "code": "capex_external_crossutil",
                    "name": "External Cross-Utilization",
                    "version": "1.0.0",
                    "triggers": ["proposal.submitted:budgeted:insufficient_budget:external", "proposal.submitted:unbudgeted"],
                    "description": "Workflow for external budget reallocation across departments"
                }
            ],

            # Business Roles (for approval routing)
            "business_roles": [
                {
                    "code": "HOD",
                    "name": "Head of Department",
                    "category": "approval",
                    "scope": "department",
                    "description": "Department head responsible for budget approvals"
                },
                {
                    "code": "GM",
                    "name": "General Manager",
                    "category": "approval",
                    "scope": "department",
                    "description": "Level 1 approver for CapEx proposals"
                },
                {
                    "code": "VP",
                    "name": "Vice President",
                    "category": "approval",
                    "scope": "workspace",
                    "description": "Level 2 approver for high-value proposals"
                },
                {
                    "code": "EVP",
                    "name": "Executive Vice President",
                    "category": "approval",
                    "scope": "workspace",
                    "description": "Level 3 approver for very high-value proposals"
                },
                {
                    "code": "DyCEO",
                    "name": "Deputy CEO",
                    "category": "approval",
                    "scope": "account",
                    "description": "Level 4 approver for critical proposals"
                },
                {
                    "code": "CEO",
                    "name": "Chief Executive Officer",
                    "category": "approval",
                    "scope": "account",
                    "description": "Final approver for highest-value proposals"
                },
                {
                    "code": "SPG",
                    "name": "Strategic Planning Group",
                    "category": "approval",
                    "scope": "account",
                    "description": "Approves cross-utilization requests"
                }
            ],

            # Entities managed by this playbook
            "entities": [
                "capex_proposal",
                "aop_project",
                "cross_utilization_request",
                "cross_utilization_allocation",
                "approval_threshold",
                "approval_matrix",
                "approval_chain",
                "approval_level"
            ],

            # Approval Matrix Configuration
            "approval_matrix": {
                "default_chain": "standard_3_tier",
                "thresholds": [
                    {"min": 0, "max": 500000, "chain": "gm_only"},
                    {"min": 500000, "max": 1000000, "chain": "gm_vp"},
                    {"min": 1000000, "max": 1500000, "chain": "gm_vp_evp"},
                    {"min": 1500000, "max": 2000000, "chain": "gm_vp_evp_dyceo"},
                    {"min": 2000000, "max": None, "chain": "full_chain"}  # Python None (not null)
                ]
            },

            # AI Agents Configuration
            "agents": [
                {
                    "id": "capex_assistant",
                    "name": "CapEx Assistant",
                    "model": "gpt-4",
                    "purpose": "Help users create and manage CapEx proposals",
                    "capabilities": [
                        "proposal_drafting",
                        "cost_breakdown_analysis",
                        "roi_calculation",
                        "budget_optimization"
                    ]
                }
            ],

            # Feature Flags
            "features": {
                "cross_utilization": True,  # Python booleans (capital T)
                "multi_year_planning": True,
                "ai_insights": True,
                "approval_matrix": True,
                "budget_tracking": True
            }
        }

    def _get_knowledge_manifest(self) -> Dict[str, Any]:
        """
        Get Knowledge Assistant playbook manifest.

        Configuration for KnowledgeIQ playbook including:
        - Navigation structure
        - Document management
        - Q&A capabilities
        - Search and retrieval
        """
        return {
            # Navigation Configuration
            "navigation": {
                "route_base": "knowledge",
                "icon": "book-open",
                "slug": "knowledge",
                "color": "#2563eb",  # Blue
                "tabs": [
                    {"id": "base", "label": "Knowledge Base", "route": "", "description": "View all documents"},
                    {"id": "upload", "label": "Upload", "route": "upload", "description": "Upload & manage documents"},
                    {"id": "ask", "label": "Ask", "route": "ask", "description": "Ask questions"}
                ]
            },

            # Workflow Definitions
            "workflows": [
                {
                    "code": "document_ingestion",
                    "name": "Document Ingestion",
                    "version": "1.0.0",
                    "is_default": True,
                    "triggers": ["document.uploaded"],
                    "description": "Process uploaded documents through chunking, embedding, and vector storage"
                },
                {
                    "code": "document_review",
                    "name": "Document Review",
                    "version": "1.0.0",
                    "triggers": ["document.ingested"],
                    "description": "Review and approve documents for publication"
                }
            ],

            # Business Roles (for document management)
            "business_roles": [
                {
                    "code": "KNOWLEDGE_ADMIN",
                    "name": "Knowledge Administrator",
                    "category": "management",
                    "scope": "workspace",
                    "description": "Manages knowledge base content and settings"
                },
                {
                    "code": "KNOWLEDGE_EDITOR",
                    "name": "Knowledge Editor",
                    "category": "content",
                    "scope": "workspace",
                    "description": "Reviews and approves documents"
                },
                {
                    "code": "KNOWLEDGE_USER",
                    "name": "Knowledge User",
                    "category": "user",
                    "scope": "workspace",
                    "description": "Can search and ask questions from knowledge base"
                }
            ],

            # Entities managed by this playbook
            "entities": [
                "knowledge_item",
                "knowledge_chunk",
                "knowledge_citation",
                "document_review",
                "document_tag",
                "document_topic"
            ],

            # AI Agents Configuration
            "agents": [
                {
                    "id": "knowledge_assistant",
                    "name": "Knowledge Assistant",
                    "model": "gpt-4",
                    "purpose": "Help users find information and answer questions from the knowledge base",
                    "capabilities": [
                        "semantic_search",
                        "question_answering",
                        "document_summarization",
                        "citation_generation",
                        "knowledge_discovery"
                    ]
                }
            ],

            # Feature Flags
            "features": {
                "document_upload": True,
                "semantic_search": True,
                "question_answering": True,
                "document_review": True,
                "citation_tracking": True,
                "knowledge_graph": True
            }
        }
