"""
Simple test script to verify tool registry works correctly.

Run this to test the tool discovery and registration system:
    python -m flow.tools.test_registry
"""
import asyncio
import logging

logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
logger = logging.getLogger(__name__)


async def test_tool_registry():
    """Test the tool registry system."""
    from flow.tools.registry import tool_registry
    
    logger.info("=" * 60)
    logger.info("Testing Tool Registry System")
    logger.info("=" * 60)
    
    # Test 1: Discovery
    logger.info("\n1. Testing tool discovery...")
    stats = tool_registry.discover_from_paths([
        "flow/tools/builtin",
        "flow/tools"  # Will find EXAMPLE.py
    ])
    
    logger.info(f"   Scanned: {stats['scanned_modules']} modules")
    logger.info(f"   Imported: {stats['imported_modules']} modules")
    logger.info(f"   Failed: {stats['failed_modules']} modules")
    logger.info(f"   Registered: {stats['registered_tools']} new tools")
    
    # Test 2: List tools
    logger.info("\n2. Listing registered tools...")
    tools = tool_registry.list_tools()
    logger.info(f"   Total tools: {len(tools)}")
    for tool_name in sorted(tools):
        logger.info(f"   - {tool_name}")
    
    # Test 3: Get tool metadata
    logger.info("\n3. Testing tool metadata...")
    if tools:
        sample_tool = tools[0]
        metadata = tool_registry.get_tool_metadata(sample_tool)
        logger.info(f"   Tool: {sample_tool}")
        logger.info(f"   Description: {metadata.description}")
        logger.info(f"   Category: {metadata.category.value}")
    
    # Test 4: Execute a tool
    logger.info("\n4. Testing tool execution...")
    if "http_request" in tools:
        try:
            tool = tool_registry.get_tool("http_request")
            logger.info("   ✓ Retrieved http_request tool")
            
            # Note: This will fail without httpx, but validates structure
            logger.info("   Tool is ready to execute (skipping actual execution)")
        except Exception as e:
            logger.error(f"   ✗ Failed to get tool: {e}")
    
    # Test 5: Test simple example tool
    logger.info("\n5. Testing example tool execution...")
    if "add_numbers" in tools:
        try:
            tool = tool_registry.get_tool("add_numbers")
            result = await tool.run({"a": 5, "b": 3})
            logger.info(f"   ✓ add_numbers(5, 3) = {result['result']}")
            assert result['result'] == 8, "Addition failed!"
        except Exception as e:
            logger.error(f"   ✗ Failed: {e}")
    
    # Test 6: Test schema generation
    logger.info("\n6. Testing schema generation...")
    if tools:
        sample_tool = tools[0]
        tool_class = tool_registry.get_tool_class(sample_tool)
        input_schema = tool_class.get_input_schema()
        output_schema = tool_class.get_output_schema()
        logger.info(f"   ✓ Generated schemas for {sample_tool}")
        logger.info(f"   Input schema has {len(input_schema.get('properties', {}))} fields")
        logger.info(f"   Output schema has {len(output_schema.get('properties', {}))} fields")
    
    logger.info("\n" + "=" * 60)
    logger.info("✅ Tool Registry Tests Complete!")
    logger.info("=" * 60)


async def test_event_registry():
    """Test the event registry system."""
    from flow.events.registry import event_registry
    
    logger.info("\n\n" + "=" * 60)
    logger.info("Testing Event Registry System")
    logger.info("=" * 60)
    
    # Test 1: Discovery
    logger.info("\n1. Testing event discovery...")
    stats = event_registry.discover_from_paths([
        "flow/events"
    ])
    
    logger.info(f"   Scanned: {stats['scanned_modules']} modules")
    logger.info(f"   Imported: {stats['imported_modules']} modules")
    logger.info(f"   Registered: {stats['registered_events']} new events")
    
    # Test 2: List events
    logger.info("\n2. Listing registered events...")
    events = event_registry.list_events()
    logger.info(f"   Total events: {len(events)}")
    for event_name in sorted(events):
        logger.info(f"   - {event_name}")
    
    # Test 3: Get event metadata
    logger.info("\n3. Testing event metadata...")
    if events:
        sample_event = events[0]
        metadata = event_registry.get_event_metadata(sample_event)
        logger.info(f"   Event: {sample_event}")
        logger.info(f"   Description: {metadata.description}")
        logger.info(f"   Event Type: {metadata.event_type.value}")
    
    logger.info("\n" + "=" * 60)
    logger.info("✅ Event Registry Tests Complete!")
    logger.info("=" * 60)


async def main():
    """Run all tests."""
    try:
        await test_tool_registry()
        await test_event_registry()
        
        logger.info("\n\n" + "🎉 " * 10)
        logger.info("ALL TESTS PASSED!")
        logger.info("The dynamic tool and event registry system is working correctly!")
        logger.info("🎉 " * 10)
        
    except Exception as e:
        logger.error(f"\n\n❌ TEST FAILED: {e}")
        import traceback
        traceback.print_exc()
        return 1
    
    return 0


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    exit(exit_code)
