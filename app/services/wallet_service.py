import httpx
from typing import Dict, Any, Optional, List
import logging
from datetime import datetime, timezone

from .couchdb_service import CouchDBService
from ..config import settings
from ..utils.auth import DIDAuthenticator, validate_wallet_name, validate_wallet_key, sanitize_error_message
from ..utils.error_handler import (
    handle_service_errors, 
    validate_input, 
    check_authentication,
    handle_not_found_error,
    handle_authentication_error
)
from ..utils.exceptions import NotFoundError, AuthenticationError, ExternalServiceError


class WalletService:
    def __init__(self):
        self.von_network_url = settings.von_network_url
        self.db = CouchDBService()
        self.did_auth = DIDAuthenticator()
        self.logger = logging.getLogger(__name__)

    @handle_service_errors("store_wallet_did_mapping")
    async def _store_wallet_did_mapping(self, wallet_id: str, did: str, wallet_name: str) -> bool:
        """Store wallet-DID relationship in database"""
        await self.db.create_database(self.db.dbs["wallets"])
        wallet_doc = {
            "wallet_id": wallet_id,
            "did": did,
            "wallet_name": wallet_name,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "status": "active",
            "type": "wallet_mapping"
        }
        
        success = await self.db.store_document(
            self.db.dbs["wallets"],
            wallet_id,
            wallet_doc
        )
        
        if success:
            self.logger.info("Wallet-DID mapping stored successfully")
        else:
            raise Exception("Failed to store wallet-DID mapping")
        
        return success

    @handle_service_errors("get_wallet_did_mapping") 
    async def _get_wallet_did_mapping(self, wallet_id: str) -> Optional[Dict[str, Any]]:
        """Get wallet-DID relationship from database"""
        await self.db.create_database(self.db.dbs["wallets"])
        mapping = await self.db.get_document(self.db.dbs["wallets"], wallet_id)
        if not mapping:
            raise NotFoundError(message="Wallet mapping not found", resource_type="wallet", resource_id=wallet_id)
        return mapping

    @handle_service_errors("create_wallet")
    async def create_wallet(self, wallet_name: str, wallet_key: str, did: str, signature: str, message: str) -> Dict[str, Any]:
        """Create wallet with DID verification"""
        # Input validation using helpers
        validate_input("wallet_name", wallet_name, validate_wallet_name)
        validate_input("wallet_key", wallet_key, validate_wallet_key)
        
        # Authenticate DID using helper
        auth_result = await self.did_auth.authenticate_did(did, signature, message)
        check_authentication(auth_result, did)
        
        # Create wallet via Von Network
        async with httpx.AsyncClient(timeout=30.0) as client:
            payload = {
                "wallet_name": wallet_name,
                "wallet_key": wallet_key,
                "did": did
            }
            response = await client.post(
                f"{self.von_network_url}/wallet/create",
                json=payload,
                headers={"Content-Type": "application/json"}
            )
            
            if response.status_code not in [200, 201]:
                raise ExternalServiceError(
                    message="Wallet creation failed on Von Network",
                    service="von_network",
                    status_code=response.status_code
                )
            
            wallet_response = response.json()
            wallet_id = wallet_response.get("wallet_id") or wallet_response.get("id")
            
            if not wallet_id:
                raise ValueError("No wallet ID returned from Von Network")
            
            # Store wallet-DID mapping
            await self._store_wallet_did_mapping(wallet_id, did, wallet_name)
            
            self.logger.info("Wallet created successfully with DID verification")
            
            return {
                "wallet_id": wallet_id,
                "wallet_name": wallet_name,
                "did": did,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "status": "active"
            }

    @handle_service_errors("get_wallet")
    async def get_wallet(self, wallet_id: str, did: str, signature: str, message: str) -> Dict[str, Any]:
        """Get wallet with DID authorization"""
        # Validate inputs
        if not wallet_id or not isinstance(wallet_id, str):
            raise ValueError("Invalid wallet ID")
        
        # Get wallet-DID mapping
        mapping = await self._get_wallet_did_mapping(wallet_id)
        
        # Verify requesting DID owns this wallet
        if mapping["did"] != did:
            self.logger.warning("Unauthorized wallet access attempt")
            raise AuthenticationError(
                message="Access denied: DID mismatch",
                did=did,
                details={"wallet_did": mapping["did"]}
            )
        
        # Verify DID ownership
        auth_result = await self.did_auth.authenticate_did(did, signature, message)
        check_authentication(auth_result, did)
        
        # Get wallet from Von Network
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(
                f"{self.von_network_url}/wallet/{wallet_id}",
                headers={"Content-Type": "application/json"}
            )
            
            if response.status_code == 404:
                raise NotFoundError(
                    message="Wallet not found on Von Network",
                    resource_type="wallet",
                    resource_id=wallet_id
                )
            elif response.status_code != 200:
                raise ExternalServiceError(
                    message="Failed to retrieve wallet from Von Network",
                    service="von_network",
                    status_code=response.status_code
                )
            
            wallet_data = response.json()
            
            # Add DID information to response
            wallet_data.update({
                "did": mapping["did"],
                "wallet_name": mapping["wallet_name"],
                "created_at": mapping["created_at"]
            })
            
            self.logger.info("Wallet retrieved successfully")
            return wallet_data

    @handle_service_errors("delete_wallet")
    async def delete_wallet(self, wallet_id: str, did: str, signature: str, message: str) -> Dict[str, Any]:
        """Delete wallet with DID authorization"""
        # Validate inputs
        if not wallet_id or not isinstance(wallet_id, str):
            raise ValueError("Invalid wallet ID")
        
        # Get wallet-DID mapping
        mapping = await self._get_wallet_did_mapping(wallet_id)
        
        # Verify requesting DID owns this wallet
        if mapping["did"] != did:
            self.logger.warning("Unauthorized wallet deletion attempt")
            raise AuthenticationError(
                message="Access denied: DID mismatch", 
                did=did,
                details={"wallet_did": mapping["did"]}
            )
        
        # Verify DID ownership
        auth_result = await self.did_auth.authenticate_did(did, signature, message)
        check_authentication(auth_result, did)
        
        # Delete wallet from Von Network
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.delete(
                f"{self.von_network_url}/wallet/{wallet_id}",
                headers={"Content-Type": "application/json"}
            )
            
            if response.status_code not in [200, 404]:
                raise ExternalServiceError(
                    message="Failed to delete wallet from Von Network",
                    service="von_network", 
                    status_code=response.status_code
                )
        
        # Remove wallet-DID mapping
        mapping_deleted = await self.db.delete_document(self.db.dbs["wallets"], wallet_id)
        if not mapping_deleted:
            self.logger.warning("Failed to delete wallet-DID mapping")
        
        self.logger.info("Wallet deleted successfully")
        
        return {
            "wallet_id": wallet_id,
            "status": "deleted",
            "deleted_at": datetime.now(timezone.utc).isoformat()
        }

    @handle_service_errors("list_wallets")
    async def list_wallets(self, did: str, signature: str, message: str) -> Dict[str, Any]:
        """List wallets owned by DID"""
        # Authenticate DID
        auth_result = await self.did_auth.authenticate_did(did, signature, message)
        check_authentication(auth_result, did)
        
        # Get all wallets owned by this DID from database
        await self.db.create_database(self.db.dbs["wallets"])
        wallet_docs = await self.db.get_documents_by_view(
            self.db.dbs["wallets"],
            "by_did",
            did
        )
        
        wallets = []
        for doc in wallet_docs:
            if doc.get("value", {}).get("status") == "active":
                wallet_data = doc["value"]
                wallets.append({
                    "wallet_id": wallet_data["wallet_id"],
                    "wallet_name": wallet_data["wallet_name"],
                    "did": wallet_data["did"],
                    "created_at": wallet_data["created_at"],
                    "status": wallet_data["status"]
                })
        
        self.logger.info(f"Retrieved {len(wallets)} wallets")
        
        return {
            "wallets": wallets,
            "count": len(wallets),
            "did": did
        }

    @handle_service_errors("get_wallets_by_did")
    async def get_wallets_by_did(self, did: str) -> List[Dict[str, Any]]:
        """Internal method to get wallets by DID (no signature required)"""
        await self.db.create_database(self.db.dbs["wallets"])
        wallet_docs = await self.db.get_documents_by_view(
            self.db.dbs["wallets"],
            "by_did",
            did
        )
        
        return [doc["value"] for doc in wallet_docs if doc.get("value", {}).get("status") == "active"]