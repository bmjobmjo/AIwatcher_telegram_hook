"""Tests for tool registry."""

import sys
import asyncio
import shutil
import logging
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.database import LocalDB
from src.tools.registry import ToolRegistry, get_tool_registry


# Configure logging for tests
logging.basicConfig(level=logging.WARNING)


async def setup_test_registry():
    """Create test database and registry."""
    test_dir = Path("./test_registry_temp")
    if test_dir.exists():
        shutil.rmtree(test_dir)

    db = LocalDB(str(test_dir))

    # Create registry
    registry = ToolRegistry(db)

    return db, registry, test_dir


async def test_tool_registration():
    """Test that all tools are registered."""
    print("\nTesting tool registration...")

    db, registry, test_dir = await setup_test_registry()

    # Check total count (7 DB + 4 OTP = 11 tools without email)
    tool_count = len(registry.tools)

    if tool_count < 11:
        print(f"  [FAIL] Expected at least 11 tools, got {tool_count}")
        shutil.rmtree(test_dir)
        return False

    print(f"  [OK] Registered {tool_count} tools")

    # Check specific tools exist
    required_tools = [
        # Database tools
        "get_user_state",
        "save_user_state",
        "query_prompts",
        "create_prompt",
        "delete_prompt",
        "query_events",
        "list_user_devices",
        # OTP tools
        "generate_otp",
        "verify_otp",
        "lookup_email",
        "resend_otp"
    ]

    for tool_name in required_tools:
        if tool_name not in registry.tools:
            print(f"  [FAIL] Missing required tool: {tool_name}")
            shutil.rmtree(test_dir)
            return False

    print(f"  [OK] All {len(required_tools)} required tools present")

    shutil.rmtree(test_dir)
    return True


async def test_tool_execution():
    """Test executing tools by name."""
    print("\nTesting tool execution...")

    db, registry, test_dir = await setup_test_registry()

    # Test executing a database tool
    result = await registry.execute(
        action="get_user_state",
        parameters={"chat_id": "test_chat"}
    )

    if not result.get("success"):
        print(f"  [FAIL] Tool execution failed: {result.get('error')}")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Successfully executed get_user_state tool")

    # Verify response format
    if "data" not in result:
        print("  [FAIL] Response should include 'data' field")
        shutil.rmtree(test_dir)
        return False

    if "message" not in result:
        print("  [FAIL] Response should include 'message' field")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Response format is consistent")

    shutil.rmtree(test_dir)
    return True


async def test_invalid_tool():
    """Test handling of invalid tool names."""
    print("\nTesting invalid tool handling...")

    db, registry, test_dir = await setup_test_registry()

    # Try to execute non-existent tool
    result = await registry.execute(
        action="nonexistent_tool",
        parameters={}
    )

    if result.get("success"):
        print("  [FAIL] Should return error for invalid tool")
        shutil.rmtree(test_dir)
        return False

    if "not found" not in result.get("error", "").lower():
        print("  [FAIL] Error message should indicate tool not found")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Returns error for invalid tool name")

    # Check that available tools are listed
    if "available_tools" not in result.get("data", {}):
        print("  [FAIL] Should include available tools in error response")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Error response includes available tools")

    shutil.rmtree(test_dir)
    return True


async def test_list_tools():
    """Test listing all registered tools."""
    print("\nTesting list_tools...")

    db, registry, test_dir = await setup_test_registry()

    tools = registry.list_tools()

    if not isinstance(tools, list):
        print("  [FAIL] list_tools should return a list")
        shutil.rmtree(test_dir)
        return False

    if len(tools) == 0:
        print("  [FAIL] Should have registered tools")
        shutil.rmtree(test_dir)
        return False

    print(f"  [OK] Returns list of {len(tools)} tools")

    # Verify all returned items are strings
    if not all(isinstance(name, str) for name in tools):
        print("  [FAIL] All tool names should be strings")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] All tool names are strings")

    shutil.rmtree(test_dir)
    return True


async def test_get_tool_info():
    """Test getting tool information."""
    print("\nTesting get_tool_info...")

    db, registry, test_dir = await setup_test_registry()

    # Get info for existing tool
    info = registry.get_tool_info("get_user_state")

    if info is None:
        print("  [FAIL] Should return info for existing tool")
        shutil.rmtree(test_dir)
        return False

    # Check required fields
    required_fields = ["name", "description", "version", "execution_count"]

    for field in required_fields:
        if field not in info:
            print(f"  [FAIL] Missing required field: {field}")
            shutil.rmtree(test_dir)
            return False

    print("  [OK] Tool info includes all required fields")

    # Test non-existent tool
    info = registry.get_tool_info("nonexistent")

    if info is not None:
        print("  [FAIL] Should return None for non-existent tool")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Returns None for non-existent tool")

    shutil.rmtree(test_dir)
    return True


async def test_execution_tracking():
    """Test execution count tracking."""
    print("\nTesting execution tracking...")

    db, registry, test_dir = await setup_test_registry()

    tool_name = "get_user_state"

    # Get initial count
    initial_count = registry.execution_count.get(tool_name, 0)

    # Execute tool
    await registry.execute(tool_name, {"chat_id": "test"})

    # Check count increased
    new_count = registry.execution_count.get(tool_name, 0)

    if new_count != initial_count + 1:
        print(f"  [FAIL] Execution count should increase (was {initial_count}, now {new_count})")
        shutil.rmtree(test_dir)
        return False

    print(f"  [OK] Execution count tracked correctly")

    # Execute multiple times
    for i in range(5):
        await registry.execute(tool_name, {"chat_id": f"test_{i}"})

    final_count = registry.execution_count.get(tool_name, 0)

    if final_count != initial_count + 6:
        print(f"  [FAIL] Count should be {initial_count + 6}, got {final_count}")
        shutil.rmtree(test_dir)
        return False

    print(f"  [OK] Multiple executions tracked correctly")

    shutil.rmtree(test_dir)
    return True


async def test_statistics():
    """Test statistics gathering."""
    print("\nTesting statistics...")

    db, registry, test_dir = await setup_test_registry()

    # Execute some tools
    await registry.execute("get_user_state", {"chat_id": "test1"})
    await registry.execute("get_user_state", {"chat_id": "test2"})
    await registry.execute("lookup_email", {"email": "test@example.com"})

    # Get statistics
    stats = registry.get_statistics()

    if "total_tools" not in stats:
        print("  [FAIL] Statistics should include total_tools")
        shutil.rmtree(test_dir)
        return False

    if "total_executions" not in stats:
        print("  [FAIL] Statistics should include total_executions")
        shutil.rmtree(test_dir)
        return False

    if stats["total_executions"] != 3:
        print(f"  [FAIL] Should have 3 total executions, got {stats['total_executions']}")
        shutil.rmtree(test_dir)
        return False

    print(f"  [OK] Statistics collected correctly")

    # Check most used tool
    if stats["most_used"] != "get_user_state":
        print(f"  [FAIL] Most used should be 'get_user_state', got {stats['most_used']}")
        shutil.rmtree(test_dir)
        return False

    print(f"  [OK] Most used tool identified correctly")

    shutil.rmtree(test_dir)
    return True


async def test_batch_execution():
    """Test batch execution of multiple tools."""
    print("\nTesting batch execution...")

    db, registry, test_dir = await setup_test_registry()

    # Prepare test data
    await db.set('users', 'user1', {
        'userName': 'testuser',
        'email': 'test@example.com'
    })

    # Execute batch
    actions = [
        {"action": "get_user_state", "parameters": {"chat_id": "chat1"}},
        {"action": "lookup_email", "parameters": {"email": "test@example.com"}},
        {"action": "get_user_state", "parameters": {"chat_id": "chat2"}}
    ]

    results = await registry.execute_batch(actions)

    if len(results) != 3:
        print(f"  [FAIL] Should return 3 results, got {len(results)}")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Batch execution returns all results")

    # Check all succeeded
    if not all(r.get("success") for r in results):
        print("  [FAIL] All batch executions should succeed")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] All batch operations succeeded")

    shutil.rmtree(test_dir)
    return True


async def test_singleton():
    """Test singleton pattern."""
    print("\nTesting singleton pattern...")

    db, registry1, test_dir = await setup_test_registry()

    # Get singleton instance
    from src.tools.registry import get_tool_registry, _registry_instance

    singleton1 = get_tool_registry(db, force_new=True)
    singleton2 = get_tool_registry()

    if singleton1 is not singleton2:
        print("  [FAIL] Singleton should return same instance")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Singleton returns same instance")

    # Force new instance
    singleton3 = get_tool_registry(db, force_new=True)

    if singleton1 is singleton3:
        print("  [FAIL] force_new should create new instance")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] force_new creates new instance")

    shutil.rmtree(test_dir)
    return True


async def main():
    """Run all validation tests."""
    print("=" * 60)
    print("Tool Registry Validation")
    print("=" * 60)

    results = []

    results.append(("Tool Registration", await test_tool_registration()))
    results.append(("Tool Execution", await test_tool_execution()))
    results.append(("Invalid Tool Handling", await test_invalid_tool()))
    results.append(("List Tools", await test_list_tools()))
    results.append(("Get Tool Info", await test_get_tool_info()))
    results.append(("Execution Tracking", await test_execution_tracking()))
    results.append(("Statistics", await test_statistics()))
    results.append(("Batch Execution", await test_batch_execution()))
    results.append(("Singleton Pattern", await test_singleton()))

    print("\n" + "=" * 60)
    print("Summary")
    print("=" * 60)

    all_passed = True
    for test_name, passed in results:
        status = "[PASS]" if passed else "[FAIL]"
        print(f"  {status} {test_name}")
        if not passed:
            all_passed = False

    print("=" * 60)

    if all_passed:
        print("[SUCCESS] All tool registry validations passed!")
        return 0
    else:
        print("[FAILED] Some validations failed.")
        return 1


if __name__ == '__main__':
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
