"""Base tool interface and response formats.

This module defines the abstract base class for all tools and standardized
response formats for success and error cases.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional, TypedDict
from enum import Enum


class ErrorCode(str, Enum):
    """Standard error codes for tool operations."""

    # General errors
    INVALID_INPUT = "INVALID_INPUT"
    MISSING_PARAMETER = "MISSING_PARAMETER"
    OPERATION_FAILED = "OPERATION_FAILED"
    NOT_IMPLEMENTED = "NOT_IMPLEMENTED"

    # Database errors
    DATABASE_ERROR = "DATABASE_ERROR"
    DOCUMENT_NOT_FOUND = "DOCUMENT_NOT_FOUND"
    DUPLICATE_ENTRY = "DUPLICATE_ENTRY"

    # Permission errors
    PERMISSION_DENIED = "PERMISSION_DENIED"
    UNAUTHORIZED = "UNAUTHORIZED"

    # Resource errors
    RESOURCE_NOT_FOUND = "RESOURCE_NOT_FOUND"
    RESOURCE_UNAVAILABLE = "RESOURCE_UNAVAILABLE"
    QUOTA_EXCEEDED = "QUOTA_EXCEEDED"

    # Network errors
    NETWORK_ERROR = "NETWORK_ERROR"
    TIMEOUT = "TIMEOUT"
    CONNECTION_FAILED = "CONNECTION_FAILED"

    # External service errors
    API_ERROR = "API_ERROR"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"


class ToolResponse(TypedDict, total=False):
    """Type definition for tool response."""

    success: bool
    data: Optional[Dict[str, Any]]
    message: Optional[str]
    error: Optional[str]
    code: Optional[str]


class BaseTool(ABC):
    """
    Abstract base class for all tools.

    All tools must inherit from this class and implement the execute() method.
    This ensures a consistent interface across all tools and standardized
    response formats.

    Attributes:
        name: Unique identifier for the tool
        description: Human-readable description of what the tool does
        version: Tool version for compatibility tracking

    Example:
        >>> class MyTool(BaseTool):
        ...     name = "my_tool"
        ...     description = "Does something useful"
        ...
        ...     async def execute(self, param1: str) -> dict:
        ...         # Implementation
        ...         return self.success_response(
        ...             data={"result": "success"},
        ...             message="Operation completed"
        ...         )
    """

    # Tool metadata (must be defined by subclasses)
    name: str = ""
    description: str = ""
    version: str = "1.0.0"

    def __init__(self):
        """Initialize the tool and validate metadata."""
        if not self.name:
            raise ValueError(f"{self.__class__.__name__} must define 'name' attribute")
        if not self.description:
            raise ValueError(f"{self.__class__.__name__} must define 'description' attribute")

    @abstractmethod
    async def execute(self, **kwargs) -> ToolResponse:
        """
        Execute the tool with given parameters.

        This method must be implemented by all subclasses. It should perform
        the tool's primary function and return a standardized response.

        Args:
            **kwargs: Tool-specific parameters

        Returns:
            ToolResponse dictionary with success/error information

        Raises:
            NotImplementedError: If not implemented by subclass
        """
        raise NotImplementedError(f"{self.__class__.__name__} must implement execute()")

    @staticmethod
    def success_response(
        data: Optional[Dict[str, Any]] = None,
        message: str = "Operation completed successfully"
    ) -> ToolResponse:
        """
        Create a standardized success response.

        Args:
            data: Optional result data to include in response
            message: Success message describing the operation

        Returns:
            ToolResponse with success=True and provided data/message

        Example:
            >>> return self.success_response(
            ...     data={"user_id": "123", "name": "Alice"},
            ...     message="User created successfully"
            ... )
            {
                "success": True,
                "data": {"user_id": "123", "name": "Alice"},
                "message": "User created successfully"
            }
        """
        response: ToolResponse = {
            "success": True,
            "message": message
        }

        if data is not None:
            response["data"] = data

        return response

    @staticmethod
    def error_response(
        error: str,
        code: str = ErrorCode.OPERATION_FAILED,
        data: Optional[Dict[str, Any]] = None
    ) -> ToolResponse:
        """
        Create a standardized error response.

        Args:
            error: Human-readable error message
            code: Error code from ErrorCode enum or custom string
            data: Optional additional error context

        Returns:
            ToolResponse with success=False and error information

        Example:
            >>> return self.error_response(
            ...     error="User not found",
            ...     code=ErrorCode.DOCUMENT_NOT_FOUND,
            ...     data={"user_id": "123"}
            ... )
            {
                "success": False,
                "error": "User not found",
                "code": "DOCUMENT_NOT_FOUND",
                "data": {"user_id": "123"}
            }
        """
        response: ToolResponse = {
            "success": False,
            "error": error,
            "code": code
        }

        if data is not None:
            response["data"] = data

        return response

    def validate_required_params(
        self,
        params: Dict[str, Any],
        required: list[str]
    ) -> Optional[ToolResponse]:
        """
        Validate that required parameters are present.

        Args:
            params: Dictionary of provided parameters
            required: List of required parameter names

        Returns:
            None if all required params present, error response otherwise

        Example:
            >>> error = self.validate_required_params(
            ...     params=kwargs,
            ...     required=["user_id", "email"]
            ... )
            >>> if error:
            ...     return error
        """
        missing = [param for param in required if param not in params or params[param] is None]

        if missing:
            return self.error_response(
                error=f"Missing required parameters: {', '.join(missing)}",
                code=ErrorCode.MISSING_PARAMETER,
                data={"missing_params": missing}
            )

        return None

    def validate_param_type(
        self,
        param_name: str,
        param_value: Any,
        expected_type: type
    ) -> Optional[ToolResponse]:
        """
        Validate parameter type.

        Args:
            param_name: Name of the parameter
            param_value: Value to validate
            expected_type: Expected type (e.g., str, int, dict)

        Returns:
            None if type is correct, error response otherwise

        Example:
            >>> error = self.validate_param_type("user_id", user_id, str)
            >>> if error:
            ...     return error
        """
        if not isinstance(param_value, expected_type):
            return self.error_response(
                error=f"Parameter '{param_name}' must be of type {expected_type.__name__}",
                code=ErrorCode.INVALID_INPUT,
                data={
                    "param_name": param_name,
                    "expected_type": expected_type.__name__,
                    "actual_type": type(param_value).__name__
                }
            )

        return None

    async def safe_execute(self, **kwargs) -> ToolResponse:
        """
        Execute the tool with automatic error handling.

        This wraps the execute() method with try/catch to ensure all errors
        are properly formatted as error responses.

        Args:
            **kwargs: Tool-specific parameters

        Returns:
            ToolResponse from execute() or error response if exception occurs
        """
        try:
            return await self.execute(**kwargs)
        except NotImplementedError as e:
            return self.error_response(
                error=str(e),
                code=ErrorCode.NOT_IMPLEMENTED
            )
        except Exception as e:
            return self.error_response(
                error=f"Tool execution failed: {str(e)}",
                code=ErrorCode.OPERATION_FAILED,
                data={"exception_type": type(e).__name__}
            )

    def __repr__(self) -> str:
        """String representation of the tool."""
        return f"{self.__class__.__name__}(name='{self.name}', version='{self.version}')"


class ToolRegistry:
    """
    Registry for managing available tools.

    Provides centralized access to all registered tools and allows
    dynamic tool discovery and execution.
    """

    def __init__(self):
        """Initialize empty tool registry."""
        self._tools: Dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        """
        Register a tool in the registry.

        Args:
            tool: Tool instance to register

        Raises:
            ValueError: If tool with same name already registered
        """
        if tool.name in self._tools:
            raise ValueError(f"Tool '{tool.name}' is already registered")

        self._tools[tool.name] = tool

    def get_tool(self, name: str) -> Optional[BaseTool]:
        """
        Get a tool by name.

        Args:
            name: Tool name

        Returns:
            Tool instance or None if not found
        """
        return self._tools.get(name)

    def list_tools(self) -> list[str]:
        """
        Get list of all registered tool names.

        Returns:
            List of tool names
        """
        return list(self._tools.keys())

    def get_tool_info(self, name: str) -> Optional[Dict[str, str]]:
        """
        Get information about a tool.

        Args:
            name: Tool name

        Returns:
            Dictionary with tool metadata or None if not found
        """
        tool = self.get_tool(name)
        if not tool:
            return None

        return {
            "name": tool.name,
            "description": tool.description,
            "version": tool.version
        }

    async def execute_tool(self, name: str, **kwargs) -> ToolResponse:
        """
        Execute a tool by name.

        Args:
            name: Tool name
            **kwargs: Tool parameters

        Returns:
            Tool response or error if tool not found
        """
        tool = self.get_tool(name)
        if not tool:
            return BaseTool.error_response(
                error=f"Tool '{name}' not found",
                code=ErrorCode.RESOURCE_NOT_FOUND,
                data={"tool_name": name, "available_tools": self.list_tools()}
            )

        return await tool.safe_execute(**kwargs)
