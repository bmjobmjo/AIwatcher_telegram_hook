"""AIWatcherChat agent wrapper for conversation management and tool integration.

This module provides a wrapper around the Google Gemini API for managing
conversations with support for tool calling and error handling.
"""

import re
import json
import logging
import asyncio
from typing import List, Dict, Optional, Any
from datetime import datetime

try:
    import google.generativeai as genai
    from google.api_core import exceptions as google_exceptions
    from google.generativeai.types import generation_types
    GEMINI_AVAILABLE = True
except ImportError:
    GEMINI_AVAILABLE = False
    genai = None
    google_exceptions = None
    generation_types = None


# Configure logging
logger = logging.getLogger(__name__)


class GeminiError(Exception):
    """Base exception for Gemini agent errors."""
    pass


class GeminiRateLimitError(GeminiError):
    """Exception raised when rate limit is exceeded."""
    pass


class GeminiAuthError(GeminiError):
    """Exception raised for authentication failures."""
    pass


class AIWatcherChat:
    """
    Wrapper around Google Gemini API for conversation management.

    Provides high-level interface for generating responses with support
    for tool calling, error handling, and retry logic.
    """

    # Available Gemini models
    MODELS = {
        "flash": "gemini-2.0-flash",
        "flash-exp": "gemini-2.0-flash-exp",
        "pro": "gemini-2.5-pro",
        "pro-vision": "gemini-pro-vision"
    }

    # Retry configuration
    MAX_RETRIES = 3
    INITIAL_RETRY_DELAY = 1  # seconds
    MAX_RETRY_DELAY = 60     # seconds
    BACKOFF_MULTIPLIER = 2

    def __init__(
        self,
        api_key: str,
        model: str = "flash",
        temperature: float = 0.7,
        max_tokens: int = 2048
    ):
        """
        Initialize AIWatcherChat agent.

        Args:
            api_key: Google Gemini API key
            model: Model name (flash, flash-exp, pro, pro-vision) or full model ID
            temperature: Response randomness (0.0-1.0)
            max_tokens: Maximum tokens in response

        Raises:
            ImportError: If google-generativeai is not installed
            ValueError: If API key is invalid
        """
        if not GEMINI_AVAILABLE:
            raise ImportError(
                "google-generativeai is required for Gemini agent. "
                "Install with: pip install google-generativeai"
            )

        if not api_key:
            raise ValueError("API key is required")

        # Configure Gemini
        genai.configure(api_key=api_key)

        # Set model
        if model in self.MODELS:
            self.model_name = self.MODELS[model]
        else:
            self.model_name = model

        # Initialize model
        self.model = genai.GenerativeModel(self.model_name)

        # Configuration
        self.temperature = temperature
        self.max_tokens = max_tokens

        # Statistics
        self.call_count = 0
        self.error_count = 0
        self.retry_count = 0

        # logger.info(f"AIWatcherChat initialized with model: {self.model_name}")

    async def generate(
        self,
        system_prompt: str,
        messages: List[Dict[str, str]],
        max_retries: Optional[int] = None
    ) -> str:
        """
        Generate response from Gemini.

        Args:
            system_prompt: System-level instructions for the agent
            messages: Conversation history in format:
                     [{"role": "user"/"assistant", "content": "..."}]
            max_retries: Override default max retries (default: 3)

        Returns:
            Generated response text

        Raises:
            GeminiRateLimitError: If rate limit exceeded after retries
            GeminiAuthError: If authentication fails
            GeminiError: For other API errors
        """
        if max_retries is None:
            max_retries = self.MAX_RETRIES

        retry_delay = self.INITIAL_RETRY_DELAY

        for attempt in range(max_retries + 1):
            try:
                # Log API call
                self.call_count += 1
                logger.info(
                    f"Gemini API call #{self.call_count} "
                    f"(attempt {attempt + 1}/{max_retries + 1})"
                )

                # Format prompt with system message
                full_prompt = self._format_prompt(system_prompt, messages)

                # Call Gemini API
                start_time = datetime.utcnow()

                response = await asyncio.to_thread(
                    self.model.generate_content,
                    full_prompt,
                    generation_config=genai.types.GenerationConfig(
                        temperature=self.temperature,
                        max_output_tokens=self.max_tokens
                    )
                )

                # Calculate latency
                latency = (datetime.utcnow() - start_time).total_seconds()

                # Extract response text safely
                try:
                    response_text = response.text
                except ValueError:
                    # Handle cases where response.text fails (e.g., finish_reason=2 or safety blocks)
                    logger.warning("Gemini API returned no text in 'parts'. Checking candidates...")
                    if response.candidates:
                        candidate = response.candidates[0]
                        # If we have parts but .text failed, join them manually
                        if candidate.content and candidate.content.parts:
                            response_text = "".join(part.text for part in candidate.content.parts)
                        # If stopped due to max tokens but has partial text
                        elif candidate.finish_reason == 2: # MAX_TOKENS
                            logger.warning("Response truncated due to MAX_TOKENS.")
                            # Try to salvage whatever text is there, though usually .text covers this.
                            # If .text failed, it might be empty.
                            response_text = " " # Return empty string or partial if possible
                        else:
                            logger.error(f"Response blocked/empty. Finish Reason: {candidate.finish_reason}")
                            response_text = "" # Safety/Filter block
                    else:
                        response_text = ""

                logger.info(
                    f"Gemini API call successful "
                    f"(latency: {latency:.3f}s, tokens: {len(response_text.split())})"
                )
                # Only log the actual response text as requested
                logger.info(f"Gemini Response:\n{response_text}")

                return response_text

            except Exception as e:
                self.error_count += 1

                # Check error type
                is_rate_limit = self._is_rate_limit_error(e)
                is_auth_error = self._is_auth_error(e)
                is_retriable = self._is_retriable_error(e)

                # Log error
                logger.warning(
                    f"Gemini API call failed (attempt {attempt + 1}): "
                    f"{type(e).__name__}: {str(e)}"
                )

                # Handle non-retriable errors
                if is_auth_error:
                    raise GeminiAuthError(f"Authentication failed: {str(e)}")

                if not is_retriable and not is_rate_limit:
                    raise GeminiError(f"API call failed: {str(e)}")

                # Check if we should retry
                if attempt >= max_retries:
                    if is_rate_limit:
                        raise GeminiRateLimitError(
                            f"Rate limit exceeded after {max_retries} retries"
                        )
                    else:
                        raise GeminiError(
                            f"API call failed after {max_retries} retries: {str(e)}"
                        )

                # Exponential backoff
                self.retry_count += 1
                logger.info(f"Retrying in {retry_delay} seconds...")

                await asyncio.sleep(retry_delay)

                # Increase delay for next retry
                retry_delay = min(
                    retry_delay * self.BACKOFF_MULTIPLIER,
                    self.MAX_RETRY_DELAY
                )

        # This should never be reached, but just in case
        raise GeminiError("Unexpected error in retry logic")

    def _format_prompt(
        self,
        system_prompt: str,
        messages: List[Dict[str, str]]
    ) -> str:
        """
        Format system prompt and messages into a single prompt.

        Args:
            system_prompt: System-level instructions
            messages: Conversation history

        Returns:
            Formatted prompt string
        """
        # Start with system prompt
        parts = [f"SYSTEM: {system_prompt}\n"]

        # Add conversation history
        for msg in messages:
            role = msg.get("role", "user").upper()
            content = msg.get("content", "")
            parts.append(f"{role}: {content}")

        return "\n\n".join(parts)

    async def extract_tool_requests(self, response_text: str) -> List[Dict[str, Any]]:
        """
        Extract tool requests from response text.

        Tool requests should be in XML format:
        <tool_request>
        {
            "tool": "tool_name",
            "parameters": {{...}}
        }
        </tool_request>

        Args:
            response_text: Response text from Gemini

        Returns:
            List of tool request dictionaries

        Example:
            >>> response = "I'll check the user state. <tool_request>..."
            >>> requests = await agent.extract_tool_requests(response)
            >>> print(requests[0]['tool'])  # 'get_user_state'
        """
        # Pattern to extract tool requests from XML blocks
        pattern = r'<tool_request>(.*?)</tool_request>'

        # Find all matches
        matches = re.findall(pattern, response_text, re.DOTALL)

        tool_requests = []

        for match in matches:
            try:
                # Parse JSON from XML block
                tool_data = json.loads(match.strip())

                # Validate required fields
                if "tool" not in tool_data:
                    logger.warning(f"Tool request missing 'tool' field: {match}")
                    continue

                # Add to results
                tool_requests.append({
                    "tool": tool_data.get("tool"),
                    "parameters": tool_data.get("parameters", {})
                })

                logger.debug(f"Extracted tool request: {tool_data.get('tool')}")

            except json.JSONDecodeError as e:
                logger.warning(f"Failed to parse tool request JSON: {e}\n{match}")
                continue

        logger.info(f"Extracted {len(tool_requests)} tool request(s)")

        return tool_requests

    def _is_rate_limit_error(self, error: Exception) -> bool:
        """Check if error is a rate limit error."""
        if not google_exceptions:
            return False

        if isinstance(error, google_exceptions.ResourceExhausted):
            return True

        error_str = str(error).lower()
        return any(term in error_str for term in [
            "rate limit",
            "quota exceeded",
            "resource exhausted",
            "429"
        ])

    def _is_auth_error(self, error: Exception) -> bool:
        """Check if error is an authentication error."""
        if not google_exceptions:
            return False

        if isinstance(error, (
            google_exceptions.Unauthenticated,
            google_exceptions.PermissionDenied
        )):
            return True

        error_str = str(error).lower()
        return any(term in error_str for term in [
            "authentication",
            "unauthorized",
            "invalid api key",
            "permission denied",
            "401",
            "403"
        ])

    def _is_retriable_error(self, error: Exception) -> bool:
        """Check if error is retriable."""
        if not google_exceptions:
            # If we can't check specific types, consider most errors retriable
            return True

        # Retriable error types
        retriable_types = (
            google_exceptions.ServiceUnavailable,
            google_exceptions.DeadlineExceeded,
            google_exceptions.InternalServerError,
            google_exceptions.ResourceExhausted
        )

        if isinstance(error, retriable_types):
            return True

        # Check error message for retriable indicators
        error_str = str(error).lower()
        retriable_terms = [
            "timeout",
            "unavailable",
            "internal error",
            "500",
            "502",
            "503",
            "504"
        ]

        return any(term in error_str for term in retriable_terms)

    async def generate_with_tools(
        self,
        system_prompt: str,
        messages: List[Dict[str, str]],
        available_tools: List[str]
    ) -> tuple[str, List[Dict[str, Any]]]:
        """
        Generate response and extract tool requests in one call.

        Args:
            system_prompt: System-level instructions
            messages: Conversation history
            available_tools: List of available tool names

        Returns:
            Tuple of (response_text, tool_requests)

        Example:
            >>> response, tools = await agent.generate_with_tools(
            ...     system_prompt="You are an assistant with tools",
            ...     messages=[{"role": "user", "content": "Check user state"}],
            ...     available_tools=["get_user_state", "save_user_state"]
            ... )
        """
        # Add tool information to system prompt
        enhanced_prompt = f"""{system_prompt}

Available Tools:
{', '.join(available_tools)}

When you need to use a tool, format your request as:
<tool_request>
{{
    "tool": "tool_name",
    "parameters": {{
        "param1": "value1"
    }}
}}
</tool_request>

You can request multiple tools by using multiple <tool_request> blocks.
"""

        # Generate response
        response_text = await self.generate(enhanced_prompt, messages)

        # Extract tool requests
        tool_requests = await self.extract_tool_requests(response_text)

        return response_text, tool_requests

    def get_statistics(self) -> Dict[str, Any]:
        """
        Get agent statistics.

        Returns:
            Dictionary with usage statistics

        Example:
            >>> stats = agent.get_statistics()
            >>> print(f"API calls: {stats['call_count']}")
        """
        return {
            "call_count": self.call_count,
            "error_count": self.error_count,
            "retry_count": self.retry_count,
            "success_rate": (
                (self.call_count - self.error_count) / self.call_count
                if self.call_count > 0 else 0.0
            ),
            "model": self.model_name,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens
        }

    def reset_statistics(self) -> None:
        """Reset usage statistics."""
        self.call_count = 0
        self.error_count = 0
        self.retry_count = 0
        logger.info("Agent statistics reset")

    def __repr__(self) -> str:
        """String representation of agent."""
        return (
            f"AIWatcherChat(model={self.model_name}, "
            f"calls={self.call_count}, "
            f"errors={self.error_count})"
        )


# Backwards compatibility alias (deprecated)
GeminiAgent = AIWatcherChat