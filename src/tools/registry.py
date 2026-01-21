"""Tool registry for managing and executing all available tools.

This module provides centralized management of all tools, allowing them to be
registered once and executed by name throughout the application.
"""

import logging
from typing import Dict, Optional, List
from datetime import datetime

from .base_tool import BaseTool, ToolResponse, ErrorCode

# Database tools
from .db_tools import (
    GetUserStateTool,
    SaveUserStateTool,
    QueryPromptsTool,
    CreatePromptTool,
    DeletePromptTool,
    QueryEventsTool,
    ListUserDevicesTool
)

from .camera_tools import (
    GetDeviceBySerialTool,
    RegisterCameraTool
)

# OTP tools
from .otp_tools import (
    GenerateOtpTool,
    VerifyOtpTool,
    LookupEmailTool,
    ResendOtpTool
)

# Email tools (optional - may not be available if aiosmtplib not installed)
try:
    from .email_tools import SendOtpEmailTool, SendNotificationEmailTool
    EMAIL_TOOLS_AVAILABLE = True
except ImportError:
    EMAIL_TOOLS_AVAILABLE = False
    SendOtpEmailTool = None
    SendNotificationEmailTool = None

# User tools
from .user_tools import LinkChatIdTool


# Configure logging
logger = logging.getLogger(__name__)


class ToolRegistry:
    """
    Registry for managing and executing all available tools.

    Provides centralized access to all tools with consistent execution
    interface and logging.
    """

    def __init__(self, db_client, config=None, email_sender=None):
        """
        Initialize tool registry with database client and configuration.

        Args:
            db_client: Database client instance (LocalDB or FirestoreClient)
            config: Optional application configuration
            email_sender: Optional email sender tool instance

        Example:
            >>> from src.database import get_database
            >>> from src.config import get_config
            >>> config = get_config()
            >>> db = get_database(config)
            >>> registry = ToolRegistry(db, config)
        """
        self.db_client = db_client
        self.config = config
        self.email_sender = email_sender
        self.tools: Dict[str, BaseTool] = {}
        self.execution_count: Dict[str, int] = {}
        self.last_execution: Dict[str, str] = {}

        # Register all available tools
        self.register_all_tools()

        logger.info(f"ToolRegistry initialized with {len(self.tools)} tools")

    def register_tool(self, tool: BaseTool) -> None:
        """
        Register a tool in the registry.

        Args:
            tool: Tool instance to register

        Raises:
            ValueError: If tool with same name already registered
        """
        if tool.name in self.tools:
            raise ValueError(f"Tool '{tool.name}' is already registered")

        self.tools[tool.name] = tool
        self.execution_count[tool.name] = 0
        self.last_execution[tool.name] = None

        logger.debug(f"Registered tool: {tool.name} ({tool.description})")

    def register_all_tools(self) -> None:
        """
        Register all available tools from all tool modules.

        This includes:
        - Database tools (7 tools)
        - OTP tools (4 tools)
        - Email tools (2 tools, if available)
        """
        # Register database tools
        self._register_database_tools()

        # Register email tools (if available) - MUST be before OTP tools
        # so we can pass the email sender to them
        if EMAIL_TOOLS_AVAILABLE:
            self._register_email_tools()
        else:
            logger.warning(
                "Email tools not available. Install aiosmtplib to enable email functionality."
            )

        # Register OTP tools
        self._register_otp_tools()

        # Register user tools
        self._register_user_tools()

    def _register_database_tools(self) -> None:
        """Register all database tools."""
        db_tools = [
            GetUserStateTool(self.db_client),
            SaveUserStateTool(self.db_client),
            QueryPromptsTool(self.db_client),
            CreatePromptTool(self.db_client),
            DeletePromptTool(self.db_client),
            QueryEventsTool(self.db_client),
            ListUserDevicesTool(self.db_client),
            GetDeviceBySerialTool(self.db_client),
            RegisterCameraTool(self.db_client)
        ]

        for tool in db_tools:
            self.register_tool(tool)

        logger.info(f"Registered {len(db_tools)} database tools")

    def _register_otp_tools(self) -> None:
        """Register all OTP tools."""
        otp_tools = [
            GenerateOtpTool(self.db_client, self.email_sender),
            VerifyOtpTool(self.db_client),
            LookupEmailTool(self.db_client),
            ResendOtpTool(self.db_client, self.email_sender)
        ]

        for tool in otp_tools:
            self.register_tool(tool)

        logger.info(f"Registered {len(otp_tools)} OTP tools")

    def _register_email_tools(self) -> None:
        """Register email tools (if configuration available)."""
        if not self.config or not hasattr(self.config, 'email'):
            logger.warning("Email configuration not available, skipping email tool registration")
            return

        try:
            # Create email tools with configuration
            send_otp_email = SendOtpEmailTool(
                smtp_server=self.config.email.smtp_server,
                smtp_port=self.config.email.smtp_port,
                email_address=self.config.email.smtp_username,
                email_password=self.config.email.smtp_password,
                use_tls=self.config.email.use_tls
            )

            # Capture this sender for OTP tools
            self.email_sender = send_otp_email

            send_notification = SendNotificationEmailTool(
                smtp_server=self.config.email.smtp_server,
                smtp_port=self.config.email.smtp_port,
                email_address=self.config.email.smtp_username,
                email_password=self.config.email.smtp_password,
                use_tls=self.config.email.use_tls
            )

            self.register_tool(send_otp_email)
            self.register_tool(send_notification)

            logger.info("Registered 2 email tools")

        except Exception as e:
            logger.error(f"Failed to register email tools: {e}")
    
    def _register_user_tools(self) -> None:
        """Register all user-related tools."""
        user_tools = [
            LinkChatIdTool(self.db_client)
        ]
        for tool in user_tools:
            self.register_tool(tool)
        logger.info(f"Registered {len(user_tools)} user tools")

    def get_tool(self, name: str) -> Optional[BaseTool]:
        """
        Get a tool by name.

        Args:
            name: Tool name

        Returns:
            Tool instance or None if not found
        """
        return self.tools.get(name)

    def list_tools(self) -> List[str]:
        """
        Get list of all registered tool names.

        Returns:
            List of tool names

        Example:
            >>> registry = ToolRegistry(db)
            >>> tools = registry.list_tools()
            >>> print(tools)
            ['get_user_state', 'save_user_state', ...]
        """
        return list(self.tools.keys())

    def get_tool_info(self, name: str) -> Optional[Dict[str, str]]:
        """
        Get information about a tool.

        Args:
            name: Tool name

        Returns:
            Dictionary with tool metadata or None if not found

        Example:
            >>> info = registry.get_tool_info('get_user_state')
            >>> print(info['description'])
        """
        tool = self.get_tool(name)
        if not tool:
            return None

        return {
            "name": tool.name,
            "description": tool.description,
            "version": tool.version,
            "execution_count": self.execution_count.get(tool.name, 0),
            "last_execution": self.last_execution.get(tool.name)
        }

    def get_all_tools_info(self) -> List[Dict[str, str]]:
        """
        Get information about all registered tools.

        Returns:
            List of tool metadata dictionaries

        Example:
            >>> all_info = registry.get_all_tools_info()
            >>> for tool_info in all_info:
            ...     print(f"{tool_info['name']}: {tool_info['description']}")
        """
        return [
            self.get_tool_info(name)
            for name in sorted(self.list_tools())
        ]

    async def execute(self, action: str, parameters: Optional[Dict] = None) -> ToolResponse:
        """
        Find and execute tool by name.

        Args:
            action: Tool name to execute
            parameters: Dictionary of parameters to pass to tool

        Returns:
            Tool response with success/error information

        Example:
            >>> result = await registry.execute(
            ...     action="get_user_state",
            ...     parameters={"chat_id": "123456"}
            ... )
            >>> if result["success"]:
            ...     state = result["data"]["state"]
        """
        # Normalize parameters
        if parameters is None:
            parameters = {}

        # Log execution attempt
        logger.info(f"Executing tool: {action} with parameters: {list(parameters.keys())}")

        # Check if tool exists
        if action not in self.tools:
            logger.warning(f"Tool not found: {action}")
            return {
                "success": False,
                "error": f"Tool '{action}' not found",
                "code": ErrorCode.RESOURCE_NOT_FOUND,
                "data": {
                    "action": action,
                    "available_tools": self.list_tools()
                }
            }

        # Get tool
        tool = self.tools[action]

        # Execute tool
        start_time = datetime.utcnow()
        try:
            result = await tool.safe_execute(**parameters)

            # Update execution tracking
            self.execution_count[action] = self.execution_count.get(action, 0) + 1
            self.last_execution[action] = start_time.isoformat() + "Z"

            # Log result
            execution_time = (datetime.utcnow() - start_time).total_seconds()
            if result.get("success"):
                logger.info(
                    f"Tool execution successful: {action} "
                    f"(took {execution_time:.3f}s)"
                )
            else:
                logger.warning(
                    f"Tool execution failed: {action} - {result.get('error')} "
                    f"(took {execution_time:.3f}s)"
                )

            return result

        except Exception as e:
            # Log unexpected errors
            logger.error(f"Unexpected error executing tool {action}: {e}", exc_info=True)

            return {
                "success": False,
                "error": f"Unexpected error executing tool: {str(e)}",
                "code": ErrorCode.OPERATION_FAILED,
                "data": {
                    "action": action,
                    "exception_type": type(e).__name__
                }
            }

    async def execute_batch(
        self,
        actions: List[Dict[str, any]]
    ) -> List[ToolResponse]:
        """
        Execute multiple tools in sequence.

        Args:
            actions: List of dicts with 'action' and 'parameters' keys

        Returns:
            List of tool responses

        Example:
            >>> results = await registry.execute_batch([
            ...     {"action": "get_user_state", "parameters": {"chat_id": "123"}},
            ...     {"action": "list_user_devices", "parameters": {"user_id": "user1"}}
            ... ])
        """
        results = []

        for item in actions:
            action = item.get("action")
            parameters = item.get("parameters", {})

            result = await self.execute(action, parameters)
            results.append(result)

            # Stop on first error if critical
            if not result.get("success") and item.get("critical", False):
                logger.warning(f"Batch execution stopped on critical error: {action}")
                break

        return results

    def get_statistics(self) -> Dict:
        """
        Get execution statistics for all tools.

        Returns:
            Dictionary with statistics

        Example:
            >>> stats = registry.get_statistics()
            >>> print(f"Total executions: {stats['total_executions']}")
        """
        return {
            "total_tools": len(self.tools),
            "total_executions": sum(self.execution_count.values()),
            "tools": {
                name: {
                    "count": self.execution_count.get(name, 0),
                    "last_execution": self.last_execution.get(name)
                }
                for name in self.tools.keys()
            },
            "most_used": max(
                self.execution_count.items(),
                key=lambda x: x[1],
                default=(None, 0)
            )[0] if self.execution_count else None
        }

    def reset_statistics(self) -> None:
        """Reset execution statistics for all tools."""
        self.execution_count = {name: 0 for name in self.tools.keys()}
        self.last_execution = {name: None for name in self.tools.keys()}
        logger.info("Tool execution statistics reset")

    def __repr__(self) -> str:
        """String representation of registry."""
        return f"ToolRegistry(tools={len(self.tools)}, executions={sum(self.execution_count.values())})"


# Singleton instance (can be initialized once and reused)
_registry_instance: Optional[ToolRegistry] = None


def get_tool_registry(db_client=None, config=None, email_sender=None, force_new=False) -> ToolRegistry:
    """
    Get or create tool registry singleton.

    Args:
        db_client: Database client (required for first call)
        config: Application configuration (optional)
        email_sender: Email sender tool (optional)
        force_new: Force creation of new registry (default: False)

    Returns:
        ToolRegistry instance

    Example:
        >>> from src.database import get_database
        >>> db = get_database(config)
        >>> registry = get_tool_registry(db, config)
        >>> # Later calls don't need parameters
        >>> registry = get_tool_registry()
    """
    global _registry_instance

    if force_new or _registry_instance is None:
        if db_client is None:
            raise ValueError("db_client required for first initialization")

        _registry_instance = ToolRegistry(db_client, config, email_sender)

    return _registry_instance
