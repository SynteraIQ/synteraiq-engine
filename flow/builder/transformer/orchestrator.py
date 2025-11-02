"""
Transformation Orchestrator (Type-Safe)

Coordinates the entire transformation pipeline:
1. Parse React Flow JSON
2. Transform to internal format
3. Validate internal format
4. Return result

Features:
- Type-safe end-to-end
- Comprehensive error handling
- Result aggregation
- Performance tracking
"""

from typing import Dict, Any, Optional
from uuid import UUID
from datetime import datetime

from flow.builder.models import ReactFlowWorkflow
from flow.builder.transformer.react_flow import ReactFlowParser, ParseResult
from flow.builder.transformer.internal.builder import WorkflowBuilder, TransformationResult
from flow.builder.transformer.internal.validator import WorkflowValidator, ValidationResult
from flow.core.models import WorkflowDefinition
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class TransformationOrchestrator:
    """
    Type-safe transformation orchestrator.
    
    Coordinates the entire transformation pipeline with comprehensive
    error handling and result aggregation.
    
    Pipeline:
    1. Parse React Flow JSON (validate structure)
    2. Transform to internal format (map nodes to steps)
    3. Validate internal format (check business rules)
    4. Return comprehensive result
    
    Usage:
        orchestrator = TransformationOrchestrator()
        result = orchestrator.transform(json_data, workflow_name="My Workflow")
        
        if result.success:
            workflow_def = result.workflow
            # Use validated, transformed workflow
        else:
            # Handle errors
            for error in result.errors:
                print(error)
    """
    
    def __init__(self):
        self.parser = ReactFlowParser()
        self.builder = WorkflowBuilder()
        self.validator = WorkflowValidator()
    
    def transform(
        self,
        json_data: Dict[str, Any],
        workflow_id: Optional[UUID] = None,
        workflow_name: Optional[str] = None,
        validate: bool = True,
        include_warnings: bool = True
    ) -> 'PipelineResult':
        """
        Transform React Flow JSON to validated workflow definition.
        
        Args:
            json_data: Raw React Flow JSON from frontend
            workflow_id: Optional workflow ID
            workflow_name: Optional workflow name
            validate: Whether to validate internal format
            include_warnings: Whether to include warnings in result
            
        Returns:
            PipelineResult with success status and workflow or errors
            
        Example:
            orchestrator = TransformationOrchestrator()
            
            result = orchestrator.transform(
                json_data={
                    "nodes": [...],
                    "edges": [...]
                },
                workflow_name="CapEx Approval Flow"
            )
            
            if result.success:
                print(f"✅ Workflow created: {result.workflow.name}")
                print(f"   Steps: {result.step_count}")
                print(f"   Duration: {result.duration_ms}ms")
            else:
                print(f"❌ Transformation failed:")
                for error in result.errors:
                    print(f"   - {error}")
        """
        start_time = datetime.now()
        
        logger.info(f"Starting transformation pipeline for workflow: {workflow_name or 'Untitled'}")
        
        try:
            # STEP 1: Parse React Flow JSON
            logger.info("Step 1: Parsing React Flow JSON")
            parse_result = self.parser.validate_and_warn(json_data) if include_warnings else self.parser.parse(json_data)
            
            if not parse_result.valid or not parse_result.workflow:
                return self._create_failure_result(
                    stage='parse',
                    errors=parse_result.errors,
                    duration_ms=self._calculate_duration(start_time)
                )
            
            logger.info(f"✓ Parse complete: {len(parse_result.workflow.nodes)} nodes, {len(parse_result.workflow.edges)} edges")
            
            # STEP 2: Transform to internal format
            logger.info("Step 2: Transforming to internal format")
            workflow_def = self.builder.build(
                parse_result.workflow,
                workflow_id=workflow_id,
                name=workflow_name
            )
            
            logger.info(f"✓ Transform complete: {len(workflow_def.step_groups)} groups")
            
            # STEP 3: Validate internal format
            validation_result = None
            if validate:
                logger.info("Step 3: Validating internal format")
                validation_result = self.validator.validate(workflow_def)
                
                if not validation_result.valid:
                    return self._create_failure_result(
                        stage='validate',
                        errors=validation_result.errors,
                        warnings=validation_result.warnings if include_warnings else [],
                        duration_ms=self._calculate_duration(start_time)
                    )
                
                logger.info(f"✓ Validation complete: {validation_result.warning_count} warnings")
                
                warnings = validation_result.warnings if include_warnings else []
            else:
                warnings = []
            
            # Success!
            duration_ms = self._calculate_duration(start_time)
            logger.info(f"✅ Transformation pipeline complete in {duration_ms}ms")
            
            # Add parse warnings
            all_warnings = parse_result.warnings + [w.message for w in warnings]
            
            return PipelineResult(
                success=True,
                workflow=workflow_def,
                errors=[],
                warnings=all_warnings,
                parse_result=parse_result,
                validation_result=validation_result if validate else None,
                duration_ms=duration_ms
            )
            
        except Exception as e:
            logger.error(f"Unexpected error in transformation pipeline: {e}", exc_info=True)
            
            return self._create_failure_result(
                stage='unexpected',
                errors=[f"Unexpected error: {str(e)}"],
                duration_ms=self._calculate_duration(start_time)
            )
    
    def transform_and_summarize(
        self,
        json_data: Dict[str, Any],
        workflow_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Transform and return user-friendly summary.
        
        Perfect for API responses!
        
        Args:
            json_data: React Flow JSON
            workflow_name: Workflow name
            
        Returns:
            Dictionary with transformation summary
        """
        result = self.transform(json_data, workflow_name=workflow_name)
        
        if result.success and result.workflow:
            return {
                "success": True,
                "workflow_name": result.workflow.name,
                "step_count": result.step_count,
                "group_count": result.group_count,
                "duration_ms": result.duration_ms,
                "warnings": result.warnings,
                "summary": result.summary
            }
        else:
            return {
                "success": False,
                "stage": result.failed_stage,
                "error_count": len(result.errors),
                "errors": result.errors[:10],  # Limit to first 10
                "warnings": result.warnings,
                "duration_ms": result.duration_ms
            }
    
    def _create_failure_result(
        self,
        stage: str,
        errors: list,
        warnings: Optional[list] = None,
        duration_ms: int = 0
    ) -> 'PipelineResult':
        """Create failure result"""
        error_messages = []
        for error in errors:
            if hasattr(error, 'field') and hasattr(error, 'message'):
                error_messages.append(f"{error.field}: {error.message}")
            elif hasattr(error, 'message'):
                error_messages.append(str(error.message))
            elif hasattr(error, 'to_dict'):
                error_messages.append(error.to_dict()['message'])
            else:
                error_messages.append(str(error))
        
        warning_messages = []
        if warnings:
            for warning in warnings:
                if hasattr(warning, 'message'):
                    warning_messages.append(warning.message)
                else:
                    warning_messages.append(str(warning))
        
        return PipelineResult(
            success=False,
            workflow=None,
            errors=error_messages,
            warnings=warning_messages,
            failed_stage=stage,
            duration_ms=duration_ms
        )
    
    def _calculate_duration(self, start_time: datetime) -> int:
        """Calculate duration in milliseconds"""
        return int((datetime.now() - start_time).total_seconds() * 1000)


# ============================================================================
# Result Model (Type-Safe)
# ============================================================================

class PipelineResult:
    """
    Type-safe result of transformation pipeline.
    
    Contains:
    - Success status
    - Transformed workflow (if successful)
    - Errors (if failed)
    - Warnings
    - Performance metrics
    """
    
    def __init__(
        self,
        success: bool,
        workflow: Optional[WorkflowDefinition] = None,
        errors: Optional[list] = None,
        warnings: Optional[list] = None,
        parse_result: Optional[ParseResult] = None,
        validation_result: Optional[ValidationResult] = None,
        failed_stage: Optional[str] = None,
        duration_ms: int = 0
    ):
        self.success = success
        self.workflow = workflow
        self.errors = errors or []
        self.warnings = warnings or []
        self.parse_result = parse_result
        self.validation_result = validation_result
        self.failed_stage = failed_stage
        self.duration_ms = duration_ms
    
    @property
    def step_count(self) -> int:
        """Total number of steps"""
        if not self.workflow:
            return 0
        return sum(len(group.steps) for group in self.workflow.step_groups)
    
    @property
    def group_count(self) -> int:
        """Number of step groups"""
        if not self.workflow:
            return 0
        return len(self.workflow.step_groups)
    
    @property
    def error_count(self) -> int:
        """Number of errors"""
        return len(self.errors)
    
    @property
    def warning_count(self) -> int:
        """Number of warnings"""
        return len(self.warnings)
    
    @property
    def summary(self) -> str:
        """User-friendly summary"""
        if self.success:
            return f"Successfully transformed workflow with {self.step_count} steps in {self.group_count} groups"
        else:
            return f"Transformation failed at {self.failed_stage} stage with {self.error_count} errors"
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for API responses"""
        return {
            "success": self.success,
            "workflow_name": self.workflow.name if self.workflow else None,
            "step_count": self.step_count,
            "group_count": self.group_count,
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "errors": self.errors,
            "warnings": self.warnings,
            "failed_stage": self.failed_stage,
            "duration_ms": self.duration_ms,
            "summary": self.summary
        }

