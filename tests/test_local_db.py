"""Tests for LocalDB implementation."""

import pytest
import asyncio
import shutil
from pathlib import Path
from src.database.local_db import LocalDB, DocumentNotFoundError, LocalDBError


@pytest.fixture
async def temp_db():
    """Create a temporary database for testing."""
    test_dir = Path("./test_data_temp")

    # Clean up if exists
    if test_dir.exists():
        shutil.rmtree(test_dir)

    db = LocalDB(str(test_dir))
    yield db

    # Cleanup
    if test_dir.exists():
        shutil.rmtree(test_dir)


@pytest.mark.asyncio
async def test_set_and_get(temp_db):
    """Test creating and retrieving a document."""
    # Create a document
    user_data = {
        'name': 'John Doe',
        'email': 'john@example.com',
        'age': 30
    }

    result = await temp_db.set('users', 'user1', user_data)

    # Verify result
    assert result['_id'] == 'user1'
    assert result['name'] == 'John Doe'
    assert result['email'] == 'john@example.com'
    assert result['age'] == 30
    assert '_created_at' in result
    assert '_updated_at' in result

    # Retrieve document
    retrieved = await temp_db.get('users', 'user1')
    assert retrieved is not None
    assert retrieved['name'] == 'John Doe'
    assert retrieved['_id'] == 'user1'


@pytest.mark.asyncio
async def test_get_nonexistent(temp_db):
    """Test retrieving a non-existent document."""
    result = await temp_db.get('users', 'nonexistent')
    assert result is None


@pytest.mark.asyncio
async def test_query_with_equality_filter(temp_db):
    """Test querying with equality filter."""
    # Create multiple users
    await temp_db.set('users', 'user1', {'name': 'Alice', 'status': 'active', 'age': 25})
    await temp_db.set('users', 'user2', {'name': 'Bob', 'status': 'inactive', 'age': 30})
    await temp_db.set('users', 'user3', {'name': 'Charlie', 'status': 'active', 'age': 35})

    # Query active users
    results = await temp_db.query('users', {
        'status': ('==', 'active')
    })

    assert len(results) == 2
    assert all(user['status'] == 'active' for user in results)


@pytest.mark.asyncio
async def test_query_with_comparison_filters(temp_db):
    """Test querying with comparison operators."""
    # Create test data
    await temp_db.set('users', 'user1', {'name': 'Alice', 'age': 25})
    await temp_db.set('users', 'user2', {'name': 'Bob', 'age': 30})
    await temp_db.set('users', 'user3', {'name': 'Charlie', 'age': 35})

    # Query users older than 28
    results = await temp_db.query('users', {
        'age': ('>', 28)
    })

    assert len(results) == 2
    assert all(user['age'] > 28 for user in results)

    # Query users 30 or younger
    results = await temp_db.query('users', {
        'age': ('<=', 30)
    })

    assert len(results) == 2
    assert all(user['age'] <= 30 for user in results)


@pytest.mark.asyncio
async def test_query_with_in_filter(temp_db):
    """Test querying with 'in' operator."""
    # Create test data
    await temp_db.set('users', 'user1', {'name': 'Alice', 'role': 'admin'})
    await temp_db.set('users', 'user2', {'name': 'Bob', 'role': 'user'})
    await temp_db.set('users', 'user3', {'name': 'Charlie', 'role': 'moderator'})

    # Query users with specific roles
    results = await temp_db.query('users', {
        'role': ('in', ['admin', 'moderator'])
    })

    assert len(results) == 2
    assert all(user['role'] in ['admin', 'moderator'] for user in results)


@pytest.mark.asyncio
async def test_query_with_multiple_filters(temp_db):
    """Test querying with multiple filters."""
    # Create test data
    await temp_db.set('users', 'user1', {'name': 'Alice', 'age': 25, 'status': 'active'})
    await temp_db.set('users', 'user2', {'name': 'Bob', 'age': 30, 'status': 'active'})
    await temp_db.set('users', 'user3', {'name': 'Charlie', 'age': 35, 'status': 'inactive'})

    # Query active users over 28
    results = await temp_db.query('users', {
        'status': ('==', 'active'),
        'age': ('>', 28)
    })

    assert len(results) == 1
    assert results[0]['name'] == 'Bob'


@pytest.mark.asyncio
async def test_update_merge(temp_db):
    """Test updating a document with merge."""
    # Create initial document
    await temp_db.set('users', 'user1', {
        'name': 'John Doe',
        'email': 'john@example.com'
    })

    # Update with merge
    updated = await temp_db.set('users', 'user1', {
        'age': 30,
        'status': 'active'
    }, merge=True)

    # Verify all fields are present
    assert updated['name'] == 'John Doe'
    assert updated['email'] == 'john@example.com'
    assert updated['age'] == 30
    assert updated['status'] == 'active'


@pytest.mark.asyncio
async def test_update_replace(temp_db):
    """Test updating a document with replace."""
    # Create initial document
    await temp_db.set('users', 'user1', {
        'name': 'John Doe',
        'email': 'john@example.com'
    })

    # Update without merge (replace)
    updated = await temp_db.set('users', 'user1', {
        'age': 30
    }, merge=False)

    # Verify old fields are gone
    assert 'name' not in updated
    assert 'email' not in updated
    assert updated['age'] == 30


@pytest.mark.asyncio
async def test_delete(temp_db):
    """Test deleting a document."""
    # Create document
    await temp_db.set('users', 'user1', {'name': 'John Doe'})

    # Verify it exists
    doc = await temp_db.get('users', 'user1')
    assert doc is not None

    # Delete document
    success = await temp_db.delete('users', 'user1')
    assert success is True

    # Verify it's gone
    doc = await temp_db.get('users', 'user1')
    assert doc is None

    # Try deleting again
    success = await temp_db.delete('users', 'user1')
    assert success is False


@pytest.mark.asyncio
async def test_collection(temp_db):
    """Test getting all documents in a collection."""
    # Create multiple documents
    await temp_db.set('users', 'user1', {'name': 'Alice'})
    await temp_db.set('users', 'user2', {'name': 'Bob'})
    await temp_db.set('users', 'user3', {'name': 'Charlie'})

    # Get all documents
    all_users = await temp_db.collection('users')

    assert len(all_users) == 3
    names = {user['name'] for user in all_users}
    assert names == {'Alice', 'Bob', 'Charlie'}


@pytest.mark.asyncio
async def test_count(temp_db):
    """Test counting documents."""
    # Create test data
    await temp_db.set('users', 'user1', {'name': 'Alice', 'status': 'active'})
    await temp_db.set('users', 'user2', {'name': 'Bob', 'status': 'inactive'})
    await temp_db.set('users', 'user3', {'name': 'Charlie', 'status': 'active'})

    # Count all users
    total = await temp_db.count('users')
    assert total == 3

    # Count active users
    active = await temp_db.count('users', {'status': ('==', 'active')})
    assert active == 2


@pytest.mark.asyncio
async def test_persistence(temp_db):
    """Test that data persists to disk."""
    # Create documents
    await temp_db.set('users', 'user1', {'name': 'Alice'})
    await temp_db.set('users', 'user2', {'name': 'Bob'})

    # Create new DB instance with same directory
    db2 = LocalDB(str(temp_db.data_dir))

    # Verify data was loaded
    user1 = await db2.get('users', 'user1')
    assert user1 is not None
    assert user1['name'] == 'Alice'

    user2 = await db2.get('users', 'user2')
    assert user2 is not None
    assert user2['name'] == 'Bob'


@pytest.mark.asyncio
async def test_nested_field_query(temp_db):
    """Test querying with nested field paths."""
    # Create documents with nested data
    await temp_db.set('users', 'user1', {
        'name': 'Alice',
        'address': {
            'city': 'New York',
            'country': 'USA'
        }
    })
    await temp_db.set('users', 'user2', {
        'name': 'Bob',
        'address': {
            'city': 'London',
            'country': 'UK'
        }
    })

    # Query by nested field
    results = await temp_db.query('users', {
        'address.city': ('==', 'New York')
    })

    assert len(results) == 1
    assert results[0]['name'] == 'Alice'


@pytest.mark.asyncio
async def test_batch_set(temp_db):
    """Test batch setting documents."""
    documents = [
        ('user1', {'name': 'Alice', 'age': 25}),
        ('user2', {'name': 'Bob', 'age': 30}),
        ('user3', {'name': 'Charlie', 'age': 35})
    ]

    results = await temp_db.batch_set('users', documents)

    assert len(results) == 3
    assert all('_id' in doc for doc in results)

    # Verify all were saved
    all_users = await temp_db.collection('users')
    assert len(all_users) == 3


@pytest.mark.asyncio
async def test_update_method(temp_db):
    """Test the update method."""
    # Create document
    await temp_db.set('users', 'user1', {
        'name': 'John Doe',
        'email': 'john@example.com'
    })

    # Update with update method
    updated = await temp_db.update('users', 'user1', {
        'age': 30
    })

    # Verify merge behavior
    assert updated['name'] == 'John Doe'
    assert updated['email'] == 'john@example.com'
    assert updated['age'] == 30

    # Test updating non-existent document
    with pytest.raises(DocumentNotFoundError):
        await temp_db.update('users', 'nonexistent', {'age': 30})


def test_list_collections(temp_db):
    """Test listing all collections."""
    # Initially empty
    assert temp_db.list_collections() == []

    # Add collections
    asyncio.run(temp_db.set('users', 'user1', {'name': 'Alice'}))
    asyncio.run(temp_db.set('messages', 'msg1', {'text': 'Hello'}))

    collections = temp_db.list_collections()
    assert set(collections) == {'users', 'messages'}


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
