import asyncio
import sys
import os
import json
from pathlib import Path
from types import SimpleNamespace

# Add project root to python path
project_root = str(Path(__file__).parent.absolute())
sys.path.append(project_root)

from src.config import load_database_config
from src.database.local_db import LocalDB
from src.database.firestore_client import FirestoreClient

async def migrate_data():
    print("--- Starting Migration: LocalDB -> Firestore ---")

    # 1. Initialize LocalDB (Source)
    local_db_path = "./local_data"
    print(f"Source: LocalDB at {local_db_path}")
    source_db = LocalDB(local_db_path)
    
    # 2. Initialize Firestore (Destination)
    # Force load config as if we are using Firestore
    try:
        # We need to make sure the env vars for Firestore are available
        # They should be in .env.local
        from dotenv import load_dotenv
        load_dotenv(".env.local")
        
        project_id = os.getenv("FIRESTORE_PROJECT_ID")
        cred_path = os.getenv("FIRESTORE_CREDENTIALS_PATH")
        
        if not project_id or not cred_path:
             print("Error: FIRESTORE_PROJECT_ID or FIRESTORE_CREDENTIALS_PATH not set in .env.local")
             return

        print(f"Destination: Firestore Project '{project_id}'")
        dest_db = FirestoreClient(project_id, cred_path)
        
    except Exception as e:
        print(f"Failed to connect to Firestore: {e}")
        return

    # 3. Migrate Collections
    collections = source_db.list_collections()
    print(f"\nFound {len(collections)} collections to migrate: {collections}")

    for col_name in collections:
        print(f"\nProcessing collection: '{col_name}'...")
        
        # Get all docs from source
        docs = await source_db.collection(col_name)
        if not docs:
            print(f"  - Skipping empty collection.")
            continue
            
        print(f"  - Found {len(docs)} documents.")
        
        # Prepare batch
        batch_data = []
        for doc in docs:
            doc_id = doc.get('_id')
            if not doc_id:
                print(f"  - Warning: Document missing '_id', skipping: {doc}")
                continue
            
            # Remove _id from data as it's passed as key
            data_to_write = doc.copy()
            
            # Cleanup: LocalDB might have 'updated_at' strings, FirestoreClient adds its own timestamps
            # But we want to preserve the data. FirestoreClient.batch_set calculates timestamps if missing.
            # Let's just pass the data as is.
            
            batch_data.append((doc_id, data_to_write))

        # Write to destination
        try:
            # FirestoreClient.batch_set takes a list of (doc_id, data)
            # It handles removing '_id' from the data dict internally if present
            results = await dest_db.batch_set(col_name, batch_data, merge=True)
            print(f"  - Successfully migrated {len(results)} documents to Firestore.")
        except Exception as e:
            print(f"  - Error migrating collection '{col_name}': {e}")

    print("\n--- Migration Complete ---")

if __name__ == "__main__":
    asyncio.run(migrate_data())
