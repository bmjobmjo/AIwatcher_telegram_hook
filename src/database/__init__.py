"""Database package - Local and Firestore implementations."""

from typing import Union
from .local_db import LocalDB
from .firestore_client import FirestoreClient

# Type alias for database client
DatabaseClient = Union[LocalDB, FirestoreClient]


def get_database(config) -> DatabaseClient:
    """
    Factory function to get appropriate database client based on configuration.

    Args:
        config: Application configuration object with database settings

    Returns:
        LocalDB instance if USE_LOCAL_DB is True, otherwise FirestoreClient

    Raises:
        ValueError: If configuration is invalid

    Example:
        >>> from src.config import get_config
        >>> config = get_config()
        >>> db = get_database(config)
        >>> # Now use db.get(), db.set(), etc. regardless of implementation
    """
    if config.database.use_local_db:
        # Use local JSON database
        return LocalDB(config.database.local_db_path)
    else:
        # Use Google Cloud Firestore
        return FirestoreClient(
            project_id=config.database.firestore_project_id,
            credentials_path=config.database.firestore_credentials_path
        )


__all__ = ["LocalDB", "FirestoreClient", "get_database", "DatabaseClient"]
