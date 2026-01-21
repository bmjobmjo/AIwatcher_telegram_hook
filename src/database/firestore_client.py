"""Firestore client wrapper that matches LocalDB interface."""

import os
from typing import Any, Dict, List, Optional, Tuple, Union
from datetime import datetime
from copy import deepcopy

try:
    from google.cloud import firestore
    from google.cloud.firestore_v1.base_query import FieldFilter
    from google.api_core import exceptions as gcp_exceptions
    FIRESTORE_AVAILABLE = True
except ImportError:
    FIRESTORE_AVAILABLE = False
    firestore = None
    FieldFilter = None
    gcp_exceptions = None


class FirestoreError(Exception):
    """Base exception for Firestore errors."""
    pass


class FirestoreConnectionError(FirestoreError):
    """Exception raised when connection to Firestore fails."""
    pass


class FirestorePermissionError(FirestoreError):
    """Exception raised when permission is denied."""
    pass


class FirestoreQuotaError(FirestoreError):
    """Exception raised when quota is exceeded."""
    pass


class DocumentNotFoundError(FirestoreError):
    """Exception raised when a document is not found."""
    pass


class FirestoreClient:
    """
    Firestore client wrapper that mimics LocalDB interface.

    Provides the same async API as LocalDB for seamless switching between
    local JSON storage and cloud Firestore.
    """

    def __init__(self, project_id: str, credentials_path: Optional[str] = None):
        """
        Initialize Firestore client.

        Args:
            project_id: Google Cloud project ID
            credentials_path: Optional path to service account credentials

        Raises:
            FirestoreError: If Firestore library is not available
            FirestoreConnectionError: If connection fails
        """
        if not FIRESTORE_AVAILABLE:
            raise FirestoreError(
                "google-cloud-firestore is not installed. "
                "Install with: pip install google-cloud-firestore"
            )

        self.project_id = project_id

        # Set credentials if provided
        if credentials_path:
            os.environ['GOOGLE_APPLICATION_CREDENTIALS'] = credentials_path

        # Check for emulator
        self.using_emulator = 'FIRESTORE_EMULATOR_HOST' in os.environ

        try:
            # Initialize Firestore client
            self.db = firestore.Client(project=project_id)

            if self.using_emulator:
                print(f"[INFO] Connected to Firestore Emulator: {os.environ['FIRESTORE_EMULATOR_HOST']}")
            else:
                print(f"[INFO] Connected to Firestore project: {project_id}")

        except Exception as e:
            raise FirestoreConnectionError(f"Failed to connect to Firestore: {e}")

    def _handle_firestore_error(self, e: Exception, operation: str) -> None:
        """
        Handle Firestore-specific errors and raise appropriate exceptions.

        Args:
            e: The caught exception
            operation: Description of the operation that failed

        Raises:
            FirestoreConnectionError: For connection issues
            FirestorePermissionError: For permission issues
            FirestoreQuotaError: For quota exceeded issues
            FirestoreError: For other Firestore errors
        """
        if not gcp_exceptions:
            raise FirestoreError(f"{operation} failed: {e}")

        if isinstance(e, gcp_exceptions.GoogleAPIError):
            if isinstance(e, gcp_exceptions.PermissionDenied):
                raise FirestorePermissionError(f"Permission denied for {operation}: {e}")
            elif isinstance(e, gcp_exceptions.ResourceExhausted):
                raise FirestoreQuotaError(f"Quota exceeded for {operation}: {e}")
            elif isinstance(e, (gcp_exceptions.ServiceUnavailable, gcp_exceptions.DeadlineExceeded)):
                raise FirestoreConnectionError(f"Connection failed for {operation}: {e}")
            else:
                raise FirestoreError(f"{operation} failed: {e}")
        else:
            raise FirestoreError(f"{operation} failed: {e}")

    def _convert_filter_operator(self, operator: str) -> str:
        """
        Convert LocalDB filter operator to Firestore operator.

        Args:
            operator: LocalDB operator (==, >, <, >=, <=, !=, in, array-contains)

        Returns:
            Firestore operator string

        Raises:
            FirestoreError: If operator is not supported
        """
        operator_map = {
            '==': '==',
            '!=': '!=',
            '>': '>',
            '<': '<',
            '>=': '>=',
            '<=': '<=',
            'in': 'in',
            'array-contains': 'array_contains'
        }

        if operator not in operator_map:
            raise FirestoreError(f"Unsupported operator: {operator}")

        return operator_map[operator]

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

        Raises:
            FirestoreError: If operation fails
        """
        try:
            doc_ref = self.db.collection(collection).document(doc_id)
            doc = doc_ref.get()

            if not doc.exists:
                return None

            data = doc.to_dict()
            data['_id'] = doc_id
            return data

        except Exception as e:
            self._handle_firestore_error(e, f"get document {collection}/{doc_id}")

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

        Raises:
            FirestoreError: If operation fails
        """
        try:
            query = self.db.collection(collection)

            # Apply filters
            if filters:
                for field, filter_spec in filters.items():
                    if isinstance(filter_spec, tuple) and len(filter_spec) == 2:
                        operator, value = filter_spec
                        fs_operator = self._convert_filter_operator(operator)

                        # Use FieldFilter for proper filtering
                        query = query.where(
                            filter=FieldFilter(field, fs_operator, value)
                        )
                    else:
                        raise FirestoreError(
                            f"Invalid filter format for field '{field}'. "
                            f"Expected (operator, value), got {filter_spec}"
                        )

            # Apply ordering
            if order_by:
                direction = firestore.Query.DESCENDING if descending else firestore.Query.ASCENDING
                query = query.order_by(order_by, direction=direction)

            # Apply limit
            if limit is not None and limit > 0:
                query = query.limit(limit)

            # Execute query
            docs = query.stream()

            results = []
            for doc in docs:
                data = doc.to_dict()
                data['_id'] = doc.id
                results.append(data)

            return results

        except Exception as e:
            self._handle_firestore_error(e, f"query collection {collection}")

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
            FirestoreError: If operation fails
        """
        try:
            doc_ref = self.db.collection(collection).document(doc_id)

            # Remove _id if present in data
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
            now = datetime.utcnow()

            # Check if document exists
            doc = doc_ref.get()
            if not doc.exists:
                save_data['_created_at'] = now

            save_data['_updated_at'] = now

            # Set document with merge option
            doc_ref.set(save_data, merge=merge)

            # Retrieve and return the updated document
            updated_doc = doc_ref.get()
            result = updated_doc.to_dict()
            result['_id'] = doc_id

            return result

        except Exception as e:
            self._handle_firestore_error(e, f"set document {collection}/{doc_id}")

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

        Raises:
            FirestoreError: If operation fails
        """
        try:
            doc_ref = self.db.collection(collection).document(doc_id)

            # Check if document exists
            doc = doc_ref.get()
            if not doc.exists:
                return False

            # Delete document
            doc_ref.delete()
            return True

        except Exception as e:
            self._handle_firestore_error(e, f"delete document {collection}/{doc_id}")

    async def collection(self, name: str) -> List[Dict[str, Any]]:
        """
        Get all documents in a collection.

        Args:
            name: Collection name

        Returns:
            List of all documents in collection, each with '_id' field

        Raises:
            FirestoreError: If operation fails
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
            FirestoreError: If operation fails
        """
        try:
            doc_ref = self.db.collection(collection).document(doc_id)

            # Check if document exists
            doc = doc_ref.get()
            if not doc.exists:
                raise DocumentNotFoundError(
                    f"Document '{doc_id}' not found in collection '{collection}'"
                )

            return await self.set(collection, doc_id, data, merge=True)

        except DocumentNotFoundError:
            raise
        except Exception as e:
            self._handle_firestore_error(e, f"update document {collection}/{doc_id}")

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

        Raises:
            FirestoreError: If operation fails
        """
        try:
            batch = self.db.batch()
            doc_refs = []

            now = datetime.utcnow()

            for doc_id, data in documents:
                doc_ref = self.db.collection(collection).document(doc_id)
                doc_refs.append(doc_ref)

                save_data = deepcopy(data)
                save_data.pop('_id', None)

                # Check if document exists
                doc = doc_ref.get()
                if not doc.exists:
                    save_data['_created_at'] = now

                save_data['_updated_at'] = now

                if merge:
                    batch.set(doc_ref, save_data, merge=True)
                else:
                    batch.set(doc_ref, save_data)

            # Commit batch
            batch.commit()

            # Retrieve updated documents
            results = []
            for doc_ref in doc_refs:
                doc = doc_ref.get()
                data = doc.to_dict()
                data['_id'] = doc.id
                results.append(data)

            return results

        except Exception as e:
            self._handle_firestore_error(e, f"batch set in collection {collection}")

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

        Raises:
            FirestoreError: If operation fails
        """
        results = await self.query(collection, filters=filters)
        return len(results)

    def clear_collection(self, collection: str, batch_size: int = 100) -> None:
        """
        Remove all documents from a collection (synchronous).

        Args:
            collection: Collection name
            batch_size: Number of documents to delete per batch

        Raises:
            FirestoreError: If operation fails
        """
        try:
            col_ref = self.db.collection(collection)
            docs = col_ref.limit(batch_size).stream()

            deleted = 0
            for doc in docs:
                doc.reference.delete()
                deleted += 1

            if deleted >= batch_size:
                # Recursively delete remaining documents
                self.clear_collection(collection, batch_size)

        except Exception as e:
            self._handle_firestore_error(e, f"clear collection {collection}")

    def list_collections(self) -> List[str]:
        """
        Get list of all collection names.

        Note: Firestore doesn't provide a direct way to list all collections.
        This returns collections that are currently referenced.

        Returns:
            List of collection names

        Raises:
            FirestoreError: If operation fails
        """
        try:
            collections = self.db.collections()
            return [col.id for col in collections]

        except Exception as e:
            self._handle_firestore_error(e, "list collections")
