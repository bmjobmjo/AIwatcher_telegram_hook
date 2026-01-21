"""Common Data Area for shared application state.

This Singleton/Static class holds configuration, keys, and references
that need to be accessible across the system without passing them
via constructors (e.g. API keys, global config).
"""

from typing import Optional, Any


class CommonDataArea:
    """
    Singleton-style storage for application-wide shared data.
    """
    _instance = None

    # Static variables for easy access
    gemini_api_key: Optional[str] = None
    config: Optional[Any] = None

    # You can add other shared resources here
    # db_client: Optional[Any] = None

    @classmethod
    def initialize(cls, gemini_api_key: str, config: Any = None):
        """Setup the common data."""
        cls.gemini_api_key = gemini_api_key
        cls.config = config

    @classmethod
    def get_gemini_key(cls) -> str:
        if not cls.gemini_api_key:
            raise ValueError("CommonDataArea: Gemini API Key not initialized.")
        return cls.gemini_api_key