"""
Simple test script for tools and events registration.

Run: python -m flow.registry_test
"""
import asyncio
from pydantic import BaseModel, Field

from flow.tools.base import BaseTool, ToolCategory
from flow.tools.registry import register_tool, tool_registry

from flow.events.base import BaseEvent, EventType
from flow.events.registry import register_event, event_registry


# Define a test tool
@register_tool("test_add")
class TestAddTool(BaseTool):
    name = "test_add"
    description = "Add two numbers"
    category = ToolCategory.TRANSFORMATION
    
    class Input(BaseModel):
        a: float = Field(..., description="First number")
        b: float = Field(..., description="Second number")
    
    class Output(BaseModel):
        result: float = Field(..., description="Sum")
    
    async def execute(self, inputs: Input) -> Output:
        return self.Output(result=inputs.a + inputs.b)


# Define a test event
@register_event("test_notification")
class TestNotificationEvent(BaseEvent):
    event_name = "test_notification"
    description = "Test notification event"
    event_type = EventType.INTERNAL
    
    class Payload(BaseModel):
        message: str = Field(..., description="Notification message")
        priority: str = Field(default="normal", description="Priority level")


async def test_tools():
    """Test tool registration and execution."""
    print("\n=== Testing Tool Registry ===")
    
    # Discover tools from entire codebase
    print("Scanning entire codebase for tools...")
    stats = tool_registry.discover_from_paths([
        "flow",                # Flow directory
        "agents",              # Agents directory
        "core_platform",       # Core platform
        "orchestrator",        # Orchestrator
        "api_gateway",         # API gateway
    ])
    print(f"✓ Discovered: {stats['registered_tools']} new tools from {stats['imported_modules']} modules")
    print(f"✓ Scanned: {stats['scanned_modules']} modules, Failed: {stats['failed_modules']}")
    
    # List registered tools
    tools = tool_registry.list_tools()
    print(f"✓ Total registered tools: {len(tools)} - {tools}")
    
    # Get tool metadata
    metadata = tool_registry.get_tool_metadata("test_add")
    print(f"✓ Tool description: {metadata.description}")
    print(f"✓ Tool category: {metadata.category.value}")
    
    # Get and execute tool
    tool = tool_registry.get_tool("test_add")
    result = await tool.run({"a": 5, "b": 3})
    print(f"✓ Tool execution: 5 + 3 = {result['result']}")
    
    assert result['result'] == 8, "Tool execution failed!"
    print("✓ All tool tests passed!")


async def test_events():
    """Test event registration."""
    print("\n=== Testing Event Registry ===")
    
    # Discover events from entire codebase
    print("Scanning entire codebase for events...")
    stats = event_registry.discover_from_paths([
        "flow",                # Flow directory
        "agents",              # Agents directory
        "core_platform",       # Core platform
        "api_gateway",         # API gateway
    ])
    print(f"✓ Discovered: {stats['registered_events']} new events from {stats['imported_modules']} modules")
    print(f"✓ Scanned: {stats['scanned_modules']} modules, Failed: {stats['failed_modules']}")
    
    # List registered events
    events = event_registry.list_events()
    print(f"✓ Total registered events: {len(events)} - {events}")
    
    # Get event metadata
    metadata = event_registry.get_event_metadata("test_notification")
    print(f"✓ Event description: {metadata.description}")
    print(f"✓ Event type: {metadata.event_type.value}")
    
    # Validate payload
    test_payload = {"message": "Test", "priority": "high"}
    error = event_registry.validate_event_payload("test_notification", test_payload)
    print(f"✓ Payload validation: {'passed' if error is None else f'failed - {error}'}")
    
    assert error is None, "Payload validation failed!"
    print("✓ All event tests passed!")


async def main():
    print("=" * 50)
    print("Tool & Event Registry Test")
    print("=" * 50)
    
    try:
        await test_tools()
        await test_events()
        
        print("\n" + "=" * 50)
        print("✅ ALL TESTS PASSED!")
        print("=" * 50)
        return 0
        
    except Exception as e:
        print(f"\n❌ TEST FAILED: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit(asyncio.run(main()))
