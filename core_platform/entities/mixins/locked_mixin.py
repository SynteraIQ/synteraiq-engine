"""
Locked Entity Mixin

Provides locking functionality for entities that need to prevent modifications
during certain states (e.g., during approval workflows).
"""

from datetime import datetime
from typing import Any, Optional
from sqlalchemy import Column, Boolean, DateTime, String, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import validates


class LockedMixin:
    """
    Mixin for entities that can be locked to prevent modifications.
    
    Use cases:
    - Documents under approval
    - Finalized records
    - Entities in workflow processing
    
    Provides:
    - is_locked flag
    - Lock tracking (who, when, why)
    - Validation to prevent changes when locked
    """
    
    # Locking fields
    is_locked = Column(
        Boolean,
        nullable=False,
        default=False,
        comment="Whether entity is locked for editing"
    )
    
    locked_at = Column(
        DateTime,
        nullable=True,
        comment="Timestamp when entity was locked"
    )
    
    locked_by = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        comment="User who locked the entity"
    )
    
    lock_reason = Column(
        String(100),
        nullable=True,
        comment="Reason for locking"
    )
    
    lock_timeout = Column(
        DateTime,
        nullable=True,
        comment="Auto-recovery timeout - unlock if exceeded and workflow hasn't started"
    )
    
    def lock(self, user_id: UUID, reason: str = "manual_lock") -> None:
        """
        Lock the entity to prevent modifications.
        
        Args:
            user_id: ID of user performing the lock
            reason: Reason for locking
        """
        if self.is_locked:
            raise ValueError(f"Entity is already locked since {self.locked_at}")
        
        self.is_locked = True
        self.locked_at = datetime.utcnow()
        self.locked_by = user_id
        self.lock_reason = reason
    
    def unlock(self, user_id: UUID, force: bool = False) -> None:
        """
        Unlock the entity to allow modifications.
        
        Args:
            user_id: ID of user performing the unlock
            force: Force unlock even if locked by different user
        """
        if not self.is_locked:
            raise ValueError("Entity is not locked")
        
        if not force and self.locked_by != user_id:
            raise ValueError("Only the user who locked can unlock (or use force=True)")
        
        self.is_locked = False
        self.locked_at = None
        self.locked_by = None
        self.lock_reason = None
    
    def check_locked(self) -> None:
        """
        Check if entity is locked and raise exception if it is.
        Call this in validators to prevent modifications.
        """
        if self.is_locked:
            raise ValueError(f"Cannot modify locked entity (locked since {self.locked_at} for {self.lock_reason})")
    
    @validates('*')
    def validate_not_locked(self, key, value) -> Any:
        """
        Generic validator to prevent any field changes when locked.
        
        Note: Override this in your entity if you want to allow
        certain fields to be modified even when locked.
        """
        # Skip validation for lock-related fields themselves
        if key in ['is_locked', 'locked_at', 'locked_by', 'lock_reason', 'lock_timeout']:
            return value
        
        # Check if we're locked and prevent changes
        if hasattr(self, 'is_locked') and self.is_locked:
            # Allow certain fields to be updated even when locked
            # (override this list in your entity)
            allowed_when_locked = getattr(self, '__allowed_when_locked__', [])
            if key not in allowed_when_locked:
                raise ValueError(f"Cannot modify {key} - entity is locked")
        
        return value