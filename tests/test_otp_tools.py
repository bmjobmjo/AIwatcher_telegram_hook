"""Tests for OTP tools."""

import sys
import asyncio
import shutil
from pathlib import Path
from datetime import datetime, timedelta

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.database import LocalDB
from src.tools.otp_tools import (
    GenerateOtpTool,
    VerifyOtpTool,
    LookupEmailTool,
    ResendOtpTool
)


async def setup_test_db():
    """Create test database with sample data."""
    test_dir = Path("./test_otp_tools_temp")
    if test_dir.exists():
        shutil.rmtree(test_dir)

    db = LocalDB(str(test_dir))

    # Create test user with email
    await db.set('users', 'testuser1', {
        'userName': 'testuser',
        'email': 'testuser@example.com',
        'mobile': '1234567890',
        'status': 'active',
        'role': 'user'
    })

    return db, test_dir


async def test_generate_otp_tool():
    """Test GenerateOtpTool."""
    print("\nTesting GenerateOtpTool...")

    db, test_dir = await setup_test_db()
    tool = GenerateOtpTool(db)

    # Test generating OTP
    result = await tool.execute(email="test@example.com")

    if not result.get("success"):
        print(f"  [FAIL] Failed to generate OTP: {result.get('error')}")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Generates OTP successfully")

    # Verify OTP was stored
    doc_id = result["data"]["request_id"]
    otp_record = await db.get('registration_requests', doc_id)

    if otp_record is None:
        print("  [FAIL] OTP not stored in database")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] OTP stored in database")

    # Verify OTP is 6 digits
    otp = otp_record.get('otp')
    if not otp or len(otp) != 6 or not otp.isdigit():
        print(f"  [FAIL] OTP should be 6 digits, got: {otp}")
        shutil.rmtree(test_dir)
        return False

    print(f"  [OK] OTP is 6 random digits: {otp}")

    # Verify expiry time
    if 'otp_expires_at' not in otp_record:
        print("  [FAIL] Missing otp_expires_at field")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] OTP has expiry timestamp")

    # Verify attempts counter
    if otp_record.get('otp_attempts') != 0:
        print("  [FAIL] Initial otp_attempts should be 0")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] OTP attempts initialized to 0")

    # Test custom OTP length
    result = await tool.execute(email="test2@example.com", otp_length=8)

    if result.get("success"):
        doc_id = result["data"]["request_id"]
        otp_record = await db.get('registration_requests', doc_id)
        otp = otp_record.get('otp')

        if len(otp) == 8:
            print("  [OK] Custom OTP length works")
        else:
            print(f"  [FAIL] Expected 8 digit OTP, got {len(otp)} digits")
            shutil.rmtree(test_dir)
            return False

    # Test invalid email
    result = await tool.execute(email="invalid-email")

    if result.get("success"):
        print("  [FAIL] Should reject invalid email format")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Validates email format")

    shutil.rmtree(test_dir)
    return True


async def test_verify_otp_tool():
    """Test VerifyOtpTool."""
    print("\nTesting VerifyOtpTool...")

    db, test_dir = await setup_test_db()
    generate_tool = GenerateOtpTool(db)
    verify_tool = VerifyOtpTool(db)

    email = "verify@example.com"

    # Generate OTP first
    gen_result = await generate_tool.execute(email=email)
    if not gen_result.get("success"):
        print("  [FAIL] Failed to generate OTP for test")
        shutil.rmtree(test_dir)
        return False

    # Get the generated OTP from database
    doc_id = gen_result["data"]["request_id"]
    otp_record = await db.get('registration_requests', doc_id)
    correct_otp = otp_record.get('otp')

    print(f"  Generated OTP: {correct_otp}")

    # Test correct OTP
    result = await verify_tool.execute(email=email, otp=correct_otp)

    if not result.get("success"):
        print(f"  [FAIL] Failed to verify correct OTP: {result.get('error')}")
        shutil.rmtree(test_dir)
        return False

    if not result["data"].get("verified"):
        print("  [FAIL] OTP should be verified")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Verifies correct OTP")

    # Test already verified
    result = await verify_tool.execute(email=email, otp=correct_otp)

    if not result.get("success"):
        print("  [FAIL] Should allow checking already verified OTP")
        shutil.rmtree(test_dir)
        return False

    if not result["data"].get("already_verified"):
        print("  [FAIL] Should indicate OTP is already verified")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Handles already verified OTP")

    # Test wrong OTP with attempt tracking
    email2 = "attempts@example.com"
    gen_result = await generate_tool.execute(email=email2)
    doc_id2 = gen_result["data"]["request_id"]

    # Try wrong OTP 3 times
    for i in range(3):
        result = await verify_tool.execute(email=email2, otp="000000")

        if result.get("success"):
            print(f"  [FAIL] Wrong OTP should not verify (attempt {i+1})")
            shutil.rmtree(test_dir)
            return False

        attempts_remaining = result["data"]["attempts_remaining"]
        expected_remaining = 3 - (i + 1)

        if attempts_remaining != expected_remaining:
            print(f"  [FAIL] Expected {expected_remaining} attempts remaining, got {attempts_remaining}")
            shutil.rmtree(test_dir)
            return False

    print("  [OK] Tracks failed attempts correctly")

    # Try again after max attempts
    result = await verify_tool.execute(email=email2, otp="000000")

    if result.get("success"):
        print("  [FAIL] Should block verification after max attempts")
        shutil.rmtree(test_dir)
        return False

    if "maximum" not in result.get("error", "").lower():
        print("  [FAIL] Should indicate maximum attempts exceeded")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Blocks verification after max attempts")

    shutil.rmtree(test_dir)
    return True


async def test_otp_expiry():
    """Test OTP expiry."""
    print("\nTesting OTP expiry...")

    db, test_dir = await setup_test_db()
    generate_tool = GenerateOtpTool(db)
    verify_tool = VerifyOtpTool(db)

    email = "expiry@example.com"

    # Generate OTP
    gen_result = await generate_tool.execute(email=email)
    doc_id = gen_result["data"]["request_id"]

    # Get OTP
    otp_record = await db.get('registration_requests', doc_id)
    correct_otp = otp_record.get('otp')

    # Manually set expiry to past
    past_time = (datetime.utcnow() - timedelta(minutes=11)).isoformat() + "Z"
    await db.set('registration_requests', doc_id, {
        "otp_expires_at": past_time
    }, merge=True)

    # Try to verify expired OTP
    result = await verify_tool.execute(email=email, otp=correct_otp)

    if result.get("success"):
        print("  [FAIL] Expired OTP should not verify")
        shutil.rmtree(test_dir)
        return False

    if "expired" not in result.get("error", "").lower():
        print("  [FAIL] Should indicate OTP is expired")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Rejects expired OTP")

    shutil.rmtree(test_dir)
    return True


async def test_lookup_email_tool():
    """Test LookupEmailTool."""
    print("\nTesting LookupEmailTool...")

    db, test_dir = await setup_test_db()
    tool = LookupEmailTool(db)

    # Test finding existing user
    result = await tool.execute(email="testuser@example.com")

    if not result.get("success"):
        print(f"  [FAIL] Failed to lookup email: {result.get('error')}")
        shutil.rmtree(test_dir)
        return False

    if not result["data"].get("found"):
        print("  [FAIL] Should find existing user")
        shutil.rmtree(test_dir)
        return False

    user_info = result["data"]["user_info"]
    if user_info["userName"] != "testuser":
        print(f"  [FAIL] Wrong user data returned")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Finds existing user by email")

    # Test email not found
    result = await tool.execute(email="notfound@example.com")

    if not result.get("success"):
        print("  [FAIL] Should return success even if not found")
        shutil.rmtree(test_dir)
        return False

    if result["data"].get("found"):
        print("  [FAIL] Should indicate email not found")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Handles email not found gracefully")

    # Test invalid email format
    result = await tool.execute(email="invalid-email")

    if result.get("success"):
        print("  [FAIL] Should reject invalid email format")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Validates email format")

    shutil.rmtree(test_dir)
    return True


async def test_resend_otp_tool():
    """Test ResendOtpTool with rate limiting."""
    print("\nTesting ResendOtpTool...")

    db, test_dir = await setup_test_db()
    resend_tool = ResendOtpTool(db)

    email = "resend@example.com"

    # First send
    result = await resend_tool.execute(email=email)

    if not result.get("success"):
        print(f"  [FAIL] Failed to send OTP: {result.get('error')}")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Sends OTP on first request")

    # Try to resend immediately (should be rate limited)
    result = await resend_tool.execute(email=email)

    if result.get("success"):
        print("  [FAIL] Should rate limit immediate resend")
        shutil.rmtree(test_dir)
        return False

    if "wait" not in result.get("error", "").lower():
        print("  [FAIL] Should indicate wait time")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Rate limits resend requests")

    # Manually update last send time to allow resend
    doc_id = email.replace('@', '_at_').replace('.', '_')
    past_time = (datetime.utcnow() - timedelta(minutes=2)).isoformat() + "Z"
    await db.set('registration_requests', doc_id, {
        "last_otp_sent": past_time
    }, merge=True)

    # Try resend again (should succeed)
    result = await resend_tool.execute(email=email)

    if not result.get("success"):
        print(f"  [FAIL] Should allow resend after cooldown: {result.get('error')}")
        shutil.rmtree(test_dir)
        return False

    print("  [OK] Allows resend after cooldown period")

    shutil.rmtree(test_dir)
    return True


async def test_tool_metadata():
    """Test that all tools have proper metadata."""
    print("\nTesting tool metadata...")

    db, test_dir = await setup_test_db()

    tools = [
        GenerateOtpTool(db),
        VerifyOtpTool(db),
        LookupEmailTool(db),
        ResendOtpTool(db)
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
    print("OTP Tools Validation")
    print("=" * 60)

    results = []

    results.append(("Tool Metadata", await test_tool_metadata()))
    results.append(("GenerateOtpTool", await test_generate_otp_tool()))
    results.append(("VerifyOtpTool", await test_verify_otp_tool()))
    results.append(("OTP Expiry", await test_otp_expiry()))
    results.append(("LookupEmailTool", await test_lookup_email_tool()))
    results.append(("ResendOtpTool", await test_resend_otp_tool()))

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
        print("[SUCCESS] All OTP tools validated!")
        return 0
    else:
        print("[FAILED] Some validations failed.")
        return 1


if __name__ == '__main__':
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
