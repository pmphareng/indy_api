import httpx
from typing import Dict, Any, Optional, List
import logging
import re
from datetime import datetime, timezone

from .couchdb_service import CouchDBService
from ..config import settings
from ..utils.auth import DIDAuthenticator, validate_wallet_name, validate_wallet_key, sanitize_error_message

class WalletService:
    def __init__(self):
        self.von_network_url = settings.von_network_url
        self.db = CouchDBService()
        self.did_auth = DIDAuthenticator()
        self.logger = logging.getLogger(__name__)
    
    
    async def _store_wallet_did_mapping(self, wallet_id: str, did: str, wallet_name: str) -> bool:
        """Store wallet-DID relationship in database"""
        try:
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
                self.logger.error("Failed to store wallet-DID mapping")
                
            return success
        except Exception as e:
            self.logger.error(f"Error storing wallet-DID mapping: {str(e)}")
            return False
    
    async def _get_wallet_did_mapping(self, wallet_id: str) -> Optional[Dict[str, Any]]:
        """Get wallet-DID relationship from database"""
        try:
            await self.db.create_database(self.db.dbs["wallets"])
            mapping = await self.db.get_document(self.db.dbs["wallets"], wallet_id)
            return mapping
        except Exception as e:
            self.logger.error(f"Error retrieving wallet-DID mapping: {str(e)}")
            return None
    
    async def create_wallet(self, wallet_name: str, wallet_key: str, did: str, signature: str, message: str) -> Dict[str, Any]:
        """Create wallet with DID verification"""
        try:
            # Input validation
            if not validate_wallet_name(wallet_name):
                raise ValueError("Invalid wallet name format")
            
            if not validate_wallet_key(wallet_key):
                raise ValueError("Wallet key must be at least 8 characters with letters and numbers")
            
            # Authenticate DID (includes format validation, existence check, and ownership verification)
            auth_result = await self.did_auth.authenticate_did(did, signature, message)
            if not auth_result["authenticated"]:
                raise ValueError(f"Authentication failed: {auth_result.get('error', 'Unknown error')}")
            
            # Create wallet via Von Network
            async with httpx.AsyncClient(timeout=30.0) as client:
                payload = {
                    "wallet_name": wallet_name,
                    "wallet_key": wallet_key,
                    "did": did  # Include DID in wallet creation
                }
                response = await client.post(
                    f"{self.von_network_url}/wallet/create",
                    json=payload,
                    headers={"Content-Type": "application/json"}
                )
                
                if response.status_code not in [200, 201]:
                    self.logger.error(f"Wallet creation failed: {response.status_code}")
                    raise Exception("Wallet creation failed")
                
                wallet_response = response.json()
                wallet_id = wallet_response.get("wallet_id") or wallet_response.get("id")
                
                if not wallet_id:
                    raise Exception("No wallet ID returned from Von Network")
                
                # Store wallet-DID mapping
                mapping_success = await self._store_wallet_did_mapping(wallet_id, did, wallet_name)
                if not mapping_success:
                    # Attempt to rollback wallet creation
                    try:
                        await self.delete_wallet(wallet_id, did, signature, message)
                    except:
                        pass
                    raise Exception("Failed to store wallet-DID mapping")
                
                self.logger.info("Wallet created successfully with DID verification")
                
                return {
                    "wallet_id": wallet_id,
                    "wallet_name": wallet_name,
                    "did": did,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "status": "active"
                }
                
        except ValueError as e:
            self.logger.warning(f"Wallet creation validation error: {str(e)}")
            raise
        except httpx.TimeoutException:
            self.logger.error("Wallet creation timeout")
            raise Exception("Wallet creation request timed out")
        except Exception as e:
            self.logger.error(f"Wallet creation error: {str(e)}")
            raise Exception("Wallet creation failed")

    async def get_wallet(self, wallet_id: str, did: str, signature: str, message: str) -> Dict[str, Any]:
        """Get wallet with DID authorization"""
        try:
            # Validate inputs
            if not wallet_id or not isinstance(wallet_id, str):
                raise ValueError("Invalid wallet ID")
            
            # Get wallet-DID mapping
            mapping = await self._get_wallet_did_mapping(wallet_id)
            if not mapping:
                raise ValueError("Wallet not found or access denied")
            
            # Verify requesting DID owns this wallet
            if mapping["did"] != did:
                self.logger.warning(f"Unauthorized wallet access attempt")
                raise ValueError("Access denied: DID mismatch")
            
            # Verify DID ownership
            is_valid_owner = await self._verify_did_ownership(did, signature, message)
            if not is_valid_owner:
                raise ValueError("DID ownership verification failed")
            
            # Get wallet from Von Network
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.get(
                    f"{self.von_network_url}/wallet/{wallet_id}",
                    headers={"Content-Type": "application/json"}
                )
                
                if response.status_code == 404:
                    raise ValueError("Wallet not found")
                elif response.status_code != 200:
                    self.logger.error(f"Von Network error: {response.status_code}")
                    raise Exception("Failed to retrieve wallet")
                
                wallet_data = response.json()
                
                # Add DID information to response
                wallet_data.update({
                    "did": mapping["did"],
                    "wallet_name": mapping["wallet_name"],
                    "created_at": mapping["created_at"]
                })
                
                self.logger.info("Wallet retrieved successfully")
                return wallet_data
                
        except ValueError as e:
            self.logger.warning(f"Wallet retrieval validation error: {str(e)}")
            raise
        except httpx.TimeoutException:
            self.logger.error("Wallet retrieval timeout")
            raise Exception("Wallet retrieval request timed out")
        except Exception as e:
            self.logger.error(f"Wallet retrieval error: {str(e)}")
            raise Exception("Failed to retrieve wallet")

    async def delete_wallet(self, wallet_id: str, did: str, signature: str, message: str) -> Dict[str, Any]:
        """Delete wallet with DID authorization"""
        try:
            # Validate inputs
            if not wallet_id or not isinstance(wallet_id, str):
                raise ValueError("Invalid wallet ID")
            
            # Get wallet-DID mapping
            mapping = await self._get_wallet_did_mapping(wallet_id)
            if not mapping:
                raise ValueError("Wallet not found or access denied")
            
            # Verify requesting DID owns this wallet
            if mapping["did"] != did:
                self.logger.warning(f"Unauthorized wallet deletion attempt")
                raise ValueError("Access denied: DID mismatch")
            
            # Verify DID ownership
            is_valid_owner = await self._verify_did_ownership(did, signature, message)
            if not is_valid_owner:
                raise ValueError("DID ownership verification failed")
            
            # Delete wallet from Von Network
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.delete(
                    f"{self.von_network_url}/wallet/{wallet_id}",
                    headers={"Content-Type": "application/json"}
                )
                
                if response.status_code == 404:
                    # Wallet already deleted, clean up mapping
                    pass
                elif response.status_code != 200:
                    self.logger.error(f"Von Network deletion error: {response.status_code}")
                    raise Exception("Failed to delete wallet from Von Network")
            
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
            
        except ValueError as e:
            self.logger.warning(f"Wallet deletion validation error: {str(e)}")
            raise
        except httpx.TimeoutException:
            self.logger.error("Wallet deletion timeout")
            raise Exception("Wallet deletion request timed out")
        except Exception as e:
            self.logger.error(f"Wallet deletion error: {str(e)}")
            raise Exception("Failed to delete wallet")

    async def list_wallets(self, did: str, signature: str, message: str) -> Dict[str, Any]:
        """List wallets owned by DID"""
        try:
            # Authenticate DID
            auth_result = await self.did_auth.authenticate_did(did, signature, message)
            if not auth_result["authenticated"]:
                raise ValueError(f"Authentication failed: {auth_result.get('error', 'Unknown error')}")
            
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
            
        except ValueError as e:
            self.logger.warning(f"Wallet listing validation error: {sanitize_error_message(e)}")
            raise
        except Exception as e:
            self.logger.error(f"Wallet listing error: {sanitize_error_message(e)}")
            raise Exception("Failed to list wallets")
    
    async def get_wallets_by_did(self, did: str) -> List[Dict[str, Any]]:
        """Internal method to get wallets by DID (no signature required)"""
        try:
            await self.db.create_database(self.db.dbs["wallets"])
            wallet_docs = await self.db.get_documents_by_view(
                self.db.dbs["wallets"],
                "by_did",
                did
            )
            
            return [doc["value"] for doc in wallet_docs if doc.get("value", {}).get("status") == "active"]
            
        except Exception as e:
            self.logger.error(f"Error getting wallets by DID: {sanitize_error_message(e)}")
            return []