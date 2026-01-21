"""Database tools for interacting with user states, prompts, events, and devices.

This module provides tools for all database operations with proper validation
and error handling.
"""

from typing import Any, Dict, Optional, List
from datetime import datetime, timedelta
import uuid

from .base_tool import BaseTool, ToolResponse, ErrorCode


class GetUserStateTool(BaseTool):
    """
    Retrieve user state by chat ID.

    Returns complete user_states document with all fields. If not found,
    returns empty state with defaults.
    """

    name = "get_user_state"
    description = "Get user conversation state by chat ID"
    version = "1.0.0"

    def __init__(self, db_client):
        """
        Initialize tool with database client.

        Args:
            db_client: Database client instance (LocalDB or FirestoreClient)
        """
        super().__init__()
        self.db = db_client

    async def execute(self, chat_id: str) -> ToolResponse:
        """
        Get user state by chat ID.

        Args:
            chat_id: Telegram chat ID

        Returns:
            Success response with user state data or default state if not found

        Example:
            >>> result = await tool.execute(chat_id="123456789")
            >>> state = result["data"]["state"]
        """
        # Validate required parameters
        error = self.validate_required_params(
            params={"chat_id": chat_id},
            required=["chat_id"]
        )
        if error:
            return error

        # Validate type
        error = self.validate_param_type("chat_id", chat_id, str)
        if error:
            return error

        try:
            # Query database for user state
            state = await self.db.get('user_states', chat_id)

            if state is None:
                # Return default state if not found
                default_state = {
                    "chatId": chat_id,
                    "state": "awaiting_command",
                    "context": {},
                    "history": [],
                    "registration_status": None,
                    "linked_device_id": None,
                    "awaiting_prompt_step": None,
                    "new_prompt": None,
                    "last_interaction": None,
                    "updated_at": None
                }

                return self.success_response(
                    data={"state": default_state, "found": False},
                    message="No existing state found, returning defaults"
                )

            return self.success_response(
                data={"state": state, "found": True},
                message="User state retrieved successfully"
            )

        except Exception as e:
            return self.error_response(
                error=f"Failed to retrieve user state: {str(e)}",
                code=ErrorCode.DATABASE_ERROR,
                data={"chat_id": chat_id}
            )


class SaveUserStateTool(BaseTool):
    """
    Save or update user state.

    Merges provided fields with existing state without overwriting
    unspecified fields.
    """

    name = "save_user_state"
    description = "Save or update user conversation state"
    version = "1.0.0"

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
        chat_id: str,
        state: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        registration_status: Optional[str] = None,
        linked_device_id: Optional[str] = None,
        awaiting_prompt_step: Optional[str] = None,
        new_prompt: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> ToolResponse:
        """
        Save or update user state.

        Args:
            chat_id: Telegram chat ID
            state: User state (e.g., "awaiting_command", "in_configuration")
            context: Additional context data
            registration_status: Device registration status
            linked_device_id: ID of linked device
            awaiting_prompt_step: Current prompt creation step
            new_prompt: Partial prompt being created
            **kwargs: Any other fields to update

        Returns:
            Success response with updated state

        Example:
            >>> result = await tool.execute(
            ...     chat_id="123456789",
            ...     state="in_configuration",
            ...     linked_device_id="ESP32_001"
            ... )
        """
        # Validate required parameters
        error = self.validate_required_params(
            params={"chat_id": chat_id},
            required=["chat_id"]
        )
        if error:
            return error

        # Validate type
        error = self.validate_param_type("chat_id", chat_id, str)
        if error:
            return error

        try:
            # Build update data
            update_data = {
                "chatId": chat_id,
                "last_interaction": datetime.utcnow().isoformat() + "Z"
            }

            # Add provided fields
            if state is not None:
                update_data["state"] = state

            if context is not None:
                update_data["context"] = context

            if registration_status is not None:
                update_data["registration_status"] = registration_status

            if linked_device_id is not None:
                update_data["linked_device_id"] = linked_device_id

            if awaiting_prompt_step is not None:
                update_data["awaiting_prompt_step"] = awaiting_prompt_step

            if new_prompt is not None:
                update_data["new_prompt"] = new_prompt

            # Add any additional kwargs
            for key, value in kwargs.items():
                if value is not None:
                    update_data[key] = value

            # Save to database (merge with existing)
            updated_state = await self.db.set('user_states', chat_id, update_data, merge=True)

            return self.success_response(
                data={"state": updated_state},
                message="User state saved successfully"
            )

        except Exception as e:
            return self.error_response(
                error=f"Failed to save user state: {str(e)}",
                code=ErrorCode.DATABASE_ERROR,
                data={"chat_id": chat_id}
            )


class QueryPromptsTool(BaseTool):
    """
    Query prompts for a device.

    Returns array of prompts with optional filtering by active status.
    """

    name = "query_prompts"
    description = "Query prompts for a specific device"
    version = "1.0.0"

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
        device_id: str,
        include_inactive: bool = False
    ) -> ToolResponse:
        """
        Query prompts for a device.

        Args:
            device_id: Device ID to query prompts for
            include_inactive: Whether to include inactive prompts (default: False)

        Returns:
            Success response with array of prompts

        Example:
            >>> result = await tool.execute(device_id="ESP32_001")
            >>> prompts = result["data"]["prompts"]
        """
        # Validate required parameters
        error = self.validate_required_params(
            params={"device_id": device_id},
            required=["device_id"]
        )
        if error:
            return error

        # Validate type
        error = self.validate_param_type("device_id", device_id, str)
        if error:
            return error

        try:
            # Build query filters
            filters = {"deviceId": ("==", device_id)}

            # Add active filter if requested
            if not include_inactive:
                filters["is_active"] = ("==", True)

            # Query database
            prompts = await self.db.query('prompts', filters=filters)

            return self.success_response(
                data={
                    "prompts": prompts,
                    "count": len(prompts),
                    "device_id": device_id,
                    "include_inactive": include_inactive
                },
                message=f"Found {len(prompts)} prompt(s) for device {device_id}"
            )

        except Exception as e:
            return self.error_response(
                error=f"Failed to query prompts: {str(e)}",
                code=ErrorCode.DATABASE_ERROR,
                data={"device_id": device_id}
            )


class CreatePromptTool(BaseTool):
    """
    Create a new prompt with validation.

    Validates input parameters and creates prompt with unique ID.
    """

    name = "create_prompt"
    description = "Create a new prompt for a device"
    version = "1.0.0"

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
        device_id: str,
        prompt_text: str,
        detection_method: str,
        active_days: Optional[List[str]] = None,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        detection_frequency: Optional[int] = None, # Added detection_frequency
        category: str = "custom",
        priority: str = "medium",
        status: str = "active"
    ) -> ToolResponse:
        """
        Create a new prompt.

        Args:
            device_id: Device ID this prompt is for
            prompt_text: Prompt text (10-200 characters)
            detection_method: Method to trigger the prompt (e.g., "motion", "time_interval")
            active_days: List of active days (default: all days)
            start_time: Start time in HH:MM format (default: "00:00")
            end_time: End time in HH:MM format (default: "23:59")
            detection_frequency: Frequency in minutes for periodic detection (optional)
            category: Prompt category (default: "custom")
            priority: Priority level (default: "medium")
            status: Prompt status (default: "active")

        Returns:
            Success response with created prompt
        """
        # Defaults
        if active_days is None or (isinstance(active_days, list) and not active_days):
            active_days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
        if start_time is None:
            start_time = "00:00"
        if end_time is None:
            end_time = "23:59"

        # Validate required parameters
        error = self.validate_required_params(
            params={
                "device_id": device_id,
                "prompt_text": prompt_text,
                "detection_method": detection_method
            },
            required=["device_id", "prompt_text", "detection_method"]
        )
        if error:
            return error

        # Validate prompt_text length
        if not isinstance(prompt_text, str) or len(prompt_text) < 10 or len(prompt_text) > 200:
            return self.error_response(
                error="Prompt text must be between 10 and 200 characters",
                code=ErrorCode.INVALID_INPUT,
                data={"prompt_text_length": len(prompt_text) if isinstance(prompt_text, str) else 0}
            )

        # Validate active_days
        valid_days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
        if not isinstance(active_days, list) or not active_days:
            return self.error_response(
                error="active_days must be a non-empty list",
                code=ErrorCode.INVALID_INPUT
            )

        for day in active_days:
            if day.lower() not in valid_days:
                return self.error_response(
                    error=f"Invalid day: {day}. Must be one of: {', '.join(valid_days)}",
                    code=ErrorCode.INVALID_INPUT,
                    data={"invalid_day": day, "valid_days": valid_days}
                )

        # Validate time format (HH:MM)
        def validate_time_format(time_str: str, field_name: str) -> Optional[ToolResponse]:
            if not isinstance(time_str, str):
                return self.error_response(
                    error=f"{field_name} must be a string",
                    code=ErrorCode.INVALID_INPUT
                )

            parts = time_str.split(':')
            if len(parts) != 2:
                return self.error_response(
                    error=f"{field_name} must be in HH:MM format",
                    code=ErrorCode.INVALID_INPUT,
                    data={field_name: time_str}
                )

            try:
                hour = int(parts[0])
                minute = int(parts[1])

                if hour < 0 or hour > 23 or minute < 0 or minute > 59:
                    return self.error_response(
                        error=f"{field_name} has invalid hour or minute",
                        code=ErrorCode.INVALID_INPUT,
                        data={field_name: time_str}
                    )
            except ValueError:
                return self.error_response(
                    error=f"{field_name} must contain valid numbers",
                    code=ErrorCode.INVALID_INPUT,
                    data={field_name: time_str}
                )

            return None

        # Validate start_time
        error = validate_time_format(start_time, "start_time")
        if error:
            return error

        # Validate end_time
        error = validate_time_format(end_time, "end_time")
        if error:
            return error
            
        # Validate detection_frequency
        if detection_frequency is not None:
            if not isinstance(detection_frequency, int) or detection_frequency < 1:
                return self.error_response(
                    error="detection_frequency must be an integer >= 1 minute",
                    code=ErrorCode.INVALID_INPUT,
                    data={"detection_frequency": detection_frequency}
                )
            
        # Validate status
        if status not in ["active", "disabled"]:
             return self.error_response(
                error="status must be 'active' or 'disabled'",
                code=ErrorCode.INVALID_INPUT,
                data={"status": status}
            )

        try:
            # Generate unique prompt ID
            prompt_id = f"prompt_{uuid.uuid4().hex[:12]}"

            # Create prompt document
            prompt_data = {
                "promptId": prompt_id,
                "deviceId": device_id,
                "prompt_text": prompt_text,
                "active_days": [day.lower() for day in active_days],
                "start_time": start_time,
                "end_time": end_time,
                "detection_method": detection_method,
                "detection_frequency": detection_frequency, # Added field
                "category": category,
                "priority": priority,
                "status": status,
                "is_active": status == "active",
                "created_at": datetime.utcnow().isoformat() + "Z",
                "updated_at": datetime.utcnow().isoformat() + "Z"
            }

            # Save to database
            created_prompt = await self.db.set('prompts', prompt_id, prompt_data)

            return self.success_response(
                data={"prompt": created_prompt},
                message=f"Prompt created successfully with ID: {prompt_id}"
            )

        except Exception as e:
            return self.error_response(
                error=f"Failed to create prompt: {str(e)}",
                code=ErrorCode.DATABASE_ERROR,
                data={"device_id": device_id}
            )


class DeletePromptTool(BaseTool):
    """
    Delete or soft-delete a prompt.

    Supports both soft delete (set is_active=false) and hard delete
    (remove from database).
    """

    name = "delete_prompt"
    description = "Delete or deactivate a prompt"
    version = "1.0.0"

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
        prompt_id: str,
        soft_delete: bool = True
    ) -> ToolResponse:
        """
        Delete or deactivate a prompt.

        Args:
            prompt_id: Prompt ID to delete
            soft_delete: If True, set is_active=false; if False, delete document (default: True)

        Returns:
            Success response with confirmation

        Example:
            >>> # Soft delete (deactivate)
            >>> result = await tool.execute(prompt_id="prompt_123", soft_delete=True)
            >>> # Hard delete
            >>> result = await tool.execute(prompt_id="prompt_123", soft_delete=False)
        """
        # Validate required parameters
        error = self.validate_required_params(
            params={"prompt_id": prompt_id},
            required=["prompt_id"]
        )
        if error:
            return error

        # Validate type
        error = self.validate_param_type("prompt_id", prompt_id, str)
        if error:
            return error

        try:
            # Check if prompt exists
            prompt = await self.db.get('prompts', prompt_id)

            if prompt is None:
                return self.error_response(
                    error=f"Prompt not found: {prompt_id}",
                    code=ErrorCode.DOCUMENT_NOT_FOUND,
                    data={"prompt_id": prompt_id}
                )

            if soft_delete:
                # Soft delete: set is_active to false
                await self.db.set('prompts', prompt_id, {
                    "is_active": False,
                    "deleted_at": datetime.utcnow().isoformat() + "Z"
                }, merge=True)

                return self.success_response(
                    data={"prompt_id": prompt_id, "soft_delete": True},
                    message=f"Prompt {prompt_id} deactivated successfully"
                )
            else:
                # Hard delete: remove document
                success = await self.db.delete('prompts', prompt_id)

                if success:
                    return self.success_response(
                        data={"prompt_id": prompt_id, "soft_delete": False},
                        message=f"Prompt {prompt_id} deleted permanently"
                    )
                else:
                    return self.error_response(
                        error=f"Failed to delete prompt: {prompt_id}",
                        code=ErrorCode.OPERATION_FAILED,
                        data={"prompt_id": prompt_id}
                    )

        except Exception as e:
            return self.error_response(
                error=f"Failed to delete prompt: {str(e)}",
                code=ErrorCode.DATABASE_ERROR,
                data={"prompt_id": prompt_id}
            )


class QueryEventsTool(BaseTool):
    """
    Query events for a device.

    Returns array of events sorted by timestamp descending.
    """

    name = "query_events"
    description = "Query events for a device within a time period"
    version = "1.0.0"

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
        device_id: str,
        hours: int = 24,
        limit: int = 10
    ) -> ToolResponse:
        """
        Query events for a device.

        Args:
            device_id: Device ID to query events for
            hours: Number of hours to look back (default: 24)
            limit: Maximum number of events to return (default: 10)

        Returns:
            Success response with array of events sorted by timestamp

        Example:
            >>> result = await tool.execute(
            ...     device_id="ESP32_001",
            ...     hours=48,
            ...     limit=20
            ... )
            >>> events = result["data"]["events"]
        """
        # Validate required parameters
        error = self.validate_required_params(
            params={"device_id": device_id},
            required=["device_id"]
        )
        if error:
            return error

        # Validate types
        error = self.validate_param_type("device_id", device_id, str)
        if error:
            return error

        if not isinstance(hours, int) or hours <= 0:
            return self.error_response(
                error="hours must be a positive integer",
                code=ErrorCode.INVALID_INPUT,
                data={"hours": hours}
            )

        if not isinstance(limit, int) or limit <= 0:
            return self.error_response(
                error="limit must be a positive integer",
                code=ErrorCode.INVALID_INPUT,
                data={"limit": limit}
            )

        try:
            # Calculate time threshold
            time_threshold = (datetime.utcnow() - timedelta(hours=hours)).isoformat() + "Z"

            # Query database
            # Note: This queries all events for the device and filters in-memory
            # For production, consider adding timestamp index in database
            all_events = await self.db.query(
                'events',
                filters={"deviceId": ("==", device_id)}
            )

            # Filter by time and sort
            filtered_events = [
                event for event in all_events
                if event.get('detected_at', '') >= time_threshold
            ]

            # Sort by timestamp descending
            sorted_events = sorted(
                filtered_events,
                key=lambda x: x.get('detected_at', ''),
                reverse=True
            )

            # Apply limit
            limited_events = sorted_events[:limit]

            return self.success_response(
                data={
                    "events": limited_events,
                    "count": len(limited_events),
                    "total_in_period": len(filtered_events),
                    "device_id": device_id,
                    "hours": hours,
                    "limit": limit
                },
                message=f"Found {len(limited_events)} event(s) for device {device_id}"
            )

        except Exception as e:
            return self.error_response(
                error=f"Failed to query events: {str(e)}",
                code=ErrorCode.DATABASE_ERROR,
                data={"device_id": device_id}
            )


class ListUserDevicesTool(BaseTool):
    """
    List devices for a user.

    Returns array of devices with optional filtering by active status.
    """

    name = "list_user_devices"
    description = "List all devices for a specific user"
    version = "1.0.0"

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
        user_id: str,
        include_inactive: bool = False
    ) -> ToolResponse:
        """
        List devices for a user.

        Args:
            user_id: User ID to query devices for
            include_inactive: Whether to include inactive devices (default: False)

        Returns:
            Success response with array of devices

        Example:
            >>> result = await tool.execute(user_id="user1")
            >>> devices = result["data"]["devices"]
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
            # Build query filters
            filters = {"userId": ("==", user_id)}

            # Add active filter if requested
            if not include_inactive:
                filters["status"] = ("==", "online")

            # Query database
            devices = await self.db.query('devices', filters=filters)

            # If not filtering by online status but still want to exclude inactive
            if not include_inactive and not devices:
                # Try again with different status values
                all_devices = await self.db.query(
                    'devices',
                    filters={"userId": ("==", user_id)}
                )
                devices = [
                    device for device in all_devices
                    if device.get('status') not in ['inactive', 'disabled', 'deleted']
                ]

            return self.success_response(
                data={
                    "devices": devices,
                    "count": len(devices),
                    "user_id": user_id,
                    "include_inactive": include_inactive
                },
                message=f"Found {len(devices)} device(s) for user {user_id}"
            )

        except Exception as e:
            return self.error_response(
                error=f"Failed to list devices: {str(e)}",
                code=ErrorCode.DATABASE_ERROR,
                data={"user_id": user_id}
            )
