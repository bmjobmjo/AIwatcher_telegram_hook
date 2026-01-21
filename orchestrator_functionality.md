# Orchestrator Functionality

The `orchestrator.py` file defines the `ChatOrchestrator` class, which serves as the central control unit for managing conversation flow and tool execution within the Gemini CLI agent.

## Core Functionalities:

1.  **Initialization (`__init__`)**:
    *   Sets up the `AIWatcherChat` (for interacting with the Gemini model) using the provided API key and configuration.
    *   Initializes the `ToolRegistry`, which is responsible for managing and executing various available tools (e.g., database tools, email tools, OTP tools).
    *   Loads a fixed system prompt from `src/prompts/system.txt` once during initialization. This prompt provides the foundational instructions for the agent's behavior.

2.  **Message Processing (`process_message`)**: This is the primary method that orchestrates the entire chat interaction:
    *   **State Management**: Loads the current user's conversation state from the database (`_load_state`). If a state doesn't exist for the given `chat_id`, a new default state is created. The state is updated and saved back to the database (`_save_state`) after each interaction.
    *   **Context Building**: Dynamically constructs a context message (`_format_context_message`) based on the user's current state (including chat ID, user data, preferences, and active context). This dynamic context is crucial for providing the agent with relevant, up-to-date information without altering the fixed system prompt.
    *   **Agent Interaction**: Compiles a list of messages comprising the dynamic context, recent conversation history, and the current user input. This message list, along with the fixed system prompt, is sent to the `AIWatcherChat` to generate an initial response.
    *   **Tool Execution Loop**:
        *   Analyzes the agent's response to identify any requested tool calls (`_parse_tool_requests`).
        *   If tool requests are found, it executes them sequentially using the `ToolRegistry` (`_execute_tools`).
        *   The results from these tool executions are then formatted (`_format_tool_results`) and fed back to the `AIWatcherChat` as additional messages. This allows the agent to incorporate tool outputs into its final response or to make further tool calls.
        *   This loop can iterate multiple times (up to `MAX_TOOL_ITERATIONS`) to handle complex scenarios requiring chained tool actions.
    *   **History Management**: Appends the user's message and the agent's response to the conversation history stored in the state, maintaining a configurable maximum number of messages (`MAX_HISTORY_MESSAGES`).

3.  **Helper Methods**:
    *   `_load_system_prompt`: Reads the initial system prompt from a text file.
    *   `_load_state`, `_save_state`: Abstract the database operations for retrieving and storing user states.
    *   `_format_context_message`: Generates a structured message containing current user and chat context.
    *   `_parse_tool_requests`: Extracts structured tool call information (tool name, parameters) from the agent's text response.
    *   `_execute_tools`: Orchestrates the actual invocation of tools via the `ToolRegistry` and collects their results.
    *   `_format_tool_results`: Prepares the results of tool executions into a human-readable format for the agent.

4.  **Statistics**:
    *   `get_statistics()`: Provides performance metrics for the agent and tool usage.
    *   `reset_statistics()`: Clears the collected statistics.

In summary, the `ChatOrchestrator` acts as the brain of the application, intelligently directing the flow of information between the user, the AI model, the database, and various external tools to provide a coherent and functional conversational experience.