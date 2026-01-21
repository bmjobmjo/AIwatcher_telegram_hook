"""Chat orchestrator in Stateful Executive mode.

Responsibilities:
1. Hydrate Context (Fetch DB data).
2. Route (Determine Agent).
3. Execute Loop (Agent -> Tool -> Agent).
4. Log EVERY step for observability.
"""

import logging
import json
import re
import asyncio
from pathlib import Path
from typing import Dict, Any, Optional, List
from datetime import datetime

# 1. Import Common Data Area
from .common import CommonDataArea

from .agent import AIWatcherChat
from .agents.prompt_creation_agent import PromptCreationAgent
from .agents.prompt_management_agent import PromptManagementAgent
from .agents.registration_agent import RegistrationAgent
from .agents.camera_registration_agent import CameraRegistrationAgent
from .agents.general_help_agent import GeneralHelpAgent # Added import
from .tools.registry import get_tool_registry
from .utils.serialization import json_dumps_with_dates

# Configure logging
logger = logging.getLogger(__name__)


class ChatOrchestrator:
    """
    Stateful Executive Orchestrator.
    Manages the conversation loop and data hydration.
    """

    MAX_HISTORY_MESSAGES = 20
    MAX_TOOL_ITERATIONS = 10

    def __init__(
            self,
            gemini_api_key: Optional[str] = None,
            db_client=None,
            config=None,
            email_sender=None,
    ):
        self.db = db_client
        self.config = config

        # Load API key
        if not gemini_api_key:
            gemini_api_key = self._load_api_key_from_file()
        if not gemini_api_key:
            raise ValueError("Gemini API key not found.")
        self.gemini_api_key = gemini_api_key

        # --- INITIALIZE COMMON DATA AREA ---
        # This makes the key and config available globally to all agents
        CommonDataArea.initialize(gemini_api_key=gemini_api_key, config=config)

        # 1. Router LLM (Orchestrator keeps its own router instance)
        self.router_llm = AIWatcherChat(
            api_key=gemini_api_key,
            model="pro",
            temperature=0.0,
            max_tokens=1024,
        )

        # 2. Initialize Stateless Agents
        # We no longer pass keys/config here. The agent fetches them from CDA.
        self.prompt_creation_agent = PromptCreationAgent()
        self.prompt_management_agent = PromptManagementAgent()
        self.registration_agent = RegistrationAgent()
        self.camera_registration_agent = CameraRegistrationAgent()
        self.general_help_agent = GeneralHelpAgent() # Initialize Help Agent

        # 3. Tool Registry (Orchestrator executes tools)
        self.tool_registry = get_tool_registry(
            db_client=db_client,
            config=config,
            email_sender=email_sender
        )

        # 4. Load Router Prompt
        self.router_prompt_template = self._load_prompt("router_prompt.txt")

        # logger.info("ChatOrchestrator initialized in STATEFUL EXECUTIVE mode.")

    # -------------------------------------------------------------------------
    # Main Event Loop
    # -------------------------------------------------------------------------

    async def process_message(
            self,
            chat_id: str,
            user_message: str,
            user_data: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        Main Loop: Collect Data -> Route -> Execute (Loop) -> Respond.
        """
        # logger.info(f"========== START REQUEST: chat_id={chat_id} ==========")
        # logger.info(f"[INPUT] User Message: '{user_message}'")

        # --- STEP 1: HYDRATE CONTEXT ---
        # logger.info("[STEP 1] Hydrating User Context from DB...")
        try:
            full_context = await self._hydrate_user_context(chat_id, user_data)
            # logger.info("[STEP 1] Context Hydrated Successfully.")
        except Exception as e:
            logger.error(f"[STEP 1] Failed to hydrate context: {e}", exc_info=True)
            return "System Error: Could not load your profile."

        # --- Add Current User Message to Context (In-Memory) ---
        # This ensures the agent sees the user's LATEST message in history sequence,
        # followed by any tool calls it generates.
        full_context["history"].append({"role": "user", "content": user_message})

        # --- STEP 2: ROUTING ---
        # logger.info("[STEP 2] Determining Target Agent...")
        target_agent_name, router_log = await self._determine_target_agent(full_context, user_message)

        # Log Router Decision
        if router_log.get("prompt"):
            self._log_prompt_to_file("router", router_log["prompt"], router_log["response"])

        # logger.info(f"[STEP 2] Routed to: {target_agent_name}")

        # --- STEP 3: EXECUTION LOOP ---
        # logger.info("[STEP 3] Entering Execution Loop...")
        current_input = user_message
        input_source = "USER"

        # Determine Initial Reason
        current_reason = "User Initiated"
        # Check penultimate message (since we just added user message at end)
        if len(full_context["history"]) >= 2 and full_context["history"][-2].get("role") == "assistant":
            current_reason = "User Response"

        for iteration in range(self.MAX_TOOL_ITERATIONS):
            # logger.info(f"--- Loop Iteration {iteration + 1}/{self.MAX_TOOL_ITERATIONS} ---")
            # logger.info(f"[EXEC] Active Agent: {target_agent_name}")

            # A. Get Agent Instance
            agent_instance = self._get_agent_instance(target_agent_name)
            if not agent_instance:
                logger.error(f"[EXEC] Unknown agent: {target_agent_name}")
                return "System Error: Routed to unknown agent."

            # B. Call Agent (Stateless)
            try:
                # logger.debug(f"[EXEC] Calling Agent.process_turn() with reason='{current_reason}'...")
                agent_response_json = await agent_instance.process_turn(
                    context=full_context,
                    current_input=current_input,
                    input_source=input_source,
                    reason=current_reason
                )
                # logger.debug(f"[EXEC] Agent JSON Decision: {json.dumps(agent_response_json)}")
            except Exception as e:
                logger.error(f"[EXEC] Agent failed: {e}", exc_info=True)
                return "I'm having trouble thinking right now."

            # C. Interpret Decision
            decision_type = agent_response_json.get("request_type")
            # logger.info(f"[DECISION] Agent returned decision_type: '{decision_type}'")

            # CASE: RESPONSE TO USER
            if decision_type == "user_prompt":
                response_text = agent_response_json.get("user_prompt", "")
                next_action = agent_response_json.get("next_action", "completed")

                if next_action == "completed":
                    # We only pass assistant_msg because user_msg is already in history
                    await self._save_interaction(chat_id, full_context, assistant_msg=response_text)
                    # logger.info("========== REQUEST COMPLETED ==========")
                    return response_text

                # Treat incomplete user_prompts as final unless there is also a tool call
                tool_request = agent_response_json.get("tool_request")
                if not tool_request or not isinstance(tool_request, dict) or not tool_request.get("tool"):
                    await self._save_interaction(chat_id, full_context, assistant_msg=response_text)
                    # logger.info("========== REQUEST COMPLETED (Early Exit) ==========")
                    return response_text

            # CASE: TOOL CALL
            if decision_type == "tool_call":
                tool_req_raw = agent_response_json.get("tool_request", {})

                # Handle list of tool requests (take first one for now)
                # Note: Registration agent sends a LIST of tool calls (save state + generate otp)
                # We need to loop through them if it is a list
                tool_requests = []
                if isinstance(tool_req_raw, list):
                    tool_requests = tool_req_raw
                else:
                    tool_requests = [tool_req_raw]

                # Execute all tools in sequence
                batch_results = []
                final_success = True

                # Check for hallucinated mixed types
                # If the agent returned 'tool_call' but the tool_request is empty/invalid
                # AND it also provided a user_prompt, we prioritize the user_prompt.
                if not tool_requests or (not tool_requests[0].get("tool") and agent_response_json.get("user_prompt")):
                    logger.warning(
                        "[DECISION] Agent returned 'tool_call' but invalid tool_request, prioritizing user_prompt.")
                    decision_type = "user_prompt"
                    # Reroute to user_prompt logic by breaking and letting next loop handle or recursing?
                    # Simpler: just return the prompt if it exists
                    if agent_response_json.get("user_prompt"):
                        await self._save_interaction(chat_id, full_context,
                                                     assistant_msg=agent_response_json["user_prompt"])
                        return agent_response_json["user_prompt"]

                for tool_req in tool_requests:
                    tool_name = tool_req.get("tool")
                    tool_params = tool_req.get("parameters", {})

                    if not tool_name:
                        logger.warning("[TOOL] Agent requested tool call but 'tool' name is missing.")
                        continue

                    # Inject chat_id if missing (ONLY for context-aware tools that need it)
                    context_aware_tools = ["save_user_state", "get_user_state", "list_user_devices"]
                    if tool_name in context_aware_tools and "chat_id" not in tool_params:
                        # For list_user_devices, the param is actually 'user_id' but maps to chat_id concept
                        if tool_name == "list_user_devices":
                             if "user_id" not in tool_params:
                                 tool_params["user_id"] = chat_id
                        else:
                             tool_params["chat_id"] = chat_id

                    # Add TOOL CALL to history so agent sees it in next turn
                    full_context["history"].append({
                        "role": "tool_call",
                        "content": f"Calling tool '{tool_name}' with params: {json_dumps_with_dates(tool_params, ensure_ascii=False)}"
                    })

                    # Execute
                    try:
                        tool_result = await self.tool_registry.execute(tool_name, tool_params)
                        batch_results.append(tool_result)
                        if not tool_result.get("success"):
                            final_success = False
                    except Exception as e:
                        logger.error(f"[TOOL] Execution Exception: {e}")
                        batch_results.append({"success": False, "error": str(e)})
                        final_success = False

                    # Update IN-MEMORY History
                    self._append_tool_event_to_context(full_context, tool_name, batch_results[-1])

                # Prepare next loop
                # If multiple tools, we usually feed back the last result or a summary
                # For simplicity, we feed back the list of results as JSON
                if len(batch_results) == 1:
                    current_input = json_dumps_with_dates(batch_results[0], ensure_ascii=False)
                else:
                    current_input = json_dumps_with_dates(batch_results, ensure_ascii=False)

                input_source = "TOOL_RESULT"

                if final_success:
                    current_reason = "Tool Call Result: Success"
                else:
                    current_reason = "Tool Call Result: Failure"

                continue

            logger.warning(f"[EXEC] Unhandled decision type: {decision_type}")
            return "I'm not sure what to do next."

        logger.warning("[EXEC] Max iterations reached.")
        return "I'm working too hard on this request. Let's start over."

    # -------------------------------------------------------------------------
    # Context & State Logic
    # -------------------------------------------------------------------------

    async def _hydrate_user_context(self, chat_id: str, user_data: Dict) -> Dict[str, Any]:
        """Fetches 'Snapshot' of user state from DB."""
        # 1. State
        state = await self.db.get("user_states", chat_id)
        if state is None:
            now = datetime.utcnow().isoformat() + "Z"
            state = {
                "chatId": chat_id, "history": [], "userData": user_data or {},
                "createdAt": now, "lastMessageAt": now,
                "registration_status": "new"
            }

        if user_data:
            state.setdefault("userData", {}).update(user_data)

        # CRITICAL: Check User Status Source of Truth
        # Prioritize lookup by 'chatId' then fallback to 'userId'
        existing_user = None

        # Try to find user by the current chat_id in the 'chatId' field
        users_by_chat_id = await self.db.query("users", {"chatId": ("==", chat_id)})
        if users_by_chat_id:
            existing_user = users_by_chat_id[0]
            logger.debug(f"User found by chatId: {existing_user.get('userId')}")
        else:
            # Fallback: Try to find user by current chat_id in the 'userId' field (legacy/direct match)
            users_by_user_id = await self.db.query("users", {"userId": ("==", chat_id)})
            if users_by_user_id:
                existing_user = users_by_user_id[0]
                logger.debug(f"User found by userId: {existing_user.get('userId')}")

        if existing_user:
             if existing_user.get("status") == "active":
                 state["registration_status"] = "active"
             # Ensure userData in state reflects the DB source of truth
             state["userData"] = existing_user
        else:
            # If no user is found, we don't create a placeholder here.
            # The registration process will create/link the user via LinkChatIdTool.
            state["registration_status"] = "new"
        
        # 2. Fallback: Check userData passed in or already in state (Legacy check, now mostly redundant)
        if not state.get("registration_status") and state.get("userData", {}).get("status") == "active":
            state["registration_status"] = "active"
        
        # 3. Default to new if still not set
        elif not state.get("registration_status"):
             state["registration_status"] = "new"

        user_id = state.get("userData", {}).get("userId") or chat_id # Use user ID from fetched data, or chat_id if new

        # 2. Devices
        # Query devices using the actual user_id from the fetched user data,
        # or chat_id if we are in a new registration flow and no user_id is yet established.
        devices = []
        if user_id:
            devices = await self.db.query("devices", {"userId": ("==", user_id)})

        # 3. Prompts
        active_prompts = []
        if devices:
            # Firestore/LocalDB adapters include document id as "_id". Some device documents
            # may not have a dedicated "deviceId" field, so we fall back to "_id".
            device_ids: List[str] = []
            normalized_devices: List[Dict[str, Any]] = []
            for device in devices:
                device_id = device.get("deviceId") or device.get("_id") or device.get("id")
                normalized = dict(device)
                if device_id and not normalized.get("deviceId"):
                    normalized["deviceId"] = device_id
                if normalized.get("name") and not normalized.get("deviceName"):
                    normalized["deviceName"] = normalized["name"]
                normalized_devices.append(normalized)
                if device_id:
                    device_ids.append(device_id)

            devices = normalized_devices
            try:
                active_prompts = await self.db.query("prompts", {"deviceId": ("in", device_ids)})
            except Exception:
                active_prompts = []

        if active_prompts and devices:
            devices_by_id = {d.get("deviceId"): d for d in devices if d.get("deviceId")}
            enriched_prompts = []
            for prompt in active_prompts:
                device_id = prompt.get("deviceId")
                device = devices_by_id.get(device_id) if device_id else None
                if device:
                    enriched = dict(prompt)
                    if device.get("deviceName") and not enriched.get("deviceName"):
                        enriched["deviceName"] = device.get("deviceName")
                    if device.get("location") and not enriched.get("deviceLocation"):
                        enriched["deviceLocation"] = device.get("location")
                    enriched_prompts.append(enriched)
                else:
                    enriched_prompts.append(prompt)
            active_prompts = enriched_prompts

        return {
            "chat_id": chat_id,
            "user_id": user_id,
            "user_profile": state.get("userData", {}),
            "devices": devices or [],
            "active_prompts": active_prompts or [],
            "history": state.get("history", []),
            "raw_state": state
        }

    async def _save_interaction(self, chat_id: str, context: Dict, assistant_msg: str, user_msg: str = None):
        """Saves the final Assistant turn to DB (User turn assumed already added)."""
        history = context["history"]

        # If user_msg provided (legacy call), append it, but ideally it's already there
        if user_msg:
            if not history or history[-1].get("content") != user_msg:
                history.append({"role": "user", "content": user_msg})

        history.append({"role": "assistant", "content": assistant_msg})

        if len(history) > self.MAX_HISTORY_MESSAGES * 2:
            history = history[-(self.MAX_HISTORY_MESSAGES * 2):]

        state = context["raw_state"]
        state["history"] = history
        state["lastMessageAt"] = datetime.utcnow().isoformat() + "Z"

        await self.db.set("user_states", chat_id, state, merge=True)

    def _append_tool_event_to_context(self, context: Dict, tool_name: str, result: Dict):
        """Adds tool result to the in-memory history for the next agent turn."""
        context["history"].append({
            "role": "tool_exec",
            "content": f"Tool '{tool_name}' returned: {json_dumps_with_dates(result, ensure_ascii=False)}"
        })

    async def _determine_target_agent(self, context: Dict, user_message: str):
        """
        Decides agent. Returns (agent_name, debug_log_dict).
        """
        # --- NEW LOGIC: HARDCODED ROUTE FOR REGISTRATION ---
        # If user is not active, force registration agent.
        # Check raw_state for 'registration_status'
        reg_status = context.get("raw_state", {}).get("registration_status")

        # Valid active statuses: 'active'. Anything else (None, 'new', 'otp_sent', etc.) -> Registration.
        if reg_status != "active":
            logger.info(f"[ROUTER] User status is '{reg_status}'. Forcing RegistrationAgent.")
            return "registration_agent", {
                "prompt": None,  # No LLM prompt generated
                "response": {"target_agent": "registration_agent", "reason": f"Status: {reg_status}"}
            }

        # --- STANDARD ROUTING (LLM) ---
        history_text = self._build_history_text_for_router(context.get("history", []))
        router_context = {
            "user": context["user_profile"].get("name", "Unknown"),
            "devices": [d.get("deviceName", "Unnamed") for d in context["devices"]]
        }

        prompt = (
            self.router_prompt_template
            .replace("{CONVERSATION_HISTORY}", history_text)
            .replace("{CURRENT_USER_MESSAGE}", user_message)
            .replace("{USER_CONTEXT_JSON}", json_dumps_with_dates(router_context))
        )

        response_text = await self.router_llm.generate(prompt, [])
        decision = self._parse_route_decision(response_text)

        return decision.get("target_agent", "general_help_agent"), {
            "prompt": prompt,
            "response": decision
        }

    def _get_agent_instance(self, agent_name: str):
        if agent_name == "prompt_creation_agent":
            return self.prompt_creation_agent
        if agent_name == "prompt_management_agent":
            return self.prompt_management_agent
        if agent_name == "registration_agent":
            return self.registration_agent
        if agent_name == "camera_registration_agent":
            return self.camera_registration_agent
        if agent_name == "general_help_agent":
            return self.general_help_agent

        return self.prompt_creation_agent  # Fallback for now

    def _build_history_text_for_router(self, history: List[Dict]) -> str:
        lines = []
        for msg in history[-6:]:
            if msg.get("role") == "tool_exec": continue
            role = "USER" if msg.get("role") == "user" else "ASSISTANT"
            lines.append(f"{role}: {msg.get('content', '')}")
        return "\n".join(lines) if lines else "(No history)"

    def _parse_route_decision(self, text: str) -> Dict:
        try:
            match = re.search(r"<route_decision>(.*?)</route_decision>", text, re.DOTALL)
            if match:
                return json.loads(match.group(1))

            clean_text = text.strip()
            if clean_text.startswith("```json"):
                clean_text = clean_text[7:]
            elif clean_text.startswith("```"):
                clean_text = clean_text[3:]

            if clean_text.endswith("```"):
                clean_text = clean_text[:-3]

            return json.loads(clean_text.strip())
        except Exception as e:
            logger.error(f"Router JSON parse failed: {e}. Text: {text}")
            return {"target_agent": "general_help_agent"}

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
        except Exception as e:
            logger.error(f"Failed to log prompt: {e}")

    def _load_prompt(self, filename: str) -> str:
        path = Path(__file__).parent / "prompts" / filename
        if path.exists():
            with open(path, "r", encoding="utf-8") as f:
                return f.read()
        return ""

    def _load_api_key_from_file(self) -> Optional[str]:
        try:
            key_file = Path(__file__).parent.parent / "local_data" / "api_keys.json"
            if key_file.exists():
                with open(key_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for v in data.values():
                        if v.get("service") == "gemini": return v.get("apiKey")
        except:
            pass
        return None
