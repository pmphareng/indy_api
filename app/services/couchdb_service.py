import httpx
from typing import Dict, Any, List, Optional
import json
import logging
import re
from ..config import settings
from ..utils.auth import sanitize_error_message
from ..utils.error_handler import handle_service_errors, validate_input
from ..utils.exceptions import ValidationError, DatabaseError, AuthorizationError


class CouchDBService:
    def __init__(self):
        self.base_url = settings.couchdb_url
        self.username = settings.couchdb_user
        self.password = settings.couchdb_password
        self.database = settings.couchdb_database
        self.logger = logging.getLogger(__name__)
        
        self.dbs = {
            "credentials": f"{self.database}_credentials",
            "dids": f"{self.database}_dids",
            "wallets": f"{self.database}_wallets"
        }
        
        # Validate database names (prevent injection)
        self._validate_db_names()
    
    def _validate_db_names(self) -> None:
        """Validate database names to prevent injection attacks"""
        db_name_pattern = re.compile(r'^[a-z][a-z0-9_$()+/-]*$')
        for _, db_name in self.dbs.items():
            if not db_name_pattern.match(db_name):
                raise ValidationError(
                    message=f"Invalid database name: {db_name}",
                    field="database_name"
                )
    
    def _validate_doc_id(self, doc_id: str) -> bool:
        """Validate document ID to prevent injection"""
        if not doc_id or not isinstance(doc_id, str):
            return False
        # Allow alphanumeric, hyphens, underscores, colons (for DIDs)
        return bool(re.match(r'^[a-zA-Z0-9:_-]+$', doc_id))
    
    def _get_auth(self) -> Optional[tuple]:
        if self.username and self.password:
            return (self.username, self.password)
        return None
    
    def _check_database_access(self, db_name: str):
        """Check if database access is authorized"""
        if db_name not in self.dbs.values():
            raise AuthorizationError(
                message=f"Unauthorized database access: {db_name}",
                resource=db_name
            )

    @handle_service_errors("create_database")
    async def create_database(self, db_name: str) -> bool:
        self._check_database_access(db_name)
            
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.put(
                f"{self.base_url}/{db_name}",
                auth=self._get_auth(),
                headers={"Content-Type": "application/json"}
            )
            success = response.status_code in [201, 412]  # 412 means already exists
            if success:
                self.logger.info(f"Database ready: {db_name}")
            else:
                raise DatabaseError(
                    message="Failed to create database",
                    operation="create_database",
                    details={"status_code": response.status_code}
                )
            return success

    @handle_service_errors("store_document")
    async def store_document(self, db_name: str, doc_id: str, document: Dict[str, Any]) -> bool:
        self._check_database_access(db_name)
        validate_input("document_id", doc_id, self._validate_doc_id)
            
        async with httpx.AsyncClient(timeout=10.0) as client:
            document["_id"] = doc_id
            response = await client.put(
                f"{self.base_url}/{db_name}/{doc_id}",
                json=document,
                auth=self._get_auth(),
                headers={"Content-Type": "application/json"}
            )
            success = response.status_code in [201, 200]
            if success:
                self.logger.debug("Document stored successfully")
            else:
                raise DatabaseError(
                    message="Failed to store document",
                    operation="store_document",
                    details={"status_code": response.status_code}
                )
            return success

    @handle_service_errors("get_document")
    async def get_document(self, db_name: str, doc_id: str) -> Optional[Dict[str, Any]]:
        self._check_database_access(db_name)
        validate_input("document_id", doc_id, self._validate_doc_id)
            
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                f"{self.base_url}/{db_name}/{doc_id}",
                auth=self._get_auth()
            )
            if response.status_code == 200:
                return response.json()
            elif response.status_code == 404:
                return None
            else:
                raise DatabaseError(
                    message="Failed to retrieve document",
                    operation="get_document",
                    details={"status_code": response.status_code}
                )

    @handle_service_errors("get_documents_by_view")
    async def get_documents_by_view(self, db_name: str, view_name: str, key: str) -> List[Dict[str, Any]]:
        self._check_database_access(db_name)
            
        # Validate view name (whitelist approach)
        allowed_views = ['by_did', 'by_wallet_id', 'by_type', 'by_issuer']
        if view_name not in allowed_views:
            raise AuthorizationError(
                message=f"Unauthorized view access: {view_name}",
                resource=view_name
            )
            
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                f"{self.base_url}/{db_name}/_design/default/_view/{view_name}",
                params={"key": json.dumps(key)},
                auth=self._get_auth()
            )
            if response.status_code == 200:
                result = response.json()
                return result.get("rows", [])
            else:
                raise DatabaseError(
                    message="Failed to query view",
                    operation="get_documents_by_view",
                    details={"status_code": response.status_code, "view": view_name}
                )

    @handle_service_errors("delete_document")
    async def delete_document(self, db_name: str, doc_id: str) -> bool:
        self._check_database_access(db_name)
        validate_input("document_id", doc_id, self._validate_doc_id)
            
        async with httpx.AsyncClient(timeout=10.0) as client:
            # Get current document to get _rev
            doc = await self.get_document(db_name, doc_id)
            if not doc:
                return False
            
            response = await client.delete(
                f"{self.base_url}/{db_name}/{doc_id}",
                params={"rev": doc["_rev"]},
                auth=self._get_auth()
            )
            success = response.status_code == 200
            if success:
                self.logger.info("Document deleted successfully")
            else:
                raise DatabaseError(
                    message="Failed to delete document",
                    operation="delete_document",
                    details={"status_code": response.status_code}
                )
            return success

    @handle_service_errors("create_views")
    async def create_views(self) -> bool:
        design_doc = {
            "_id": "_design/default",
            "views": {
                "by_did": {
                    "map": "function(doc) { if(doc.did) { emit(doc.did, doc); } }"
                },
                "by_wallet_id": {
                    "map": "function(doc) { if(doc.wallet_id) { emit(doc.wallet_id, doc); } }"
                },
                "by_type": {
                    "map": "function(doc) { if(doc.type) { emit(doc.type, doc); } }"
                },
                "by_issuer": {
                    "map": "function(doc) { if(doc.issuer_did) { emit(doc.issuer_did, doc); } }"
                }
            }
        }
        
        for db_name in self.dbs.values():
            await self.create_database(db_name)
            success = await self.store_document(db_name, "_design/default", design_doc)
            if not success:
                raise DatabaseError(
                    message="Failed to create views",
                    operation="create_views"
                )
        
        return True