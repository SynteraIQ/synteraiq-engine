"""
Test suite for Agent Registry
"""

import pytest
from unittest.mock import Mock, patch
from agents.core.registry import (
    register,
    resolve,
    get_agent,
    list_agents,
    list_agents_by_type,
    clear_registry,
    is_registered,
    get_agent_info,
    REGISTRY
)
from agents.core.base_agent import BaseAgent, AgentRequest, AgentResponse
from agents.agent_types import AgentType


class TestAgentRegistry:
    """Test agent registry functionality"""
    
    def setup_method(self):
        """Clear registry before each test"""
        clear_registry()
    
    def test_register_decorator(self):
        """Test agent registration with decorator"""
        @register("TestAgent")
        class TestAgent(BaseAgent):
            def __init__(self):
                super().__init__(
                    name="test",
                    agent_type=AgentType.UTILITY,
                    description="Test agent"
                )
            
            async def _setup(self):
                pass
            
            async def process(self, request: AgentRequest) -> AgentResponse:
                return AgentResponse(
                    result="test",
                    confidence=1.0,
                    reasoning="test"
                )
        
        assert is_registered("TestAgent")
        assert "TestAgent" in list_agents()
    
    def test_register_without_name(self):
        """Test registration using class name"""
        @register()
        class MyTestAgent(BaseAgent):
            def __init__(self):
                super().__init__(
                    name="mytest",
                    agent_type=AgentType.UTILITY,
                    description="My test agent"
                )
            
            async def _setup(self):
                pass
            
            async def process(self, request: AgentRequest) -> AgentResponse:
                return AgentResponse(
                    result="mytest",
                    confidence=1.0,
                    reasoning="mytest"
                )
        
        assert is_registered("MyTestAgent")
    
    def test_register_direct_class(self):
        """Test direct class registration"""
        @register
        class DirectAgent(BaseAgent):
            def __init__(self):
                super().__init__(
                    name="direct",
                    agent_type=AgentType.UTILITY,
                    description="Direct agent"
                )
            
            async def _setup(self):
                pass
            
            async def process(self, request: AgentRequest) -> AgentResponse:
                return AgentResponse(
                    result="direct",
                    confidence=1.0,
                    reasoning="direct"
                )
        
        assert is_registered("DirectAgent")
    
    def test_resolve_registered_agent(self):
        """Test resolving a registered agent"""
        @register("ResolveTest")
        class ResolveTestAgent(BaseAgent):
            def __init__(self):
                super().__init__(
                    name="resolve",
                    agent_type=AgentType.UTILITY,
                    description="Resolve test"
                )
            
            async def _setup(self):
                pass
            
            async def process(self, request: AgentRequest) -> AgentResponse:
                return AgentResponse(
                    result="resolve",
                    confidence=1.0,
                    reasoning="resolve"
                )
        
        agent_class = resolve("ResolveTest")
        assert agent_class == ResolveTestAgent
    
    def test_resolve_unregistered_agent(self):
        """Test resolving an unregistered agent raises error"""
        with pytest.raises(KeyError) as exc_info:
            resolve("NonExistent")
        
        assert "NonExistent" in str(exc_info.value)
        assert "not found" in str(exc_info.value)
    
    def test_get_agent_instance(self):
        """Test getting an agent instance"""
        @register("GetTest")
        class GetTestAgent(BaseAgent):
            def __init__(self):
                super().__init__(
                    name="gettest",
                    agent_type=AgentType.UTILITY,
                    description="Get test"
                )
            
            async def _setup(self):
                pass
            
            async def process(self, request: AgentRequest) -> AgentResponse:
                return AgentResponse(
                    result="get",
                    confidence=1.0,
                    reasoning="get"
                )
        
        agent = get_agent("GetTest")
        assert isinstance(agent, BaseAgent)
        assert agent.name == "gettest"
    
    def test_get_agent_with_config(self):
        """Test getting an agent instance with config"""
        @register("ConfigTest")
        class ConfigTestAgent(BaseAgent):
            def __init__(self, config=None):
                super().__init__(
                    name="configtest",
                    agent_type=AgentType.UTILITY,
                    description="Config test",
                    config=config
                )
            
            async def _setup(self):
                pass
            
            async def process(self, request: AgentRequest) -> AgentResponse:
                return AgentResponse(
                    result=self.config.get("test_value", "default"),
                    confidence=1.0,
                    reasoning="config"
                )
        
        config = {"test_value": "custom"}
        agent = get_agent("ConfigTest", config=config)
        assert agent.config["test_value"] == "custom"
    
    def test_list_agents(self):
        """Test listing all registered agents"""
        @register("Agent1")
        class Agent1(BaseAgent):
            def __init__(self):
                super().__init__(
                    name="agent1",
                    agent_type=AgentType.UTILITY,
                    description="Agent 1"
                )
            
            async def _setup(self):
                pass
            
            async def process(self, request: AgentRequest) -> AgentResponse:
                return AgentResponse(result="1", confidence=1.0, reasoning="1")
        
        @register("Agent2")
        class Agent2(BaseAgent):
            def __init__(self):
                super().__init__(
                    name="agent2",
                    agent_type=AgentType.ANALYTICS,
                    description="Agent 2"
                )
            
            async def _setup(self):
                pass
            
            async def process(self, request: AgentRequest) -> AgentResponse:
                return AgentResponse(result="2", confidence=1.0, reasoning="2")
        
        agents = list_agents()
        assert "Agent1" in agents
        assert "Agent2" in agents
        assert len(agents) >= 2
    
    def test_list_agents_by_type(self):
        """Test listing agents by type"""
        @register("UtilAgent")
        class UtilAgent(BaseAgent):
            def __init__(self):
                super().__init__(
                    name="util",
                    agent_type=AgentType.UTILITY,
                    description="Utility agent"
                )
            
            async def _setup(self):
                pass
            
            async def process(self, request: AgentRequest) -> AgentResponse:
                return AgentResponse(result="util", confidence=1.0, reasoning="util")
        
        @register("AnalyticsAgent")
        class TestAnalyticsAgent(BaseAgent):
            def __init__(self):
                super().__init__(
                    name="analytics",
                    agent_type=AgentType.ANALYTICS,
                    description="Analytics agent"
                )
            
            async def _setup(self):
                pass
            
            async def process(self, request: AgentRequest) -> AgentResponse:
                return AgentResponse(result="analytics", confidence=1.0, reasoning="analytics")
        
        util_agents = list_agents_by_type(AgentType.UTILITY)
        analytics_agents = list_agents_by_type(AgentType.ANALYTICS)
        
        assert "UtilAgent" in util_agents
        assert "AnalyticsAgent" in analytics_agents
        assert "UtilAgent" not in analytics_agents
        assert "AnalyticsAgent" not in util_agents
    
    def test_clear_registry(self):
        """Test clearing the registry"""
        @register("ToClear")
        class ToClearAgent(BaseAgent):
            def __init__(self):
                super().__init__(
                    name="toclear",
                    agent_type=AgentType.UTILITY,
                    description="To clear"
                )
            
            async def _setup(self):
                pass
            
            async def process(self, request: AgentRequest) -> AgentResponse:
                return AgentResponse(result="clear", confidence=1.0, reasoning="clear")
        
        assert is_registered("ToClear")
        clear_registry()
        assert not is_registered("ToClear")
        assert len(list_agents()) == 0
    
    def test_get_agent_info(self):
        """Test getting agent information"""
        @register("InfoTest")
        class InfoTestAgent(BaseAgent):
            """Test agent for info retrieval"""
            def __init__(self):
                super().__init__(
                    name="infotest",
                    agent_type=AgentType.UTILITY,
                    description="Info test agent"
                )
            
            async def _setup(self):
                pass
            
            async def process(self, request: AgentRequest) -> AgentResponse:
                return AgentResponse(result="info", confidence=1.0, reasoning="info")
        
        info = get_agent_info("InfoTest")
        
        assert info["class_name"] == "InfoTestAgent"
        assert info["name"] == "infotest"
        assert info["type"] == str(AgentType.UTILITY)
        assert info["description"] == "Info test agent"
        assert "Test agent for info retrieval" in info["docstring"]
    
    def test_duplicate_registration_warning(self, caplog):
        """Test that duplicate registration logs warning"""
        @register("Duplicate")
        class DuplicateAgent1(BaseAgent):
            def __init__(self):
                super().__init__(
                    name="dup1",
                    agent_type=AgentType.UTILITY,
                    description="Duplicate 1"
                )
            
            async def _setup(self):
                pass
            
            async def process(self, request: AgentRequest) -> AgentResponse:
                return AgentResponse(result="dup1", confidence=1.0, reasoning="dup1")
        
        # Register another agent with same name
        @register("Duplicate")
        class DuplicateAgent2(BaseAgent):
            def __init__(self):
                super().__init__(
                    name="dup2",
                    agent_type=AgentType.UTILITY,
                    description="Duplicate 2"
                )
            
            async def _setup(self):
                pass
            
            async def process(self, request: AgentRequest) -> AgentResponse:
                return AgentResponse(result="dup2", confidence=1.0, reasoning="dup2")
        
        # Check that warning was logged
        assert "already registered" in caplog.text
        
        # Check that second registration overwrote the first
        agent = get_agent("Duplicate")
        assert agent.name == "dup2"


class TestAutoRegistration:
    """Test auto-registration functionality"""
    
    def test_auto_register_imports(self):
        """Test that auto_register attempts to import agents"""
        # This test verifies auto_register doesn't crash
        # Even if agents don't exist
        from agents.core.registry import auto_register
        
        # Should not raise any exceptions
        auto_register()
    
    def test_registry_singleton(self):
        """Test registry singleton pattern"""
        from agents.core.registry import get_registry
        
        registry1 = get_registry()
        registry2 = get_registry()
        
        assert registry1 is registry2
        assert 'register' in registry1
        assert 'resolve' in registry1
        assert 'get_agent' in registry1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])