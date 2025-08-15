"""
Few-shot Examples Management

Manages examples for few-shot learning in prompts.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Set
import json
import random


@dataclass
class FewShotExample:
    """Single few-shot example"""
    example_id: str
    input_text: str
    output_text: str
    
    # Metadata
    category: Optional[str] = None
    tags: Set[str] = field(default_factory=set)
    explanation: Optional[str] = None
    
    # Quality metrics
    quality_score: float = 1.0  # 0-1 score
    usage_count: int = 0
    success_rate: float = 1.0
    
    # Versioning
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    created_by: Optional[str] = None
    
    # Validation
    is_validated: bool = False
    validation_notes: Optional[str] = None
    
    def format(self, include_explanation: bool = False) -> str:
        """Format example for inclusion in prompt"""
        parts = [
            f"Input: {self.input_text}",
            f"Output: {self.output_text}"
        ]
        
        if include_explanation and self.explanation:
            parts.append(f"Explanation: {self.explanation}")
        
        return "\n".join(parts)
    
    def record_usage(self, success: bool):
        """Record usage of this example"""
        self.usage_count += 1
        # Update success rate with exponential moving average
        alpha = 0.1  # Smoothing factor
        self.success_rate = (1 - alpha) * self.success_rate + alpha * (1.0 if success else 0.0)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "example_id": self.example_id,
            "input_text": self.input_text,
            "output_text": self.output_text,
            "category": self.category,
            "tags": list(self.tags),
            "explanation": self.explanation,
            "quality_score": self.quality_score,
            "usage_count": self.usage_count,
            "success_rate": self.success_rate,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "created_by": self.created_by,
            "is_validated": self.is_validated,
            "validation_notes": self.validation_notes
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "FewShotExample":
        """Create from dictionary"""
        return cls(
            example_id=data["example_id"],
            input_text=data["input_text"],
            output_text=data["output_text"],
            category=data.get("category"),
            tags=set(data.get("tags", [])),
            explanation=data.get("explanation"),
            quality_score=data.get("quality_score", 1.0),
            usage_count=data.get("usage_count", 0),
            success_rate=data.get("success_rate", 1.0),
            created_at=datetime.fromisoformat(data["created_at"]) if "created_at" in data else datetime.utcnow(),
            updated_at=datetime.fromisoformat(data["updated_at"]) if "updated_at" in data else datetime.utcnow(),
            created_by=data.get("created_by"),
            is_validated=data.get("is_validated", False),
            validation_notes=data.get("validation_notes")
        )


@dataclass
class ExampleSet:
    """Collection of related examples"""
    name: str
    description: Optional[str] = None
    examples: List[FewShotExample] = field(default_factory=list)
    
    # Selection strategy
    selection_strategy: str = "quality"  # quality, random, diverse, recent
    max_examples: int = 5
    
    # Metadata
    category: Optional[str] = None
    tags: Set[str] = field(default_factory=set)
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def add_example(self, example: FewShotExample):
        """Add an example to the set"""
        self.examples.append(example)
        
        # Update tags
        self.tags.update(example.tags)
    
    def remove_example(self, example_id: str) -> bool:
        """Remove an example"""
        for i, ex in enumerate(self.examples):
            if ex.example_id == example_id:
                self.examples.pop(i)
                return True
        return False
    
    def select_examples(
        self,
        count: Optional[int] = None,
        strategy: Optional[str] = None
    ) -> List[FewShotExample]:
        """
        Select examples based on strategy
        
        Args:
            count: Number of examples to select
            strategy: Selection strategy to use
            
        Returns:
            Selected examples
        """
        count = count or self.max_examples
        strategy = strategy or self.selection_strategy
        
        if not self.examples:
            return []
        
        if strategy == "quality":
            # Select highest quality examples
            sorted_examples = sorted(
                self.examples,
                key=lambda e: e.quality_score * e.success_rate,
                reverse=True
            )
            return sorted_examples[:count]
        
        elif strategy == "random":
            # Random selection
            return random.sample(
                self.examples,
                min(count, len(self.examples))
            )
        
        elif strategy == "diverse":
            # Select diverse examples (by tags)
            selected = []
            covered_tags = set()
            
            # First pass: select examples with unique tags
            for ex in self.examples:
                if len(selected) >= count:
                    break
                
                new_tags = ex.tags - covered_tags
                if new_tags:
                    selected.append(ex)
                    covered_tags.update(ex.tags)
            
            # Second pass: fill remaining slots
            remaining = [e for e in self.examples if e not in selected]
            remaining.sort(key=lambda e: e.quality_score, reverse=True)
            
            for ex in remaining:
                if len(selected) >= count:
                    break
                selected.append(ex)
            
            return selected
        
        elif strategy == "recent":
            # Select most recently updated
            sorted_examples = sorted(
                self.examples,
                key=lambda e: e.updated_at,
                reverse=True
            )
            return sorted_examples[:count]
        
        else:
            # Default to quality
            return self.select_examples(count, "quality")
    
    def filter_by_tags(self, required_tags: Set[str]) -> List[FewShotExample]:
        """Filter examples by tags"""
        return [
            ex for ex in self.examples
            if required_tags.issubset(ex.tags)
        ]
    
    def filter_by_quality(self, min_quality: float) -> List[FewShotExample]:
        """Filter examples by quality score"""
        return [
            ex for ex in self.examples
            if ex.quality_score >= min_quality
        ]
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get statistics about the example set"""
        if not self.examples:
            return {
                "total_examples": 0,
                "avg_quality": 0,
                "avg_success_rate": 0,
                "total_usage": 0
            }
        
        return {
            "total_examples": len(self.examples),
            "avg_quality": sum(e.quality_score for e in self.examples) / len(self.examples),
            "avg_success_rate": sum(e.success_rate for e in self.examples) / len(self.examples),
            "total_usage": sum(e.usage_count for e in self.examples),
            "validated_count": sum(1 for e in self.examples if e.is_validated),
            "unique_tags": len(self.tags),
            "categories": len(set(e.category for e in self.examples if e.category))
        }
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "name": self.name,
            "description": self.description,
            "examples": [e.to_dict() for e in self.examples],
            "selection_strategy": self.selection_strategy,
            "max_examples": self.max_examples,
            "category": self.category,
            "tags": list(self.tags),
            "metadata": self.metadata,
            "statistics": self.get_statistics()
        }


class ExampleManager:
    """
    Manages all few-shot examples
    """
    
    def __init__(self):
        self.examples: Dict[str, FewShotExample] = {}
        self.example_sets: Dict[str, ExampleSet] = {}
        
        # Indexes for fast lookup
        self.category_index: Dict[str, Set[str]] = {}
        self.tag_index: Dict[str, Set[str]] = {}
    
    def add_example(self, example: FewShotExample) -> bool:
        """Add an example"""
        if example.example_id in self.examples:
            return False
        
        self.examples[example.example_id] = example
        
        # Update indexes
        if example.category:
            if example.category not in self.category_index:
                self.category_index[example.category] = set()
            self.category_index[example.category].add(example.example_id)
        
        for tag in example.tags:
            if tag not in self.tag_index:
                self.tag_index[tag] = set()
            self.tag_index[tag].add(example.example_id)
        
        return True
    
    def get_example(self, example_id: str) -> Optional[FewShotExample]:
        """Get an example by ID"""
        return self.examples.get(example_id)
    
    def create_example_set(
        self,
        name: str,
        description: Optional[str] = None,
        **kwargs
    ) -> ExampleSet:
        """Create a new example set"""
        example_set = ExampleSet(name, description, **kwargs)
        self.example_sets[name] = example_set
        return example_set
    
    def get_example_set(self, name: str) -> Optional[ExampleSet]:
        """Get an example set"""
        return self.example_sets.get(name)
    
    def find_examples(
        self,
        category: Optional[str] = None,
        tags: Optional[Set[str]] = None,
        min_quality: float = 0.0,
        validated_only: bool = False
    ) -> List[FewShotExample]:
        """Find examples matching criteria"""
        candidates = set(self.examples.keys())
        
        # Filter by category
        if category:
            if category in self.category_index:
                candidates &= self.category_index[category]
            else:
                return []
        
        # Filter by tags
        if tags:
            for tag in tags:
                if tag in self.tag_index:
                    candidates &= self.tag_index[tag]
                else:
                    return []
        
        # Get examples and apply remaining filters
        results = []
        for example_id in candidates:
            example = self.examples[example_id]
            
            if example.quality_score < min_quality:
                continue
            
            if validated_only and not example.is_validated:
                continue
            
            results.append(example)
        
        return results
    
    def validate_example(
        self,
        example_id: str,
        is_valid: bool,
        notes: Optional[str] = None
    ) -> bool:
        """Validate an example"""
        example = self.get_example(example_id)
        if not example:
            return False
        
        example.is_validated = True
        example.validation_notes = notes
        
        if not is_valid:
            example.quality_score *= 0.5  # Reduce quality for invalid examples
        
        example.updated_at = datetime.utcnow()
        return True
    
    def get_best_examples(
        self,
        count: int = 5,
        category: Optional[str] = None
    ) -> List[FewShotExample]:
        """Get best performing examples"""
        if category:
            examples = [
                self.examples[eid]
                for eid in self.category_index.get(category, [])
            ]
        else:
            examples = list(self.examples.values())
        
        # Sort by combined score
        examples.sort(
            key=lambda e: e.quality_score * e.success_rate * (2.0 if e.is_validated else 1.0),
            reverse=True
        )
        
        return examples[:count]
    
    def cleanup_poor_examples(
        self,
        min_success_rate: float = 0.3,
        min_quality: float = 0.3
    ) -> int:
        """Remove poor performing examples"""
        to_remove = []
        
        for example_id, example in self.examples.items():
            if (example.success_rate < min_success_rate or 
                example.quality_score < min_quality):
                to_remove.append(example_id)
        
        for example_id in to_remove:
            self.remove_example(example_id)
        
        return len(to_remove)
    
    def remove_example(self, example_id: str) -> bool:
        """Remove an example"""
        example = self.examples.get(example_id)
        if not example:
            return False
        
        # Remove from indexes
        if example.category in self.category_index:
            self.category_index[example.category].discard(example_id)
        
        for tag in example.tags:
            if tag in self.tag_index:
                self.tag_index[tag].discard(example_id)
        
        # Remove from example sets
        for example_set in self.example_sets.values():
            example_set.remove_example(example_id)
        
        del self.examples[example_id]
        return True
    
    def export(self) -> Dict[str, Any]:
        """Export all examples and sets"""
        return {
            "examples": {
                eid: ex.to_dict()
                for eid, ex in self.examples.items()
            },
            "example_sets": {
                name: es.to_dict()
                for name, es in self.example_sets.items()
            }
        }
    
    def import_from(self, data: Dict[str, Any]):
        """Import examples and sets"""
        # Import examples
        for example_id, example_data in data.get("examples", {}).items():
            example = FewShotExample.from_dict(example_data)
            self.add_example(example)
        
        # Import example sets
        for name, set_data in data.get("example_sets", {}).items():
            example_set = ExampleSet(
                name=name,
                description=set_data.get("description"),
                selection_strategy=set_data.get("selection_strategy", "quality"),
                max_examples=set_data.get("max_examples", 5),
                category=set_data.get("category"),
                tags=set(set_data.get("tags", [])),
                metadata=set_data.get("metadata", {})
            )
            
            # Add examples to set
            for ex_data in set_data.get("examples", []):
                example = FewShotExample.from_dict(ex_data)
                example_set.add_example(example)
            
            self.example_sets[name] = example_set


# Global example manager
_example_manager = ExampleManager()


def get_examples(
    category: Optional[str] = None,
    tags: Optional[Set[str]] = None,
    count: int = 5
) -> List[FewShotExample]:
    """Get examples from global manager"""
    examples = _example_manager.find_examples(category=category, tags=tags)
    return examples[:count]