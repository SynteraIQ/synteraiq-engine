"""
Workflow Validator (Type-Safe)

Validates internal workflow definitions.

Features:
- Cycle detection
- Dependency validation
- Agent configuration validation
- Step connectivity checks
"""

from typing import List, Set, Dict, Any, Optional
from collections import deque

from flow.core.models import WorkflowDefinition, Step, StepGroup
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class ValidationIssue:
    """Type-safe validation issue"""

    def __init__(
        self,
        severity: str,  # 'error' or 'warning'
        code: str,
        message: str,
        context: Optional[Dict[str, Any]] = None
    ):
        self.severity = severity
        self.code = code
        self.message = message
        self.context = context or {}
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
            "context": self.context
        }


class WorkflowValidator:
    """
    Type-safe workflow validator.
    
    Performs comprehensive validation of internal workflow definitions.
    
    Validations:
    - No cycles in workflow graph
    - All dependencies are satisfied
    - Agent configurations are valid
    - Steps are properly connected
    - No unreachable steps
    
    Usage:
        validator = WorkflowValidator()
        result = validator.validate(workflow_def)
        
        if result.valid:
            print("Workflow is valid!")
        else:
            for issue in result.issues:
                print(f"{issue.severity}: {issue.message}")
    """
    
    def validate(self, workflow: WorkflowDefinition) -> 'ValidationResult':
        """
        Validate workflow definition.
        
        Args:
            workflow: Workflow definition to validate
            
        Returns:
            ValidationResult with issues
        """
        logger.info(f"Validating workflow: {workflow.name}")
        
        issues = []
        
        # 1. Basic structure validation
        issues.extend(self._validate_structure(workflow))
        
        # 2. Items validation (Steps or StepGroups)
        issues.extend(self._validate_items(workflow))
        
        # 3. Dependency validation
        issues.extend(self._validate_dependencies(workflow))
        
        # 4. Cycle detection
        issues.extend(self._detect_cycles(workflow))
        
        # 5. Reachability check
        issues.extend(self._check_reachability(workflow))
        
        # 6. Agent configuration validation
        issues.extend(self._validate_agent_configs(workflow))
        
        # Separate errors and warnings
        errors = [i for i in issues if i.severity == 'error']
        warnings = [i for i in issues if i.severity == 'warning']
        
        logger.info(
            f"Validation complete: {len(errors)} errors, {len(warnings)} warnings"
        )
        
        return ValidationResult(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings
        )
    
    def _validate_structure(
        self,
        workflow: WorkflowDefinition
    ) -> List[ValidationIssue]:
        """Validate basic workflow structure"""
        issues = []

        # Must have at least one item
        if not workflow.items:
            issues.append(ValidationIssue(
                severity='error',
                code='NO_ITEMS',
                message="Workflow must have at least one item (Step or StepGroup)"
            ))

        # Must have at least one step
        total_steps = len(workflow.get_all_steps())
        if total_steps == 0:
            issues.append(ValidationIssue(
                severity='error',
                code='NO_STEPS',
                message="Workflow must have at least one step"
            ))
        
        # Workflow name should not be empty
        if not workflow.name or workflow.name.strip() == '':
            issues.append(ValidationIssue(
                severity='warning',
                code='EMPTY_NAME',
                message="Workflow name is empty"
            ))
        
        return issues
    
    def _validate_items(
        self,
        workflow: WorkflowDefinition
    ) -> List[ValidationIssue]:
        """Validate workflow items (Steps or StepGroups)"""
        issues = []

        for i, item in enumerate(workflow.items):
            # Check if item is a StepGroup (has 'steps' attribute)
            if hasattr(item, 'steps') and hasattr(item, 'name'):
                # It's a StepGroup
                group = item

                # Group must have steps
                if not group.steps:
                    issues.append(ValidationIssue(
                        severity='error',
                        code='EMPTY_GROUP',
                        message=f"Step group '{group.name}' is empty",
                        context={'group_id': group.id, 'group_index': i}
                    ))

                # Check for duplicate step IDs within group
                step_ids = [step.id for step in group.steps]
                duplicates = set([id for id in step_ids if step_ids.count(id) > 1])
                if duplicates:
                    issues.append(ValidationIssue(
                        severity='error',
                        code='DUPLICATE_STEP_IDS',
                        message=f"Duplicate step IDs in group '{group.name}': {duplicates}",
                        context={'group_id': group.id, 'duplicates': list(duplicates)}
                    ))

                # Validate each step
                for step in group.steps:
                    issues.extend(self._validate_step(step, group))
            else:
                # It's a direct Step
                step = item
                issues.extend(self._validate_step(step, None))

        return issues
    
    def _validate_step(
        self,
        step: Step,
        group: Optional[StepGroup]
    ) -> List[ValidationIssue]:
        """Validate individual step"""
        issues = []

        # Step name should not be empty
        if not step.name or step.name.strip() == '':
            context = {'step_id': step.id}
            if group:
                context['group_id'] = group.id
            issues.append(ValidationIssue(
                severity='warning',
                code='EMPTY_STEP_NAME',
                message=f"Step '{step.id}' has no name",
                context=context
            ))
        
        # Agent type should be specified
        if not step.agent_type:
            issues.append(ValidationIssue(
                severity='error',
                code='NO_AGENT_TYPE',
                message=f"Step '{step.name}' has no agent type",
                context={'step_id': step.id}
            ))
        
        # Timeout should be reasonable (if specified)
        if step.timeout_seconds:
            if step.timeout_seconds < 1:
                issues.append(ValidationIssue(
                    severity='error',
                    code='INVALID_TIMEOUT',
                    message=f"Step '{step.name}' has invalid timeout (< 1 second)",
                    context={'step_id': step.id, 'timeout': step.timeout_seconds}
                ))
            elif step.timeout_seconds > 86400:  # 24 hours
                issues.append(ValidationIssue(
                    severity='warning',
                    code='LONG_TIMEOUT',
                    message=f"Step '{step.name}' has very long timeout (> 24 hours)",
                    context={'step_id': step.id, 'timeout': step.timeout_seconds}
                ))
        
        return issues
    
    def _validate_dependencies(
        self,
        workflow: WorkflowDefinition
    ) -> List[ValidationIssue]:
        """Validate step dependencies"""
        issues = []
        
        # Build step ID map using get_all_steps()
        all_step_ids = set(step.id for step in workflow.get_all_steps())

        # Check dependencies
        for step in workflow.get_all_steps():
                depends_on = getattr(step, 'depends_on', None)
                if depends_on:
                    for dep_id in depends_on:
                        if dep_id not in all_step_ids:
                            issues.append(ValidationIssue(
                                severity='error',
                                code='INVALID_DEPENDENCY',
                                message=f"Step '{step.name}' depends on non-existent step '{dep_id}'",
                                context={'step_id': step.id, 'dependency': dep_id}
                            ))
        
        return issues
    
    def _detect_cycles(
        self,
        workflow: WorkflowDefinition
    ) -> List[ValidationIssue]:
        """
        Detect cycles in workflow graph.
        
        Uses DFS to detect back edges (cycles).
        """
        issues = []
        
        # Build adjacency list
        graph = self._build_graph(workflow)
        
        # DFS for cycle detection
        visited = set()
        rec_stack = set()
        
        def dfs(node: str, path: List[str]) -> bool:
            """Returns True if cycle found"""
            visited.add(node)
            rec_stack.add(node)
            path.append(node)
            
            for neighbor in graph.get(node, []):
                if neighbor not in visited:
                    if dfs(neighbor, path):
                        return True
                elif neighbor in rec_stack:
                    # Cycle found!
                    cycle_start = path.index(neighbor)
                    cycle = path[cycle_start:] + [neighbor]
                    issues.append(ValidationIssue(
                        severity='error',
                        code='CYCLE_DETECTED',
                        message=f"Cycle detected: {' -> '.join(cycle)}",
                        context={'cycle': cycle}
                    ))
                    return True
            
            path.pop()
            rec_stack.remove(node)
            return False
        
        # Check all nodes
        for node in graph.keys():
            if node not in visited:
                dfs(node, [])
        
        return issues
    
    def _check_reachability(
        self,
        workflow: WorkflowDefinition
    ) -> List[ValidationIssue]:
        """Check if all steps are reachable"""
        issues = []

        if not workflow.items:
            return issues

        # Get all steps
        all_steps = set(step.id for step in workflow.get_all_steps())

        # BFS from first item
        reachable = set()
        first_item = workflow.items[0]
        # Handle first item being a Step or StepGroup
        if hasattr(first_item, 'steps'):
            # It's a StepGroup
            queue = deque([step.id for step in first_item.steps])
        else:
            # It's a direct Step
            queue = deque([first_item.id])
        
        graph = self._build_graph(workflow)
        
        while queue:
            node = queue.popleft()
            if node in reachable:
                continue
            
            reachable.add(node)
            
            # Add neighbors
            for neighbor in graph.get(node, []):
                if neighbor not in reachable:
                    queue.append(neighbor)
        
        # Find unreachable steps
        unreachable = all_steps - reachable
        if unreachable:
            issues.append(ValidationIssue(
                severity='warning',
                code='UNREACHABLE_STEPS',
                message=f"Steps are unreachable: {unreachable}",
                context={'unreachable_steps': list(unreachable)}
            ))
        
        return issues
    
    def _validate_agent_configs(
        self,
        workflow: WorkflowDefinition
    ) -> List[ValidationIssue]:
        """Validate agent configurations"""
        issues = []

        for step in workflow.get_all_steps():
                # Check agent-specific requirements
                if step.type.value == 'approval':
                    if not step.inputs.get('approvers'):
                        issues.append(ValidationIssue(
                            severity='error',
                            code='MISSING_APPROVERS',
                            message=f"Approval step '{step.name}' has no approvers",
                            context={'step_id': step.id}
                        ))
                
                elif step.type.value == 'notification':
                    if not step.inputs.get('recipients'):
                        issues.append(ValidationIssue(
                            severity='error',
                            code='MISSING_RECIPIENTS',
                            message=f"Notification step '{step.name}' has no recipients",
                            context={'step_id': step.id}
                        ))
        
        return issues
    
    def _build_graph(self, workflow: WorkflowDefinition) -> Dict[str, List[str]]:
        """
        Build adjacency list representation of workflow graph.

        For now, assumes sequential items.
        In future, can be enhanced to handle explicit edges.
        """
        graph = {}

        for i, item in enumerate(workflow.items):
            # Get steps from item (can be Step or StepGroup)
            if hasattr(item, 'steps'):
                # It's a StepGroup
                current_steps = item.steps
            else:
                # It's a direct Step
                current_steps = [item]

            for step in current_steps:
                graph[step.id] = []

                # Add edges to next item's steps
                if i < len(workflow.items) - 1:
                    next_item = workflow.items[i + 1]
                    if hasattr(next_item, 'steps'):
                        # Next item is a StepGroup
                        graph[step.id] = [s.id for s in next_item.steps]
                    else:
                        # Next item is a direct Step
                        graph[step.id] = [next_item.id]

        return graph


class ValidationResult:
    """Type-safe validation result"""

    def __init__(
        self,
        valid: bool,
        errors: Optional[List[ValidationIssue]] = None,
        warnings: Optional[List[ValidationIssue]] = None
    ):
        self.valid = valid
        self.errors = errors or []
        self.warnings = warnings or []
    
    @property
    def error_count(self) -> int:
        return len(self.errors)
    
    @property
    def warning_count(self) -> int:
        return len(self.warnings)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "valid": self.valid,
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "errors": [e.to_dict() for e in self.errors],
            "warnings": [w.to_dict() for w in self.warnings]
        }

