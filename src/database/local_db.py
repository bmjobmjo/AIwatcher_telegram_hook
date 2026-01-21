"""Local JSON-based database that mimics Firestore API."""

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union
from datetime import datetime
import asyncio
from copy import deepcopy


class LocalDBError(Exception):
    """Base exception for LocalDB errors."""
    pass


class DocumentNotFoundError(LocalDBError):
    """Exception raised when a document is not found."""
    pass


class LocalDB:
    """
    JSON-based local database that mimics Firestore API.

    This implementation stores each collection as a separate JSON file
    and provides async methods for CRUD operations with query filtering.
    """

    def __init__(self, data_dir: str = './local_data'):
        """
        Initialize LocalDB and load all JSON files.

        Args:
            data_dir: Directory path for storing JSON files

        Raises:
            LocalDBError: If data directory cannot be created or accessed
        """
        self.data_dir = Path(data_dir)
        self._collections: Dict[str, Dict[str, Any]] = {}
        self._lock = asyncio.Lock()

        # Create data directory if it doesn't exist
        try:
            self.data_dir.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            raise LocalDBError(f"Failed to create data directory: {e}")

        # Load all existing collections
        self._load_all_collections()

    def _load_all_collections(self) -> None:
        """Load all JSON files from data directory into memory."""
        if not self.data_dir.exists():
            return

        for json_file in self.data_dir.glob("*.json"):
            collection_name = json_file.stem
            try:
                with open(json_file, 'r', encoding='utf-8') as f:
                    self._collections[collection_name] = json.load(f)
            except json.JSONDecodeError as e:
                raise LocalDBError(
                    f"Failed to parse JSON file {json_file}: {e}"
                )
            except Exception as e:
                raise LocalDBError(
                    f"Failed to load collection {collection_name}: {e}"
                )

    def _save_collection(self, collection_name: str) -> None:
        """
        Persist a collection to JSON file.

        Args:
            collection_name: Name of the collection to save

        Raises:
            LocalDBError: If file write fails
        """
        file_path = self.data_dir / f"{collection_name}.json"

        try:
            # Ensure collection exists in memory
            if collection_name not in self._collections:
                self._collections[collection_name] = {}

            # Write to file with proper formatting
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(
                    self._collections[collection_name],
                    f,
                    indent=2,
                    ensure_ascii=False,
                    default=str  # Handle datetime and other non-serializable types
                )
        except Exception as e:
            raise LocalDBError(
                f"Failed to save collection {collection_name}: {e}"
            )

    def _get_nested_value(self, doc: Dict[str, Any], field: str) -> Any:
        """
        Get nested field value from document using dot notation.

        Args:
            doc: Document dictionary
            field: Field path (supports dot notation like 'user.name')

        Returns:
            Field value or None if not found
        """
        keys = field.split('.')
        value = doc

        for key in keys:
            if isinstance(value, dict) and key in value:
                value = value[key]
            else:
                return None

        return value

    def _apply_filter(
        self,
        doc: Dict[str, Any],
        field: str,
        operator: str,
        value: Any
    ) -> bool:
        """
        Apply a single filter to a document.

        Args:
            doc: Document to filter
            field: Field name to filter on
            operator: Comparison operator ('==', '>', '<', '>=', '<=', '!=', 'in', 'array-contains')
            value: Value to compare against

        Returns:
            True if document matches filter, False otherwise
        """
        doc_value = self._get_nested_value(doc, field)

        if operator == '==':
            return doc_value == value
        elif operator == '!=':
            return doc_value != value
        elif operator == '>':
            return doc_value is not None and doc_value > value
        elif operator == '<':
            return doc_value is not None and doc_value < value
        elif operator == '>=':
            return doc_value is not None and doc_value >= value
        elif operator == '<=':
            return doc_value is not None and doc_value <= value
        elif operator == 'in':
            return doc_value in value if isinstance(value, (list, tuple)) else False
        elif operator == 'array-contains':
            return (
                isinstance(doc_value, (list, tuple)) and value in doc_value
            )
        else:
            raise LocalDBError(f"Unsupported operator: {operator}")

    def _matches_filters(
        self,
        doc: Dict[str, Any],
        filters: Optional[Dict[str, Tuple[str, Any]]]
    ) -> bool:
        """
        Check if document matches all filters.

        Args:
            doc: Document to check
            filters: Dictionary of field: (operator, value) filters

        Returns:
            True if document matches all filters, False otherwise
        """
        if not filters:
            return True

        for field, filter_spec in filters.items():
            if isinstance(filter_spec, tuple) and len(filter_spec) == 2:
                operator, value = filter_spec
                if not self._apply_filter(doc, field, operator, value):
                    return False
            else:
                raise LocalDBError(
                    f"Invalid filter format for field '{field}'. "
                    f"Expected (operator, value), got {filter_spec}"
                )

        return True

    async def get(
        self,
        collection: str,
        doc_id: str
    ) -> Optional[Dict[str, Any]]:
        """
        Get a single document by ID.

        Args:
            collection: Collection name
            doc_id: Document ID

        Returns:
            Document data with '_id' field, or None if not found

        Example:
            >>> db = LocalDB()
            >>> user = await db.get('users', 'user123')
            >>> print(user['name'])
        """
        async with self._lock:
            if collection not in self._collections:
                return None

            doc = self._collections[collection].get(doc_id)
            if doc is None:
                return None

            # Return a copy with document ID included
            result = deepcopy(doc)
            result['_id'] = doc_id
            return result

    async def query(
        self,
        collection: str,
        filters: Optional[Dict[str, Tuple[str, Any]]] = None,
        limit: Optional[int] = None,
        order_by: Optional[str] = None,
        descending: bool = False
    ) -> List[Dict[str, Any]]:
        """
        Query documents in a collection with optional filters.

        Args:
            collection: Collection name
            filters: Dictionary of field: (operator, value) filters
            limit: Maximum number of documents to return
            order_by: Field name to sort by
            descending: Sort in descending order if True

        Returns:
            List of documents matching filters, each with '_id' field

        Example:
            >>> db = LocalDB()
            >>> # Find active users over 18
            >>> users = await db.query('users', {
            ...     'status': ('==', 'active'),
            ...     'age': ('>', 18)
            ... })
            >>> # Find users in specific list
            >>> users = await db.query('users', {
            ...     'role': ('in', ['admin', 'moderator'])
            ... })
        """
        async with self._lock:
            if collection not in self._collections:
                return []

            results = []

            # Filter documents
            for doc_id, doc in self._collections[collection].items():
                if self._matches_filters(doc, filters):
                    result = deepcopy(doc)
                    result['_id'] = doc_id
                    results.append(result)

            # Sort if requested
            if order_by:
                results.sort(
                    key=lambda x: self._get_nested_value(x, order_by) or '',
                    reverse=descending
                )

            # Apply limit
            if limit is not None and limit > 0:
                results = results[:limit]

            return results

    async def set(
        self,
        collection: str,
        doc_id: str,
        data: Dict[str, Any],
        merge: bool = False
    ) -> Dict[str, Any]:
        """
        Create or update a document.

        Args:
            collection: Collection name
            doc_id: Document ID
            data: Document data (without '_id' field)
            merge: If True, merge with existing data; if False, replace

        Returns:
            Updated document with '_id' field

        Raises:
            LocalDBError: If save fails

        Example:
            >>> db = LocalDB()
            >>> # Create new user
            >>> user = await db.set('users', 'user123', {
            ...     'name': 'John Doe',
            ...     'email': 'john@example.com'
            ... })
            >>> # Update user (merge)
            >>> user = await db.set('users', 'user123', {
            ...     'status': 'active'
            ... }, merge=True)
        """
        async with self._lock:
            # Ensure collection exists
            if collection not in self._collections:
                self._collections[collection] = {}

            # Prepare data (remove _id if present)
            save_data = deepcopy(data)
            save_data.pop('_id', None)

            # Enforce convention: Firestore document id == stored id field
            id_field_by_collection = {
                "users": "userId",
                "devices": "deviceId",
                "prompts": "promptId",
                "events": "eventId",
                "user_states": "chatId",
            }
            id_field = id_field_by_collection.get(collection)
            if id_field:
                save_data[id_field] = doc_id

            # Add timestamps
            now = datetime.utcnow().isoformat()
            if doc_id not in self._collections[collection]:
                save_data['_created_at'] = now

            save_data['_updated_at'] = now

            # Merge or replace
            if merge and doc_id in self._collections[collection]:
                existing = self._collections[collection][doc_id]
                merged = deepcopy(existing)
                merged.update(save_data)
                self._collections[collection][doc_id] = merged
            else:
                self._collections[collection][doc_id] = save_data

            # Persist to file
            self._save_collection(collection)

            # Return with ID
            result = deepcopy(self._collections[collection][doc_id])
            result['_id'] = doc_id
            return result

    async def delete(
        self,
        collection: str,
        doc_id: str
    ) -> bool:
        """
        Delete a document.

        Args:
            collection: Collection name
            doc_id: Document ID

        Returns:
            True if document was deleted, False if not found

        Example:
            >>> db = LocalDB()
            >>> success = await db.delete('users', 'user123')
        """
        async with self._lock:
            if collection not in self._collections:
                return False

            if doc_id not in self._collections[collection]:
                return False

            del self._collections[collection][doc_id]

            # Persist to file
            self._save_collection(collection)

            return True

    async def collection(self, name: str) -> List[Dict[str, Any]]:
        """
        Get all documents in a collection.

        Args:
            name: Collection name

        Returns:
            List of all documents in collection, each with '_id' field

        Example:
            >>> db = LocalDB()
            >>> all_users = await db.collection('users')
        """
        return await self.query(name)

    async def update(
        self,
        collection: str,
        doc_id: str,
        data: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """
        Update an existing document (merge mode).

        Args:
            collection: Collection name
            doc_id: Document ID
            data: Fields to update

        Returns:
            Updated document with '_id' field, or None if document not found

        Raises:
            DocumentNotFoundError: If document doesn't exist

        Example:
            >>> db = LocalDB()
            >>> user = await db.update('users', 'user123', {
            ...     'last_login': datetime.utcnow().isoformat()
            ... })
        """
        async with self._lock:
            if collection not in self._collections:
                raise DocumentNotFoundError(
                    f"Collection '{collection}' not found"
                )

            if doc_id not in self._collections[collection]:
                raise DocumentNotFoundError(
                    f"Document '{doc_id}' not found in collection '{collection}'"
                )

        return await self.set(collection, doc_id, data, merge=True)

    async def batch_set(
        self,
        collection: str,
        documents: List[Tuple[str, Dict[str, Any]]],
        merge: bool = False
    ) -> List[Dict[str, Any]]:
        """
        Set multiple documents in a single batch operation.

        Args:
            collection: Collection name
            documents: List of (doc_id, data) tuples
            merge: If True, merge with existing data

        Returns:
            List of updated documents

        Example:
            >>> db = LocalDB()
            >>> users = await db.batch_set('users', [
            ...     ('user1', {'name': 'Alice'}),
            ...     ('user2', {'name': 'Bob'})
            ... ])
        """
        results = []
        for doc_id, data in documents:
            result = await self.set(collection, doc_id, data, merge=merge)
            results.append(result)
        return results

    async def count(
        self,
        collection: str,
        filters: Optional[Dict[str, Tuple[str, Any]]] = None
    ) -> int:
        """
        Count documents in a collection.

        Args:
            collection: Collection name
            filters: Optional filters to apply

        Returns:
            Number of matching documents

        Example:
            >>> db = LocalDB()
            >>> active_count = await db.count('users', {
            ...     'status': ('==', 'active')
            ... })
        """
        results = await self.query(collection, filters=filters)
        return len(results)

    def clear_collection(self, collection: str) -> None:
        """
        Remove all documents from a collection (synchronous).

        Args:
            collection: Collection name

        Example:
            >>> db = LocalDB()
            >>> db.clear_collection('temp_data')
        """
        if collection in self._collections:
            self._collections[collection] = {}
            self._save_collection(collection)

    def list_collections(self) -> List[str]:
        """
        Get list of all collection names.

        Returns:
            List of collection names

        Example:
            >>> db = LocalDB()
            >>> collections = db.list_collections()
            >>> print(collections)  # ['users', 'messages', 'sessions']
        """
        return list(self._collections.keys())
