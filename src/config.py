"""Configuration management for ChatAgent UI Developer."""

import os
from typing import Optional
from pathlib import Path
from pydantic import BaseModel, Field, validator
from dotenv import load_dotenv


# Load environment variables from .env.local
env_path = Path(__file__).parent.parent / ".env.local"
load_dotenv(dotenv_path=env_path)


class DatabaseConfig(BaseModel):
    """Database configuration."""

    use_local_db: bool = Field(default=False)
    firestore_project_id: Optional[str] = Field(default=None)
    firestore_credentials_path: Optional[str] = Field(default=None)
    local_db_path: Optional[str] = Field(default="./local_data")

    @validator("firestore_project_id", always=True)
    def validate_firestore_project(cls, v, values):
        """Validate Firestore project ID when not using local DB."""
        if not values.get("use_local_db") and not v:
            raise ValueError("FIRESTORE_PROJECT_ID is required when USE_LOCAL_DB=false")
        return v

    @validator("firestore_credentials_path", always=True)
    def validate_firestore_credentials(cls, v, values):
        """Validate Firestore credentials path when not using local DB."""
        # If provided, ensure it exists
        if v and not Path(v).exists():
             raise ValueError(f"Firestore credentials file not found: {v}")
        return v

    class Config:
        """Pydantic config."""
        validate_assignment = True


class TelegramConfig(BaseModel):
    """Telegram bot configuration."""

    bot_token: str = Field(..., min_length=1)
    webhook_url: Optional[str] = Field(default=None)
    webhook_secret: Optional[str] = Field(default=None)

    @validator("bot_token")
    def validate_bot_token(cls, v):
        """Validate Telegram bot token format."""
        if not v or len(v) < 10:
            raise ValueError("Invalid TELEGRAM_BOT_TOKEN")
        return v

    class Config:
        """Pydantic config."""
        validate_assignment = True


class GeminiConfig(BaseModel):
    """Google Gemini AI configuration."""

    api_key: str = Field(..., min_length=1)
    model_name: str = Field(default="gemini-pro")
    temperature: float = Field(default=0.7, ge=0.0, le=1.0)
    max_tokens: int = Field(default=2048, gt=0)

    @validator("api_key")
    def validate_api_key(cls, v):
        """Validate Gemini API key."""
        if not v or len(v) < 10:
            raise ValueError("Invalid GEMINI_API_KEY")
        return v

    class Config:
        """Pydantic config."""
        validate_assignment = True


class EmailConfig(BaseModel):
    """Email configuration."""

    smtp_server: str = Field(..., min_length=1)
    smtp_port: int = Field(default=587, gt=0)
    smtp_username: str = Field(..., min_length=1)
    smtp_password: str = Field(..., min_length=1)
    from_email: str = Field(..., min_length=1)
    use_tls: bool = Field(default=True)

    @validator("smtp_server")
    def validate_smtp_server(cls, v):
        """Validate SMTP server."""
        if not v:
            raise ValueError("SMTP_SERVER is required")
        return v

    @validator("from_email")
    def validate_from_email(cls, v):
        """Validate from email address."""
        if not v or "@" not in v:
            raise ValueError("Invalid FROM_EMAIL address")
        return v

    class Config:
        """Pydantic config."""
        validate_assignment = True


class AppConfig(BaseModel):
    """Main application configuration."""

    database: DatabaseConfig
    telegram: TelegramConfig
    gemini: GeminiConfig
    email: Optional[EmailConfig] = None
    environment: str = Field(default="development")
    debug: bool = Field(default=False)
    log_level: str = Field(default="INFO")

    class Config:
        """Pydantic config."""
        validate_assignment = True


def load_database_config() -> DatabaseConfig:
    """Load database configuration from environment variables."""
    use_local_db = os.getenv("USE_LOCAL_DB", "false").lower() == "true"

    return DatabaseConfig(
        use_local_db=use_local_db,
        firestore_project_id=os.getenv("FIRESTORE_PROJECT_ID"),
        firestore_credentials_path=os.getenv("FIRESTORE_CREDENTIALS_PATH"),
        local_db_path=os.getenv("LOCAL_DB_PATH", "./local_data")
    )


def load_telegram_config() -> TelegramConfig:
    """Load Telegram configuration from environment variables."""
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not bot_token:
        raise ValueError("TELEGRAM_BOT_TOKEN environment variable is required")

    return TelegramConfig(
        bot_token=bot_token,
        webhook_url=os.getenv("TELEGRAM_WEBHOOK_URL"),
        webhook_secret=os.getenv("TELEGRAM_WEBHOOK_SECRET")
    )


def load_gemini_config() -> GeminiConfig:
    """Load Gemini AI configuration from environment variables."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY environment variable is required")

    return GeminiConfig(
        api_key=api_key,
        model_name=os.getenv("GEMINI_MODEL_NAME", "gemini-pro"),
        temperature=float(os.getenv("GEMINI_TEMPERATURE", "0.7")),
        max_tokens=int(os.getenv("GEMINI_MAX_TOKENS", "2048"))
    )


def load_email_config() -> Optional[EmailConfig]:
    """Load email configuration from environment variables. Returns None if incomplete."""
    smtp_server = os.getenv("SMTP_SERVER")
    smtp_username = os.getenv("SMTP_USERNAME")
    smtp_password = os.getenv("SMTP_PASSWORD")
    from_email = os.getenv("FROM_EMAIL")

    if not all([smtp_server, smtp_username, smtp_password, from_email]):
        return None

    return EmailConfig(
        smtp_server=smtp_server,
        smtp_port=int(os.getenv("SMTP_PORT", "587")),
        smtp_username=smtp_username,
        smtp_password=smtp_password,
        from_email=from_email,
        use_tls=os.getenv("SMTP_USE_TLS", "true").lower() == "true"
    )


def get_config() -> AppConfig:
    """
    Load and return complete application configuration.

    Returns appropriate configuration based on USE_LOCAL_DB flag and other
    environment variables.

    Returns:
        AppConfig: Validated application configuration

    Raises:
        ValueError: If required configuration is missing or invalid
    """
    try:
        database_config = load_database_config()
        telegram_config = load_telegram_config()
        gemini_config = load_gemini_config()
        email_config = load_email_config()

        app_config = AppConfig(
            database=database_config,
            telegram=telegram_config,
            gemini=gemini_config,
            email=email_config,
            environment=os.getenv("ENVIRONMENT", "development"),
            debug=os.getenv("DEBUG", "false").lower() == "true",
            log_level=os.getenv("LOG_LEVEL", "INFO")
        )

        return app_config

    except Exception as e:
        raise ValueError(f"Configuration error: {str(e)}")


# Global config instance (lazy loaded)
_config: Optional[AppConfig] = None


def get_cached_config() -> AppConfig:
    """
    Get cached configuration instance.

    Loads configuration once and caches it for subsequent calls.

    Returns:
        AppConfig: Cached application configuration
    """
    global _config
    if _config is None:
        _config = get_config()
    return _config


def reload_config() -> AppConfig:
    """
    Reload configuration from environment variables.

    Forces a fresh load of all configuration, clearing the cache.

    Returns:
        AppConfig: Freshly loaded application configuration
    """
    global _config
    _config = None
    load_dotenv(dotenv_path=env_path, override=True)
    return get_cached_config()
