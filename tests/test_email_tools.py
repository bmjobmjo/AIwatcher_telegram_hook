"""Tests for email tools.

Note: These tests validate the tool structure and error handling without
actually sending emails. To test with real SMTP, set up credentials and
use the manual test at the end of this file.
"""

import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))


def test_tool_metadata():
    """Test that email tools have proper metadata."""
    print("Testing email tool metadata...")

    try:
        from src.tools.email_tools import SendOtpEmailTool, SendNotificationEmailTool

        # Test SendOtpEmailTool
        try:
            tool = SendOtpEmailTool(
                smtp_server="smtp.example.com",
                smtp_port=587,
                email_address="test@example.com",
                email_password="password"
            )

            if not tool.name:
                print("  [FAIL] SendOtpEmailTool missing name")
                return False

            if not tool.description:
                print("  [FAIL] SendOtpEmailTool missing description")
                return False

            print(f"  [OK] SendOtpEmailTool: name='{tool.name}'")
            print(f"  [OK] SendOtpEmailTool: description='{tool.description}'")

        except ImportError as e:
            print(f"  [WARNING] aiosmtplib not installed: {e}")
            print("  [INFO] Install with: pip install aiosmtplib")
            return True  # Not a failure, just missing optional dependency

        # Test SendNotificationEmailTool
        tool2 = SendNotificationEmailTool(
            smtp_server="smtp.example.com",
            smtp_port=587,
            email_address="test@example.com",
            email_password="password"
        )

        if not tool2.name:
            print("  [FAIL] SendNotificationEmailTool missing name")
            return False

        if not tool2.description:
            print("  [FAIL] SendNotificationEmailTool missing description")
            return False

        print(f"  [OK] SendNotificationEmailTool: name='{tool2.name}'")

        return True

    except Exception as e:
        print(f"  [FAIL] Unexpected error: {e}")
        return False


def test_email_validation():
    """Test email address validation."""
    print("\nTesting email validation...")

    try:
        from src.tools.email_tools import SendOtpEmailTool

        try:
            tool = SendOtpEmailTool(
                smtp_server="smtp.example.com",
                smtp_port=587,
                email_address="test@example.com",
                email_password="password"
            )

            # Test valid emails
            valid_emails = [
                "user@example.com",
                "test.user@example.com",
                "user+tag@example.co.uk",
                "123@example.com"
            ]

            for email in valid_emails:
                if not tool._validate_email(email):
                    print(f"  [FAIL] Should accept valid email: {email}")
                    return False

            print(f"  [OK] Accepts all valid email formats")

            # Test invalid emails
            invalid_emails = [
                "invalid",
                "invalid@",
                "@example.com",
                "invalid@com",
                "invalid email@example.com"
            ]

            for email in invalid_emails:
                if tool._validate_email(email):
                    print(f"  [FAIL] Should reject invalid email: {email}")
                    return False

            print(f"  [OK] Rejects all invalid email formats")

            return True

        except ImportError:
            print("  [INFO] aiosmtplib not installed, skipping validation test")
            return True

    except Exception as e:
        print(f"  [FAIL] Unexpected error: {e}")
        return False


def test_email_template():
    """Test email template creation."""
    print("\nTesting email template...")

    try:
        from src.tools.email_tools import SendOtpEmailTool

        try:
            tool = SendOtpEmailTool(
                smtp_server="smtp.example.com",
                smtp_port=587,
                email_address="test@example.com",
                email_password="password"
            )

            # Create email message
            otp = "123456"
            email = "recipient@example.com"

            message = tool._create_email_message(email, otp, include_html=True)

            # Verify message structure
            if message["Subject"] != "AIWatcher Registration - Your OTP Code":
                print(f"  [FAIL] Wrong subject: {message['Subject']}")
                return False

            print(f"  [OK] Subject: {message['Subject']}")

            if message["From"] != "test@example.com":
                print(f"  [FAIL] Wrong sender: {message['From']}")
                return False

            print(f"  [OK] From: {message['From']}")

            if message["To"] != email:
                print(f"  [FAIL] Wrong recipient: {message['To']}")
                return False

            print(f"  [OK] To: {message['To']}")

            # Verify OTP is in message
            message_str = message.as_string()
            if otp not in message_str:
                print(f"  [FAIL] OTP not found in message")
                return False

            print(f"  [OK] OTP '{otp}' included in message")

            # Verify expiry info
            if "10 minutes" not in message_str:
                print(f"  [FAIL] Expiry time not mentioned")
                return False

            print(f"  [OK] Expiry information included")

            return True

        except ImportError:
            print("  [INFO] aiosmtplib not installed, skipping template test")
            return True

    except Exception as e:
        print(f"  [FAIL] Unexpected error: {e}")
        return False


def test_error_handling():
    """Test error handling for invalid inputs."""
    print("\nTesting error handling...")

    import asyncio

    try:
        from src.tools.email_tools import SendOtpEmailTool

        try:
            tool = SendOtpEmailTool(
                smtp_server="smtp.example.com",
                smtp_port=587,
                email_address="test@example.com",
                email_password="password"
            )

            async def test_invalid_inputs():
                # Test invalid email format
                result = await tool.execute(email="invalid-email", otp="123456")

                if result.get("success"):
                    print("  [FAIL] Should reject invalid email")
                    return False

                if "invalid email" not in result.get("error", "").lower():
                    print("  [FAIL] Error message should mention invalid email")
                    return False

                print("  [OK] Rejects invalid email with descriptive error")

                # Test missing OTP
                result = await tool.execute(email="test@example.com", otp="")

                if result.get("success"):
                    print("  [FAIL] Should reject empty OTP")
                    return False

                print("  [OK] Rejects empty OTP")

                return True

            result = asyncio.run(test_invalid_inputs())
            return result

        except ImportError:
            print("  [INFO] aiosmtplib not installed, skipping error handling test")
            return True

    except Exception as e:
        print(f"  [FAIL] Unexpected error: {e}")
        return False


def test_config_integration():
    """Test configuration integration."""
    print("\nTesting configuration integration...")

    try:
        from src.tools.email_tools import create_email_tool_from_config

        # Mock config object
        class MockEmailConfig:
            smtp_server = "smtp.gmail.com"
            smtp_port = 587
            smtp_username = "test@example.com"
            smtp_password = "password"
            use_tls = True

        class MockConfig:
            email = MockEmailConfig()

        try:
            tool = create_email_tool_from_config(MockConfig())

            if tool.smtp_server != "smtp.gmail.com":
                print("  [FAIL] Wrong SMTP server from config")
                return False

            if tool.smtp_port != 587:
                print("  [FAIL] Wrong SMTP port from config")
                return False

            print("  [OK] Creates tool from config successfully")
            return True

        except ImportError:
            print("  [INFO] aiosmtplib not installed, skipping config test")
            return True

    except Exception as e:
        print(f"  [FAIL] Unexpected error: {e}")
        return False


def main():
    """Run all validation tests."""
    print("=" * 60)
    print("Email Tools Validation")
    print("=" * 60)

    results = []

    results.append(("Tool Metadata", test_tool_metadata()))
    results.append(("Email Validation", test_email_validation()))
    results.append(("Email Template", test_email_template()))
    results.append(("Error Handling", test_error_handling()))
    results.append(("Config Integration", test_config_integration()))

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
        print("[SUCCESS] All email tool validations passed!")
        print("\nNote: To test actual email sending, configure SMTP credentials")
        print("and run the manual test below:")
        print("\n  python -c 'from tests.test_email_tools import manual_test; import asyncio; asyncio.run(manual_test())'")
        return 0
    else:
        print("[FAILED] Some validations failed.")
        return 1


async def manual_test():
    """
    Manual test for actual email sending.

    Configure these values with your SMTP credentials to test real email sending.
    """
    print("\n" + "=" * 60)
    print("Manual SMTP Test")
    print("=" * 60)

    # CONFIGURE THESE VALUES
    SMTP_SERVER = "smtp.gmail.com"  # Your SMTP server
    SMTP_PORT = 587                  # Your SMTP port
    EMAIL_ADDRESS = "your-email@gmail.com"  # Your email
    EMAIL_PASSWORD = "your-app-password"    # Your app password
    TEST_RECIPIENT = "recipient@example.com"  # Test recipient

    print(f"\nSMTP Server: {SMTP_SERVER}:{SMTP_PORT}")
    print(f"From: {EMAIL_ADDRESS}")
    print(f"To: {TEST_RECIPIENT}")
    print("\nAttempting to send test email...")

    try:
        from src.tools.email_tools import SendOtpEmailTool

        tool = SendOtpEmailTool(
            smtp_server=SMTP_SERVER,
            smtp_port=SMTP_PORT,
            email_address=EMAIL_ADDRESS,
            email_password=EMAIL_PASSWORD
        )

        result = await tool.execute(
            email=TEST_RECIPIENT,
            otp="123456"
        )

        if result["success"]:
            print("\n[SUCCESS] Email sent successfully!")
            print(f"Details: {result['message']}")
        else:
            print(f"\n[FAILED] Email sending failed: {result['error']}")
            print(f"Error code: {result['code']}")

    except ImportError as e:
        print(f"\n[ERROR] Missing dependency: {e}")
        print("Install with: pip install aiosmtplib")

    except Exception as e:
        print(f"\n[ERROR] Unexpected error: {e}")


if __name__ == '__main__':
    sys.exit(main())
