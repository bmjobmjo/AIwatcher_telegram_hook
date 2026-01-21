import asyncio
import sys
import os
from pathlib import Path

# Add project root to python path
project_root = str(Path(__file__).parent.absolute())
sys.path.append(project_root)

from src.config import get_config
from src.database import get_database, FirestoreClient, LocalDB

async def verify_connection():
    print("--- Verifying Database Connection ---")
    
    # 1. Load Configuration
    try:
        config = get_config()
        print(f"Configuration Loaded.")
        print(f"USE_LOCAL_DB: {config.database.use_local_db}")
        if not config.database.use_local_db:
            print(f"Firestore Project ID: {config.database.firestore_project_id}")
            print(f"Credentials Path: {config.database.firestore_credentials_path}")
    except Exception as e:
        print(f"Error loading configuration: {e}")
        return

    # 2. Initialize Database
    try:
        db = get_database(config)
        print(f"\nDatabase Client Initialized: {type(db).__name__}")
        
        if isinstance(db, LocalDB):
            print("WARNING: Still using LocalDB. Check your .env.local file to ensure USE_LOCAL_DB=false")
        elif isinstance(db, FirestoreClient):
            print("SUCCESS: Using FirestoreClient.")
    except Exception as e:
        print(f"Error initializing database: {e}")
        return

    # 3. Test Data Retrieval (Users)
    print("\n--- Testing Data Retrieval: Users ---")
    try:
        users = await db.collection("users")
        print(f"Successfully retrieved {len(users)} users.")
        for user in users[:5]: # Print first 5
            print(f" - ID: {user.get('_id')}, Name: {user.get('userName', 'N/A')}, Mobile: {user.get('mobile', 'N/A')}")
    except Exception as e:
        print(f"Error retrieving users: {e}")

    # 4. Test Data Retrieval (Devices)
    print("\n--- Testing Data Retrieval: Devices ---")
    try:
        devices = await db.collection("devices")
        print(f"Successfully retrieved {len(devices)} devices.")
        for device in devices[:5]: # Print first 5
            print(f" - ID: {device.get('_id')}, Name: {device.get('camera_name', 'N/A')}, Device ID: {device.get('device_id', 'N/A')}")
    except Exception as e:
        print(f"Error retrieving devices: {e}")

if __name__ == "__main__":
    asyncio.run(verify_connection())
