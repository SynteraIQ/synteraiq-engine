import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from api.entities.integrations.assistant import Assistant, AssistantType
from api.entities.integrations.conversation import (
    Conversation,
    ConversationStatus,
    MessageRole,
)
from api.schemas.integrations.assistant import (
    AssistantCreate,
    AssistantResponse,
    AssistantUpdate,
)


class AssistantService:
    """Service class for assistant management operations"""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create_assistant(
        self, assistant_data: AssistantCreate, created_by: Optional[UUID] = None
    ) -> Assistant:
        """Create a new assistant"""
        # Check if assistant with same slug already exists in the organization
        existing_assistant = (
            self.db.query(Assistant)
            .filter(
                and_(
                    Assistant.account_id == assistant_data.account_id,
                    Assistant.organization_id == assistant_data.organization_id,
                    Assistant.slug == assistant_data.slug,
                )
            )
            .first()
        )

        if existing_assistant:
            raise ValueError(
                f"Assistant with slug '{assistant_data.slug}' already exists in this organization"
            )  # Create new assistant
        db_assistant = Assistant(
            id=uuid.uuid4(),
            account_id=assistant_data.account_id,
            organization_id=assistant_data.organization_id,
            name=assistant_data.name,
            slug=assistant_data.slug,
            description=assistant_data.description,
            assistant_type=assistant_data.assistant_type,
            domain=assistant_data.domain,
            is_active=assistant_data.is_active,
            model_config=assistant_data.model_config,
            prompt_templates=assistant_data.prompt_templates,
            tools_config=assistant_data.tools_config,
            conversation_memory=assistant_data.conversation_memory,
            max_context_length=assistant_data.max_context_length,
            response_format=assistant_data.response_format,
            form_schema=assistant_data.form_schema,
            form_ui_config=assistant_data.form_ui_config,
            default_workflow_id=assistant_data.default_workflow_id,
            created_by=created_by,
        )

        self.db.add(db_assistant)
        self.db.commit()
        self.db.refresh(db_assistant)

        return db_assistant

    def get_assistant_by_id(
        self, assistant_id: UUID, account_id: UUID, organization_id: UUID
    ) -> Optional[Assistant]:
        """Get assistant by ID within account and organization scope"""
        return (
            self.db.query(Assistant)
            .filter(
                and_(
                    Assistant.id == assistant_id,
                    Assistant.account_id == account_id,
                    Assistant.organization_id == organization_id,
                )
            )
            .first()
        )

    def get_assistant_by_slug(
        self, slug: str, account_id: UUID, organization_id: UUID
    ) -> Optional[Assistant]:
        """Get assistant by slug within account and organization scope"""
        return (
            self.db.query(Assistant)
            .filter(
                and_(
                    Assistant.slug == slug,
                    Assistant.account_id == account_id,
                    Assistant.organization_id == organization_id,
                )
            )
            .first()
        )

    def get_assistants(
        self,
        account_id: UUID,
        organization_id: UUID,
        domain: Optional[str] = None,
        is_active: Optional[bool] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[Assistant]:
        """Get assistants with optional filtering and pagination"""
        query = self.db.query(Assistant).filter(
            and_(
                Assistant.account_id == account_id,
                Assistant.organization_id == organization_id,
            )
        )  # Apply domain filter
        if domain:
            query = query.filter(
                Assistant.domain == domain.lower()
            )  # Apply active status filter
        if is_active is not None:
            query = query.filter(Assistant.is_active == is_active)  # Apply pagination
        query = query.offset(skip).limit(limit)

        return query.all()

    def get_assistants_by_domain(
        self, account_id: UUID, organization_id: UUID, domain: str
    ) -> List[Assistant]:
        """Get all assistants for a specific domain"""
        return (
            self.db.query(Assistant)
            .filter(
                and_(
                    Assistant.account_id == account_id,
                    Assistant.organization_id == organization_id,
                    Assistant.domain == domain.lower(),
                    Assistant.is_active == True,
                )
            )
            .all()
        )

    def update_assistant(
        self,
        assistant_id: UUID,
        account_id: UUID,
        organization_id: UUID,
        assistant_data: AssistantUpdate,
        updated_by: Optional[UUID] = None,
    ) -> Optional[Assistant]:
        """Update an existing assistant"""
        db_assistant = self.get_assistant_by_id(
            assistant_id, account_id, organization_id
        )

        if not db_assistant:
            return None  # Check for unique constraints if updating slug
        if assistant_data.slug and assistant_data.slug != db_assistant.slug:
            existing_slug = (
                self.db.query(Assistant)
                .filter(
                    and_(
                        Assistant.slug == assistant_data.slug,
                        Assistant.account_id == account_id,
                        Assistant.organization_id == organization_id,
                        Assistant.id != assistant_id,
                    )
                )
                .first()
            )
            if existing_slug:
                raise ValueError(
                    f"Assistant with slug '{assistant_data.slug}' already exists in this organization"
                )  # Update fields
        update_data = assistant_data.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(db_assistant, field, value)  # Update timestamp
        db_assistant.updated_at = datetime.utcnow()

        self.db.commit()
        self.db.refresh(db_assistant)

        return db_assistant

    def delete_assistant(
        self, assistant_id: UUID, account_id: UUID, organization_id: UUID
    ) -> bool:
        """Delete an assistant (soft delete by setting is_active to False)"""
        db_assistant = self.get_assistant_by_id(
            assistant_id, account_id, organization_id
        )

        if not db_assistant:
            return False

        db_assistant.is_active = False
        db_assistant.updated_at = datetime.utcnow()

        self.db.commit()
        return True

    def activate_assistant(
        self, assistant_id: UUID, account_id: UUID, organization_id: UUID
    ) -> Optional[Assistant]:
        """Activate an assistant"""
        db_assistant = self.get_assistant_by_id(
            assistant_id, account_id, organization_id
        )

        if not db_assistant:
            return None

        db_assistant.is_active = True
        db_assistant.updated_at = datetime.utcnow()

        self.db.commit()
        self.db.refresh(db_assistant)

        return db_assistant

    def get_assistant_stats(
        self, account_id: UUID, organization_id: UUID
    ) -> Dict[str, Any]:
        """Get assistant statistics for the organization"""
        total_assistants = (
            self.db.query(Assistant)
            .filter(
                and_(
                    Assistant.account_id == account_id,
                    Assistant.organization_id == organization_id,
                )
            )
            .count()
        )

        active_assistants = (
            self.db.query(Assistant)
            .filter(
                and_(
                    Assistant.account_id == account_id,
                    Assistant.organization_id == organization_id,
                    Assistant.is_active == True,
                )
            )
            .count()
        )  # Count by domain
        domain_counts = {}
        assistants = (
            self.db.query(Assistant)
            .filter(
                and_(
                    Assistant.account_id == account_id,
                    Assistant.organization_id == organization_id,
                )
            )
            .all()
        )

        for assistant in assistants:
            domain = assistant.domain
            domain_counts[domain] = domain_counts.get(domain, 0) + 1

        return {
            "account_id": account_id,
            "organization_id": organization_id,
            "total_assistants": total_assistants,
            "active_assistants": active_assistants,
            "inactive_assistants": total_assistants - active_assistants,
            "domain_counts": domain_counts,
        }

    # Conversation Management
    def start_conversation(
        self,
        assistant_id: UUID,
        user_id: UUID,
        account_id: UUID,
        organization_id: UUID,
        session_id: Optional[str] = None,
    ) -> Conversation:
        """Start a new conversation with an assistant"""
        # Validate assistant exists and is active
        assistant = self.get_assistant_by_id(assistant_id, account_id, organization_id)
        if not assistant or not assistant.is_active:
            raise ValueError(
                "Assistant not found or not active"
            )  # Generate session ID if not provided
        if not session_id:
            session_id = f"session_{uuid.uuid4().hex[:8]}"  # Create conversation
        conversation = Conversation(
            id=uuid.uuid4(),
            account_id=account_id,
            organization_id=organization_id,
            assistant_id=assistant_id,
            user_id=user_id,
            session_id=session_id,
            messages=[],
            status=ConversationStatus.ACTIVE,
        )

        self.db.add(conversation)
        self.db.commit()
        self.db.refresh(conversation)

        return conversation

    def add_message(
        self,
        conversation_id: UUID,
        role: MessageRole,
        content: str,
        content_type: str = "text",
        metadata: Optional[dict] = None,
    ) -> dict:
        """Add a message to a conversation"""
        conversation = (
            self.db.query(Conversation)
            .filter(Conversation.id == conversation_id)
            .first()
        )
        if not conversation:
            raise ValueError("Conversation not found")  # Create message object
        message = {
            "id": str(uuid.uuid4()),
            "role": role.value,
            "content": content,
            "content_type": content_type,
            "metadata": metadata or {},
            "created_at": datetime.utcnow().isoformat(),
        }  # Add to conversation messages
        conversation.messages.append(message)
        conversation.last_activity_at = datetime.utcnow()

        self.db.commit()
        self.db.refresh(conversation)

        return message

    def get_conversation(
        self, conversation_id: UUID, account_id: UUID, organization_id: UUID
    ) -> Optional[Conversation]:
        """Get conversation by ID within account and organization scope"""
        return (
            self.db.query(Conversation)
            .filter(
                and_(
                    Conversation.id == conversation_id,
                    Conversation.account_id == account_id,
                    Conversation.organization_id == organization_id,
                )
            )
            .first()
        )

    def get_user_conversations(
        self,
        user_id: UUID,
        account_id: UUID,
        organization_id: UUID,
        assistant_id: Optional[UUID] = None,
        status: Optional[ConversationStatus] = None,
        skip: int = 0,
        limit: int = 50,
    ) -> List[Conversation]:
        """Get conversations for a user"""
        query = self.db.query(Conversation).filter(
            and_(
                Conversation.user_id == user_id,
                Conversation.account_id == account_id,
                Conversation.organization_id == organization_id,
            )
        )

        if assistant_id:
            query = query.filter(Conversation.assistant_id == assistant_id)

        if status:
            query = query.filter(Conversation.status == status)

        query = query.order_by(Conversation.last_activity_at.desc())
        query = query.offset(skip).limit(limit)

        return query.all()

    def complete_conversation(
        self, conversation_id: UUID, account_id: UUID, organization_id: UUID
    ) -> bool:
        """Mark a conversation as completed"""
        conversation = self.get_conversation(
            conversation_id, account_id, organization_id
        )
        if not conversation:
            return False

        conversation.status = ConversationStatus.COMPLETED
        conversation.completed_at = datetime.utcnow()

        self.db.commit()
        return True

    def search_assistants(
        self, account_id: UUID, organization_id: UUID, search_term: str, limit: int = 50
    ) -> List[Assistant]:
        """Search assistants by name, description, or slug"""
        search_filter = or_(
            Assistant.name.ilike(f"%{search_term}%"),
            Assistant.description.ilike(f"%{search_term}%"),
            Assistant.slug.ilike(f"%{search_term}%"),
        )

        return (
            self.db.query(Assistant)
            .filter(
                and_(
                    Assistant.account_id == account_id,
                    Assistant.organization_id == organization_id,
                    search_filter,
                )
            )
            .limit(limit)
            .all()
        )
