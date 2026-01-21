"""Tests for BaseTool interface and implementations."""

import sys
import asyncio
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.tools import BaseTool, ToolResponse, ToolRegistry, ErrorCode
from src.tools.example_tool import EchoTool, CalculatorTool


def test_abstract_base_class():
    """Test that BaseTool is properly abstract."""
    print("Testing abstract base class...")

    # Try to instantiate BaseTool directly (should fail)
    try:
        # This should raise TypeError because BaseTool has abstract methods
        tool = BaseTool()
        print("  [FAIL] BaseTool should not be instantiable")
        return False
    except TypeError as e:
        if "abstract" in str(e).lower():
            print("  [OK] BaseTool is properly abstract")
            return True
        else:
            print(f"  [FAIL] Unexpected error: {e}")
            return False


def test_incomplete_subclass():
    """Test that subclass without execute() cannot be instantiated."""
    print("\nTesting incomplete subclass...")

    # Create a subclass without implementing execute()
    class IncompleteTool(BaseTool):
        name = "incomplete"
        description = "Incomplete tool"

    try:
        tool = IncompleteTool()
        print("  [FAIL] Incomplete tool should not be instantiable")
        return False
    except TypeError as e:
        if "execute" in str(e).lower():
            print("  [OK] Incomplete tool cannot be instantiated")
            return True
        else:
            print(f"  [WARNING] Unexpected error: {e}")
            return True  # Still counts as pass since it failed to instantiate


def test_tool_without_metadata():
    """Test that tool without name/description raises error."""
    print("\nTesting tool without metadata...")

    # Tool without name
    class NoNameTool(BaseTool):
        description = "Tool without name"

        async def execute(self, **kwargs):
            return self.success_response()

    try:
        tool = NoNameTool()
        print("  [FAIL] Tool without name should raise ValueError")
        return False
    except ValueError as e:
        if "name" in str(e).lower():
            print("  [OK] Tool without name raises ValueError")
        else:
            print(f"  [WARNING] Unexpected error: {e}")

    # Tool without description
    class NoDescTool(BaseTool):
        name = "no_desc"

        async def execute(self, **kwargs):
            return self.success_response()

    try:
        tool = NoDescTool()
        print("  [FAIL] Tool without description should raise ValueError")
        return False
    except ValueError as e:
        if "description" in str(e).lower():
            print("  [OK] Tool without description raises ValueError")
            return True
        else:
            print(f"  [WARNING] Unexpected error: {e}")
            return True


async def test_success_response_format():
    """Test that success responses have correct format."""
    print("\nTesting success response format...")

    tool = EchoTool()
    result = await tool.execute(message="test")

    # Check required fields
    if not isinstance(result, dict):
        print("  [FAIL] Response should be a dictionary")
        return False

    if result.get("success") != True:
        print("  [FAIL] Success response should have success=True")
        return False

    if "message" not in result:
        print("  [FAIL] Success response should have 'message' field")
        return False

    if "data" not in result:
        print("  [FAIL] Success response should have 'data' field")
        return False

    print("  [OK] Success response format is correct")
    print(f"       Response: {result}")
    return True


async def test_error_response_format():
    """Test that error responses have correct format."""
    print("\nTesting error response format...")

    tool = CalculatorTool()

    # Trigger an error (divide by zero)
    result = await tool.execute(operation="divide", a=5, b=0)

    # Check required fields
    if result.get("success") != False:
        print("  [FAIL] Error response should have success=False")
        return False

    if "error" not in result:
        print("  [FAIL] Error response should have 'error' field")
        return False

    if "code" not in result:
        print("  [FAIL] Error response should have 'code' field")
        return False

    print("  [OK] Error response format is correct")
    print(f"       Response: {result}")
    return True


async def test_parameter_validation():
    """Test parameter validation helpers."""
    print("\nTesting parameter validation...")

    tool = EchoTool()

    # Test missing required parameter
    result = await tool.execute(message=None)

    if result.get("success") != False:
        print("  [FAIL] Missing parameter should return error")
        return False

    if result.get("code") != ErrorCode.MISSING_PARAMETER:
        print("  [FAIL] Missing parameter should have correct error code")
        return False

    print("  [OK] Parameter validation works correctly")
    return True


async def test_example_tools():
    """Test example tool implementations."""
    print("\nTesting example tools...")

    # Test EchoTool
    echo = EchoTool()
    result = await echo.execute(message="Hello World", prefix="Bot")

    if not result.get("success"):
        print(f"  [FAIL] EchoTool failed: {result.get('error')}")
        return False

    if result["data"]["echoed"] != "Bot: Hello World":
        print("  [FAIL] EchoTool produced incorrect output")
        return False

    print("  [OK] EchoTool works correctly")

    # Test CalculatorTool
    calc = CalculatorTool()

    # Test addition
    result = await calc.execute(operation="add", a=5, b=3)
    if not result.get("success") or result["data"]["result"] != 8:
        print("  [FAIL] CalculatorTool addition failed")
        return False

    # Test division
    result = await calc.execute(operation="divide", a=10, b=2)
    if not result.get("success") or result["data"]["result"] != 5:
        print("  [FAIL] CalculatorTool division failed")
        return False

    print("  [OK] CalculatorTool works correctly")
    return True


def test_tool_registry():
    """Test tool registry functionality."""
    print("\nTesting tool registry...")

    registry = ToolRegistry()

    # Register tools
    echo = EchoTool()
    calc = CalculatorTool()

    registry.register(echo)
    registry.register(calc)

    # Test list_tools
    tools = registry.list_tools()
    if set(tools) != {"echo", "calculator"}:
        print(f"  [FAIL] Registry should contain both tools, got: {tools}")
        return False

    print("  [OK] Tool registration works")

    # Test get_tool
    retrieved = registry.get_tool("echo")
    if retrieved is None or retrieved.name != "echo":
        print("  [FAIL] Could not retrieve registered tool")
        return False

    print("  [OK] Tool retrieval works")

    # Test duplicate registration
    try:
        registry.register(echo)
        print("  [FAIL] Should not allow duplicate registration")
        return False
    except ValueError:
        print("  [OK] Duplicate registration prevented")

    return True


async def test_registry_execution():
    """Test executing tools through registry."""
    print("\nTesting registry execution...")

    registry = ToolRegistry()
    registry.register(EchoTool())

    # Execute tool by name
    result = await registry.execute_tool("echo", message="Test", prefix="Registry")

    if not result.get("success"):
        print(f"  [FAIL] Registry execution failed: {result.get('error')}")
        return False

    if result["data"]["echoed"] != "Registry: Test":
        print("  [FAIL] Registry execution produced incorrect result")
        return False

    print("  [OK] Registry execution works")

    # Test non-existent tool
    result = await registry.execute_tool("nonexistent", param="value")

    if result.get("success") != False:
        print("  [FAIL] Non-existent tool should return error")
        return False

    if result.get("code") != ErrorCode.RESOURCE_NOT_FOUND:
        print("  [FAIL] Non-existent tool should have correct error code")
        return False

    print("  [OK] Registry handles non-existent tools correctly")
    return True


async def test_safe_execute():
    """Test safe_execute wrapper."""
    print("\nTesting safe_execute wrapper...")

    # Create a tool that raises an exception
    class FailingTool(BaseTool):
        name = "failing"
        description = "Tool that always fails"

        async def execute(self, **kwargs):
            raise RuntimeError("Intentional failure")

    tool = FailingTool()
    result = await tool.safe_execute()

    if result.get("success") != False:
        print("  [FAIL] safe_execute should return error response")
        return False

    if result.get("code") != ErrorCode.OPERATION_FAILED:
        print("  [FAIL] safe_execute should have correct error code")
        return False

    print("  [OK] safe_execute handles exceptions correctly")
    return True


async def main():
    """Run all validation tests."""
    print("=" * 60)
    print("BaseTool Interface Validation")
    print("=" * 60)

    results = []

    # Synchronous tests
    results.append(("Abstract Base Class", test_abstract_base_class()))
    results.append(("Incomplete Subclass", test_incomplete_subclass()))
    results.append(("Tool Metadata Validation", test_tool_without_metadata()))
    results.append(("Tool Registry", test_tool_registry()))

    # Asynchronous tests
    results.append(("Success Response Format", await test_success_response_format()))
    results.append(("Error Response Format", await test_error_response_format()))
    results.append(("Parameter Validation", await test_parameter_validation()))
    results.append(("Example Tools", await test_example_tools()))
    results.append(("Registry Execution", await test_registry_execution()))
    results.append(("Safe Execute", await test_safe_execute()))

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
        print("[SUCCESS] All validations passed!")
        return 0
    else:
        print("[FAILED] Some validations failed.")
        return 1


if __name__ == '__main__':
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
