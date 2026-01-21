import uuid
from typing import Any, Dict, Optional
from datetime import datetime

from .base_tool import BaseTool, ToolResponse, ErrorCode

class LinkChatIdTool(BaseTool):
    """
    Links a given chat ID to an existing user's profile based on email,
    or creates a new user if not found and links the chat ID.
    """
    name = "link_chat_id"
    description = "Links a given chat ID to a user's profile based on email or creates a new user if not found. Requires verified email and the chat ID to link."
    version = "1.0.0"

    def __init__(self, db_client):
        super().__init__()
        self.db = db_client

    async def execute(
        self,
        email: str,
        chat_id: str,
        name: Optional[str] = None
    ) -> ToolResponse:
        """
        Executes the linking process.

        Args:
            email: The verified email address of the user.
            chat_id: The unique identifier for the current chat session.
            name: Optional. The user's name.

        Returns:
            ToolResponse: Indicates success or failure.
        """
        # 1. Validate required parameters
        error = self.validate_required_params(
            params={"email": email, "chat_id": chat_id},
            required=["email", "chat_id"]
        )
        if error:
            return error

        # 2. Basic email format validation
        if not isinstance(email, str) or '@' not in email or '.' not in email:
            return self.error_response(
                error="Invalid email format",
                code=ErrorCode.INVALID_INPUT,
                data={"email": email}
            )
        
        # Normalize email to lowercase for case-insensitive matching
        email = email.lower()

        if not isinstance(chat_id, str) or not chat_id:
            return self.error_response(
                error="Invalid chat_id provided",
                code=ErrorCode.INVALID_INPUT,
                data={"chat_id": chat_id}
            )

        try:
            # 3. Find Users
            # Check by Email (Primary Identity)
            users_by_email = await self.db.query('users', filters={"email": ("==", email)})
            user_by_email = users_by_email[0] if users_by_email else None

            # Check by Chat ID (Current Session)
            users_by_chat = await self.db.query('users', filters={"chatId": ("==", chat_id)})
            user_by_chat = users_by_chat[0] if users_by_chat else None

            # 4. Logic Implementation
            
            # CASE A: User exists with this EMAIL (Req 5)
            # We treat the Email as the anchor. We link the Chat ID to this user.
            if user_by_email:
                target_user_id = user_by_email.get("userId") or user_by_email.get("_id")
                
                # Update logic
                update_data = {
                    "chatId": chat_id,
                    "status": "active",
                    "updated_at": datetime.utcnow().isoformat() + "Z"
                }
                if name and not user_by_email.get("name"):
                    update_data["name"] = name
                
                # Perform Update
                await self.db.set('users', target_user_id, update_data, merge=True)

                # Cleanup: If a DIFFERENT user previously held this chat_id, remove it from them
                # to prevent duplicate mapping (Orchestrator finds first match).
                if user_by_chat and (user_by_chat.get("userId") != target_user_id):
                    other_user_id = user_by_chat.get("userId") or user_by_chat.get("_id")
                    # We remove the chatId from the old user. 
                    # Note: We can't strictly 'delete field' with simple set/merge in all adaptors, 
                    # but we can set it to None or empty.
                    await self.db.set('users', other_user_id, {"chatId": None}, merge=True)

                return self.success_response(
                    data={
                        "user_id": target_user_id,
                        "chat_id": chat_id,
                        "email": email,
                        "status": "active",
                        "operation": "linked_existing_email_user"
                    },
                    message=f"Chat ID linked to existing account for {email}."
                )

            # CASE B: User exists with this CHAT ID, but email is new (Req 8)
            # The user is updating their email or registering a fresh email on an existing connection.
            elif user_by_chat:
                target_user_id = user_by_chat.get("userId") or user_by_chat.get("_id")
                
                update_data = {
                    "email": email, # Update to the new verified email
                    "status": "active",
                    "updated_at": datetime.utcnow().isoformat() + "Z"
                }
                if name:
                    update_data["name"] = name

                await self.db.set('users', target_user_id, update_data, merge=True)

                return self.success_response(
                    data={
                        "user_id": target_user_id,
                        "chat_id": chat_id,
                        "email": email,
                        "status": "active",
                        "operation": "updated_chat_user_email"
                    },
                    message=f"Email updated to {email} for this chat session."
                )

            # CASE C: Brand New User (Req 6)
            else:
                new_user_id = str(uuid.uuid4())
                new_user_data = {
                    "userId": new_user_id,
                    "_id": new_user_id,
                    "name": name if name else "AIWatcher User",
                    "email": email,
                    "chatId": chat_id,
                    "status": "active",
                    "created_at": datetime.utcnow().isoformat() + "Z",
                    "updated_at": datetime.utcnow().isoformat() + "Z"
                }
                await self.db.set('users', new_user_id, new_user_data)
                
                return self.success_response(
                    data={
                        "user_id": new_user_id,
                        "chat_id": chat_id,
                        "email": email,
                        "status": "active",
                        "operation": "created_new_user"
                    },
                    message=f"New account created for {email}."
                )

        except Exception as e:
            return self.error_response(
                error=f"Failed to link chat ID: {str(e)}",
                code=ErrorCode.OPERATION_FAILED,
                data={"email": email, "chat_id": chat_id}
            )
