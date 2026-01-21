import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox
import asyncio
import threading
import os
import json
from dotenv import load_dotenv
from datetime import datetime
import logging

# Import your project modules
from src.orchestrator import ChatOrchestrator
from src.database import get_database
from src.config import get_config

# Configure logging for the UI
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Load environment variables (API Key)
load_dotenv()
load_dotenv(".env.local")


class ChatTesterApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Orchestrator Test UI")
        self.root.geometry("900x700")

        # Internal state
        self.orchestrator = None
        self.async_loop = None
        self.async_thread = None
        self.users_map = {}
        self.db = None

        # --- UI Layout ---

        # Top Bar: Settings
        self.top_frame = ttk.LabelFrame(root, text="User Controls", padding="10")
        self.top_frame.pack(fill=tk.X, padx=10, pady=5)

        # User Selection (Test Convenience)
        ttk.Label(self.top_frame, text="Select User (Test Only):").pack(side=tk.LEFT)
        self.combo_selection_var = tk.StringVar()
        self.user_combo = ttk.Combobox(self.top_frame, textvariable=self.combo_selection_var, width=20)
        self.user_combo.pack(side=tk.LEFT, padx=5)
        self.user_combo.bind('<<ComboboxSelected>>', self.on_user_select)

        # Chat ID Field (Primary Identifier)
        ttk.Label(self.top_frame, text="Chat ID:").pack(side=tk.LEFT, padx=(10, 0))
        self.chat_id_var = tk.StringVar()
        self.chat_id_entry = ttk.Entry(self.top_frame, textvariable=self.chat_id_var, width=15)
        self.chat_id_entry.pack(side=tk.LEFT, padx=5)

        # User Name Field (Editable)
        ttk.Label(self.top_frame, text="Name:").pack(side=tk.LEFT)
        self.user_name_var = tk.StringVar()
        self.name_entry = ttk.Entry(self.top_frame, textvariable=self.user_name_var, width=20)
        self.name_entry.pack(side=tk.LEFT, padx=5)

        # Reset Button
        self.reset_btn = ttk.Button(self.top_frame, text="Reset State", command=self.reset_user_state)
        self.reset_btn.pack(side=tk.LEFT, padx=10)

        # Status
        self.status_var = tk.StringVar(value="Initializing...")
        self.status_label = ttk.Label(self.top_frame, textvariable=self.status_var, foreground="blue")
        self.status_label.pack(side=tk.RIGHT, padx=10)

        # Middle: Chat History
        self.history_area = scrolledtext.ScrolledText(root, state='disabled', wrap=tk.WORD, font=("Consolas", 10))
        self.history_area.pack(expand=True, fill=tk.BOTH, padx=10, pady=5)

        # Bottom: Input
        self.bottom_frame = ttk.Frame(root, padding="10")
        self.bottom_frame.pack(fill=tk.X)

        self.msg_entry = ttk.Entry(self.bottom_frame, font=("Arial", 11))
        self.msg_entry.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 5))
        self.msg_entry.bind("<Return>", self.send_message)

        self.send_btn = ttk.Button(self.bottom_frame, text="Send Message", command=self.send_message)
        self.send_btn.pack(side=tk.LEFT)

        # Focus
        self.msg_entry.focus()

        # Start Async
        self.start_async_thread()
        self.root.after(100, self.run_async_task, self._async_init_orchestrator())

    def start_async_thread(self):
        self.async_loop = asyncio.new_event_loop()
        self.async_thread = threading.Thread(target=self._run_async_loop, daemon=True)
        self.async_thread.start()

    def _run_async_loop(self):
        asyncio.set_event_loop(self.async_loop)
        self.async_loop.run_forever()

    def run_async_task(self, coro):
        if self.async_loop and self.async_loop.is_running():
            future = asyncio.run_coroutine_threadsafe(coro, self.async_loop)
            self.root.after(10, self._check_async_task_result, future)
        else:
            self.update_status("Error: Async loop not running.")

    def _check_async_task_result(self, future):
        if future.done():
            try:
                future.result()
            except Exception as e:
                logger.error(f"Async task failed: {e}")
                self.root.after(0, lambda: self.update_status(f"Error: {str(e)}"))
        else:
            self.root.after(10, self._check_async_task_result, future)

    async def _async_init_orchestrator(self):
        try:
            # 1. Load Database Config ONLY (to establish connection)
            from src.config import load_database_config
            from types import SimpleNamespace

            try:
                db_config = load_database_config()
            except Exception as e:
                # Fallback if .env not loaded properly
                logger.warning(f"Failed to load db config via helper, trying direct load: {e}")
                load_dotenv(".env.local")
                db_config = load_database_config()

            # Create a temporary config object for the factory
            temp_config = SimpleNamespace(database=db_config)

            # 2. Initialize Database Client
            self.db = get_database(temp_config)

            # 3. Retrieve API Key from the active Database (Local or Firestore)
            # Strategy: Query for active keys, or just grab the first one if schema is simple
            api_key = None
            try:
                # Try fetching keys that are active
                keys = await self.db.query("api_keys", {"is_active": ("==", True)})

                # If no active filter works (or field missing), just try getting all
                if not keys:
                    keys = await self.db.collection("api_keys")

                if keys:
                    # Look for 'api_key' OR 'apikey' (based on inspection)
                    first_key = keys[0]
                    api_key = first_key.get("api_key") or first_key.get("apikey")

                    if not api_key and "apiKey" in first_key:
                        api_key = first_key.get("apiKey")
            except Exception as e:
                logger.error(f"Failed to query api_keys: {e}")

            if not api_key:
                source = "LocalDB" if db_config.use_local_db else "Firestore"
                msg = f"Error: Valid Gemini API Key not found in {source} 'api_keys' collection."
                logger.error(msg)
                self.root.after(0, lambda: self.update_status(msg))
                return

            # 4. Set Env Var so full get_config() validation passes
            os.environ["GEMINI_API_KEY"] = api_key

            # 5. Now load full App Config
            try:
                app_config = get_config()
            except Exception as e:
                logger.warning(f"Failed to load full config: {e}")
                self.root.after(0, lambda: self.update_status(f"Config Error: {str(e)}"))
                return

            self.orchestrator = ChatOrchestrator(
                gemini_api_key=api_key,
                db_client=self.db,
                config=app_config
            )

            # Populate users
            users = await self.db.collection('users')

            # Handle field differences
            # Firestore (observed): userId, name, _id
            self.users_map = {}
            for u in users:
                uid = u.get("userId") or u.get("_id")
                name = u.get("name") or u.get("userName") or "Unknown"
                if uid:
                    self.users_map[f"{name} ({uid})"] = uid

            def update_combo():
                if self.users_map:
                    combo_values = list(self.users_map.keys())
                    self.user_combo['values'] = combo_values
                    if combo_values:
                        self.combo_selection_var.set(combo_values[0])
                        self.on_user_select(None) # Trigger population of chat_id and user_name
                else:
                    self.combo_selection_var.set("") # Clear combobox
                    self.user_combo['values'] = []
                    self.chat_id_var.set("new_user_01")
                    self.user_name_var.set("New User")

            self.root.after(0, update_combo)
            self.root.after(0, lambda: self.update_status(f"System Ready ({'Firestore' if not app_config.database.use_local_db else 'LocalDB'})"))

        except Exception as e:
            logger.exception("Error during init:")
            self.root.after(0, lambda: self.update_status(f"Init Error: {str(e)}"))

    def on_user_entry(self, event):
        # Allow user to type a new ID and press Enter to 'select' it visually
        pass

    def on_user_select(self, event):
        # Just standard selection
        pass

    def get_current_chat_id(self):
        selected = self.chat_id_var.get().strip()
        # If input matches a key in map (e.g. "Name (ID)"), use ID. Else use raw input as new Chat ID.
        return self.users_map.get(selected, selected)

    def update_user_combo_values(self, new_selection_id=None):
        """Refreshes the combobox values and selects an item."""
        if self.users_map:
            # map keys are "Name (ID)"
            combo_values = list(self.users_map.keys())
            self.user_combo['values'] = combo_values

            if combo_values:
                # Select the first item in the combobox and trigger its selection logic
                self.combo_selection_var.set(combo_values[0])
                self.on_user_select(None) # Trigger name/chat_id update

            if new_selection_id:
                # If a specific ID is requested, set it in the chat_id_var
                self.chat_id_var.set(new_selection_id)
        else:
            self.combo_selection_var.set("") # Clear combobox
            self.user_combo['values'] = []
            self.chat_id_var.set("new_user_01")
            self.user_name_var.set("New User")

    def on_user_select(self, event):
        selected_str = self.combo_selection_var.get()

        # Extract ID from "Name (ID)" string if present
        chat_id = None
        if "(" in selected_str and selected_str.endswith(")"):
            try:
                # Find the last '(' and ')' to get the ID
                start_idx = selected_str.rfind('(')
                end_idx = selected_str.rfind(')')
                if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
                    chat_id = selected_str[start_idx + 1:end_idx]
                    name_part = selected_str[:start_idx].strip()
                    self.user_name_var.set(name_part)
            except Exception:
                pass # Fallback to using the whole string as ID

        if chat_id:
            self.chat_id_var.set(chat_id)
        else:
            # If unable to parse, use the whole selection as chat_id (e.g., if it was just an ID)
            self.chat_id_var.set(selected_str)
            # Clear name if not explicitly set by parsing
            self.user_name_var.set("")

    def get_current_chat_id(self):
        return self.chat_id_var.get().strip()

    def send_message(self, event=None):
        user_text = self.msg_entry.get().strip()
        if not user_text: return

        chat_id = self.get_current_chat_id()
        user_name = self.user_name_var.get().strip() or "Unknown User"

        if not chat_id:
            messagebox.showwarning("Input Error", "Please enter a valid Chat ID", parent=self.root)
            return

        self.msg_entry.delete(0, tk.END)
        self.append_message("You", user_text)
        self.update_status(f"Processing for {chat_id}...")

        # Pass name in user_data so Orchestrator can use it for new user creation
        user_data = {"name": user_name}
        self.run_async_task(self._process_message_async(chat_id, user_text, user_data))

    async def _process_message_async(self, chat_id, text, user_data=None):
        try:
            # If chat_id is new, orchestrator will treat it as a new user registration flow
            response = await self.orchestrator.process_message(chat_id, text, user_data)
            self.root.after(0, lambda: self.append_message("AI Watcher", response))
        except Exception as e:
            self.root.after(0, lambda: self.append_system_message(f"Error: {str(e)}"))
        finally:
            self.root.after(0, lambda: self.update_status("Ready"))

    def reset_user_state(self):
        chat_id = self.get_current_chat_id()
        if not chat_id: return

        if messagebox.askyesno("Confirm Reset", f"Delete registration state for {chat_id}?"):
            self.run_async_task(self._async_reset_user(chat_id))

    async def _async_reset_user(self, chat_id):
        try:
            await self.db.delete("user_states", chat_id)
            self.root.after(0, lambda: self.append_system_message(
                f"State reset for {chat_id}. Registration flow will restart."))
        except Exception as e:
            self.root.after(0, lambda: self.append_system_message(f"Reset Failed: {e}"))

    def append_message(self, sender, text):
        self.history_area.config(state='normal')
        tag = "user" if sender == "You" else "agent"
        self.history_area.tag_config("user", foreground="black", font=("Consolas", 10, "bold"))
        self.history_area.tag_config("agent", foreground="green")

        self.history_area.insert(tk.END, f"\n[{sender}]: ", tag)
        self.history_area.insert(tk.END, f"{text}\n")
        self.history_area.see(tk.END)
        self.history_area.config(state='disabled')

    def append_system_message(self, text):
        self.history_area.config(state='normal')
        self.history_area.insert(tk.END, f"\n[SYSTEM]: {text}\n", "system")
        self.history_area.tag_config("system", foreground="red")
        self.history_area.see(tk.END)
        self.history_area.config(state='disabled')

    def update_status(self, text):
        self.status_var.set(text)


if __name__ == "__main__":
    root = tk.Tk()
    app = ChatTesterApp(root)
    root.mainloop()
