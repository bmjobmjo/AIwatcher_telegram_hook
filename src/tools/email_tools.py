"""Email tools for sending OTP and notifications via SMTP.

This module provides tools for sending emails using SMTP with proper
error handling and configuration management.
"""

import re
from typing import Optional
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from .base_tool import BaseTool, ToolResponse, ErrorCode

# Try to import aiosmtplib (optional dependency)
try:
    import aiosmtplib
    SMTP_AVAILABLE = True
except ImportError:
    SMTP_AVAILABLE = False
    aiosmtplib = None


class SendOtpEmailTool(BaseTool):
    """
    Send OTP via email using SMTP.

    Uses configured SMTP credentials to send OTP codes with proper
    formatting and error handling.
    """

    name = "send_otp_email"
    description = "Send OTP code to email address via SMTP"
    version = "1.0.0"

    # Email template
    SUBJECT_TEMPLATE = "AIWatcher Registration - Your OTP Code"

    BODY_TEMPLATE = """Hello,

Your OTP code for AIWatcher registration is: {otp}

This code expires in 10 minutes.

If you didn't request this, please ignore this email.

Best regards,
AIWatcher Team"""

    HTML_BODY_TEMPLATE = """<!DOCTYPE html>
<html>
<head>
    <style>
        body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
        .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
        .header {{ background-color: #4CAF50; color: white; padding: 10px; text-align: center; }}
        .content {{ background-color: #f9f9f9; padding: 20px; margin: 20px 0; border-radius: 5px; }}
        .otp {{ font-size: 32px; font-weight: bold; color: #4CAF50; text-align: center; padding: 20px; background-color: #fff; border: 2px dashed #4CAF50; border-radius: 5px; margin: 20px 0; letter-spacing: 5px; }}
        .footer {{ color: #666; font-size: 12px; text-align: center; margin-top: 20px; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h2>AIWatcher Registration</h2>
        </div>
        <div class="content">
            <p>Hello,</p>
            <p>Your OTP code for AIWatcher registration is:</p>
            <div class="otp">{otp}</div>
            <p><strong>This code expires in 10 minutes.</strong></p>
            <p>If you didn't request this, please ignore this email.</p>
        </div>
        <div class="footer">
            <p>Best regards,<br>AIWatcher Team</p>
        </div>
    </div>
</body>
</html>"""

    def __init__(
        self,
        smtp_server: str,
        smtp_port: int,
        email_address: str,
        email_password: str,
        use_tls: bool = True
    ):
        """
        Initialize email tool with SMTP credentials.

        Args:
            smtp_server: SMTP server hostname (e.g., 'smtp.gmail.com')
            smtp_port: SMTP port (e.g., 587 for TLS, 465 for SSL)
            email_address: Sender email address
            email_password: Email password or app-specific password
            use_tls: Whether to use TLS (default: True)

        Raises:
            ImportError: If aiosmtplib is not installed
        """
        super().__init__()

        if not SMTP_AVAILABLE:
            raise ImportError(
                "aiosmtplib is required for email functionality. "
                "Install with: pip install aiosmtplib"
            )

        self.smtp_server = smtp_server
        self.smtp_port = smtp_port
        self.email_address = email_address
        self.email_password = email_password
        self.use_tls = use_tls

    def _validate_email(self, email: str) -> bool:
        """
        Validate email address format.

        Args:
            email: Email address to validate

        Returns:
            True if email format is valid
        """
        # Basic email regex pattern
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        return bool(re.match(pattern, email))

    def _create_email_message(
        self,
        to_email: str,
        otp: str,
        include_html: bool = True
    ) -> MIMEMultipart:
        """
        Create email message with OTP.

        Args:
            to_email: Recipient email address
            otp: OTP code to include
            include_html: Whether to include HTML version (default: True)

        Returns:
            MIMEMultipart message object
        """
        message = MIMEMultipart("alternative")
        message["Subject"] = self.SUBJECT_TEMPLATE
        message["From"] = self.email_address
        message["To"] = to_email

        # Plain text version
        text_body = self.BODY_TEMPLATE.format(otp=otp)
        text_part = MIMEText(text_body, "plain")
        message.attach(text_part)

        # HTML version
        if include_html:
            html_body = self.HTML_BODY_TEMPLATE.format(otp=otp)
            html_part = MIMEText(html_body, "html")
            message.attach(html_part)

        return message

    async def execute(
        self,
        email: str,
        otp: str,
        include_html: bool = True
    ) -> ToolResponse:
        """
        Send OTP via email.

        Args:
            email: Recipient email address
            otp: OTP code to send
            include_html: Whether to include HTML formatted email (default: True)

        Returns:
            Success response if email sent, error response otherwise

        Example:
            >>> tool = SendOtpEmailTool(
            ...     smtp_server="smtp.gmail.com",
            ...     smtp_port=587,
            ...     email_address="noreply@aiwatcher.com",
            ...     email_password="app_password"
            ... )
            >>> result = await tool.execute(
            ...     email="user@example.com",
            ...     otp="123456"
            ... )
        """
        # Validate required parameters
        error = self.validate_required_params(
            params={"email": email, "otp": otp},
            required=["email", "otp"]
        )
        if error:
            return error

        # Validate email format
        if not self._validate_email(email):
            return self.error_response(
                error=f"Invalid email address format: {email}",
                code=ErrorCode.INVALID_INPUT,
                data={"email": email}
            )

        # Validate OTP format
        if not isinstance(otp, str) or not otp:
            return self.error_response(
                error="OTP must be a non-empty string",
                code=ErrorCode.INVALID_INPUT,
                data={"otp_type": type(otp).__name__}
            )

        try:
            # Create email message
            message = self._create_email_message(email, otp, include_html)

            # Determine TLS strategy based on port
            # Port 465: Implicit TLS (use_tls=True in init)
            # Port 587: STARTTLS (use_tls=False in init, call starttls())
            init_use_tls = self.use_tls and self.smtp_port == 465
            do_starttls = self.use_tls and self.smtp_port == 587

            # Send email via SMTP
            async with aiosmtplib.SMTP(
                hostname=self.smtp_server,
                port=self.smtp_port,
                use_tls=self.use_tls if self.smtp_port == 465 else False, # Use implicit TLS only for port 465
                start_tls=self.use_tls if self.smtp_port == 587 else False # Use STARTTLS only for port 587
            ) as smtp:
                # Login
                try:
                    await smtp.login(self.email_address, self.email_password)
                except aiosmtplib.SMTPAuthenticationError as e:
                    return self.error_response(
                        error=f"SMTP authentication failed: {str(e)}",
                        code=ErrorCode.PERMISSION_DENIED,
                        data={
                            "smtp_server": self.smtp_server,
                            "email_address": self.email_address
                        }
                    )

                # Send message
                await smtp.send_message(message)

            return self.success_response(
                data={
                    "email": email,
                    "otp_length": len(otp),
                    "smtp_server": self.smtp_server,
                    "include_html": include_html
                },
                message=f"OTP email sent successfully to {email}"
            )

        except aiosmtplib.SMTPConnectError as e:
            return self.error_response(
                error=f"Failed to connect to SMTP server: {str(e)}",
                code=ErrorCode.CONNECTION_FAILED,
                data={
                    "smtp_server": self.smtp_server,
                    "smtp_port": self.smtp_port
                }
            )

        except aiosmtplib.SMTPException as e:
            return self.error_response(
                error=f"SMTP error: {str(e)}",
                code=ErrorCode.OPERATION_FAILED,
                data={
                    "error_type": type(e).__name__,
                    "smtp_server": self.smtp_server
                }
            )

        except Exception as e:
            return self.error_response(
                error=f"Failed to send email: {str(e)}",
                code=ErrorCode.OPERATION_FAILED,
                data={
                    "error_type": type(e).__name__,
                    "email": email
                }
            )


class SendNotificationEmailTool(BaseTool):
    """
    Send general notification emails.

    Provides a flexible interface for sending notification emails
    with custom subject and body.
    """

    name = "send_notification_email"
    description = "Send notification email with custom subject and body"
    version = "1.0.0"

    def __init__(
        self,
        smtp_server: str,
        smtp_port: int,
        email_address: str,
        email_password: str,
        use_tls: bool = True
    ):
        """
        Initialize email tool with SMTP credentials.

        Args:
            smtp_server: SMTP server hostname
            smtp_port: SMTP port
            email_address: Sender email address
            email_password: Email password
            use_tls: Whether to use TLS (default: True)
        """
        super().__init__()

        if not SMTP_AVAILABLE:
            raise ImportError(
                "aiosmtplib is required for email functionality. "
                "Install with: pip install aiosmtplib"
            )

        self.smtp_server = smtp_server
        self.smtp_port = smtp_port
        self.email_address = email_address
        self.email_password = email_password
        self.use_tls = use_tls

    async def execute(
        self,
        to_email: str,
        subject: str,
        body: str,
        html_body: Optional[str] = None
    ) -> ToolResponse:
        """
        Send notification email.

        Args:
            to_email: Recipient email address
            subject: Email subject
            body: Plain text email body
            html_body: Optional HTML email body

        Returns:
            Success response if email sent, error response otherwise

        Example:
            >>> result = await tool.execute(
            ...     to_email="user@example.com",
            ...     subject="Device Alert",
            ...     body="Motion detected at 12:00 PM"
            ... )
        """
        # Validate required parameters
        error = self.validate_required_params(
            params={"to_email": to_email, "subject": subject, "body": body},
            required=["to_email", "subject", "body"]
        )
        if error:
            return error

        try:
            # Create message
            if html_body:
                message = MIMEMultipart("alternative")
                message.attach(MIMEText(body, "plain"))
                message.attach(MIMEText(html_body, "html"))
            else:
                message = MIMEText(body, "plain")

            message["Subject"] = subject
            message["From"] = self.email_address
            message["To"] = to_email

            # Determine TLS strategy based on port
            init_use_tls = self.use_tls and self.smtp_port == 465
            do_starttls = self.use_tls and self.smtp_port == 587

            # Send email
            async with aiosmtplib.SMTP(
                hostname=self.smtp_server,
                port=self.smtp_port,
                use_tls=self.use_tls if self.smtp_port == 465 else False, # Use implicit TLS only for port 465
                start_tls=self.use_tls if self.smtp_port == 587 else False # Use STARTTLS only for port 587
            ) as smtp:
                await smtp.login(self.email_address, self.email_password)
                await smtp.send_message(message)

            return self.success_response(
                data={"to_email": to_email, "subject": subject},
                message=f"Email sent successfully to {to_email}"
            )

        except Exception as e:
            return self.error_response(
                error=f"Failed to send email: {str(e)}",
                code=ErrorCode.OPERATION_FAILED,
                data={"to_email": to_email, "error_type": type(e).__name__}
            )


def create_email_tool_from_config(config) -> SendOtpEmailTool:
    """
    Create SendOtpEmailTool from configuration.

    Args:
        config: Application configuration with email settings

    Returns:
        Configured SendOtpEmailTool instance

    Example:
        >>> from src.config import get_config
        >>> config = get_config()
        >>> email_tool = create_email_tool_from_config(config)
    """
    return SendOtpEmailTool(
        smtp_server=config.email.smtp_server,
        smtp_port=config.email.smtp_port,
        email_address=config.email.smtp_username,
        email_password=config.email.smtp_password,
        use_tls=config.email.use_tls
    )
