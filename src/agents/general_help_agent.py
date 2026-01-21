"""General Help agent for AIWatcher.

Handles general queries about system capabilities, user account, and devices.
"""

import json
import logging
from pathlib import Path
from typing import Dict, Any, List

from ..common import CommonDataArea
from ..agent import AIWatcherChat
from ..utils.serialization import json_dumps_with_dates

logger = logging.getLogger(__name__)


class GeneralHelpAgent:
    """
    Agent for General Q&A.
    """

    MAX_HISTORY_MESSAGES: int = 10

    def __init__(self):
        # Access Shared Data
        self.api_key = CommonDataArea.get_gemini_key()
        self.config = CommonDataArea.config

        # Initialize Gemini Wrapper
        self.agent = AIWatcherChat(
            api_key=self.api_key,
            model="gemini-2.0-flash", # Fast model is fine for simple Q&A
            temperature=0.7,
            max_tokens=1024,
        )

        self.system_prompt_template = self._load_system_prompt_template()
        logger.info("GeneralHelpAgent initialized")

    async def process_turn(
            self,
            context: Dict[str, Any],
            current_input: str,
            input_source: str = "USER",
            reason: str = "User Initiated"
    ) -> Dict[str, Any]:
        """
        Process a single conversation turn.
        """
        # 1. Format Context
        # We need User Profile and Devices mainly.
        help_context = json_dumps_with_dates({
            "user_profile": context.get("user_profile"),
            "available_devices": context.get("devices", [])
        }, ensure_ascii=False, indent=2)

        # 2. Format History
        history_str = self._build_history_text(context.get("history", []))

        # 3. Handle Inputs
        final_message = current_input
        # Help agent unlikely to get tool results, but good practice to handle
        if input_source == "TOOL_RESULT":
            final_message = f"[SYSTEM_DATA: {current_input}]"

        # 4. Inject into Prompt
        system_prompt = (
            self.system_prompt_template
            .replace("{CONVERSATION_HISTORY}", history_str)
            .replace("{USER_CONTEXT}", help_context)
            .replace("{CURRENT_USER_MESSAGE}", final_message)
        )

        logger.debug("[HELP_AGENT] Processing query...")

        # 5. Generate Response
        raw_response = await self.agent.generate(
            system_prompt=system_prompt,
            messages=[]
        )

        # 6. Parse
        return self._normalize_response(raw_response)

    def _normalize_response(self, raw_text: str) -> Dict[str, Any]:
        """Guards against LLM markdown output."""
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
            # Fallback for chatty responses
            return {
                "request_type": "user_prompt",
                "next_action": "completed",
                "tool_request": {},
                "user_prompt": raw_text
            }

    def _load_system_prompt_template(self) -> str:
        try:
            prompt_file = Path(__file__).parent.parent / "prompts" / "general_help_agent.txt"
            if prompt_file.exists():
                with open(prompt_file, "r", encoding="utf-8") as f:
                    return f.read().strip()
        except Exception as e:
            logger.error(f"Error loading prompt file: {e}")
        return "You are a helpful assistant."

    def _build_history_text(self, history_messages: List[Dict[str, Any]]) -> str:
        if not history_messages:
            return "(No previous messages)"

        trimmed = history_messages[-self.MAX_HISTORY_MESSAGES:]
        lines = []
        for msg in trimmed:
            role = msg.get("role", "user").lower()
            content = msg.get("content", "")
            # Skip tool logs for help agent to reduce noise, unless critical?
            # We'll include them just in case user asks "what did you just do?"
            if role == "tool_exec":
                display_role = "SYSTEM_LOG"
            elif role == "tool_call":
                display_role = "SYSTEM_ACTION"
            else:
                display_role = role.upper()

            lines.append(f"{display_role}: {content}")

        return "\n".join(lines)
