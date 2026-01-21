"""Prompt management sub-agent for AIWatcher.

This module defines PromptManagementAgent, responsible for listing,
deleting, and managing existing automation prompts.
"""

import json
import logging
from pathlib import Path
from typing import Dict, Any, Optional, List
from datetime import datetime

# 1. Import CommonDataArea
from ..common import CommonDataArea
from ..agent import AIWatcherChat
from ..utils.serialization import json_dumps_with_dates

logger = logging.getLogger(__name__)


class PromptManagementAgent:
    """
    Sub-agent for managing (listing/deleting) AIWatcher rules.
    """

    MAX_HISTORY_MESSAGES: int = 20

    def __init__(self):
        """
        Initialize the agent.
        """
        # 2. Access Shared Data
        self.api_key = CommonDataArea.get_gemini_key()
        self.config = CommonDataArea.config

        # Initialize Gemini Wrapper
        self.agent = AIWatcherChat(
            api_key=self.api_key,
            model="pro",
            temperature=0.0, # Low temp for precise matching
            max_tokens=16384,
        )

        # Load the system prompt template
        self.system_prompt_template = self._load_system_prompt_template()

        logger.info("PromptManagementAgent initialized")

    # --------------------------------------------------------------------- #
    # The Stateless Processing Core
    # --------------------------------------------------------------------- #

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
        # 1. Format the 'World View'
        user_context_str = json_dumps_with_dates({
            "user_profile": context.get("user_profile"),
            "available_devices": context.get("devices", []),
            "active_rules": context.get("active_prompts", [])
        }, ensure_ascii=False, indent=2)

        # 2. Format History
        history_str = self._build_history_text(context.get("history", []))

        # 3. Handle Tool Inputs
        final_message = current_input
        if input_source == "TOOL_RESULT":
            final_message = f"[SYSTEM_DATA: The previous tool execution returned: {current_input}]"

        # 4. Inject into Prompt Template
        system_prompt = (
            self.system_prompt_template
            .replace("{CONVERSATION_HISTORY}", history_str)
            .replace("{USER_CONTEXT}", user_context_str)
            .replace("{CURRENT_USER_MESSAGE}", final_message)
            .replace("{REASON}", reason)
        )

        logger.debug(f"[MGMT_AGENT] Calling Gemini with input source: {input_source}")

        # 5. Generate Response
        raw_response = await self.agent.generate(
            system_prompt=system_prompt,
            messages=[]
        )

        # 6. Log
        self._log_prompt_to_file("prompt_management_agent", system_prompt, raw_response)

        # 7. Parse
        return self._normalize_response(raw_response)

    # --------------------------------------------------------------------- #
    # Internal Helpers
    # --------------------------------------------------------------------- #

    def _normalize_response(self, raw_text: str) -> Dict[str, Any]:
        """Guards against LLM markdown output. Extracts pure JSON."""
        clean_text = raw_text.strip()
        if clean_text.startswith("```json"):
            clean_text = clean_text[7:]
        elif clean_text.startswith("```"):
            clean_text = clean_text[3:]
        if clean_text.endswith("```"):
            clean_text = clean_text[:-3]

        clean_text = clean_text.strip()

        try:
            data = json.loads(clean_text)
            if "request_type" in data:
                return data
        except json.JSONDecodeError:
            pass

        return {
            "request_type": "user_prompt",
            "next_action": "completed",
            "tool_request": {},
            "user_prompt": raw_text
        }

    def _log_prompt_to_file(self, source: str, prompt_text: str, response_data: Any):
        try:
            log_dir = Path("aiwatcher_log")
            log_dir.mkdir(exist_ok=True)
            timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S_%f")
            filename = f"{timestamp}_{source}.txt"
            
            response_str = json_dumps_with_dates(response_data, indent=2, ensure_ascii=False) \
                if isinstance(response_data, (dict, list)) else str(response_data)

            with open(log_dir / filename, "w", encoding="utf-8") as f:
                f.write(f"--- PROMPT ---\n{prompt_text}\n\n--- RESPONSE ---\n{response_str}")
        except Exception:
            pass

    def _load_system_prompt_template(self) -> str:
        try:
            prompt_file = Path(__file__).parent.parent / "prompts" / "prompt_management_agent.txt"
            if prompt_file.exists():
                with open(prompt_file, "r", encoding="utf-8") as f:
                    return f.read().strip()
        except Exception as e:
            logger.error(f"Error loading prompt file: {e}")
        return "You are an AI assistant."

    def _build_history_text(self, history_messages: List[Dict[str, Any]]) -> str:
        if not history_messages:
            return "(No previous messages)"

        trimmed = history_messages[-self.MAX_HISTORY_MESSAGES:]
        lines = []
        # Chronological: Oldest -> Latest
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
