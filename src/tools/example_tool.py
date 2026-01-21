"""Example tool implementation demonstrating BaseTool usage.

This file shows how to create a tool by inheriting from BaseTool
and implementing the required methods.
"""

from typing import Any, Dict
from .base_tool import BaseTool, ToolResponse, ErrorCode


class EchoTool(BaseTool):
    """
    Example tool that echoes back the input.

    This simple tool demonstrates the BaseTool interface and proper
    response formatting.
    """

    name = "echo"
    description = "Echoes back the provided message with optional prefix"
    version = "1.0.0"

    async def execute(self, message: str, prefix: str = "Echo") -> ToolResponse:
        """
        Echo the message with optional prefix.

        Args:
            message: Message to echo back
            prefix: Optional prefix to add (default: "Echo")

        Returns:
            Success response with echoed message

        Example:
            >>> tool = EchoTool()
            >>> result = await tool.execute(message="Hello", prefix="Bot says")
            >>> print(result)
            {
                "success": True,
                "data": {"echoed": "Bot says: Hello"},
                "message": "Message echoed successfully"
            }
        """
        # Validate required parameters
        error = self.validate_required_params(
            params={"message": message},
            required=["message"]
        )
        if error:
            return error

        # Validate parameter types
        error = self.validate_param_type("message", message, str)
        if error:
            return error

        if prefix is not None:
            error = self.validate_param_type("prefix", prefix, str)
            if error:
                return error

        # Execute tool logic
        echoed_message = f"{prefix}: {message}"

        return self.success_response(
            data={"echoed": echoed_message},
            message="Message echoed successfully"
        )


class CalculatorTool(BaseTool):
    """
    Example calculator tool with multiple operations.

    Demonstrates error handling and parameter validation.
    """

    name = "calculator"
    description = "Performs basic arithmetic operations (add, subtract, multiply, divide)"
    version = "1.0.0"

    async def execute(
        self,
        operation: str,
        a: float,
        b: float
    ) -> ToolResponse:
        """
        Perform arithmetic operation.

        Args:
            operation: Operation to perform (add, subtract, multiply, divide)
            a: First operand
            b: Second operand

        Returns:
            Success response with calculation result or error response

        Example:
            >>> tool = CalculatorTool()
            >>> result = await tool.execute(operation="add", a=5, b=3)
            >>> print(result["data"]["result"])  # 8
        """
        # Validate required parameters
        error = self.validate_required_params(
            params={"operation": operation, "a": a, "b": b},
            required=["operation", "a", "b"]
        )
        if error:
            return error

        # Validate types
        error = self.validate_param_type("operation", operation, str)
        if error:
            return error

        # Check if a and b are numeric
        if not isinstance(a, (int, float)):
            return self.error_response(
                error=f"Parameter 'a' must be numeric, got {type(a).__name__}",
                code=ErrorCode.INVALID_INPUT
            )

        if not isinstance(b, (int, float)):
            return self.error_response(
                error=f"Parameter 'b' must be numeric, got {type(b).__name__}",
                code=ErrorCode.INVALID_INPUT
            )

        # Perform operation
        operation = operation.lower()

        if operation == "add":
            result = a + b
        elif operation == "subtract":
            result = a - b
        elif operation == "multiply":
            result = a * b
        elif operation == "divide":
            if b == 0:
                return self.error_response(
                    error="Cannot divide by zero",
                    code=ErrorCode.INVALID_INPUT,
                    data={"operation": operation, "a": a, "b": b}
                )
            result = a / b
        else:
            return self.error_response(
                error=f"Unsupported operation: {operation}",
                code=ErrorCode.INVALID_INPUT,
                data={
                    "operation": operation,
                    "supported_operations": ["add", "subtract", "multiply", "divide"]
                }
            )

        return self.success_response(
            data={
                "operation": operation,
                "a": a,
                "b": b,
                "result": result
            },
            message=f"Calculation completed: {a} {operation} {b} = {result}"
        )


class UserLookupTool(BaseTool):
    """
    Example tool demonstrating database integration.

    Shows how to use the database client within a tool.
    """

    name = "user_lookup"
    description = "Look up user information by user ID"
    version = "1.0.0"

    def __init__(self, db_client):
        """
        Initialize tool with database client.

        Args:
            db_client: Database client instance (LocalDB or FirestoreClient)
        """
        super().__init__()
        self.db = db_client

    async def execute(self, user_id: str) -> ToolResponse:
        """
        Look up user by ID.

        Args:
            user_id: User ID to look up

        Returns:
            Success response with user data or error if not found
        """
        # Validate required parameters
        error = self.validate_required_params(
            params={"user_id": user_id},
            required=["user_id"]
        )
        if error:
            return error

        # Validate type
        error = self.validate_param_type("user_id", user_id, str)
        if error:
            return error

        try:
            # Query database
            user = await self.db.get('users', user_id)

            if user is None:
                return self.error_response(
                    error=f"User not found: {user_id}",
                    code=ErrorCode.DOCUMENT_NOT_FOUND,
                    data={"user_id": user_id}
                )

            return self.success_response(
                data={"user": user},
                message=f"User found: {user.get('userName', 'Unknown')}"
            )

        except Exception as e:
            return self.error_response(
                error=f"Database error: {str(e)}",
                code=ErrorCode.DATABASE_ERROR,
                data={"user_id": user_id}
            )
