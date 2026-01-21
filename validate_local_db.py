"""Simple validation script for LocalDB implementation."""

import asyncio
import shutil
from pathlib import Path
from src.database.local_db import LocalDB


async def test_basic_operations():
    """Test basic CRUD operations."""
    print("Testing LocalDB implementation...")
    print("-" * 50)

    # Setup test directory
    test_dir = Path("./test_local_db_validation")
    if test_dir.exists():
        shutil.rmtree(test_dir)

    db = LocalDB(str(test_dir))

    # Test 1: Create document
    print("\n[OK] Test 1: Create document")
    user = await db.set('users', 'user1', {
        'name': 'John Doe',
        'email': 'john@example.com',
        'age': 30
    })
    assert user['_id'] == 'user1'
    assert user['name'] == 'John Doe'
    print(f"  Created user: {user['name']}")

    # Test 2: Get document
    print("\n[OK] Test 2: Get document")
    retrieved = await db.get('users', 'user1')
    assert retrieved is not None
    assert retrieved['name'] == 'John Doe'
    print(f"  Retrieved user: {retrieved['name']}")

    # Test 3: Query with equality filter
    print("\n[OK] Test 3: Query with filters")
    await db.set('users', 'user2', {'name': 'Alice', 'status': 'active', 'age': 25})
    await db.set('users', 'user3', {'name': 'Bob', 'status': 'inactive', 'age': 35})

    active_users = await db.query('users', {
        'status': ('==', 'active')
    })
    assert len(active_users) == 1
    print(f"  Found {len(active_users)} active user(s)")

    # Test 4: Query with comparison operator
    print("\n[OK] Test 4: Query with comparison operators")
    older_users = await db.query('users', {
        'age': ('>', 28)
    })
    assert len(older_users) == 2
    print(f"  Found {len(older_users)} users over 28")

    # Test 5: Query with 'in' operator
    print("\n[OK] Test 5: Query with 'in' operator")
    await db.set('users', 'user4', {'name': 'Charlie', 'role': 'admin'})
    await db.set('users', 'user5', {'name': 'Diana', 'role': 'moderator'})

    privileged = await db.query('users', {
        'role': ('in', ['admin', 'moderator'])
    })
    assert len(privileged) == 2
    print(f"  Found {len(privileged)} privileged users")

    # Test 6: Update with merge
    print("\n[OK] Test 6: Update with merge")
    updated = await db.set('users', 'user1', {
        'status': 'active'
    }, merge=True)
    assert updated['name'] == 'John Doe'
    assert updated['status'] == 'active'
    print(f"  Updated user retains old fields")

    # Test 7: Delete document
    print("\n[OK] Test 7: Delete document")
    success = await db.delete('users', 'user1')
    assert success is True
    deleted = await db.get('users', 'user1')
    assert deleted is None
    print(f"  Successfully deleted user")

    # Test 8: Collection method
    print("\n[OK] Test 8: Get all documents in collection")
    all_users = await db.collection('users')
    print(f"  Total users in collection: {len(all_users)}")

    # Test 9: Count method
    print("\n[OK] Test 9: Count documents")
    total = await db.count('users')
    print(f"  Total count: {total}")

    # Test 10: Persistence
    print("\n[OK] Test 10: Data persistence")
    db2 = LocalDB(str(test_dir))
    user2 = await db2.get('users', 'user2')
    assert user2 is not None
    assert user2['name'] == 'Alice'
    print(f"  Data persisted and loaded successfully")

    # Test 11: Nested field queries
    print("\n[OK] Test 11: Nested field queries")
    await db.set('users', 'user6', {
        'name': 'Eve',
        'address': {
            'city': 'New York',
            'country': 'USA'
        }
    })

    ny_users = await db.query('users', {
        'address.city': ('==', 'New York')
    })
    assert len(ny_users) == 1
    print(f"  Found {len(ny_users)} user(s) in New York")

    # Test 12: Batch set
    print("\n[OK] Test 12: Batch set")
    batch_docs = [
        ('batch1', {'name': 'Frank'}),
        ('batch2', {'name': 'Grace'})
    ]
    results = await db.batch_set('batch_users', batch_docs)
    assert len(results) == 2
    print(f"  Batch created {len(results)} documents")

    # Cleanup
    shutil.rmtree(test_dir)

    print("\n" + "=" * 50)
    print("[SUCCESS] All tests passed successfully!")
    print("=" * 50)


if __name__ == '__main__':
    asyncio.run(test_basic_operations())
