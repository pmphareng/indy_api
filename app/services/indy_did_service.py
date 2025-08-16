"""
Indy DID Service for Hyperledger Indy integration
Replaces the current DID service with proper Indy ledger operations
"""
from typing import Optional, Dict, Any, Tuple
import json
import logging
from datetime import datetime, timezone

try:
    import indy
    from indy import pool, wallet, did, ledger, anoncreds
    from indy.error import IndyError
    INDY_AVAILABLE = True
except ImportError:
    INDY_AVAILABLE = False
    print("Warning: Indy SDK not installed. Install with: pip install python3-indy")

from .couchdb_service import CouchDBService
from ..utils.error_handler import handle_service_errors
from ..utils.exceptions import ValidationError, NotFoundError, CryptographicError


class IndyDIDService:
    def __init__(self):
        self.db = CouchDBService()
        self.logger = logging.getLogger(__name__)
        self.pool_handle = None
        self.pool_name = "chainverify_pool"
        self.genesis_file_path = "../von-network/genesis"
        
        if not INDY_AVAILABLE:
            raise ImportError("Indy SDK is required. Run: pip install python3-indy")
    
    async def initialize_pool(self):
        """Initialize connection to Indy pool (von-network)"""
        try:
            # Create pool configuration
            pool_config = {
                "genesis_txn": self.genesis_file_path
            }
            
            # Create and open pool
            await pool.create_pool_ledger_config(
                self.pool_name, 
                json.dumps(pool_config)
            )
            
            self.pool_handle = await pool.open_pool_ledger(self.pool_name, None)
            self.logger.info("Connected to Indy pool successfully")
            
        except IndyError as e:
            if e.error_code == 306:  # Pool already exists
                self.pool_handle = await pool.open_pool_ledger(self.pool_name, None)
            else:
                self.logger.error(f"Failed to initialize pool: {e}")
                raise
    
    async def close_pool(self):
        """Close pool connection"""
        if self.pool_handle:
            await pool.close_pool_ledger(self.pool_handle)
            self.pool_handle = None
    
    @handle_service_errors("create_indy_wallet")
    async def create_wallet(self, wallet_id: str, wallet_key: str = None) -> Tuple[int, str]:
        """Create and open Indy wallet"""
        if not wallet_key:
            wallet_key = "default_key_123"  # In production, use secure key generation
            
        wallet_config = json.dumps({"id": wallet_id})
        wallet_credentials = json.dumps({"key": wallet_key})
        
        try:
            # Create wallet
            await wallet.create_wallet(wallet_config, wallet_credentials)
            
            # Open wallet  
            wallet_handle = await wallet.open_wallet(wallet_config, wallet_credentials)
            
            self.logger.info(f"Created and opened wallet: {wallet_id}")
            return wallet_handle, wallet_key
            
        except IndyError as e:
            if e.error_code == 203:  # Wallet already exists
                wallet_handle = await wallet.open_wallet(wallet_config, wallet_credentials)
                return wallet_handle, wallet_key
            else:
                raise CryptographicError(
                    message="Failed to create Indy wallet",
                    operation="create_wallet",
                    details={"wallet_id": wallet_id}
                )
    
    @handle_service_errors("create_indy_did")
    async def create_did(self, wallet_handle: int, seed: Optional[str] = None) -> Dict[str, Any]:
        """Create DID using Indy SDK and write to ledger"""
        try:
            # Create DID and verkey
            did_info = {}
            if seed:
                did_info["seed"] = seed
                
            (created_did, verkey) = await did.create_and_store_my_did(
                wallet_handle, 
                json.dumps(did_info)
            )
            
            # Create NYM transaction to write DID to ledger
            nym_request = await ledger.build_nym_request(
                created_did,  # submitter_did
                created_did,  # target_did  
                verkey,       # verkey
                None,         # alias
                "TRUSTEE"     # role
            )
            
            # Sign and submit to ledger
            nym_response = await ledger.sign_and_submit_request(
                self.pool_handle,
                wallet_handle, 
                created_did,
                nym_request
            )
            
            # Store DID metadata in CouchDB for quick access
            await self.db.create_database(self.db.dbs["dids"])
            did_document = {
                "did": created_did,
                "verkey": verkey,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "ledger_response": json.loads(nym_response),
                "type": "indy_did_document"
            }
            
            await self.db.store_document(
                self.db.dbs["dids"],
                created_did,
                did_document
            )
            
            self.logger.info(f"Created Indy DID: {created_did}")
            
            return {
                "did": created_did,
                "verkey": verkey,
                "created_at": did_document["created_at"],
                "ledger_txn": json.loads(nym_response)
            }
            
        except IndyError as e:
            raise CryptographicError(
                message="Failed to create Indy DID",
                operation="create_did",
                details={"indy_error_code": e.error_code}
            )
    
    @handle_service_errors("get_did_from_ledger") 
    async def get_did_from_ledger(self, target_did: str) -> Optional[Dict[str, Any]]:
        """Retrieve DID document from Indy ledger"""
        try:
            # Build GET_NYM request
            get_nym_request = await ledger.build_get_nym_request(
                None,  # submitter_did (can be None for read)
                target_did
            )
            
            # Submit request to ledger
            get_nym_response = await ledger.submit_request(
                self.pool_handle,
                get_nym_request
            )
            
            response_data = json.loads(get_nym_response)
            
            if response_data["result"]["data"]:
                nym_data = json.loads(response_data["result"]["data"])
                return {
                    "did": target_did,
                    "verkey": nym_data.get("verkey"),
                    "role": nym_data.get("role"),
                    "from_ledger": True
                }
            else:
                return None
                
        except IndyError as e:
            self.logger.error(f"Failed to get DID from ledger: {e}")
            return None
    
    @handle_service_errors("verify_did_signature")
    async def verify_signature(self, did_info: str, signature: str, message: str) -> bool:
        """Verify signature using Indy DID's verkey"""
        try:
            # Get verkey from DID document
            did_doc = await self.get_did_from_ledger(did_info)
            if not did_doc:
                return False
                
            verkey = did_doc["verkey"]
            
            # Verify signature using Indy crypto
            valid = await did.verify_signature(
                verkey,
                message.encode(),
                signature.encode()
            )
            
            return valid
            
        except IndyError as e:
            self.logger.error(f"Signature verification failed: {e}")
            return False
    
    @handle_service_errors("create_schema")
    async def create_schema(
        self, 
        wallet_handle: int, 
        issuer_did: str,
        schema_name: str, 
        schema_version: str,
        attributes: list
    ) -> Dict[str, Any]:
        """Create credential schema on Indy ledger"""
        try:
            # Create schema
            (schema_id, schema_json) = await anoncreds.issuer_create_schema(
                issuer_did,
                schema_name, 
                schema_version,
                json.dumps(attributes)
            )
            
            # Build schema request
            schema_request = await ledger.build_schema_request(
                issuer_did,
                schema_json
            )
            
            # Submit to ledger
            schema_response = await ledger.sign_and_submit_request(
                self.pool_handle,
                wallet_handle,
                issuer_did, 
                schema_request
            )
            
            self.logger.info(f"Created schema: {schema_id}")
            
            return {
                "schema_id": schema_id,
                "schema_json": json.loads(schema_json),
                "ledger_response": json.loads(schema_response)
            }
            
        except IndyError as e:
            raise ValidationError(
                message="Failed to create schema",
                field="schema_creation",
                details={"indy_error": str(e)}
            )
    
    @handle_service_errors("create_credential_definition")
    async def create_credential_definition(
        self,
        wallet_handle: int,
        issuer_did: str, 
        schema_id: str,
        tag: str = "default"
    ) -> Dict[str, Any]:
        """Create credential definition on ledger"""
        try:
            # Get schema from ledger first
            get_schema_request = await ledger.build_get_schema_request(None, schema_id)
            get_schema_response = await ledger.submit_request(self.pool_handle, get_schema_request)
            
            (received_schema_id, schema_json) = await ledger.parse_get_schema_response(get_schema_response)
            
            # Create credential definition
            (cred_def_id, cred_def_json) = await anoncreds.issuer_create_and_store_credential_def(
                wallet_handle,
                issuer_did,
                schema_json,
                tag,
                "CL",  # signature_type
                json.dumps({"support_revocation": False})
            )
            
            # Submit credential definition to ledger
            cred_def_request = await ledger.build_cred_def_request(issuer_did, cred_def_json)
            cred_def_response = await ledger.sign_and_submit_request(
                self.pool_handle,
                wallet_handle,
                issuer_did,
                cred_def_request
            )
            
            self.logger.info(f"Created credential definition: {cred_def_id}")
            
            return {
                "cred_def_id": cred_def_id, 
                "cred_def_json": json.loads(cred_def_json),
                "ledger_response": json.loads(cred_def_response)
            }
            
        except IndyError as e:
            raise ValidationError(
                message="Failed to create credential definition",
                field="cred_def_creation", 
                details={"indy_error": str(e)}
            )

    async def __aenter__(self):
        """Async context manager entry"""
        await self.initialize_pool()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        await self.close_pool()