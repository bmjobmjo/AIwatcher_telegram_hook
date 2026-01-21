"""Validate that sample data was created correctly."""

import json
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))


def validate_json_file(file_path):
    """Validate that a file exists and contains valid JSON."""
    if not file_path.exists():
        return False, f"File not found: {file_path}"

    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return True, f"Valid JSON with {len(data)} documents"
    except json.JSONDecodeError as e:
        return False, f"Invalid JSON: {e}"
    except Exception as e:
        return False, f"Error: {e}"


def main():
    """Validate all sample data files."""
    print("Validating Sample Data")
    print("=" * 60)

    data_dir = Path("./local_data")

    # Expected files with minimum document count
    expected_files = {
        "users.json": 2,
        "devices.json": 2,
        "prompts.json": 3,
        "registration_requests.json": 2,
        "user_states.json": 2,
        "events.json": 5,
        "api_keys.json": 1
    }

    all_valid = True

    for filename, min_count in expected_files.items():
        file_path = data_dir / filename
        valid, message = validate_json_file(file_path)

        status = "[OK]" if valid else "[FAIL]"
        print(f"{status} {filename:30} {message}")

        if valid:
            # Verify document count
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                actual_count = len(data)

                if actual_count < min_count:
                    print(f"      WARNING: Expected at least {min_count} documents, found {actual_count}")
                    all_valid = False
        else:
            all_valid = False

    print("=" * 60)

    if all_valid:
        print("[SUCCESS] All validations passed!")
        return 0
    else:
        print("[FAILED] Some validations failed.")
        return 1


if __name__ == '__main__':
    sys.exit(main())
