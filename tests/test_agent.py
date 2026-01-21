"""Tests for AIWatcherChat Agent."""

import sys
import asyncio
import logging
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Configure logging
logging.basicConfig(level=logging.WARNING)


def test_agent_initialization():
    """Test AIWatcherChat agent initialization."""
    print("\nTesting agent initialization...")

    try:
        from src.agent import AIWatcherChat

        try:
            # Test with dummy API key
            agent = AIWatcherChat(api_key="test_api_key_dummy")

            if not agent.model_name:
                print("  [FAIL] Agent should have model name")
                return False

            print(f"  [OK] Agent initialized with model: {agent.model_name}")

            # Test default values
            if agent.temperature != 0.7:
                print(f"  [FAIL] Default temperature should be 0.7, got {agent.temperature}")
                return False

            if agent.max_tokens != 2048:
                print(f"  [FAIL] Default max_tokens should be 2048, got {agent.max_tokens}")
                return False

            print("  [OK] Default configuration values set correctly")

            return True

        except ImportError as e:
            print(f"  [WARNING] google-generativeai not installed: {e}")
            print("  [INFO] Install with: pip install google-generativeai")
            return True  # Not a failure, just missing optional dependency

    except Exception as e:
        print(f"  [FAIL] Unexpected error: {e}")
        return False


def test_model_selection():
    """Test model selection."""
    print("\nTesting model selection...")

    try:
        from src.agent import AIWatcherChat

        try:
            # Test with shorthand
            agent1 = AIWatcherChat(api_key="test_key", model="flash")
            if "flash" not in agent1.model_name.lower():
                print(f"  [FAIL] Model should contain 'flash', got {agent1.model_name}")
                return False

            print(f"  [OK] Shorthand model 'flash' resolved to: {agent1.model_name}")

            # Test with full model name
            agent2 = AIWatcherChat(api_key="test_key", model="gemini-pro")
            if agent2.model_name != "gemini-pro":
                print(f"  [FAIL] Full model name should be preserved")
                return False

            print("  [OK] Full model name preserved")

            return True

        except ImportError:
            print("  [INFO] google-generativeai not installed, skipping test")
            return True

    except Exception as e:
        print(f"  [FAIL] Unexpected error: {e}")
        return False


async def test_tool_extraction():
    """Test extracting tool requests from response text."""
    print("\nTesting tool request extraction...")

    try:
        from src.agent import AIWatcherChat

        try:
            agent = AIWatcherChat(api_key="test_key")

            # Test single tool request
            response = """I'll check the user state for you.
<tool_request>
{
    "tool": "get_user_state",
    "parameters": {
        "chat_id": "123456"
    }
}
</tool_request>
Let me get that information."""

            tool_requests = await agent.extract_tool_requests(response)

            if len(tool_requests) != 1:
                print(f"  [FAIL] Should extract 1 tool request, got {len(tool_requests)}")
                return False

            if tool_requests[0]["tool"] != "get_user_state":
                print(f"  [FAIL] Wrong tool name: {tool_requests[0]['tool']}")
                return False

            if tool_requests[0]["parameters"]["chat_id"] != "123456":
                print("  [FAIL] Wrong parameter value")
                return False

            print("  [OK] Extracts single tool request correctly")

            # Test multiple tool requests
            response_multi = """I'll check both devices and events.
<tool_request>
{
    "tool": "list_user_devices",
    "parameters": {
        "user_id": "user1"
    }
}
</tool_request>
Now let me get the events:
<tool_request>
{
    "tool": "query_events",
    "parameters": {
        "device_id": "device1",
        "hours": 24
    }
}
</tool_request>"""

            tool_requests = await agent.extract_tool_requests(response_multi)

            if len(tool_requests) != 2:
                print(f"  [FAIL] Should extract 2 tool requests, got {len(tool_requests)}")
                return False

            print("  [OK] Extracts multiple tool requests correctly")

            # Test response with no tool requests
            response_none = "Here's some information without using tools."

            tool_requests = await agent.extract_tool_requests(response_none)

            if len(tool_requests) != 0:
                print(f"  [FAIL] Should extract 0 tool requests, got {len(tool_requests)}")
                return False

            print("  [OK] Handles responses without tool requests")

            # Test malformed JSON
            response_bad = """<tool_request>
{
    "tool": "test",
    "invalid_json":
}
</tool_request>"""

            tool_requests = await agent.extract_tool_requests(response_bad)

            if len(tool_requests) != 0:
                print("  [FAIL] Should skip malformed JSON")
                return False

            print("  [OK] Handles malformed JSON gracefully")

            return True

        except ImportError:
            print("  [INFO] google-generativeai not installed, skipping test")
            return True

    except Exception as e:
        print(f"  [FAIL] Unexpected error: {e}")
        return False


def test_error_detection():
    """Test error type detection."""
    print("\nTesting error detection...")

    try:
        from src.agent import AIWatcherChat

        try:
            agent = AIWatcherChat(api_key="test_key")

            # Test rate limit detection
            class MockRateLimitError(Exception):
                def __str__(self):
                    return "rate limit exceeded"

            if not agent._is_rate_limit_error(MockRateLimitError()):
                print("  [FAIL] Should detect rate limit error")
                return False

            print("  [OK] Detects rate limit errors")

            # Test auth error detection
            class MockAuthError(Exception):
                def __str__(self):
                    return "invalid api key"

            if not agent._is_auth_error(MockAuthError()):
                print("  [FAIL] Should detect auth error")
                return False

            print("  [OK] Detects authentication errors")

            # Test retriable error detection
            class MockTimeoutError(Exception):
                def __str__(self):
                    return "timeout"

            if not agent._is_retriable_error(MockTimeoutError()):
                print("  [FAIL] Should detect retriable error")
                return False

            print("  [OK] Detects retriable errors")

            return True

        except ImportError:
            print("  [INFO] google-generativeai not installed, skipping test")
            return True

    except Exception as e:
        print(f"  [FAIL] Unexpected error: {e}")
        return False


def test_prompt_formatting():
    """Test prompt formatting."""
    print("\nTesting prompt formatting...")

    try:
        from src.agent import AIWatcherChat

        try:
            agent = AIWatcherChat(api_key="test_key")

            system_prompt = "You are a helpful assistant"
            messages = [
                {"role": "user", "content": "Hello"},
                {"role": "assistant", "content": "Hi there!"},
                {"role": "user", "content": "How are you?"}
            ]

            formatted = agent._format_prompt(system_prompt, messages)

            # Check system prompt is included
            if "SYSTEM:" not in formatted or system_prompt not in formatted:
                print("  [FAIL] System prompt should be included")
                return False

            print("  [OK] System prompt included")

            # Check all messages are included
            for msg in messages:
                if msg["content"] not in formatted:
                    print(f"  [FAIL] Message not in prompt: {msg['content']}")
                    return False

            print("  [OK] All messages included in formatted prompt")

            return True

        except ImportError:
            print("  [INFO] google-generativeai not installed, skipping test")
            return True

    except Exception as e:
        print(f"  [FAIL] Unexpected error: {e}")
        return False


def test_statistics():
    """Test statistics tracking."""
    print("\nTesting statistics...")

    try:
        from src.agent import AIWatcherChat

        try:
            agent = AIWatcherChat(api_key="test_key")

            # Initial statistics
            stats = agent.get_statistics()

            if stats["call_count"] != 0:
                print("  [FAIL] Initial call count should be 0")
                return False

            if stats["error_count"] != 0:
                print("  [FAIL] Initial error count should be 0")
                return False

            print("  [OK] Initial statistics are zero")

            # Manually increment for testing
            agent.call_count = 10
            agent.error_count = 2

            stats = agent.get_statistics()

            if stats["call_count"] != 10:
                print(f"  [FAIL] Call count should be 10, got {stats['call_count']}")
                return False

            if stats["error_count"] != 2:
                print(f"  [FAIL] Error count should be 2, got {stats['error_count']}")
                return False

            # Check success rate calculation
            expected_success_rate = 0.8  # (10 - 2) / 10
            if abs(stats["success_rate"] - expected_success_rate) > 0.01:
                print(f"  [FAIL] Success rate should be {expected_success_rate}, got {stats['success_rate']}")
                return False

            print("  [OK] Statistics calculated correctly")

            # Test reset
            agent.reset_statistics()

            stats = agent.get_statistics()

            if stats["call_count"] != 0 or stats["error_count"] != 0:
                print("  [FAIL] Statistics should be reset to zero")
                return False

            print("  [OK] Statistics reset works")

            return True

        except ImportError:
            print("  [INFO] google-generativeai not installed, skipping test")
            return True

    except Exception as e:
        print(f"  [FAIL] Unexpected error: {e}")
        return False


def main():
    """Run all validation tests."""
    print("=" * 60)
    print("AIWatcherChat Agent Validation")
    print("=" * 60)

    results = []

    # Synchronous tests
    results.append(("Agent Initialization", test_agent_initialization()))
    results.append(("Model Selection", test_model_selection()))
    results.append(("Error Detection", test_error_detection()))
    results.append(("Prompt Formatting", test_prompt_formatting()))
    results.append(("Statistics Tracking", test_statistics()))

    # Asynchronous tests
    results.append(("Tool Extraction", asyncio.run(test_tool_extraction())))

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
        print("[SUCCESS] All AIWatcherChat agent validations passed!")
        print("\nNote: To test actual API calls, set up Gemini API key and run:")
        print("  python -c 'from tests.test_agent import manual_test; import asyncio; asyncio.run(manual_test())'")
        return 0
    else:
        print("[FAILED] Some validations failed.")
        return 1


async def manual_test():
    """
    Manual test for actual Gemini API calls.

    Configure GEMINI_API_KEY environment variable or edit this function.
    """
    import os

    print("\n" + "=" * 60)
    print("Manual Gemini API Test")
    print("=" * 60)

    # Get API key from environment
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        print("\n[ERROR] GEMINI_API_KEY environment variable not set")
        print("Set it with: export GEMINI_API_KEY='your-api-key'")
        return

    try:
        from src.agent import AIWatcherChat

        agent = AIWatcherChat(api_key=api_key, model="flash")

        print(f"\nAgent: {agent}")
        print("Calling Gemini API...")

        response = await agent.generate(
            system_prompt="You are a helpful assistant",
            messages=[
                {"role": "user", "content": "Hello! Please respond briefly."}
            ]
        )

        print(f"\n[SUCCESS] Response received:")
        print(f"{response}")

        # Show statistics
        stats = agent.get_statistics()
        print(f"\nStatistics:")
        print(f"  Calls: {stats['call_count']}")
        print(f"  Errors: {stats['error_count']}")
        print(f"  Success rate: {stats['success_rate']:.1%}")

    except ImportError as e:
        print(f"\n[ERROR] Missing dependency: {e}")
        print("Install with: pip install google-generativeai")

    except Exception as e:
        print(f"\n[ERROR] API test failed: {e}")


if __name__ == '__main__':
    sys.exit(main())
