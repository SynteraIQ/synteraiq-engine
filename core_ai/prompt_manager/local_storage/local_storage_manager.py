"""
Local Storage Prompt Manager

File-based implementation for prompt template storage and management.
"""

import json
import os
from pathlib import Path
from typing import Dict, List, Optional, Any
from datetime import datetime
import shutil

from ..base_prompt_manager import BasePromptManager, PromptTemplate, PromptStatus


class LocalStoragePromptManager(BasePromptManager):
    """
    Local file-based prompt manager implementation
    """
    
    def __init__(self, storage_dir: str = "prompt_storage"):
        """
        Initialize local storage prompt manager
        
        Args:
            storage_dir: Directory to store prompt files
        """
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        
        # Index file for quick lookups
        self.index_file = self.storage_dir / "index.json"
        self._load_index()
    
    def _load_index(self):
        """Load the prompt index from disk"""
        if self.index_file.exists():
            try:
                with open(self.index_file, 'r') as f:
                    self.index = json.load(f)
            except (json.JSONDecodeError, FileNotFoundError):
                self.index = {
                    "prompts": {},
                    "categories": {},
                    "metadata": {
                        "created_at": datetime.utcnow().isoformat(),
                        "version": "1.0.0"
                    }
                }
        else:
            self.index = {
                "prompts": {},
                "categories": {},
                "metadata": {
                    "created_at": datetime.utcnow().isoformat(),
                    "version": "1.0.0"
                }
            }
    
    def _save_index(self):
        """Save the prompt index to disk"""
        self.index["metadata"]["updated_at"] = datetime.utcnow().isoformat()
        with open(self.index_file, 'w') as f:
            json.dump(self.index, f, indent=2)
    
    def _get_prompt_file_path(self, name: str) -> Path:
        """Get the file path for a prompt"""
        # Sanitize name for filesystem
        safe_name = "".join(c for c in name if c.isalnum() or c in ('-', '_')).strip()
        return self.storage_dir / f"{safe_name}.json"
    
    def _serialize_prompt(self, prompt: PromptTemplate) -> Dict[str, Any]:
        """Convert prompt template to serializable dictionary"""
        return {
            "name": prompt.name,
            "content": prompt.content,
            "description": prompt.description,
            "category": prompt.category,
            "variables": prompt.variables,
            "system_prompt": prompt.system_prompt,
            "examples": prompt.examples,
            "metadata": prompt.metadata,
            "status": prompt.status.value,
            "version": prompt.version,
            "created_at": prompt.created_at.isoformat(),
            "updated_at": prompt.updated_at.isoformat(),
            "metrics": {
                "usage_count": prompt.metrics.usage_count,
                "success_rate": prompt.metrics.success_rate,
                "avg_latency_ms": prompt.metrics.avg_latency_ms,
                "avg_tokens": prompt.metrics.avg_tokens,
                "last_used": prompt.metrics.last_used.isoformat() if prompt.metrics.last_used else None
            }
        }
    
    def _deserialize_prompt(self, data: Dict[str, Any]) -> PromptTemplate:
        """Convert dictionary to prompt template"""
        from ..base_prompt_manager import PromptMetrics
        
        # Handle metrics
        metrics_data = data.get("metrics", {})
        metrics = PromptMetrics(
            usage_count=metrics_data.get("usage_count", 0),
            success_rate=metrics_data.get("success_rate", 0.0),
            avg_latency_ms=metrics_data.get("avg_latency_ms", 0.0),
            avg_tokens=metrics_data.get("avg_tokens", 0),
            last_used=datetime.fromisoformat(metrics_data["last_used"]) if metrics_data.get("last_used") else None
        )
        
        return PromptTemplate(
            name=data["name"],
            content=data["content"],
            description=data.get("description"),
            category=data.get("category"),
            variables=data.get("variables", []),
            system_prompt=data.get("system_prompt"),
            examples=data.get("examples", []),
            metadata=data.get("metadata", {}),
            status=PromptStatus(data.get("status", "active")),
            version=data.get("version", "1.0.0"),
            created_at=datetime.fromisoformat(data.get("created_at", datetime.utcnow().isoformat())),
            updated_at=datetime.fromisoformat(data.get("updated_at", datetime.utcnow().isoformat())),
            metrics=metrics
        )
    
    def create_prompt(self, prompt: PromptTemplate) -> bool:
        """Create a new prompt template"""
        if prompt.name in self.index["prompts"]:
            return False  # Already exists
        
        # Update timestamps
        now = datetime.utcnow()
        prompt.created_at = now
        prompt.updated_at = now
        
        # Save to file
        prompt_file = self._get_prompt_file_path(prompt.name)
        with open(prompt_file, 'w') as f:
            json.dump(self._serialize_prompt(prompt), f, indent=2)
        
        # Update index
        self.index["prompts"][prompt.name] = {
            "file": prompt_file.name,
            "category": prompt.category,
            "status": prompt.status.value,
            "created_at": prompt.created_at.isoformat()
        }
        
        # Update category index
        if prompt.category:
            if prompt.category not in self.index["categories"]:
                self.index["categories"][prompt.category] = []
            self.index["categories"][prompt.category].append(prompt.name)
        
        self._save_index()
        return True
    
    def get_prompt(self, name: str) -> Optional[PromptTemplate]:
        """Get a prompt template by name"""
        if name not in self.index["prompts"]:
            return None
        
        prompt_info = self.index["prompts"][name]
        prompt_file = self.storage_dir / prompt_info["file"]
        
        if not prompt_file.exists():
            return None
        
        try:
            with open(prompt_file, 'r') as f:
                data = json.load(f)
            return self._deserialize_prompt(data)
        except (json.JSONDecodeError, FileNotFoundError):
            return None
    
    def update_prompt(self, name: str, prompt: PromptTemplate) -> bool:
        """Update an existing prompt template"""
        if name not in self.index["prompts"]:
            return False
        
        # Update timestamp
        prompt.updated_at = datetime.utcnow()
        
        # Get old prompt info for category management
        old_info = self.index["prompts"][name]
        old_category = old_info.get("category")
        
        # Save updated prompt to file
        prompt_file = self._get_prompt_file_path(name)
        with open(prompt_file, 'w') as f:
            json.dump(self._serialize_prompt(prompt), f, indent=2)
        
        # Update index
        self.index["prompts"][name] = {
            "file": prompt_file.name,
            "category": prompt.category,
            "status": prompt.status.value,
            "created_at": old_info["created_at"],
            "updated_at": prompt.updated_at.isoformat()
        }
        
        # Update category index if category changed
        if old_category != prompt.category:
            # Remove from old category
            if old_category and old_category in self.index["categories"]:
                if name in self.index["categories"][old_category]:
                    self.index["categories"][old_category].remove(name)
                if not self.index["categories"][old_category]:
                    del self.index["categories"][old_category]
            
            # Add to new category
            if prompt.category:
                if prompt.category not in self.index["categories"]:
                    self.index["categories"][prompt.category] = []
                if name not in self.index["categories"][prompt.category]:
                    self.index["categories"][prompt.category].append(name)
        
        self._save_index()
        return True
    
    def delete_prompt(self, name: str) -> bool:
        """Delete a prompt template"""
        if name not in self.index["prompts"]:
            return False
        
        prompt_info = self.index["prompts"][name]
        
        # Delete file
        prompt_file = self.storage_dir / prompt_info["file"]
        if prompt_file.exists():
            prompt_file.unlink()
        
        # Remove from category index
        category = prompt_info.get("category")
        if category and category in self.index["categories"]:
            if name in self.index["categories"][category]:
                self.index["categories"][category].remove(name)
            if not self.index["categories"][category]:
                del self.index["categories"][category]
        
        # Remove from main index
        del self.index["prompts"][name]
        self._save_index()
        return True
    
    def list_prompts(self, category: Optional[str] = None, status: Optional[PromptStatus] = None) -> List[str]:
        """List prompt template names"""
        if category:
            return self.get_prompts_by_category(category)
        
        if status:
            return [
                name for name, info in self.index["prompts"].items()
                if info["status"] == status.value
            ]
        
        return list(self.index["prompts"].keys())
    
    def get_prompts_by_category(self, category: str) -> List[PromptTemplate]:
        """Get all prompts in a category"""
        if category not in self.index["categories"]:
            return []
        
        prompts = []
        for name in self.index["categories"][category]:
            prompt = self.get_prompt(name)
            if prompt:
                prompts.append(prompt)
        
        return prompts
    
    def search_prompts(self, query: str) -> List[PromptTemplate]:
        """Search prompts by content or metadata"""
        results = []
        query_lower = query.lower()
        
        for name in self.index["prompts"]:
            prompt = self.get_prompt(name)
            if not prompt:
                continue
            
            # Search in content, description, and metadata
            if (query_lower in prompt.content.lower() or
                (prompt.description and query_lower in prompt.description.lower()) or
                any(query_lower in str(value).lower() for value in prompt.metadata.values())):
                results.append(prompt)
        
        return results
    
    def backup_prompts(self, backup_dir: str) -> bool:
        """Create a backup of all prompts"""
        try:
            backup_path = Path(backup_dir)
            backup_path.mkdir(parents=True, exist_ok=True)
            
            # Copy all prompt files
            for prompt_file in self.storage_dir.glob("*.json"):
                if prompt_file.name != "index.json":
                    shutil.copy2(prompt_file, backup_path)
            
            # Copy index
            shutil.copy2(self.index_file, backup_path)
            return True
        except Exception:
            return False
    
    def restore_prompts(self, backup_dir: str) -> bool:
        """Restore prompts from backup"""
        try:
            backup_path = Path(backup_dir)
            
            if not backup_path.exists():
                return False
            
            # Clear current storage
            for file in self.storage_dir.glob("*.json"):
                file.unlink()
            
            # Copy files from backup
            for backup_file in backup_path.glob("*.json"):
                shutil.copy2(backup_file, self.storage_dir)
            
            # Reload index
            self._load_index()
            return True
        except Exception:
            return False
    
    def get_stats(self) -> Dict[str, Any]:
        """Get storage statistics"""
        total_prompts = len(self.index["prompts"])
        categories = len(self.index["categories"])
        
        status_counts = {}
        for info in self.index["prompts"].values():
            status = info["status"]
            status_counts[status] = status_counts.get(status, 0) + 1
        
        return {
            "total_prompts": total_prompts,
            "categories": categories,
            "status_distribution": status_counts,
            "storage_dir": str(self.storage_dir),
            "index_updated": self.index["metadata"].get("updated_at")
        }
