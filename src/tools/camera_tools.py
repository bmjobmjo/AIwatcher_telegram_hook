"""Camera registration tools.

Tools for checking and registering camera devices.
"""

from typing import Dict, Optional, Any
from datetime import datetime

from .base_tool import BaseTool, ToolResponse, ErrorCode


class GetDeviceBySerialTool(BaseTool):
    """
    Get device details by serial number.
    Used to check if a camera exists and its current registration status.
    """

    name = "get_device_by_serial"
    description = "Get device details by serial number"
    version = "1.0.0"

    def __init__(self, db_client):
        super().__init__()
        self.db = db_client

    async def execute(self, serial_number: str) -> ToolResponse:
        # Validate required parameters
        error = self.validate_required_params(
            params={"serial_number": serial_number},
            required=["serial_number"]
        )
        if error:
            return error

        try:
            # Query devices by serial number
            # Assuming 'serial_number' is a field in the devices collection
            # or the document ID IS the serial number?
            # Let's assume serial_number is a field for now, or check typical schema.
            # If doc ID is serial, we can use get(). Let's try query first as it's safer.
            
            # Try multiple fields for serial number: 'serial_number', 'serialnumber', 'deviceId'
            devices = await self.db.query('devices', filters={"serial_number": ("==", serial_number)})
            
            if not devices:
                devices = await self.db.query('devices', filters={"serialnumber": ("==", serial_number)})
                
            if not devices:
                 devices = await self.db.query('devices', filters={"deviceId": ("==", serial_number)})

            if not devices:
                # Fallback: check if the doc ID matches the serial (common pattern)
                device = await self.db.get('devices', serial_number)
                if device:
                    devices = [device]

            if not devices:
                return self.success_response(
                    data={"found": False},
                    message=f"No device found with serial {serial_number}"
                )

            device = devices[0]
            
            # Use the serial number passed in if we can't find one in the doc, or prefer the doc's
            found_serial = device.get('serial_number') or device.get('serialnumber') or device.get('deviceId') or serial_number

            # Return limited info for security (don't reveal other user's full info)
            return self.success_response(
                data={
                    "found": True,
                    "device_id": device.get('_id'),
                    "serial_number": found_serial,
                    "is_registered": bool(device.get('userId')),
                    "owner_id": device.get('userId'), # Agent needs this to compare
                    "name": device.get('name'),
                    "location": device.get('location'),
                    "status": device.get('status')
                },
                message="Device found"
            )

        except Exception as e:
            return self.error_response(
                error=f"Failed to get device: {str(e)}",
                code=ErrorCode.DATABASE_ERROR
            )


class RegisterCameraTool(BaseTool):
    """
    Register or update a camera's registration.
    """

    name = "register_camera"
    description = "Register a camera to a user or update existing registration"
    version = "1.0.0"

    def __init__(self, db_client):
        super().__init__()
        self.db = db_client

    async def execute(
        self,
        user_id: str,
        serial_number: str,
        name: str,
        location: str
    ) -> ToolResponse:
        
        # Validate
        error = self.validate_required_params(
            params={
                "user_id": user_id,
                "serial_number": serial_number,
                "name": name,
                "location": location
            },
            required=["user_id", "serial_number", "name", "location"]
        )
        if error:
            return error

        try:
            # 1. Find the device - Check all possible fields
            devices = await self.db.query('devices', filters={"serial_number": ("==", serial_number)})
            if not devices:
                 devices = await self.db.query('devices', filters={"serialnumber": ("==", serial_number)})
            if not devices:
                 devices = await self.db.query('devices', filters={"deviceId": ("==", serial_number)})

            device_id = None
            current_device = None

            if devices:
                current_device = devices[0]
                device_id = current_device['_id']
            else:
                # Check if ID matches
                current_device = await self.db.get('devices', serial_number)
                if current_device:
                    device_id = serial_number

            if not current_device:
                return self.error_response(
                    error="Camera not found. Cannot register non-existent device.",
                    code=ErrorCode.RESOURCE_NOT_FOUND
                )

            # 2. Check Ownership Logic
            current_owner = current_device.get('userId')
            
            # Case: Already registered to someone else
            if current_owner and current_owner != user_id:
                return self.error_response(
                    error="Camera is already registered to another user.",
                    code=ErrorCode.PERMISSION_DENIED
                )

            # Case: Owned by same user (Update) OR New Registration (Claim)
            # Update fields
            update_data = {
                "userId": user_id,
                "name": name,
                "location": location,
                "status": "registered", # As per requirement 6
                "updated_at": datetime.utcnow().isoformat() + "Z"
            }
            
            # If it was new, maybe add registered_at
            if not current_owner:
                update_data["registered_at"] = datetime.utcnow().isoformat() + "Z"

            await self.db.set('devices', device_id, update_data, merge=True)

            action_type = "updated" if current_owner == user_id else "registered"
            
            return self.success_response(
                data={
                    "device_id": device_id,
                    "action": action_type,
                    "name": name,
                    "location": location
                },
                message=f"Camera successfully {action_type}."
            )

        except Exception as e:
            return self.error_response(
                error=f"Failed to register camera: {str(e)}",
                code=ErrorCode.DATABASE_ERROR
            )
