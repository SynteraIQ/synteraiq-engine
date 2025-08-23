"""
Retention policies for audit logs and soft-deleted records.

Configures how long to keep various types of data for compliance and performance.
"""

from __future__ import annotations
from dataclasses import dataclass
from datetime import timedelta
from typing import Dict, Optional
from enum import Enum


class RetentionPriority(str, Enum):
    """Priority levels for retention."""
    CRITICAL = "CRITICAL"  # Never delete (financial, legal)
    HIGH = "HIGH"          # Keep for years (audit, compliance)
    MEDIUM = "MEDIUM"      # Keep for months (operational)
    LOW = "LOW"            # Keep for weeks (debug, temporary)


@dataclass
class RetentionPolicy:
    """
    Defines retention policy for a specific entity or action type.
    
    Attributes:
        duration: How long to keep the data
        priority: Importance level
        archive_after: When to move to cold storage (optional)
        compress_after: When to compress data (optional)
        description: Human-readable description
    """
    duration: timedelta
    priority: RetentionPriority
    archive_after: Optional[timedelta] = None
    compress_after: Optional[timedelta] = None
    description: str = ""


class RetentionPolicies:
    """
    Central configuration for all retention policies.
    
    This class defines how long different types of data should be retained
    based on compliance requirements and business needs.
    """
    
    # ========== AUDIT LOG RETENTION ==========
    
    AUDIT_POLICIES: Dict[str, RetentionPolicy] = {
        # Critical actions - keep forever or very long
        "CREATE": RetentionPolicy(
            duration=timedelta(days=365 * 7),  # 7 years
            priority=RetentionPriority.CRITICAL,
            archive_after=timedelta(days=365 * 2),  # Archive after 2 years
            description="Account/User creation must be kept for compliance"
        ),
        
        "DELETE": RetentionPolicy(
            duration=timedelta(days=365 * 7),  # 7 years
            priority=RetentionPriority.CRITICAL,
            archive_after=timedelta(days=365 * 2),
            description="Deletion records required for audit trail"
        ),
        
        "RESTORE": RetentionPolicy(
            duration=timedelta(days=365 * 7),  # 7 years
            priority=RetentionPriority.CRITICAL,
            archive_after=timedelta(days=365 * 2),
            description="Restoration events for compliance"
        ),
        
        # High priority - keep for years
        "UPDATE": RetentionPolicy(
            duration=timedelta(days=365 * 3),  # 3 years
            priority=RetentionPriority.HIGH,
            archive_after=timedelta(days=365),  # Archive after 1 year
            compress_after=timedelta(days=180),  # Compress after 6 months
            description="Update history for audit purposes"
        ),
        
        "APPROVE": RetentionPolicy(
            duration=timedelta(days=365 * 5),  # 5 years
            priority=RetentionPriority.CRITICAL,
            archive_after=timedelta(days=365 * 2),
            description="Approval records for financial compliance"
        ),
        
        "REJECT": RetentionPolicy(
            duration=timedelta(days=365 * 5),  # 5 years
            priority=RetentionPriority.CRITICAL,
            archive_after=timedelta(days=365 * 2),
            description="Rejection records for audit"
        ),
        
        # Medium priority - keep for months
        "SUBMIT": RetentionPolicy(
            duration=timedelta(days=365),  # 1 year
            priority=RetentionPriority.MEDIUM,
            compress_after=timedelta(days=90),
            description="Submission records"
        ),
        
        "ARCHIVE": RetentionPolicy(
            duration=timedelta(days=365 * 2),  # 2 years
            priority=RetentionPriority.MEDIUM,
            compress_after=timedelta(days=180),
            description="Archive operation records"
        ),
    }
    
    # ========== ENTITY-SPECIFIC AUDIT RETENTION ==========
    
    ENTITY_AUDIT_POLICIES: Dict[str, RetentionPolicy] = {
        "Account": RetentionPolicy(
            duration=timedelta(days=365 * 7),  # 7 years
            priority=RetentionPriority.CRITICAL,
            archive_after=timedelta(days=365 * 2),
            description="Account audit logs for compliance"
        ),
        
        "User": RetentionPolicy(
            duration=timedelta(days=365 * 5),  # 5 years
            priority=RetentionPriority.HIGH,
            archive_after=timedelta(days=365 * 2),
            description="User audit logs for security"
        ),
        
        "Workspace": RetentionPolicy(
            duration=timedelta(days=365 * 3),  # 3 years
            priority=RetentionPriority.HIGH,
            archive_after=timedelta(days=365),
            description="Workspace audit logs"
        ),
        
        "CapExProposal": RetentionPolicy(
            duration=timedelta(days=365 * 10),  # 10 years
            priority=RetentionPriority.CRITICAL,
            archive_after=timedelta(days=365 * 3),
            description="Financial proposals require long retention"
        ),
        
        "WorkflowRun": RetentionPolicy(
            duration=timedelta(days=365 * 5),  # 5 years
            priority=RetentionPriority.HIGH,
            archive_after=timedelta(days=365 * 2),
            description="Workflow execution history"
        ),
    }
    
    # ========== SOFT DELETE RETENTION ==========
    
    SOFT_DELETE_POLICIES: Dict[str, RetentionPolicy] = {
        "Account": RetentionPolicy(
            duration=timedelta(days=365),  # 1 year
            priority=RetentionPriority.HIGH,
            description="Keep deleted accounts for 1 year before permanent deletion"
        ),
        
        "User": RetentionPolicy(
            duration=timedelta(days=180),  # 6 months
            priority=RetentionPriority.MEDIUM,
            description="Keep deleted users for 6 months"
        ),
        
        "Workspace": RetentionPolicy(
            duration=timedelta(days=90),  # 3 months
            priority=RetentionPriority.MEDIUM,
            description="Keep deleted workspaces for 3 months"
        ),
        
        "CapExProposal": RetentionPolicy(
            duration=timedelta(days=365 * 2),  # 2 years
            priority=RetentionPriority.HIGH,
            description="Keep deleted proposals for 2 years"
        ),
        
        # Default policy for entities not explicitly configured
        "DEFAULT": RetentionPolicy(
            duration=timedelta(days=90),  # 3 months
            priority=RetentionPriority.LOW,
            description="Default retention for soft-deleted records"
        ),
    }
    
    @classmethod
    def get_audit_retention(cls, action: str, entity_type: Optional[str] = None) -> RetentionPolicy:
        """
        Get retention policy for audit logs.
        
        Args:
            action: The audit action (CREATE, UPDATE, DELETE, etc.)
            entity_type: Optional entity type for specific policies
            
        Returns:
            Retention policy for the audit log
        """
        # Check entity-specific policy first
        if entity_type and entity_type in cls.ENTITY_AUDIT_POLICIES:
            return cls.ENTITY_AUDIT_POLICIES[entity_type]
        
        # Fall back to action-based policy
        if action in cls.AUDIT_POLICIES:
            return cls.AUDIT_POLICIES[action]
        
        # Default audit retention
        return RetentionPolicy(
            duration=timedelta(days=365),  # 1 year default
            priority=RetentionPriority.MEDIUM,
            description="Default audit retention"
        )
    
    @classmethod
    def get_soft_delete_retention(cls, entity_type: str) -> RetentionPolicy:
        """
        Get retention policy for soft-deleted records.
        
        Args:
            entity_type: The type of entity
            
        Returns:
            Retention policy for the soft-deleted record
        """
        if entity_type in cls.SOFT_DELETE_POLICIES:
            return cls.SOFT_DELETE_POLICIES[entity_type]
        
        return cls.SOFT_DELETE_POLICIES["DEFAULT"]
    
    @classmethod
    def should_archive(cls, policy: RetentionPolicy, age: timedelta) -> bool:
        """Check if data should be archived based on age."""
        if policy.archive_after:
            return age >= policy.archive_after
        return False
    
    @classmethod
    def should_compress(cls, policy: RetentionPolicy, age: timedelta) -> bool:
        """Check if data should be compressed based on age."""
        if policy.compress_after:
            return age >= policy.compress_after
        return False
    
    @classmethod
    def should_delete(cls, policy: RetentionPolicy, age: timedelta) -> bool:
        """Check if data should be deleted based on age."""
        return age >= policy.duration
    
    @classmethod
    def get_compliance_summary(cls) -> Dict[str, Dict]:
        """
        Get a summary of all retention policies for documentation.
        
        Returns:
            Dictionary with policy summaries
        """
        summary = {
            "audit_logs": {},
            "entity_audit": {},
            "soft_delete": {}
        }
        
        for action, policy in cls.AUDIT_POLICIES.items():
            summary["audit_logs"][action] = {
                "retention_days": policy.duration.days,
                "priority": policy.priority.value,
                "description": policy.description
            }
        
        for entity, policy in cls.ENTITY_AUDIT_POLICIES.items():
            summary["entity_audit"][entity] = {
                "retention_days": policy.duration.days,
                "priority": policy.priority.value,
                "description": policy.description
            }
        
        for entity, policy in cls.SOFT_DELETE_POLICIES.items():
            summary["soft_delete"][entity] = {
                "retention_days": policy.duration.days,
                "priority": policy.priority.value,
                "description": policy.description
            }
        
        return summary


# ========== CONFIGURATION OVERRIDES ==========

class RetentionConfig:
    """
    Runtime configuration for retention policies.
    Can be overridden via environment variables or config files.
    """
    
    # Enable/disable automatic cleanup
    ENABLE_AUTO_CLEANUP = True
    
    # Run cleanup job frequency
    CLEANUP_INTERVAL_HOURS = 24  # Daily
    
    # Batch size for cleanup operations
    CLEANUP_BATCH_SIZE = 1000
    
    # Maximum records to process per cleanup run
    CLEANUP_MAX_RECORDS = 10000
    
    # Archive storage configuration
    ARCHIVE_ENABLED = False
    ARCHIVE_STORAGE = "s3"  # s3, azure, gcs
    ARCHIVE_BUCKET = "synteraiq-archive"
    
    # Compression settings
    COMPRESSION_ENABLED = True
    COMPRESSION_ALGORITHM = "gzip"  # gzip, bzip2, lz4
    
    @classmethod
    def from_env(cls):
        """Load configuration from environment variables."""
        import os
        
        cls.ENABLE_AUTO_CLEANUP = os.getenv("RETENTION_AUTO_CLEANUP", "true").lower() == "true"
        cls.CLEANUP_INTERVAL_HOURS = int(os.getenv("RETENTION_CLEANUP_HOURS", "24"))
        cls.CLEANUP_BATCH_SIZE = int(os.getenv("RETENTION_BATCH_SIZE", "1000"))
        cls.CLEANUP_MAX_RECORDS = int(os.getenv("RETENTION_MAX_RECORDS", "10000"))
        
        cls.ARCHIVE_ENABLED = os.getenv("RETENTION_ARCHIVE_ENABLED", "false").lower() == "true"
        cls.ARCHIVE_STORAGE = os.getenv("RETENTION_ARCHIVE_STORAGE", "s3")
        cls.ARCHIVE_BUCKET = os.getenv("RETENTION_ARCHIVE_BUCKET", "synteraiq-archive")
        
        cls.COMPRESSION_ENABLED = os.getenv("RETENTION_COMPRESSION", "true").lower() == "true"
        cls.COMPRESSION_ALGORITHM = os.getenv("RETENTION_COMPRESSION_ALGO", "gzip")
        
        return cls