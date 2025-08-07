"""
Unit tests for workflow utilities.
"""
import pytest
import asyncio
from datetime import datetime, timezone
from uuid import uuid4

from flow.utilities.metrics import MetricsCollector, WorkflowMetrics
from flow.utilities.templates import get_template, list_templates
from flow.utilities.retry import RetryConfig, RetryManager, CompensationConfig
from flow.utilities.hooks import HookManager, HookType, SecurityContext
from flow.utilities.visualization import WorkflowVisualizer


class TestMetrics:
    """Test metrics collection functionality."""
    
    def test_workflow_metrics_initialization(self):
        """Test WorkflowMetrics initialization."""
        metrics = WorkflowMetrics(
            workflow_id="test-workflow",
            workflow_run_id=str(uuid4())
        )
        
        assert metrics.workflow_id == "test-workflow"
        assert metrics.workflow_run_id is not None
        assert metrics.total_duration_ms == 0
        assert metrics.total_cost == 0
        assert metrics.total_tokens == 0
        assert metrics.error_rate == 0
        assert len(metrics.step_metrics) == 0
    
    def test_metrics_collector(self):
        """Test MetricsCollector functionality."""
        collector = MetricsCollector()
        
        workflow_id = "test-workflow"
        run_id = str(uuid4())
        
        # Start workflow
        metrics = collector.start_workflow(workflow_id, run_id)
        assert metrics.workflow_id == workflow_id
        assert metrics.workflow_run_id == run_id
        
        # Record step metrics
        collector.record_step(
            run_id,
            "step1",
            duration_ms=100.5,
            success=True,
            cost=0.002,
            tokens_used=150
        )
        
        collector.record_step(
            run_id,
            "step2",
            duration_ms=200.3,
            success=False,
            cost=0.003,
            tokens_used=200
        )
        
        # Check aggregated metrics
        assert metrics.total_duration_ms == 300.8
        assert metrics.total_cost == 0.005
        assert metrics.total_tokens == 350
        assert metrics.error_rate == 0.5  # 1 failure out of 2
    
    @pytest.mark.asyncio
    async def test_metrics_collector_flush(self):
        """Test flushing metrics."""
        collector = MetricsCollector()
        
        run_id = str(uuid4())
        metrics = collector.start_workflow("test", run_id)
        
        # Add some metrics
        collector.record_step(run_id, "step1", 100, True)
        
        # Flush (mock implementation just logs)
        await collector.flush(run_id)
        
        # Metrics should still be accessible
        assert run_id in collector.active_metrics


class TestTemplates:
    """Test workflow templates functionality."""
    
    def test_get_template(self):
        """Test getting a workflow template."""
        template = get_template("capex_approval")
        
        assert template is not None
        assert "name" in template
        assert "steps" in template
        assert "groups" in template
        assert len(template["steps"]) > 0
    
    def test_get_template_with_params(self):
        """Test getting template with parameters."""
        template = get_template(
            "capex_approval",
            threshold=5000000,
            require_executive=True
        )
        
        assert template is not None
        # Check that parameters are applied
        assert any(
            "executive" in step.get("id", "").lower()
            for step in template["steps"]
        )
    
    def test_list_templates(self):
        """Test listing available templates."""
        templates = list_templates()
        
        assert len(templates) > 0
        assert "capex_approval" in templates
        
        for template_name in templates:
            assert "name" in templates[template_name]
            assert "description" in templates[template_name]


class TestRetry:
    """Test retry and compensation logic."""
    
    def test_retry_config(self):
        """Test RetryConfig creation."""
        config = RetryConfig(
            max_attempts=5,
            backoff="exponential",
            initial_delay_ms=200,
            max_delay_ms=10000
        )
        
        assert config.max_attempts == 5
        assert config.backoff == "exponential"
        assert config.initial_delay_ms == 200
        assert config.max_delay_ms == 10000
    
    @pytest.mark.asyncio
    async def test_retry_manager_success(self):
        """Test retry manager with successful execution."""
        manager = RetryManager()
        config = RetryConfig(max_attempts=3)
        
        async def successful_func():
            return "success"
        
        result = await manager.execute_with_retry(
            successful_func,
            config,
            "test-step"
        )
        
        assert result == "success"
    
    @pytest.mark.asyncio
    async def test_retry_manager_with_retries(self):
        """Test retry manager retrying on failure."""
        manager = RetryManager()
        config = RetryConfig(
            max_attempts=3,
            initial_delay_ms=10  # Short delay for testing
        )
        
        attempt_count = 0
        
        async def flaky_func():
            nonlocal attempt_count
            attempt_count += 1
            if attempt_count < 3:
                raise Exception(f"Attempt {attempt_count} failed")
            return "success"
        
        result = await manager.execute_with_retry(
            flaky_func,
            config,
            "test-step"
        )
        
        assert result == "success"
        assert attempt_count == 3
    
    @pytest.mark.asyncio
    async def test_retry_manager_max_attempts_exceeded(self):
        """Test retry manager when max attempts exceeded."""
        manager = RetryManager()
        config = RetryConfig(
            max_attempts=2,
            initial_delay_ms=10
        )
        
        async def always_fails():
            raise Exception("Always fails")
        
        with pytest.raises(Exception) as exc_info:
            await manager.execute_with_retry(
                always_fails,
                config,
                "test-step"
            )
        
        assert "Max retry attempts" in str(exc_info.value)
    
    @pytest.mark.asyncio
    async def test_compensation_config(self):
        """Test compensation configuration."""
        config = CompensationConfig(
            enabled=True,
            strategy="saga",
            timeout_ms=5000
        )
        
        assert config.enabled is True
        assert config.strategy == "saga"
        assert config.timeout_ms == 5000
    
    @pytest.mark.asyncio
    async def test_compensation_execution(self):
        """Test compensation execution."""
        manager = RetryManager()
        
        executed_compensations = []
        
        async def compensation1():
            executed_compensations.append("comp1")
        
        async def compensation2():
            executed_compensations.append("comp2")
        
        compensations = [compensation1, compensation2]
        
        await manager.execute_compensations(compensations)
        
        assert len(executed_compensations) == 2
        assert "comp1" in executed_compensations
        assert "comp2" in executed_compensations


class TestHooks:
    """Test hooks and security context."""
    
    @pytest.mark.asyncio
    async def test_hook_manager(self):
        """Test HookManager functionality."""
        hooks_config = {
            "on_start": ["log_start", "validate_inputs"],
            "on_complete": ["log_complete", "send_notification"],
            "on_error": ["log_error", "alert_admin"]
        }
        
        manager = HookManager(hooks_config)
        
        # Test triggering hooks
        triggered_hooks = []
        
        # Mock hook execution (in real implementation would call actual hooks)
        original_trigger = manager.trigger
        
        async def mock_trigger(hook_type, context):
            triggered_hooks.append(hook_type)
            return await original_trigger(hook_type, context)
        
        manager.trigger = mock_trigger
        
        await manager.trigger(HookType.ON_START, {"test": "context"})
        await manager.trigger(HookType.ON_COMPLETE, {"result": "success"})
        
        assert HookType.ON_START in triggered_hooks
        assert HookType.ON_COMPLETE in triggered_hooks
    
    def test_security_context(self):
        """Test SecurityContext functionality."""
        context = SecurityContext(
            user_id="user-123",
            tenant_id="tenant-456",
            permissions=["read:workflows", "write:proposals", "execute:steps"],
            data_classification="confidential",
            audit_required=True
        )
        
        assert context.user_id == "user-123"
        assert context.tenant_id == "tenant-456"
        assert len(context.permissions) == 3
        
        # Test permission checking
        assert context.has_permission("read:workflows") is True
        assert context.has_permission("delete:everything") is False
        
        # Test data access validation
        assert context.validate_data_access("public") is True
        assert context.validate_data_access("confidential") is True
        assert context.validate_data_access("restricted") is False


class TestVisualization:
    """Test workflow visualization."""
    
    def test_ascii_diagram_generation(self):
        """Test ASCII diagram generation."""
        workflow = {
            "name": "Test Workflow",
            "steps": [
                {"id": "step1", "name": "Step 1", "uses": "approval"},
                {"id": "step2", "name": "Step 2", "uses": "validation"},
                {"id": "step3", "name": "Step 3", "uses": "notification"}
            ],
            "groups": [
                {"id": "g1", "steps": ["step1", "step2"], "type": "parallel"},
                {"id": "g2", "steps": ["step3"], "type": "sequential"}
            ],
            "flow": ["g1", "g2"]
        }
        
        diagram = WorkflowVisualizer.generate_ascii_diagram(workflow)
        
        assert diagram is not None
        assert "Test Workflow" in diagram
        assert "Step 1" in diagram
        assert "Step 2" in diagram
        assert "Step 3" in diagram
        assert "PARALLEL" in diagram
    
    def test_mermaid_diagram_generation(self):
        """Test Mermaid diagram generation."""
        workflow = {
            "name": "Test Workflow",
            "steps": [
                {"id": "step1", "name": "Step 1"},
                {"id": "step2", "name": "Step 2"}
            ],
            "groups": [
                {"id": "g1", "steps": ["step1", "step2"], "type": "sequential"}
            ],
            "flow": ["g1"]
        }
        
        mermaid = WorkflowVisualizer.generate_mermaid_diagram(workflow)
        
        assert mermaid is not None
        assert "graph TD" in mermaid
        assert "step1" in mermaid
        assert "step2" in mermaid
        assert "-->" in mermaid
    
    def test_plantuml_diagram_generation(self):
        """Test PlantUML diagram generation."""
        workflow = {
            "name": "Test Workflow",
            "steps": [
                {"id": "start", "name": "Start"},
                {"id": "end", "name": "End"}
            ],
            "groups": [
                {"id": "g1", "steps": ["start", "end"], "type": "sequential"}
            ],
            "flow": ["g1"]
        }
        
        plantuml = WorkflowVisualizer.generate_plantuml_diagram(workflow)
        
        assert plantuml is not None
        assert "@startuml" in plantuml
        assert "@enduml" in plantuml
        assert "Test Workflow" in plantuml


if __name__ == "__main__":
    pytest.main([__file__, "-v"])