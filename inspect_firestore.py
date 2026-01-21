import asyncio
import sys
import os
from pathlib import Path

# Add project root to python path
project_root = str(Path(__file__).parent.absolute())
sys.path.append(project_root)

from src.config import load_database_config
from types import SimpleNamespace
from src.database import get_database

async def inspect_data():
    print("--- Inspecting Firestore Data ---")
    
    # 1. Init DB
    try:
        db_config = load_database_config()
        # Force Firestore for this check if env vars are set, or just use what's there
        # The user has USE_LOCAL_DB=false in .env.local
        
        temp_config = SimpleNamespace(database=db_config)
        db = get_database(temp_config)
        print(f"Database: {type(db).__name__}")
    except Exception as e:
        print(f"DB Init failed: {e}")
        return

    # 2. Inspect API Keys
    print("\n--- Collection: api_keys ---")
    try:
        keys = await db.collection("api_keys")
        print(f"Count: {len(keys)}")
        for k in keys:
            print(f"Document ID: {k.get('_id')}")
            print(f"Fields: {list(k.keys())}")
            # Print values for debugging (masking actual key partially)
            masked_k = k.copy()
            for field in ['apiKey', 'api_key', 'apikey']:
                if field in masked_k:
                    val = masked_k[field]
                    if val and len(str(val)) > 10:
                        masked_k[field] = str(val)[:5] + "..."
            print(f"Content: {masked_k}")
    except Exception as e:
        print(f"Error reading api_keys: {e}")

    # 3. Inspect Users
    print("\n--- Collection: users ---")
    try:
        users = await db.collection("users")
        print(f"Count: {len(users)}")
        if users:
            print(f"Sample User: {users[0]}")
    except Exception as e:
        print(f"Error reading users: {e}")

if __name__ == "__main__":
    asyncio.run(inspect_data())
