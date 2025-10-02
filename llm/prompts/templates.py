"""
Prompt Template System

Core template management with variables and validation.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Set, Callable
from enum import Enum
import re
import json
import hashlib


class TemplateStatus(Enum):
    """Template status for lifecycle management"""
    DRAFT = "draft"
    ACTIVE = "active"
    DEPRECATED = "deprecated"
    ARCHIVED = "archived"


@dataclass
class TemplateVersion:
    """Version information for a template"""
    version: str
    created_at: datetime = field(default_factory=datetime.utcnow)
    created_by: Optional[str] = None
    change_notes: Optional[str] = None
    performance_metrics: Dict[str, float] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            "version": self.version,
            "created_at": self.created_at.isoformat(),
            "created_by": self.created_by,
            "change_notes": self.change_notes,
            "performance_metrics": self.performance_metrics
        }


@dataclass
class PromptTemplate:
    """
    Core prompt template with variable substitution
    """
    
    name: str
    template: str
    description: Optional[str] = None
    category: Optional[str] = None
    variables: Set[str] = field(default_factory=set)
    required_variables: Set[str] = field(default_factory=set)
    default_values: Dict[str, Any] = field(default_factory=dict)
    validators: Dict[str, Callable] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    # Versioning
    version: str = "1.0.0"
    status: TemplateStatus = TemplateStatus.ACTIVE
    version_history: List[TemplateVersion] = field(default_factory=list)
    
    # Performance tracking
    usage_count: int = 0
    success_rate: float = 0.0
    avg_latency_ms: float = 0.0
    avg_tokens: int = 0
    
    # System prompts and examples
    system_prompt: Optional[str] = None
    few_shot_examples: List[Dict[str, str]] = field(default_factory=list)
    
    # Output configuration
    output_format: Optional[str] = None
    output_schema: Optional[Dict[str, Any]] = None
    
    # Constraints
    max_tokens: Optional[int] = None
    temperature: Optional[float] = None
    
    def __post_init__(self):
        """Extract variables from template"""
        if not self.variables:
            self.variables = self._extract_variables()
        
        # Set required variables if not specified
        if not self.required_variables:
            self.required_variables = self.variables.copy()
    
    def _extract_variables(self) -> Set[str]:
        """Extract variable names from template"""
        # Find all {variable_name} patterns
        pattern = r'\{([^}]+)\}'
        matches = re.findall(pattern, self.template)
        
        # Also check system prompt
        if self.system_prompt:
            matches.extend(re.findall(pattern, self.system_prompt))
        
        return set(matches)
    
    def format(self, **kwargs) -> str:
        """
        Format template with variables
        
        Args:
            **kwargs: Variable values
            
        Returns:
            Formatted prompt
            
        Raises:
            ValueError: If required variables are missing or validation fails
        """
        # Check required variables
        missing = self.required_variables - set(kwargs.keys())
        if missing:
            # Try to use default values
            for var in missing:
                if var in self.default_values:
                    kwargs[var] = self.default_values[var]
                else:
                    raise ValueError(f"Missing required variables: {missing}")
        
        # Validate variables
        for var, value in kwargs.items():
            if var in self.validators:
                validator = self.validators[var]
                if not validator(value):
                    raise ValueError(f"Validation failed for variable '{var}' with value '{value}'")
        
        # Format template
        try:
            formatted = self.template.format(**kwargs)
            
            # Track usage
            self.usage_count += 1
            
            return formatted
        except KeyError as e:
            raise ValueError(f"Unknown variable in template: {e}")
    
    def format_with_system(self, **kwargs) -> Dict[str, str]:
        """
        Format template with system prompt
        
        Returns:
            Dictionary with 'system' and 'user' prompts
        """
        result = {}
        
        # Format system prompt if available
        if self.system_prompt:
            system_kwargs = {k: v for k, v in kwargs.items() 
                           if '{' + k + '}' in self.system_prompt}
            result["system"] = self.system_prompt.format(**system_kwargs)
        
        # Format main template
        result["user"] = self.format(**kwargs)
        
        return result
    
    def add_example(self, input_text: str, output_text: str, explanation: Optional[str] = None):
        """Add a few-shot example"""
        example = {
            "input": input_text,
            "output": output_text
        }
        if explanation:
            example["explanation"] = explanation
        
        self.few_shot_examples.append(example)
    
    def format_with_examples(self, num_examples: Optional[int] = None, **kwargs) -> str:
        """
        Format template with few-shot examples
        
        Args:
            num_examples: Number of examples to include (None = all)
            **kwargs: Variable values
            
        Returns:
            Formatted prompt with examples
        """
        result_parts = []
        
        # Add examples if available
        if self.few_shot_examples:
            examples = self.few_shot_examples[:num_examples] if num_examples else self.few_shot_examples
            
            result_parts.append("Examples:")
            for i, example in enumerate(examples, 1):
                result_parts.append(f"\nExample {i}:")
                result_parts.append(f"Input: {example['input']}")
                result_parts.append(f"Output: {example['output']}")
                if 'explanation' in example:
                    result_parts.append(f"Explanation: {example['explanation']}")
            
            result_parts.append("\nNow, for your task:")
        
        # Add main prompt
        result_parts.append(self.format(**kwargs))
        
        return "\n".join(result_parts)
    
    def validate(self) -> List[str]:
        """
        Validate template completeness
        
        Returns:
            List of validation issues (empty if valid)
        """
        issues = []
        
        if not self.name:
            issues.append("Template name is required")
        
        if not self.template:
            issues.append("Template content is required")
        
        # Check for unmatched braces
        if self.template.count('{') != self.template.count('}'):
            issues.append("Unmatched braces in template")
        
        # Check if all required variables have validators or defaults
        for var in self.required_variables:
            if var not in self.default_values and var not in self.validators:
                issues.append(f"Required variable '{var}' has no default value or validator")
        
        return issues
    
    def clone(self, new_name: Optional[str] = None) -> "PromptTemplate":
        """Create a copy of the template"""
        import copy
        
        cloned = copy.deepcopy(self)
        if new_name:
            cloned.name = new_name
        cloned.usage_count = 0
        cloned.version = "1.0.0"
        cloned.version_history = []
        
        return cloned
    
    def update_version(self, new_version: str, change_notes: str, created_by: Optional[str] = None):
        """Update template version"""
        # Save current version to history
        version_record = TemplateVersion(
            version=self.version,
            change_notes=change_notes,
            created_by=created_by,
            performance_metrics={
                "usage_count": self.usage_count,
                "success_rate": self.success_rate,
                "avg_latency_ms": self.avg_latency_ms,
                "avg_tokens": self.avg_tokens
            }
        )
        self.version_history.append(version_record)
        
        # Update to new version
        self.version = new_version
        
    def get_hash(self) -> str:
        """Get hash of template content for comparison"""
        content = f"{self.template}:{self.system_prompt}:{json.dumps(self.few_shot_examples, sort_keys=True)}"
        return hashlib.md5(content.encode()).hexdigest()
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        return {
            "name": self.name,
            "template": self.template,
            "description": self.description,
            "category": self.category,
            "variables": list(self.variables),
            "required_variables": list(self.required_variables),
            "default_values": self.default_values,
            "metadata": self.metadata,
            "version": self.version,
            "status": self.status.value,
            "version_history": [v.to_dict() for v in self.version_history],
            "usage_count": self.usage_count,
            "success_rate": self.success_rate,
            "avg_latency_ms": self.avg_latency_ms,
            "avg_tokens": self.avg_tokens,
            "system_prompt": self.system_prompt,
            "few_shot_examples": self.few_shot_examples,
            "output_format": self.output_format,
            "output_schema": self.output_schema,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PromptTemplate":
        """Create from dictionary"""
        template = cls(
            name=data["name"],
            template=data["template"],
            description=data.get("description"),
            category=data.get("category"),
            variables=set(data.get("variables", [])),
            required_variables=set(data.get("required_variables", [])),
            default_values=data.get("default_values", {}),
            metadata=data.get("metadata", {}),
            version=data.get("version", "1.0.0"),
            status=TemplateStatus(data.get("status", "active")),
            usage_count=data.get("usage_count", 0),
            success_rate=data.get("success_rate", 0.0),
            avg_latency_ms=data.get("avg_latency_ms", 0.0),
            avg_tokens=data.get("avg_tokens", 0),
            system_prompt=data.get("system_prompt"),
            few_shot_examples=data.get("few_shot_examples", []),
            output_format=data.get("output_format"),
            output_schema=data.get("output_schema"),
            max_tokens=data.get("max_tokens"),
            temperature=data.get("temperature")
        )
        
        # Restore version history
        for v_data in data.get("version_history", []):
            version = TemplateVersion(
                version=v_data["version"],
                created_at=datetime.fromisoformat(v_data["created_at"]),
                created_by=v_data.get("created_by"),
                change_notes=v_data.get("change_notes"),
                performance_metrics=v_data.get("performance_metrics", {})
            )
            template.version_history.append(version)
        
        return template


class TemplateRegistry:
    """
    Central registry for all templates
    """
    
    def __init__(self):
        self.templates: Dict[str, PromptTemplate] = {}
        self.categories: Dict[str, List[str]] = {}
    
    def register(self, template: PromptTemplate) -> bool:
        """Register a template"""
        if template.name in self.templates:
            return False
        
        # Validate template
        issues = template.validate()
        if issues:
            raise ValueError(f"Invalid template: {', '.join(issues)}")
        
        self.templates[template.name] = template
        
        # Update category index
        if template.category:
            if template.category not in self.categories:
                self.categories[template.category] = []
            self.categories[template.category].append(template.name)
        
        return True
    
    def get(self, name: str) -> Optional[PromptTemplate]:
        """Get template by name"""
        return self.templates.get(name)
    
    def get_by_category(self, category: str) -> List[PromptTemplate]:
        """Get all templates in a category"""
        if category not in self.categories:
            return []
        
        return [self.templates[name] for name in self.categories[category]]
    
    def list_templates(self, status: Optional[TemplateStatus] = None) -> List[str]:
        """List template names"""
        if status:
            return [
                name for name, template in self.templates.items()
                if template.status == status
            ]
        return list(self.templates.keys())
    
    def update(self, name: str, template: PromptTemplate) -> bool:
        """Update an existing template"""
        if name not in self.templates:
            return False
        
        # Validate template
        issues = template.validate()
        if issues:
            raise ValueError(f"Invalid template: {', '.join(issues)}")
        
        # Update category index if needed
        old_template = self.templates[name]
        if old_template.category != template.category:
            # Remove from old category
            if old_template.category in self.categories:
                self.categories[old_template.category].remove(name)
            
            # Add to new category
            if template.category:
                if template.category not in self.categories:
                    self.categories[template.category] = []
                self.categories[template.category].append(name)
        
        self.templates[name] = template
        return True
    
    def remove(self, name: str) -> bool:
        """Remove a template"""
        if name not in self.templates:
            return False
        
        template = self.templates[name]
        
        # Remove from category index
        if template.category in self.categories:
            self.categories[template.category].remove(name)
            if not self.categories[template.category]:
                del self.categories[template.category]
        
        del self.templates[name]
        return True
    
    def export(self) -> Dict[str, Any]:
        """Export all templates"""
        return {
            "templates": {
                name: template.to_dict()
                for name, template in self.templates.items()
            },
            "categories": self.categories
        }
    
    def import_from(self, data: Dict[str, Any]):
        """Import templates"""
        for name, template_data in data.get("templates", {}).items():
            template = PromptTemplate.from_dict(template_data)
            self.register(template)


# Global registry instance
_registry = TemplateRegistry()


def get_template(name: str) -> Optional[PromptTemplate]:
    """Get template from global registry"""
    return _registry.get(name)


def register_template(template: PromptTemplate) -> bool:
    """Register template in global registry"""
    return _registry.register(template)