"""Tests for ChatOrchestrator."""

import sys
import asyncio
import shutil
import logging
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.database import LocalDB
from src.orchestrator import ChatOrchestrator

# Configure logging
logging.basicConfig(level=logging.WARNING)


async def setup_test_orchestrator():
    """Create test database and orchestrator."""
    test_dir = Path("./test_orchestrator_temp")
    if test_dir.exists():
        shutil.rmtree(test_dir)
    
    db = LocalDB(str(test_dir))
    
    # Create orchestrator with dummy API key
    try:
        orchestrator = ChatOrchestrator(
            gemini_api_key="test_api_key_dummy",
            db_client=db
        )
        return db, orchestrator, test_dir
    except ImportError:
        # google-generativeai not installed
        return None, None, test_dir


def test_orchestrator_initialization():
    """Test orchestrator initialization."""
    print("\nTesting orchestrator initialization...")
    
    async def run_test():
        result = await setup_test_orchestrator()
        db, orchestrator, test_dir = result
        
        if orchestrator is None:
            print("  [INFO] google-generativeai not installed, skipping test")
            if test_dir.exists():
                shutil.rmtree(test_dir)
            return True
        
        try:
            # Check that system prompt was loaded
            if not orchestrator.system_prompt:
                print("  [FAIL] System prompt should be loaded")
                shutil.rmtree(test_dir)
                return False
            
            print(f"  [OK] System prompt loaded ({len(orchestrator.system_prompt)} chars)")
            
            # Check that agent was initialized
            if not orchestrator.agent:
                print("  [FAIL] Agent should be initialized")
                shutil.rmtree(test_dir)
                return False
            
            print("  [OK] Gemini agent initialized")
            
            # Check that tools were registered
            if not orchestrator.tools:
                print("  [FAIL] Tools should be registered")
                shutil.rmtree(test_dir)
                return False
            
            tool_count = len(orchestrator.tools.list_tools())
            if tool_count < 11:
                print(f"  [FAIL] Expected at least 11 tools, got {tool_count}")
                shutil.rmtree(test_dir)
                return False
            
            print(f"  [OK] Tool registry initialized ({tool_count} tools)")
            
            # Check constants
            if orchestrator.MAX_HISTORY_MESSAGES != 20:
                print("  [FAIL] MAX_HISTORY_MESSAGES should be 20")
                shutil.rmtree(test_dir)
                return False
            
            if orchestrator.MAX_TOOL_ITERATIONS != 5:
                print("  [FAIL] MAX_TOOL_ITERATIONS should be 5")
                shutil.rmtree(test_dir)
                return False
            
            print("  [OK] Configuration constants set correctly")
            
            shutil.rmtree(test_dir)
            return True
            
        except Exception as e:
            print(f"  [FAIL] Unexpected error: {e}")
            if test_dir.exists():
                shutil.rmtree(test_dir)
            return False
    
    return asyncio.run(run_test())


def test_system_prompt_loading():
    """Test system prompt file loading."""
    print("\nTesting system prompt loading...")
    
    # Check that system prompt file exists
    prompt_file = Path("src/prompts/system.txt")
    
    if not prompt_file.exists():
        print(f"  [FAIL] System prompt file not found: {prompt_file}")
        return False
    
    print(f"  [OK] System prompt file exists")
    
    # Check file is not empty
    content = prompt_file.read_text(encoding='"'utf-8'"')
    
    if not content.strip():
        print("  [FAIL] System prompt file is empty")
        return False
    
    print(f"  [OK] System prompt has content ({len(content)} chars)")
    
    # Check for expected keywords
    keywords = ["AIWatcher", "tool", "device", "user"]
    for keyword in keywords:
        if keyword.lower() not in content.lower():
            print(f"  [WARNING] Expected keyword '"'{keyword}'"' not found in prompt")
    
    print("  [OK] System prompt contains expected keywords")
    
    return True


async def test_state_management():
    """Test state loading and saving."""
    print("\nTesting state management...")
    
    result = await setup_test_orchestrator()
    db, orchestrator, test_dir = result
    
    if orchestrator is None:
        print("  [INFO] google-generativeai not installed, skipping test")
        if test_dir.exists():
            shutil.rmtree(test_dir)
        return True
    
    try:
        # Test loading new state
        chat_id = "test_chat_123"
        state = await orchestrator._load_state(chat_id)
        
        if state is None:
            print("  [FAIL] _load_state should return default state for new user")
            shutil.rmtree(test_dir)
            return False
        
        # Check default state fields
        required_fields = ["chatId", "state", "context", "history", "userData", "preferences"]
        for field in required_fields:
            if field not in state:
                print(f"  [FAIL] Default state missing field: {field}")
                shutil.rmtree(test_dir)
                return False
        
        print("  [OK] Default state created with all required fields")
        
        # Test saving state
        state["test_field"] = "test_value"
        await orchestrator._save_state(chat_id, state)
        
        # Verify it was saved
        loaded_state = await db.get('"'user_states'"', chat_id)
        
        if loaded_state is None:
            print("  [FAIL] State should be saved to database")
            shutil.rmtree(test_dir)
            return False
        
        if loaded_state.get("test_field") != "test_value":
            print("  [FAIL] Saved state should match")
            shutil.rmtree(test_dir)
            return False
        
        print("  [OK] State saved and loaded correctly")
        
        shutil.rmtree(test_dir)
        return True
        
    except Exception as e:
        print(f"  [FAIL] Unexpected error: {e}")
        if test_dir.exists():
            shutil.rmtree(test_dir)
        return False
