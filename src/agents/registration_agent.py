"""Registration agent for AIWatcher.

Handles user onboarding: Email collection, OTP generation, and Verification.
"""

import json
import logging
from pathlib import Path
from typing import Dict, Any, List

from ..common import CommonDataArea
from ..agent import AIWatcherChat
from ..utils.serialization import json_dumps_with_dates

logger = logging.getLogger(__name__)


class RegistrationAgent:
    """
    Agent responsible for User Registration flow (Email -> OTP -> Active).
    """

    MAX_HISTORY_MESSAGES: int = 10

    def __init__(self):
        # Access Shared Data from CommonDataArea
        self.api_key = CommonDataArea.get_gemini_key()
        self.config = CommonDataArea.config

        # Initialize Gemini Wrapper
        # Using 'pro' model with 0 temperature for strict logic adherence
        self.agent = AIWatcherChat(
            api_key=self.api_key,
            model="pro",
            temperature=0.0,
            max_tokens=2048,
        )

        self.system_prompt_template = self._load_system_prompt_template()
        logger.info("RegistrationAgent initialized")

    async def process_turn(
            self,
            context: Dict[str, Any],
            current_input: str,
            input_source: str = "USER",
            reason: str = "User Initiated"
    ) -> Dict[str, Any]:
        """
        Process a single conversation turn for registration.
        """
        # 1. Prepare Registration Context
        # Extract status and temporary data from the raw state
        raw_state = context.get("raw_state", {})
        reg_status = raw_state.get("registration_status", "new")

        # Helper to grab email from context if we saved it previously
        pending_email = raw_state.get("context", {}).get("pending_email")

        # Create a focused context view for the LLM
        registration_context = json_dumps_with_dates({
            "registration_status": reg_status,
            "pending_email": pending_email,
            "user_id": context.get("user_id"),
            "chat_id": context.get("chat_id")
        }, ensure_ascii=False)

        # 2. Format History
        history_str = self._build_history_text(context.get("history", []))

        # 3. Handle Tool Inputs
        final_message = current_input
        if input_source == "TOOL_RESULT":
            final_message = f"[SYSTEM_DATA: Tool execution result: {current_input}]"

        # 4. Inject into Prompt
        system_prompt = (
            self.system_prompt_template
            .replace("{CONVERSATION_HISTORY}", history_str)
            .replace("{USER_CONTEXT}", registration_context)
            .replace("{CURRENT_USER_MESSAGE}", final_message)
            .replace("{REASON}", reason)
        )

        logger.debug(f"[REG_AGENT] Processing turn. Status: {reg_status}")

        # 5. Generate Response
        raw_response = await self.agent.generate(
            system_prompt=system_prompt,
            messages=[]
        )

        # 6. Parse and Return
        return self._normalize_response(raw_response)

    def _normalize_response(self, raw_text: str) -> Dict[str, Any]:
        """Guards against LLM markdown output. Extracts pure JSON."""
        clean_text = raw_text.strip()
        if clean_text.startswith("```json"):
            clean_text = clean_text[7:]
        elif clean_text.startswith("```"):
            clean_text = clean_text[3:]
        if clean_text.endswith("```"):
            clean_text = clean_text[:-3]

        try:
            return json.loads(clean_text.strip())
        except json.JSONDecodeError:
            logger.error(f"[REG_AGENT] JSON Parse Error: {raw_text}")
            return {
                "request_type": "user_prompt",
                "next_action": "completed",
                "tool_request": {},
                "user_prompt": "I encountered a system error processing your request. Please try again."
            }

    def _load_system_prompt_template(self) -> str:
        try:
            # Adjust path: src/agents/ -> src/prompts/
            prompt_file = Path(__file__).parent.parent / "prompts" / "registration_agent.txt"
            if prompt_file.exists():
                with open(prompt_file, "r", encoding="utf-8") as f:
                    return f.read().strip()
        except Exception as e:
            logger.error(f"Error loading prompt file: {e}")
        return "You are a registration assistant."

    def _build_history_text(self, history_messages: List[Dict[str, Any]]) -> str:
        if not history_messages:
            return "(No previous messages)"

        trimmed = history_messages[-self.MAX_HISTORY_MESSAGES:]
        lines = []
        for msg in trimmed:
            role = msg.get("role", "user").lower()
            content = msg.get("content", "")

            if role == "tool_exec":
                display_role = "TOOL_RESULT"
            elif role == "tool_call":
                display_role = "TOOL_CALL"
            else:
                display_role = role.upper()

            lines.append(f"{display_role}: {content}")

        return "\n".join(lines)