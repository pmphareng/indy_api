"""
Indy Wallet Service for secure credential and key management
Aligns with original design using Hyperledger Indy wallets
"""
from typing import Optional, Dict, Any, List
import json
import logging
from datetime import datetime, timezone

try:
    import indy
    from indy import wallet, did, anoncreds
    from indy.error import IndyError
    INDY_AVAILABLE = True
except ImportError:
    INDY_AVAILABLE = False

from .indy_did_service import IndyDIDService
from .couchdb_service import CouchDBService
from ..utils.error_handler import handle_service_errors
from ..utils.exceptions import ValidationError, NotFoundError, CryptographicError


class IndyWalletService:
    def __init__(self):
        self.indy_service = None  # Initialize lazily
        self.db = CouchDBService()
        self.logger = logging.getLogger(__name__)
        
        if not INDY_AVAILABLE:
            self.logger.warning("Indy SDK not available. Some operations will be mocked.")
    
    @handle_service_errors("create_wallet")
    async def create_wallet(self, user_id: str, wallet_key: Optional[str] = None) -> Dict[str, Any]:
        """Create secure Indy wallet for user"""
        wallet_id = f"wallet_{user_id}"
        
        # Create wallet using Indy service
        wallet_handle, used_key = await self.indy_service.create_wallet(wallet_id, wallet_key)
        
        # Store wallet metadata (NOT the key!)
        await self.db.create_database(self.db.dbs["wallets"])
        wallet_metadata = {
            "user_id": user_id,
            "wallet_id": wallet_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "status": "active",
            "type": "indy_wallet"
        }
        
        await self.db.store_document(
            self.db.dbs["wallets"],
            wallet_id,
            wallet_metadata
        )
        
        return {
            "wallet_id": wallet_id,
            "wallet_handle": wallet_handle,
            "wallet_key": used_key,  # Only returned once!
            "created_at": wallet_metadata["created_at"],
            "warning": "Store wallet_key securely - not stored server-side"
        }
    
    @handle_service_errors("open_wallet")
    async def open_wallet(self, wallet_id: str, wallet_key: str) -> int:
        """Open existing Indy wallet"""
        try:
            wallet_config = json.dumps({"id": wallet_id})
            wallet_credentials = json.dumps({"key": wallet_key})
            
            wallet_handle = await wallet.open_wallet(wallet_config, wallet_credentials)
            self.logger.info(f"Opened wallet: {wallet_id}")
            return wallet_handle
            
        except IndyError as e:
            raise CryptographicError(
                message="Failed to open wallet",
                operation="open_wallet",
                details={"wallet_id": wallet_id, "error_code": e.error_code}
            )
    
    @handle_service_errors("close_wallet") 
    async def close_wallet(self, wallet_handle: int):
        """Close Indy wallet"""
        try:
            await wallet.close_wallet(wallet_handle)
            self.logger.info("Wallet closed successfully")
        except IndyError as e:
            self.logger.error(f"Failed to close wallet: {e}")
    
    @handle_service_errors("store_credential")
    async def store_credential(
        self, 
        wallet_handle: int,
        cred_id: str,
        credential: str
    ) -> bool:
        """Store Indy credential in wallet"""
        try:
            await anoncreds.prover_store_credential(
                wallet_handle,
                cred_id,
                None,  # cred_req_metadata
                credential,
                None,  # cred_def_json  
                None   # rev_reg_def_json
            )
            
            self.logger.info(f"Stored credential: {cred_id}")
            return True
            
        except IndyError as e:
            self.logger.error(f"Failed to store credential: {e}")
            return False
    
    @handle_service_errors("get_credentials")
    async def get_credentials(self, wallet_handle: int) -> List[Dict[str, Any]]:
        """Get all credentials from wallet"""
        try:
            credentials_json = await anoncreds.prover_get_credentials(wallet_handle, "{}")
            credentials = json.loads(credentials_json)
            
            self.logger.info(f"Retrieved {len(credentials)} credentials")
            return credentials
            
        except IndyError as e:
            self.logger.error(f"Failed to get credentials: {e}")
            return []
    
    @handle_service_errors("create_proof")
    async def create_proof(
        self,
        wallet_handle: int,
        proof_req: Dict[str, Any],
        requested_credentials: Dict[str, Any]
    ) -> str:
        """Create Indy proof from wallet credentials"""
        try:
            # Get credentials for proof request
            credentials_json = await anoncreds.prover_get_credentials_for_proof_req(
                wallet_handle,
                json.dumps(proof_req)
            )
            
            # Create proof
            proof_json = await anoncreds.prover_create_proof(
                wallet_handle,
                json.dumps(proof_req),
                json.dumps(requested_credentials),
                "master_secret",  # master_secret_id
                "{}"  # schemas_json - would need actual schemas
            )
            
            self.logger.info("Created proof successfully")
            return proof_json
            
        except IndyError as e:
            raise CryptographicError(
                message="Failed to create proof",
                operation="create_proof", 
                details={"error_code": e.error_code}
            )
    
    @handle_service_errors("issue_credential")
    async def issue_credential(
        self,
        issuer_wallet_handle: int,
        issuer_did: str,
        cred_def_id: str,
        cred_values: Dict[str, Any],
        holder_did: str
    ) -> Dict[str, Any]:
        """Issue Indy credential to holder"""
        try:
            # Create credential offer
            cred_offer_json = await anoncreds.issuer_create_credential_offer(
                issuer_wallet_handle,
                cred_def_id
            )
            
            # For demo, we'll create a simplified credential
            # In real implementation, holder would create credential request
            
            # Issue credential directly (simplified for hackathon)
            (credential_json, cred_rev_id, rev_reg_delta_json) = await anoncreds.issuer_create_credential(
                issuer_wallet_handle,
                cred_offer_json,
                "{}",  # cred_req_json - simplified
                json.dumps(cred_values),
                None,  # rev_reg_id
                None   # blob_storage_reader_handle
            )
            
            credential_data = {
                "credential": json.loads(credential_json),
                "cred_def_id": cred_def_id,
                "holder_did": holder_did,
                "issuer_did": issuer_did,
                "issued_at": datetime.now(timezone.utc).isoformat(),
                "status": "issued"
            }
            
            # Store credential metadata in CouchDB
            await self.db.create_database(self.db.dbs["credentials"])
            cred_id = f"cred_{holder_did}_{datetime.now().timestamp()}"
            
            await self.db.store_document(
                self.db.dbs["credentials"],
                cred_id,
                credential_data
            )
            
            self.logger.info(f"Issued credential: {cred_id}")
            
            return {
                "credential_id": cred_id,
                "credential": credential_json,
                "cred_offer": cred_offer_json,
                "issued_at": credential_data["issued_at"]
            }
            
        except IndyError as e:
            raise ValidationError(
                message="Failed to issue credential",
                field="credential_issuance",
                details={"error_code": e.error_code}
            )
    
    @handle_service_errors("get_wallet_metadata")
    async def get_wallet_metadata(self, wallet_id: str) -> Optional[Dict[str, Any]]:
        """Get wallet metadata from CouchDB"""
        await self.db.create_database(self.db.dbs["wallets"])
        return await self.db.get_document(self.db.dbs["wallets"], wallet_id)
    
    @handle_service_errors("delete_wallet")
    async def delete_wallet(self, wallet_id: str, wallet_key: str) -> bool:
        """Delete Indy wallet"""
        try:
            wallet_config = json.dumps({"id": wallet_id})
            wallet_credentials = json.dumps({"key": wallet_key})
            
            await wallet.delete_wallet(wallet_config, wallet_credentials)
            
            # Remove metadata from CouchDB
            await self.db.delete_document(self.db.dbs["wallets"], wallet_id)
            
            self.logger.info(f"Deleted wallet: {wallet_id}")
            return True
            
        except IndyError as e:
            self.logger.error(f"Failed to delete wallet: {e}")
            return False