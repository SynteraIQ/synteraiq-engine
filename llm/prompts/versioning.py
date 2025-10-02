"""
Version Control for Prompts

Manages prompt versions with history tracking and rollback capabilities.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
import json
import hashlib
import difflib


@dataclass
class PromptVersion:
    """Single version of a prompt"""
    version_id: str
    version_number: str  # Semantic versioning: major.minor.patch
    content: str
    system_prompt: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.utcnow)
    created_by: Optional[str] = None
    change_notes: Optional[str] = None
    parent_version: Optional[str] = None
    
    # Performance metrics
    usage_count: int = 0
    success_rate: float = 0.0
    avg_latency_ms: float = 0.0
    avg_tokens: int = 0
    
    # Validation
    is_validated: bool = False
    validation_notes: Optional[str] = None
    
    def __post_init__(self):
        """Generate version ID if not provided"""
        if not self.version_id:
            content_hash = hashlib.md5(
                f"{self.content}:{self.system_prompt}:{self.version_number}".encode()
            ).hexdigest()[:12]
            self.version_id = f"v_{content_hash}"
    
    def get_diff(self, other: "PromptVersion") -> str:
        """Get diff between this version and another"""
        diff = difflib.unified_diff(
            other.content.splitlines(keepends=True),
            self.content.splitlines(keepends=True),
            fromfile=f"Version {other.version_number}",
            tofile=f"Version {self.version_number}",
            n=3
        )
        return "".join(diff)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "version_id": self.version_id,
            "version_number": self.version_number,
            "content": self.content,
            "system_prompt": self.system_prompt,
            "metadata": self.metadata,
            "created_at": self.created_at.isoformat(),
            "created_by": self.created_by,
            "change_notes": self.change_notes,
            "parent_version": self.parent_version,
            "usage_count": self.usage_count,
            "success_rate": self.success_rate,
            "avg_latency_ms": self.avg_latency_ms,
            "avg_tokens": self.avg_tokens,
            "is_validated": self.is_validated,
            "validation_notes": self.validation_notes
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PromptVersion":
        """Create from dictionary"""
        return cls(
            version_id=data["version_id"],
            version_number=data["version_number"],
            content=data["content"],
            system_prompt=data.get("system_prompt"),
            metadata=data.get("metadata", {}),
            created_at=datetime.fromisoformat(data["created_at"]),
            created_by=data.get("created_by"),
            change_notes=data.get("change_notes"),
            parent_version=data.get("parent_version"),
            usage_count=data.get("usage_count", 0),
            success_rate=data.get("success_rate", 0.0),
            avg_latency_ms=data.get("avg_latency_ms", 0.0),
            avg_tokens=data.get("avg_tokens", 0),
            is_validated=data.get("is_validated", False),
            validation_notes=data.get("validation_notes")
        )


@dataclass
class VersionHistory:
    """Version history for a prompt template"""
    template_name: str
    versions: List[PromptVersion] = field(default_factory=list)
    current_version: Optional[str] = None
    
    def add_version(
        self,
        content: str,
        version_number: Optional[str] = None,
        **kwargs
    ) -> PromptVersion:
        """Add a new version"""
        # Auto-generate version number if not provided
        if not version_number:
            version_number = self._next_version_number()
        
        # Set parent version
        parent = self.current_version
        
        # Create new version
        version = PromptVersion(
            version_id="",  # Auto-generated
            version_number=version_number,
            content=content,
            parent_version=parent,
            **kwargs
        )
        
        self.versions.append(version)
        self.current_version = version.version_id
        
        return version
    
    def _next_version_number(self) -> str:
        """Generate next version number"""
        if not self.versions:
            return "1.0.0"
        
        # Get latest version
        latest = max(self.versions, key=lambda v: v.created_at)
        parts = latest.version_number.split(".")
        
        # Increment patch version
        if len(parts) == 3:
            major, minor, patch = parts
            return f"{major}.{minor}.{int(patch) + 1}"
        
        return "1.0.0"
    
    def get_version(self, version_id: str) -> Optional[PromptVersion]:
        """Get specific version"""
        for version in self.versions:
            if version.version_id == version_id:
                return version
        return None
    
    def get_current(self) -> Optional[PromptVersion]:
        """Get current version"""
        if self.current_version:
            return self.get_version(self.current_version)
        return None
    
    def rollback(self, version_id: str) -> bool:
        """Rollback to specific version"""
        if self.get_version(version_id):
            self.current_version = version_id
            return True
        return False
    
    def get_timeline(self) -> List[Tuple[str, datetime, str]]:
        """Get version timeline"""
        timeline = []
        for version in sorted(self.versions, key=lambda v: v.created_at):
            timeline.append((
                version.version_number,
                version.created_at,
                version.change_notes or "No notes"
            ))
        return timeline
    
    def compare_versions(
        self,
        version1_id: str,
        version2_id: str
    ) -> Optional[str]:
        """Compare two versions"""
        v1 = self.get_version(version1_id)
        v2 = self.get_version(version2_id)
        
        if v1 and v2:
            return v1.get_diff(v2)
        return None
    
    def prune_old_versions(self, keep_count: int = 10):
        """Remove old versions, keeping the most recent ones"""
        if len(self.versions) <= keep_count:
            return
        
        # Sort by creation date
        sorted_versions = sorted(self.versions, key=lambda v: v.created_at, reverse=True)
        
        # Keep the most recent versions
        self.versions = sorted_versions[:keep_count]
        
        # Update current version if it was pruned
        if self.current_version not in [v.version_id for v in self.versions]:
            self.current_version = self.versions[0].version_id if self.versions else None
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get version statistics"""
        if not self.versions:
            return {}
        
        total_usage = sum(v.usage_count for v in self.versions)
        avg_success = sum(v.success_rate * v.usage_count for v in self.versions) / max(total_usage, 1)
        
        return {
            "total_versions": len(self.versions),
            "total_usage": total_usage,
            "average_success_rate": avg_success,
            "most_used_version": max(self.versions, key=lambda v: v.usage_count).version_number if self.versions else None,
            "best_performing_version": max(self.versions, key=lambda v: v.success_rate).version_number if self.versions else None,
            "current_version": self.get_current().version_number if self.get_current() else None
        }


class VersionManager:
    """
    Manages versions for all prompt templates
    """
    
    def __init__(self):
        self.histories: Dict[str, VersionHistory] = {}
    
    def create_history(self, template_name: str) -> VersionHistory:
        """Create version history for a template"""
        if template_name not in self.histories:
            self.histories[template_name] = VersionHistory(template_name)
        return self.histories[template_name]
    
    def add_version(
        self,
        template_name: str,
        content: str,
        **kwargs
    ) -> PromptVersion:
        """Add a version to a template"""
        history = self.create_history(template_name)
        return history.add_version(content, **kwargs)
    
    def get_current_version(self, template_name: str) -> Optional[PromptVersion]:
        """Get current version of a template"""
        if template_name in self.histories:
            return self.histories[template_name].get_current()
        return None
    
    def rollback(self, template_name: str, version_id: str) -> bool:
        """Rollback template to specific version"""
        if template_name in self.histories:
            return self.histories[template_name].rollback(version_id)
        return False
    
    def compare(
        self,
        template_name: str,
        version1_id: str,
        version2_id: str
    ) -> Optional[str]:
        """Compare two versions of a template"""
        if template_name in self.histories:
            return self.histories[template_name].compare_versions(version1_id, version2_id)
        return None
    
    def get_history(self, template_name: str) -> Optional[VersionHistory]:
        """Get version history for a template"""
        return self.histories.get(template_name)
    
    def branch_version(
        self,
        template_name: str,
        from_version_id: str,
        branch_name: str
    ) -> Optional[PromptVersion]:
        """Create a branch from a version"""
        if template_name not in self.histories:
            return None
        
        history = self.histories[template_name]
        source_version = history.get_version(from_version_id)
        
        if not source_version:
            return None
        
        # Create branch history
        branch_history_name = f"{template_name}:{branch_name}"
        branch_history = self.create_history(branch_history_name)
        
        # Add branched version
        return branch_history.add_version(
            content=source_version.content,
            system_prompt=source_version.system_prompt,
            metadata={**source_version.metadata, "branched_from": from_version_id},
            change_notes=f"Branched from {template_name} version {source_version.version_number}"
        )
    
    def merge_branch(
        self,
        template_name: str,
        branch_name: str,
        merge_strategy: str = "replace"
    ) -> bool:
        """
        Merge a branch back to main template
        
        Args:
            template_name: Main template name
            branch_name: Branch name
            merge_strategy: "replace" or "combine"
        """
        branch_history_name = f"{template_name}:{branch_name}"
        
        if template_name not in self.histories or branch_history_name not in self.histories:
            return False
        
        main_history = self.histories[template_name]
        branch_history = self.histories[branch_history_name]
        
        branch_current = branch_history.get_current()
        if not branch_current:
            return False
        
        if merge_strategy == "replace":
            # Replace main with branch version
            main_history.add_version(
                content=branch_current.content,
                system_prompt=branch_current.system_prompt,
                metadata={**branch_current.metadata, "merged_from": branch_name},
                change_notes=f"Merged from branch {branch_name}"
            )
        elif merge_strategy == "combine":
            # Combine both versions (needs manual review)
            main_current = main_history.get_current()
            if main_current:
                combined_content = f"{main_current.content}\n\n--- Branch Content ---\n\n{branch_current.content}"
                main_history.add_version(
                    content=combined_content,
                    system_prompt=branch_current.system_prompt or main_current.system_prompt,
                    metadata={
                        **branch_current.metadata,
                        "merged_from": branch_name,
                        "requires_review": True
                    },
                    change_notes=f"Combined merge from branch {branch_name} - REQUIRES REVIEW"
                )
        
        return True
    
    def export(self) -> Dict[str, Any]:
        """Export all version histories"""
        return {
            template_name: {
                "template_name": history.template_name,
                "current_version": history.current_version,
                "versions": [v.to_dict() for v in history.versions]
            }
            for template_name, history in self.histories.items()
        }
    
    def import_from(self, data: Dict[str, Any]):
        """Import version histories"""
        for template_name, history_data in data.items():
            history = VersionHistory(template_name)
            history.current_version = history_data.get("current_version")
            
            for version_data in history_data.get("versions", []):
                version = PromptVersion.from_dict(version_data)
                history.versions.append(version)
            
            self.histories[template_name] = history


# Global version manager
_version_manager = VersionManager()


def get_version_history(template_name: str) -> Optional[VersionHistory]:
    """Get version history for a template"""
    return _version_manager.get_history(template_name)


def rollback_version(template_name: str, version_id: str) -> bool:
    """Rollback template to specific version"""
    return _version_manager.rollback(template_name, version_id)