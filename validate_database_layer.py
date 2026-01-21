"""Simple validation for database layer without external dependencies."""

import sys
import inspect
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from src.database.local_db import LocalDB
from src.database.firestore_client import FirestoreClient


def test_interface_compatibility():
    """Test that LocalDB and FirestoreClient have the same public interface."""
    print("Testing interface compatibility...")

    # Get public methods (not starting with _)
    local_methods = {
        name for name, method in inspect.getmembers(LocalDB, predicate=inspect.isfunction)
        if not name.startswith('_')
    }

    firestore_methods = {
        name for name, method in inspect.getmembers(FirestoreClient, predicate=inspect.isfunction)
        if not name.startswith('_')
    }

    # Core methods that must be present
    required_methods = {
        'get', 'set', 'query', 'delete', 'collection',
        'update', 'batch_set', 'count', 'clear_collection', 'list_collections'
    }

    print(f"\n  Required methods: {sorted(required_methods)}")
    print(f"\n  LocalDB methods: {sorted(local_methods)}")
    print(f"  FirestoreClient methods: {sorted(firestore_methods)}")

    local_has_all = required_methods.issubset(local_methods)
    firestore_has_all = required_methods.issubset(firestore_methods)

    if local_has_all and firestore_has_all:
        print("\n  [OK] Both implementations have all required methods")
        return True
    else:
        missing_local = required_methods - local_methods
        missing_firestore = required_methods - firestore_methods

        if missing_local:
            print(f"\n  [FAIL] LocalDB missing: {missing_local}")
        if missing_firestore:
            print(f"\n  [FAIL] FirestoreClient missing: {missing_firestore}")

        return False


def test_method_signatures():
    """Test that method signatures match between implementations."""
    print("\n" + "=" * 60)
    print("Testing method signatures...")
    print("=" * 60)

    required_methods = ['get', 'set', 'query', 'delete', 'collection', 'update', 'batch_set', 'count']

    all_match = True

    for method_name in required_methods:
        local_method = getattr(LocalDB, method_name)
        firestore_method = getattr(FirestoreClient, method_name)

        local_sig = inspect.signature(local_method)
        firestore_sig = inspect.signature(firestore_method)

        # Compare parameter names (excluding 'self')
        local_params = [p for p in local_sig.parameters.keys() if p != 'self']
        firestore_params = [p for p in firestore_sig.parameters.keys() if p != 'self']

        if local_params == firestore_params:
            print(f"  [OK] {method_name:15} {local_params}")
        else:
            print(f"  [FAIL] {method_name:15}")
            print(f"        LocalDB:    {local_params}")
            print(f"        Firestore:  {firestore_params}")
            all_match = False

    return all_match


def test_factory_function():
    """Test that factory function exists and has correct signature."""
    print("\n" + "=" * 60)
    print("Testing database factory function...")
    print("=" * 60)

    try:
        from src.database import get_database, DatabaseClient

        # Check function signature
        sig = inspect.signature(get_database)
        params = list(sig.parameters.keys())

        print(f"  get_database parameters: {params}")
        print(f"  get_database return type: {sig.return_annotation}")

        if 'config' in params:
            print("  [OK] Factory function accepts 'config' parameter")
        else:
            print("  [FAIL] Factory function should accept 'config' parameter")
            return False

        if sig.return_annotation == DatabaseClient:
            print("  [OK] Factory function returns DatabaseClient type")
        else:
            print(f"  [WARNING] Return type is {sig.return_annotation}, expected DatabaseClient")

        print("  [OK] Database factory function is properly defined")
        return True

    except ImportError as e:
        print(f"  [FAIL] Could not import factory function: {e}")
        return False


def test_error_classes():
    """Test that error classes are defined."""
    print("\n" + "=" * 60)
    print("Testing error classes...")
    print("=" * 60)

    # LocalDB errors
    from src.database.local_db import LocalDBError, DocumentNotFoundError as LocalDocNotFound

    print("  [OK] LocalDB error classes defined:")
    print(f"       - LocalDBError")
    print(f"       - DocumentNotFoundError")

    # Firestore errors
    from src.database.firestore_client import (
        FirestoreError,
        FirestoreConnectionError,
        FirestorePermissionError,
        FirestoreQuotaError,
        DocumentNotFoundError as FirestoreDocNotFound
    )

    print("  [OK] FirestoreClient error classes defined:")
    print(f"       - FirestoreError")
    print(f"       - FirestoreConnectionError")
    print(f"       - FirestorePermissionError")
    print(f"       - FirestoreQuotaError")
    print(f"       - DocumentNotFoundError")

    return True


def test_localdb_basic():
    """Test basic LocalDB functionality."""
    print("\n" + "=" * 60)
    print("Testing LocalDB basic functionality...")
    print("=" * 60)

    import asyncio
    import shutil
    from pathlib import Path

    test_dir = Path("./test_validation_temp")
    if test_dir.exists():
        shutil.rmtree(test_dir)

    try:
        db = LocalDB(str(test_dir))
        print("  [OK] LocalDB initialized successfully")

        # Test basic operations
        async def test_operations():
            # Set
            await db.set('test', 'doc1', {'value': 'test'})
            print("  [OK] set() works")

            # Get
            doc = await db.get('test', 'doc1')
            if doc and doc['value'] == 'test':
                print("  [OK] get() works")
            else:
                print("  [FAIL] get() returned unexpected result")
                return False

            # Query
            results = await db.query('test', {'value': ('==', 'test')})
            if len(results) == 1:
                print("  [OK] query() works")
            else:
                print("  [FAIL] query() returned unexpected results")
                return False

            # Delete
            success = await db.delete('test', 'doc1')
            if success:
                print("  [OK] delete() works")
            else:
                print("  [FAIL] delete() failed")
                return False

            return True

        result = asyncio.run(test_operations())

        # Cleanup
        shutil.rmtree(test_dir)

        return result

    except Exception as e:
        print(f"  [FAIL] LocalDB test failed: {e}")
        if test_dir.exists():
            shutil.rmtree(test_dir)
        return False


def main():
    """Run all validation tests."""
    print("=" * 60)
    print("Database Layer Validation")
    print("=" * 60)

    results = []

    results.append(("Interface Compatibility", test_interface_compatibility()))
    results.append(("Method Signatures", test_method_signatures()))
    results.append(("Database Factory", test_factory_function()))
    results.append(("Error Classes", test_error_classes()))
    results.append(("LocalDB Basic Operations", test_localdb_basic()))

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
    sys.exit(main())
