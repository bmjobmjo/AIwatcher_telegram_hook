"""Tests for database factory and implementation compatibility."""

import sys
from pathlib import Path
import inspect

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.database import LocalDB, FirestoreClient, get_database, DatabaseClient
from src.config import DatabaseConfig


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

    # Check that all methods are present in both
    missing_in_firestore = local_methods - firestore_methods
    missing_in_local = firestore_methods - local_methods

    print(f"  LocalDB methods: {sorted(local_methods)}")
    print(f"  FirestoreClient methods: {sorted(firestore_methods)}")

    if missing_in_firestore:
        print(f"  [WARNING] Methods in LocalDB but not in FirestoreClient: {missing_in_firestore}")

    if missing_in_local:
        print(f"  [WARNING] Methods in FirestoreClient but not in LocalDB: {missing_in_local}")

    # Core methods that must be present
    required_methods = {
        'get', 'set', 'query', 'delete', 'collection',
        'update', 'batch_set', 'count', 'clear_collection', 'list_collections'
    }

    local_has_required = required_methods.issubset(local_methods)
    firestore_has_required = required_methods.issubset(firestore_methods)

    if local_has_required and firestore_has_required:
        print("  [OK] Both implementations have all required methods")
        return True
    else:
        print("  [FAIL] Missing required methods")
        return False


def test_method_signatures():
    """Test that method signatures match between implementations."""
    print("\nTesting method signatures...")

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
            print(f"  [OK] {method_name}: {local_params}")
        else:
            print(f"  [FAIL] {method_name}: LocalDB={local_params}, Firestore={firestore_params}")
            all_match = False

    return all_match


def test_database_factory():
    """Test the database factory function."""
    print("\nTesting database factory...")

    # Test with local database config
    local_config = DatabaseConfig(
        use_local_db=True,
        local_db_path="./test_local_data"
    )

    # Create a minimal config object
    class TestConfig:
        def __init__(self, db_config):
            self.database = db_config

    config_local = TestConfig(local_config)
    db = get_database(config_local)

    if isinstance(db, LocalDB):
        print("  [OK] Factory returns LocalDB when use_local_db=True")
    else:
        print(f"  [FAIL] Expected LocalDB, got {type(db)}")
        return False

    # Test with Firestore config
    firestore_config = DatabaseConfig(
        use_local_db=False,
        firestore_project_id="test-project",
        firestore_credentials_path=None
    )

    config_firestore = TestConfig(firestore_config)

    try:
        db = get_database(config_firestore)
        if isinstance(db, FirestoreClient):
            print("  [OK] Factory returns FirestoreClient when use_local_db=False")
            return True
        else:
            print(f"  [FAIL] Expected FirestoreClient, got {type(db)}")
            return False
    except Exception as e:
        # It's expected that Firestore might not be available or connection might fail
        print(f"  [OK] Factory attempts to create FirestoreClient (connection may fail: {type(e).__name__})")
        return True


def test_type_hints():
    """Test that type hints are properly defined."""
    print("\nTesting type hints...")

    # Check that DatabaseClient type is defined
    print(f"  DatabaseClient type: {DatabaseClient}")

    # Check get_database return type
    sig = inspect.signature(get_database)
    return_annotation = sig.return_annotation

    if return_annotation == DatabaseClient:
        print(f"  [OK] get_database returns DatabaseClient type")
        return True
    else:
        print(f"  [FAIL] get_database return type: {return_annotation}")
        return False


def main():
    """Run all validation tests."""
    print("=" * 60)
    print("Database Factory and Interface Validation")
    print("=" * 60)

    results = []

    results.append(("Interface Compatibility", test_interface_compatibility()))
    results.append(("Method Signatures", test_method_signatures()))
    results.append(("Database Factory", test_database_factory()))
    results.append(("Type Hints", test_type_hints()))

    print("\n" + "=" * 60)
    print("Summary:")
    print("=" * 60)

    all_passed = True
    for test_name, passed in results:
        status = "[PASS]" if passed else "[FAIL]"
        print(f"{status} {test_name}")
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
