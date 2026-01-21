"""OTP tools for generation, verification, and email lookup.

This module provides tools for one-time password (OTP) generation,
verification with expiry tracking, and user email lookup.
"""

import random
import string
from typing import Any, Dict, Optional
from datetime import datetime, timedelta

from .base_tool import BaseTool, ToolResponse, ErrorCode


class GenerateOtpTool(BaseTool):
    """
    Generate and send OTP via email.

    Creates a random numeric OTP, stores it in registration_requests with
    expiry and attempt tracking, and sends it via email.
    """

    name = "generate_otp"
    description = "Generate and send OTP to email for verification"
    version = "1.0.0"

    def __init__(self, db_client, email_sender=None):
        """
        Initialize tool with database client and optional email sender.

        Args:
            db_client: Database client instance
            email_sender: Optional email sender function/class (for future implementation)
        """
        super().__init__()
        self.db = db_client
        self.email_sender = email_sender

    def _generate_otp(self, length: int = 6) -> str:
        """
        Generate random numeric OTP.

        Args:
            length: Length of OTP (default: 6)

        Returns:
            String of random digits
        """
        return ''.join(random.choices(string.digits, k=length))

    async def _send_otp_email(self, email: str, otp: str) -> bool:
        """
        Send OTP via email.

        Args:
            email: Recipient email address
            otp: OTP code to send

        Returns:
            True if email sent successfully

        Note:
            This is a placeholder implementation. In production, integrate with
            an email service (SMTP, SendGrid, etc.)
        """
        if self.email_sender:
            # Use provided email sender tool
            try:
                # The email sender is a Tool instance, so we use execute()
                result = await self.email_sender.execute(
                    email=email, # execute params match SendOtpEmailTool signature
                    otp=otp
                )
                
                if result.get("success"):
                    return True
                else:
                    print(f"Email sending failed: {result.get('error')}")
                    return False
            except Exception as e:
                print(f"Email sending exception: {e}")
                return False
        else:
            # Placeholder: Log to console
            print(f"[EMAIL PLACEHOLDER] Sending OTP to {email}: {otp}")
            return True

    async def execute(
        self,
        email: str,
        otp_length: int = 6,
        request_id: Optional[str] = None
    ) -> ToolResponse:
        """
        Generate and send OTP.

        Args:
            email: Email address to send OTP to
            otp_length: Length of OTP code (default: 6)
            request_id: Optional registration request ID (uses email as ID if not provided)

        Returns:
            Success response with confirmation that OTP was sent

        Example:
            >>> result = await tool.execute(email="user@example.com")
            >>> if result["success"]:
            ...     print("OTP sent successfully")
        """
        # Validate required parameters
        error = self.validate_required_params(
            params={"email": email},
            required=["email"]
        )
        if error:
            return error

        # Validate email format (basic check)
        if not isinstance(email, str) or '@' not in email or '.' not in email:
            return self.error_response(
                error="Invalid email format",
                code=ErrorCode.INVALID_INPUT,
                data={"email": email}
            )

        # Normalize email to lowercase
        email = email.lower()

        # Validate OTP length
        if not isinstance(otp_length, int) or otp_length < 4 or otp_length > 10:
            return self.error_response(
                error="OTP length must be between 4 and 10",
                code=ErrorCode.INVALID_INPUT,
                data={"otp_length": otp_length}
            )

        try:
            # Generate OTP
            otp = self._generate_otp(otp_length)

            # Calculate timestamps
            now = datetime.utcnow()
            expires_at = now + timedelta(minutes=10)

            # Prepare OTP data
            otp_data = {
                "email": email,
                "otp": otp,
                "otp_created_at": now.isoformat() + "Z",
                "otp_expires_at": expires_at.isoformat() + "Z",
                "otp_attempts": 0,
                "verified": False,
                "last_otp_sent": now.isoformat() + "Z"
            }

            # Use email as ID if request_id not provided
            doc_id = request_id if request_id else email.replace('@', '_at_').replace('.', '_')

            # Store in registration_requests collection
            await self.db.set('registration_requests', doc_id, otp_data, merge=True)

            # Send OTP via email
            email_sent = await self._send_otp_email(email, otp)

            if not email_sent:
                return self.error_response(
                    error="Failed to send OTP email",
                    code=ErrorCode.OPERATION_FAILED,
                    data={"email": email}
                )

            return self.success_response(
                data={
                    "email": email,
                    "otp_length": otp_length,
                    "expires_in_minutes": 10,
                    "request_id": doc_id
                },
                message=f"OTP sent successfully to {email}"
            )

        except Exception as e:
            return self.error_response(
                error=f"Failed to generate OTP: {str(e)}",
                code=ErrorCode.OPERATION_FAILED,
                data={"email": email}
            )


class VerifyOtpTool(BaseTool):
    """
    Verify OTP with expiry and attempt tracking.

    Checks if OTP matches, is not expired, and hasn't exceeded maximum attempts.
    """

    name = "verify_otp"
    description = "Verify OTP code with expiry and attempt tracking"
    version = "1.0.0"

    MAX_ATTEMPTS = 3

    def __init__(self, db_client):
        """
        Initialize tool with database client.

        Args:
            db_client: Database client instance
        """
        super().__init__()
        self.db = db_client

    async def execute(
        self,
        email: str,
        otp: str,
        request_id: Optional[str] = None
    ) -> ToolResponse:
        """
        Verify OTP code.

        Args:
            email: Email address associated with OTP
            otp: OTP code to verify
            request_id: Optional registration request ID (uses email-based ID if not provided)

        Returns:
            Response with success status, message, and attempts_remaining

        Example:
            >>> result = await tool.execute(email="user@example.com", otp="123456")
            >>> if result["success"]:
            ...     print("OTP verified!")
            >>> else:
            ...     print(f"Attempts remaining: {result['data']['attempts_remaining']}")
        """
        # Validate required parameters
        error = self.validate_required_params(
            params={"email": email, "otp": otp},
            required=["email", "otp"]
        )
        if error:
            return error

        # Validate types
        error = self.validate_param_type("email", email, str)
        if error:
            return error

        error = self.validate_param_type("otp", otp, str)
        if error:
            return error

        # Normalize email to lowercase
        email = email.lower()

        try:
            # Use email-based ID if request_id not provided
            doc_id = request_id if request_id else email.replace('@', '_at_').replace('.', '_')

            # Get OTP record
            otp_record = await self.db.get('registration_requests', doc_id)

            if otp_record is None:
                return self.error_response(
                    error="No OTP found for this email. Please request a new OTP.",
                    code=ErrorCode.DOCUMENT_NOT_FOUND,
                    data={"email": email, "attempts_remaining": 0}
                )

            # Check if already verified
            if otp_record.get('verified', False):
                return self.success_response(
                    data={
                        "email": email,
                        "already_verified": True,
                        "attempts_remaining": self.MAX_ATTEMPTS - otp_record.get('otp_attempts', 0)
                    },
                    message="OTP already verified"
                )

            # Check attempts
            current_attempts = otp_record.get('otp_attempts', 0)
            if current_attempts >= self.MAX_ATTEMPTS:
                return self.error_response(
                    error="Maximum verification attempts exceeded. Please request a new OTP.",
                    code=ErrorCode.QUOTA_EXCEEDED,
                    data={
                        "email": email,
                        "attempts_remaining": 0,
                        "max_attempts": self.MAX_ATTEMPTS
                    }
                )

            # Check expiry
            expires_at_str = otp_record.get('otp_expires_at')
            if expires_at_str:
                # Parse ISO format timestamp
                expires_at = datetime.fromisoformat(expires_at_str.replace('Z', '+00:00'))
                now = datetime.utcnow().replace(tzinfo=expires_at.tzinfo)

                if now > expires_at:
                    return self.error_response(
                        error="OTP has expired. Please request a new OTP.",
                        code=ErrorCode.OPERATION_FAILED,
                        data={
                            "email": email,
                            "expired": True,
                            "expired_at": expires_at_str,
                            "attempts_remaining": self.MAX_ATTEMPTS - current_attempts
                        }
                    )

            # Verify OTP
            stored_otp = otp_record.get('otp', '')

            if otp == stored_otp:
                # OTP matches - update record
                await self.db.set('registration_requests', doc_id, {
                    "verified": True,
                    "verified_at": datetime.utcnow().isoformat() + "Z",
                    "otp_attempts": current_attempts + 1
                }, merge=True)

                return self.success_response(
                    data={
                        "email": email,
                        "verified": True,
                        "attempts_used": current_attempts + 1,
                        "attempts_remaining": self.MAX_ATTEMPTS - (current_attempts + 1)
                    },
                    message="OTP verified successfully"
                )
            else:
                # OTP doesn't match - increment attempts
                new_attempts = current_attempts + 1
                await self.db.set('registration_requests', doc_id, {
                    "otp_attempts": new_attempts,
                    "last_attempt_at": datetime.utcnow().isoformat() + "Z"
                }, merge=True)

                attempts_remaining = self.MAX_ATTEMPTS - new_attempts

                return self.error_response(
                    error=f"Invalid OTP. {attempts_remaining} attempt(s) remaining.",
                    code=ErrorCode.INVALID_INPUT,
                    data={
                        "email": email,
                        "verified": False,
                        "attempts_used": new_attempts,
                        "attempts_remaining": attempts_remaining
                    }
                )

        except Exception as e:
            return self.error_response(
                error=f"Failed to verify OTP: {str(e)}",
                code=ErrorCode.OPERATION_FAILED,
                data={"email": email}
            )


class LookupEmailTool(BaseTool):
    """
    Look up user information by email.

    Searches devices collection for matching email address.
    """

    name = "lookup_email"
    description = "Look up user information by email address"
    version = "1.0.0"

    def __init__(self, db_client):
        """
        Initialize tool with database client.

        Args:
            db_client: Database client instance
        """
        super().__init__()
        self.db = db_client

    async def execute(self, email: str) -> ToolResponse:
        """
        Look up user by email.

        Args:
            email: Email address to search for

        Returns:
            Success response with user info if found, or found=False

        Example:
            >>> result = await tool.execute(email="user@example.com")
            >>> if result["data"]["found"]:
            ...     user_info = result["data"]["user_info"]
            ...     print(f"Found user: {user_info['userName']}")
        """
        # Validate required parameters
        error = self.validate_required_params(
            params={"email": email},
            required=["email"]
        )
        if error:
            return error

        # Validate type
        error = self.validate_param_type("email", email, str)
        if error:
            return error

        # Basic email format validation
        if '@' not in email or '.' not in email:
            return self.error_response(
                error="Invalid email format",
                code=ErrorCode.INVALID_INPUT,
                data={"email": email}
            )

        # Normalize email to lowercase
        email = email.lower()

        try:
            # Search in users collection first
            users = await self.db.query('users', filters={"email": ("==", email)})

            if users:
                user = users[0]
                return self.success_response(
                    data={
                        "found": True,
                        "user_info": {
                            "user_id": user.get('_id'),
                            "userName": user.get('userName'),
                            "email": user.get('email'),
                            "mobile": user.get('mobile'),
                            "status": user.get('status'),
                            "role": user.get('role')
                        },
                        "source": "users"
                    },
                    message=f"User found: {user.get('userName', 'Unknown')}"
                )

            # Search in devices collection if not found in users
            devices = await self.db.query('devices', filters={"email": ("==", email)})

            if devices:
                device = devices[0]
                return self.success_response(
                    data={
                        "found": True,
                        "user_info": {
                            "user_id": device.get('userId'),
                            "userName": device.get('userName'),
                            "email": email,
                            "device_id": device.get('deviceId'),
                            "device_name": device.get('deviceName')
                        },
                        "source": "devices"
                    },
                    message=f"User found via device: {device.get('userName', 'Unknown')}"
                )

            # Not found in either collection
            return self.success_response(
                data={
                    "found": False,
                    "email": email
                },
                message="No user found with this email address"
            )

        except Exception as e:
            return self.error_response(
                error=f"Failed to lookup email: {str(e)}",
                code=ErrorCode.DATABASE_ERROR,
                data={"email": email}
            )


class ResendOtpTool(BaseTool):
    """
    Resend OTP to email with rate limiting.

    Generates a new OTP and sends it, with checks to prevent abuse.
    """

    name = "resend_otp"
    description = "Resend OTP with rate limiting"
    version = "1.0.0"

    RESEND_COOLDOWN_SECONDS = 60  # 1 minute between resends

    def __init__(self, db_client, email_sender=None):
        """
        Initialize tool with database client and optional email sender.

        Args:
            db_client: Database client instance
            email_sender: Optional email sender function/class
        """
        super().__init__()
        self.db = db_client
        self.generate_tool = GenerateOtpTool(db_client, email_sender)

    async def execute(
        self,
        email: str,
        request_id: Optional[str] = None
    ) -> ToolResponse:
        """
        Resend OTP with rate limiting.

        Args:
            email: Email address to resend OTP to
            request_id: Optional registration request ID

        Returns:
            Success response if OTP resent, error if rate limited

        Example:
            >>> result = await tool.execute(email="user@example.com")
            >>> if result["success"]:
            ...     print("OTP resent successfully")
        """
        # Validate required parameters
        error = self.validate_required_params(
            params={"email": email},
            required=["email"]
        )
        if error:
            return error

        # Normalize email to lowercase
        email = email.lower()

        try:
            # Use email-based ID if request_id not provided
            doc_id = request_id if request_id else email.replace('@', '_at_').replace('.', '_')

            # Get existing OTP record
            otp_record = await self.db.get('registration_requests', doc_id)

            if otp_record:
                # Check last send time
                last_sent_str = otp_record.get('last_otp_sent')
                if last_sent_str:
                    last_sent = datetime.fromisoformat(last_sent_str.replace('Z', '+00:00'))
                    now = datetime.utcnow().replace(tzinfo=last_sent.tzinfo)
                    time_diff = (now - last_sent).total_seconds()

                    if time_diff < self.RESEND_COOLDOWN_SECONDS:
                        wait_seconds = int(self.RESEND_COOLDOWN_SECONDS - time_diff)
                        return self.error_response(
                            error=f"Please wait {wait_seconds} seconds before requesting another OTP",
                            code=ErrorCode.QUOTA_EXCEEDED,
                            data={
                                "email": email,
                                "wait_seconds": wait_seconds,
                                "cooldown_seconds": self.RESEND_COOLDOWN_SECONDS
                            }
                        )

            # Generate and send new OTP
            result = await self.generate_tool.execute(
                email=email,
                request_id=doc_id
            )

            if result["success"]:
                return self.success_response(
                    data=result["data"],
                    message=f"OTP resent successfully to {email}"
                )
            else:
                return result

        except Exception as e:
            return self.error_response(
                error=f"Failed to resend OTP: {str(e)}",
                code=ErrorCode.OPERATION_FAILED,
                data={"email": email}
            )
