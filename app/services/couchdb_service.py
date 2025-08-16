import httpx
from typing import Dict, Any, List, Optional
import json
import logging
import re
from ..config import settings
from ..utils.auth import sanitize_error_message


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
        for name, db_name in self.dbs.items():
            if not db_name_pattern.match(db_name):
                raise ValueError(f"Invalid database name: {db_name}")
    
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
    
    async def create_database(self, db_name: str) -> bool:
        if db_name not in self.dbs.values():
            self.logger.error(f"Unauthorized database access attempt: {db_name}")
            return False
            
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.put(
                    f"{self.base_url}/{db_name}",
                    auth=self._get_auth(),
                    headers={"Content-Type": "application/json"}
                )
                success = response.status_code in [201, 412]  # 412 means already exists
                if success:
                    self.logger.info(f"Database ready: {db_name}")
                else:
                    self.logger.error(f"Failed to create database: {response.status_code}")
                return success
            except httpx.TimeoutException:
                self.logger.error("Database connection timeout")
                return False
            except Exception as e:
                self.logger.error(f"Database creation error: {sanitize_error_message(e)}")
                return False
    
    async def store_document(self, db_name: str, doc_id: str, document: Dict[str, Any]) -> bool:
        if db_name not in self.dbs.values():
            self.logger.error(f"Unauthorized database access: {db_name}")
            return False
            
        if not self._validate_doc_id(doc_id):
            self.logger.error(f"Invalid document ID format: {doc_id[:50]}...")
            return False
            
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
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
                return success
            except httpx.TimeoutException:
                self.logger.error("Store operation timeout")
                return False
            except Exception as e:
                self.logger.error(f"Document store error: {sanitize_error_message(e)}")
                return False
    
    async def get_document(self, db_name: str, doc_id: str) -> Optional[Dict[str, Any]]:
        if db_name not in self.dbs.values():
            self.logger.error(f"Unauthorized database access: {db_name}")
            return None
            
        if not self._validate_doc_id(doc_id):
            self.logger.error(f"Invalid document ID format: {doc_id[:50]}...")
            return None
            
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.get(
                    f"{self.base_url}/{db_name}/{doc_id}",
                    auth=self._get_auth()
                )
                if response.status_code == 200:
                    return response.json()
                elif response.status_code == 404:
                    return None
                else:
                    self.logger.error(f"Get document failed: {response.status_code}")
                    return None
            except httpx.TimeoutException:
                self.logger.error("Get operation timeout")
                return None
            except Exception as e:
                self.logger.error(f"Document retrieval error: {sanitize_error_message(e)}")
                return None
    
    async def get_documents_by_view(self, db_name: str, view_name: str, key: str) -> List[Dict[str, Any]]:
        if db_name not in self.dbs.values():
            self.logger.error(f"Unauthorized database access: {db_name}")
            return []
            
        # Validate view name (whitelist approach)
        allowed_views = ['by_did', 'by_wallet_id', 'by_type']
        if view_name not in allowed_views:
            self.logger.error(f"Unauthorized view access: {view_name}")
            return []
            
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.get(
                    f"{self.base_url}/{db_name}/_design/default/_view/{view_name}",
                    params={"key": json.dumps(key)},
                    auth=self._get_auth()
                )
                if response.status_code == 200:
                    result = response.json()
                    return result.get("rows", [])
                return []
            except httpx.TimeoutException:
                self.logger.error("View query timeout")
                return []
            except Exception as e:
                self.logger.error(f"View query error: {sanitize_error_message(e)}")
                return []
    
    async def delete_document(self, db_name: str, doc_id: str) -> bool:
        if db_name not in self.dbs.values():
            self.logger.error(f"Unauthorized database access: {db_name}")
            return False
            
        if not self._validate_doc_id(doc_id):
            self.logger.error(f"Invalid document ID format: {doc_id[:50]}...")
            return False
            
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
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
                return success
            except httpx.TimeoutException:
                self.logger.error("Delete operation timeout")
                return False
            except Exception as e:
                self.logger.error(f"Document deletion error: {sanitize_error_message(e)}")
                return False
    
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
                }
            }
        }
        
        for db_name in self.dbs.values():
            await self.create_database(db_name)
            success = await self.store_document(db_name, "_design/default", design_doc)
            if not success:
                return False
        
        return True