from __future__ import annotations
from sqlalchemy import Column, String, ForeignKey, Index, UniqueConstraint, DateTime, CheckConstraint, text
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID, JSONB
from core_platform.entities.base import BaseEntity, Base


class AccountMembership(BaseEntity):
    __tablename__ = "account_memberships"

    account_id = Column(UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)
    user_id    = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"),    nullable=False)

    # Per-account identity knobs (scoped to the account)
    username   = Column(String(100), nullable=True)   # optional; account-scoped
    display_name_override = Column(String(255), nullable=True)

    role_hint = Column(String(64))  # optional display-only hint
    status    = Column(String(32), nullable=False, server_default=text("'ACTIVE'"))
    meta      = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))

    __table_args__ = (
        UniqueConstraint("account_id", "user_id", name="uq_account_memberships_account_user"),
        # Case-insensitive per-account username uniqueness (only when username is not null)
        Index("ux_account_memberships_account_lower_username",
              "account_id", text("lower(username)"), unique=True,
              postgresql_where=text("username IS NOT NULL")),
        Index("ix_account_memberships_account_id", "account_id"),
        Index("ix_account_memberships_user_id", "user_id"),
        Index("ix_account_memberships_status", "status"),
        CheckConstraint("status in ('ACTIVE','INVITED','SUSPENDED')", name="ck_account_memberships_status_known"),
    )

    account = relationship("Account", back_populates="memberships")
    user    = relationship("User", back_populates="account_memberships")

class WorkspaceMembership(Base):
    __tablename__ = "workspace_memberships"

    # Composite PK (pure association table)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True)
    user_id      = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"),      primary_key=True)

    # Timestamps & audit (explicit here since no BaseEntity)
    created_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)
    joined_at  = Column(DateTime(timezone=True), server_default=text("now()"), nullable=False)

    created_by = Column(UUID(as_uuid=True), nullable=True, index=True,
                        comment="User ID who created this record (no FK constraint)")
    updated_by = Column(UUID(as_uuid=True), nullable=True, index=True,
                        comment="User ID who updated this record (no FK constraint)")

    status = Column(String(32), nullable=False, server_default=text("'ACTIVE'"))
    meta   = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))

    __table_args__ = (
        Index("ix_ws_memberships_workspace_id", "workspace_id"),
        Index("ix_ws_memberships_user_id", "user_id"),
        Index("ix_ws_memberships_status", "status"),
    )

    workspace = relationship("Workspace", back_populates="memberships")
    user      = relationship("User", back_populates="workspace_memberships")
