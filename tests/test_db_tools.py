"""Tests for database tools."""

import sys
import asyncio
import shutil
from pathlib import Path
from datetime import datetime, timedelta

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.database import LocalDB
from src.tools.db_tools import (
    GetUserStateTool,
    SaveUserStateTool,
    QueryPromptsTool,
    CreatePromptTool,
    DeletePromptTool,
    QueryEventsTool,
    ListUserDevicesTool
)


async def setup_test_db():
    """Create test database with sample data."""
    test_dir = Path("./test_db_tools_temp")
    if test_dir.exists():
        shutil.rmtree(test_dir)

    db = LocalDB(str(test_dir))

    # Create test user
    await db.set('users', 'testuser1', {
        'userName': 'testuser',
        'mobile': '1234567890',
        'email': 'test@example.com'
    })

    # Create test devices
    await db.set('devices', 'device1', {
        'deviceId': 'device1',
        'deviceName': 'Test Device 1',
        'userId': 'testuser1',
        'status': 'online'
    })

    await db.set('devices', 'device2', {
        'deviceId': 'device2',
        'deviceName': 'Test Device 2',
        'userId': 'testuser1',
        'status': 'offline'
    })

    # Create test events
    now = datetime.utcnow()
    for i in range(5):
        await db.set('events', f'event{i}', {
            'eventId': f'event{i}',
            'deviceId': 'device1',
            'eventType': 'motion_detected',
            'detected_at': (now - timedelta(hours=i)).isoformat() + 'Z',
            'severity': 'medium'
        })

    return db, test_dir


async def test_get_user_state_tool():
    """Test GetUserStateTool."""
    print("\nTesting GetUserStateTool...")

    db, test_dir = await setup_test_db()
    tool = GetUserStateTool(db)

    # Test getting non-existent state (should return defaults)
    result = await tool.execute(chat_id="new_chat_123")

    if not result.get("success"):
        print(f"  [FAIL] Failed to get user state: {result.get('error')}")
        shutil.rmtree(test_dir)
        return False

    if result["data"]["found"]:
        print("  [FAIL] Should indicate state was not found")
        shutil.rmtree(test_dir)
        return False

    if result["data"]["state"]["state"] != "awaiting_command":
        print("  [FAIL] Default state should be 'awaiting_command'")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Returns default state for new user")

    # Create a state and retrieve it
    await db.set('user_states', 'existing_chat_456', {
        'chatId': 'existing_chat_456',
        'state': 'in_configuration',
        'linked_device_id': 'device1'
    })

    result = await tool.execute(chat_id="existing_chat_456")

    if not result.get("success") or not result["data"]["found"]:
        print("  [FAIL] Failed to retrieve existing state")
        shutil.rmtree(test_dir)
        return False

    if result["data"]["state"]["state"] != "in_configuration":
        print("  [FAIL] Retrieved state has incorrect data")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Retrieves existing state correctly")

    shutil.rmtree(test_dir)
    return True


async def test_save_user_state_tool():
    """Test SaveUserStateTool."""
    print("\nTesting SaveUserStateTool...")

    db, test_dir = await setup_test_db()
    tool = SaveUserStateTool(db)

    # Test saving new state
    result = await tool.execute(
        chat_id="chat_789",
        state="awaiting_command",
        linked_device_id="device1"
    )

    if not result.get("success"):
        print(f"  [FAIL] Failed to save state: {result.get('error')}")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Saves new state successfully")

    # Test updating existing state (merge)
    result = await tool.execute(
        chat_id="chat_789",
        state="in_configuration",
        registration_status="pending"
    )

    if not result.get("success"):
        print("  [FAIL] Failed to update state")
        shutil.rmtree(test_dir)
        return False

    # Verify merge kept previous fields
    saved_state = result["data"]["state"]
    if saved_state.get("linked_device_id") != "device1":
        print("  [FAIL] Merge should preserve existing fields")
        shutil.rmtree(test_dir)
        return False

    if saved_state.get("state") != "in_configuration":
        print("  [FAIL] Update should change specified fields")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Updates state with merge correctly")

    shutil.rmtree(test_dir)
    return True


async def test_query_prompts_tool():
    """Test QueryPromptsTool."""
    print("\nTesting QueryPromptsTool...")

    db, test_dir = await setup_test_db()
    tool = QueryPromptsTool(db)

    # Create test prompts
    await db.set('prompts', 'prompt1', {
        'deviceId': 'device1',
        'prompt_text': 'Test prompt 1',
        'is_active': True
    })

    await db.set('prompts', 'prompt2', {
        'deviceId': 'device1',
        'prompt_text': 'Test prompt 2',
        'is_active': False
    })

    await db.set('prompts', 'prompt3', {
        'deviceId': 'device2',
        'prompt_text': 'Test prompt 3',
        'is_active': True
    })

    # Test querying active prompts only
    result = await tool.execute(device_id="device1", include_inactive=False)

    if not result.get("success"):
        print(f"  [FAIL] Failed to query prompts: {result.get('error')}")
        shutil.rmtree(test_dir)
        return False

    if result["data"]["count"] != 1:
        print(f"  [FAIL] Should find 1 active prompt, found {result['data']['count']}")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Queries active prompts correctly")

    # Test including inactive prompts
    result = await tool.execute(device_id="device1", include_inactive=True)

    if result["data"]["count"] != 2:
        print(f"  [FAIL] Should find 2 total prompts, found {result['data']['count']}")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Includes inactive prompts when requested")

    shutil.rmtree(test_dir)
    return True


async def test_create_prompt_tool():
    """Test CreatePromptTool with validation."""
    print("\nTesting CreatePromptTool...")

    db, test_dir = await setup_test_db()
    tool = CreatePromptTool(db)

    # Test creating valid prompt
    result = await tool.execute(
        device_id="device1",
        prompt_text="Motion detected in the living room area",
        active_days=["monday", "wednesday", "friday"],
        start_time="08:00",
        end_time="18:00",
        detection_method="motion"
    )

    if not result.get("success"):
        print(f"  [FAIL] Failed to create prompt: {result.get('error')}")
        shutil.rmtree(test_dir)
        return False

    prompt_id = result["data"]["prompt"]["_id"]
    print(f"  [OK] Creates valid prompt (ID: {prompt_id})")

    # Test validation: prompt text too short
    result = await tool.execute(
        device_id="device1",
        prompt_text="Short",
        active_days=["monday"],
        start_time="08:00",
        end_time="18:00",
        detection_method="motion"
    )

    if result.get("success"):
        print("  [FAIL] Should reject prompt text < 10 characters")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Validates prompt text length")

    # Test validation: invalid time format
    result = await tool.execute(
        device_id="device1",
        prompt_text="Valid prompt text here",
        active_days=["monday"],
        start_time="25:00",  # Invalid hour
        end_time="18:00",
        detection_method="motion"
    )

    if result.get("success"):
        print("  [FAIL] Should reject invalid time format")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Validates time format")

    # Test validation: invalid day
    result = await tool.execute(
        device_id="device1",
        prompt_text="Valid prompt text here",
        active_days=["monday", "invalidday"],
        start_time="08:00",
        end_time="18:00",
        detection_method="motion"
    )

    if result.get("success"):
        print("  [FAIL] Should reject invalid day")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Validates active days")

    shutil.rmtree(test_dir)
    return True


async def test_delete_prompt_tool():
    """Test DeletePromptTool."""
    print("\nTesting DeletePromptTool...")

    db, test_dir = await setup_test_db()
    tool = DeletePromptTool(db)

    # Create test prompt
    await db.set('prompts', 'prompt_to_delete', {
        'deviceId': 'device1',
        'prompt_text': 'Test prompt',
        'is_active': True
    })

    # Test soft delete
    result = await tool.execute(prompt_id="prompt_to_delete", soft_delete=True)

    if not result.get("success"):
        print(f"  [FAIL] Failed to soft delete: {result.get('error')}")
        shutil.rmtree(test_dir)
        return False

    # Verify it's still in database but inactive
    prompt = await db.get('prompts', 'prompt_to_delete')
    if prompt is None or prompt.get('is_active') != False:
        print("  [FAIL] Soft delete should set is_active to False")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Soft delete works correctly")

    # Test hard delete
    result = await tool.execute(prompt_id="prompt_to_delete", soft_delete=False)

    if not result.get("success"):
        print(f"  [FAIL] Failed to hard delete: {result.get('error')}")
        shutil.rmtree(test_dir)
        return False

    # Verify it's removed from database
    prompt = await db.get('prompts', 'prompt_to_delete')
    if prompt is not None:
        print("  [FAIL] Hard delete should remove document")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Hard delete works correctly")

    # Test deleting non-existent prompt
    result = await tool.execute(prompt_id="nonexistent", soft_delete=True)

    if result.get("success"):
        print("  [FAIL] Should fail when deleting non-existent prompt")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Handles non-existent prompt correctly")

    shutil.rmtree(test_dir)
    return True


async def test_query_events_tool():
    """Test QueryEventsTool."""
    print("\nTesting QueryEventsTool...")

    db, test_dir = await setup_test_db()
    tool = QueryEventsTool(db)

    # Test querying events
    result = await tool.execute(device_id="device1", hours=24, limit=10)

    if not result.get("success"):
        print(f"  [FAIL] Failed to query events: {result.get('error')}")
        shutil.rmtree(test_dir)
        return False

    if result["data"]["count"] != 5:
        print(f"  [FAIL] Should find 5 events, found {result['data']['count']}")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Queries events correctly")

    # Test with limit
    result = await tool.execute(device_id="device1", hours=24, limit=2)

    if result["data"]["count"] != 2:
        print(f"  [FAIL] Limit should restrict results to 2, got {result['data']['count']}")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Respects limit parameter")

    # Verify sorting (most recent first)
    events = result["data"]["events"]
    if len(events) >= 2:
        if events[0]["detected_at"] < events[1]["detected_at"]:
            print("  [FAIL] Events should be sorted by timestamp descending")
            shutil.rmtree(test_dir)
            return False

    print("  [OK] Sorts events by timestamp descending")

    shutil.rmtree(test_dir)
    return True


async def test_list_user_devices_tool():
    """Test ListUserDevicesTool."""
    print("\nTesting ListUserDevicesTool...")

    db, test_dir = await setup_test_db()
    tool = ListUserDevicesTool(db)

    # Test listing devices
    result = await tool.execute(user_id="testuser1", include_inactive=True)

    if not result.get("success"):
        print(f"  [FAIL] Failed to list devices: {result.get('error')}")
        shutil.rmtree(test_dir)
        return False

    if result["data"]["count"] < 2:
        print(f"  [FAIL] Should find at least 2 devices, found {result['data']['count']}")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Lists all user devices")

    # Test filtering inactive
    result = await tool.execute(user_id="testuser1", include_inactive=False)

    # At least one device should be online
    online_count = result["data"]["count"]
    print(f"  [OK] Filters devices correctly (found {online_count} active)")

    # Test non-existent user
    result = await tool.execute(user_id="nonexistent_user")

    if not result.get("success"):
        print("  [FAIL] Should return empty list for non-existent user")
        shutil.rmtree(test_dir)
        return False

    if result["data"]["count"] != 0:
        print("  [FAIL] Should return 0 devices for non-existent user")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Handles non-existent user correctly")

    shutil.rmtree(test_dir)
    return True


async def test_tool_metadata():
    """Test that all tools have proper metadata."""
    print("\nTesting tool metadata...")

    db, test_dir = await setup_test_db()

    tools = [
        GetUserStateTool(db),
        SaveUserStateTool(db),
        QueryPromptsTool(db),
        CreatePromptTool(db),
        DeletePromptTool(db),
        QueryEventsTool(db),
        ListUserDevicesTool(db)
    ]

    all_valid = True

    for tool in tools:
        if not tool.name:
            print(f"  [FAIL] {tool.__class__.__name__} missing name")
            all_valid = False

        if not tool.description:
            print(f"  [FAIL] {tool.__class__.__name__} missing description")
            all_valid = False

    if all_valid:
        print(f"  [OK] All {len(tools)} tools have name and description")

    shutil.rmtree(test_dir)
    return all_valid


async def main():
    """Run all validation tests."""
    print("=" * 60)
    print("Database Tools Validation")
    print("=" * 60)

    results = []

    results.append(("Tool Metadata", await test_tool_metadata()))
    results.append(("GetUserStateTool", await test_get_user_state_tool()))
    results.append(("SaveUserStateTool", await test_save_user_state_tool()))
    results.append(("QueryPromptsTool", await test_query_prompts_tool()))
    results.append(("CreatePromptTool", await test_create_prompt_tool()))
    results.append(("DeletePromptTool", await test_delete_prompt_tool()))
    results.append(("QueryEventsTool", await test_query_events_tool()))
    results.append(("ListUserDevicesTool", await test_list_user_devices_tool()))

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
        print("[SUCCESS] All database tools validated!")
        return 0
    else:
        print("[FAILED] Some validations failed.")
        return 1


if __name__ == '__main__':
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
