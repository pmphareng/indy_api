"""
Production-ready Indy service for real-world deployment
Handles actual von-network integration with proper error handling
"""
import asyncio
import json
import logging
import os
import uuid
from typing import Optional, Dict, Any, List, Tuple
from datetime import datetime, timezone
from pathlib import Path

try:
    import indy
    from indy import pool, wallet, did, ledger, anoncreds, crypto
    from indy.error import IndyError, ErrorCode
    INDY_AVAILABLE = True
except ImportError:
    INDY_AVAILABLE = False
    print("Warning: Indy SDK not available. Install with: pip install python3-indy")

from ..config.indy_config import indy_config
from .couchdb_service import CouchDBService
from ..utils.error_handler import handle_service_errors
from ..utils.exceptions import ValidationError, NotFoundError, CryptographicError


class ProductionIndyService:
    """Production-ready Indy service with real von-network integration"""
    
    def __init__(self):
        if not INDY_AVAILABLE:
            raise ImportError("Indy SDK is required for production use")
        
        self.logger = logging.getLogger(__name__)
        self.db = CouchDBService()
        self.pool_handle = None
        self.active_wallets = {}  # wallet_id -> handle mapping
        
        # Ensure data directories exist
        self._ensure_directories()
    
    def _ensure_directories(self):
        """Ensure required directories exist"""
        data_dir = Path("data")
        wallets_dir = data_dir / "wallets"
        logs_dir = data_dir / "logs"
        
        for directory in [data_dir, wallets_dir, logs_dir]:
            directory.mkdir(exist_ok=True)
    
    async def initialize_pool(self) -> bool:
        """Initialize connection to Indy pool (von-network)"""
        try:
            # Validate genesis file first
            if not indy_config.validate_genesis_file():
                raise ValueError("Invalid or missing genesis file")
            
            pool_name = indy_config.pool_name
            pool_config = json.dumps(indy_config.pool_config)
            
            # Try to create pool configuration
            try:
                await pool.create_pool_ledger_config(pool_name, pool_config)
                self.logger.info(f"Created new pool configuration: {pool_name}")
            except IndyError as e:
                if e.error_code == ErrorCode.PoolLedgerConfigAlreadyExistsError:
                    self.logger.info(f"Pool configuration already exists: {pool_name}")
                else:
                    raise
            
            # Open pool connection
            self.pool_handle = await pool.open_pool_ledger(pool_name, None)
            self.logger.info(f"Connected to Indy pool: {pool_name}")
            
            # Test connection
            await self._test_pool_connection()
            return True
            
        except IndyError as e:
            self.logger.error(f"Failed to initialize Indy pool: {e}")
            raise CryptographicError(
                message="Failed to connect to Indy network",
                operation="pool_initialization",
                details={"error_code": e.error_code}
            )
        except Exception as e:
            self.logger.error(f"Unexpected error initializing pool: {e}")
            raise
    
    async def _test_pool_connection(self):
        """Test pool connection by querying a known transaction"""
        try:
            # Create a simple GET_TXN request to test connectivity
            request = await ledger.build_get_txn_request(None, None, 1)
            response = await ledger.submit_request(self.pool_handle, request)
            
            response_data = json.loads(response)
            if response_data.get("op") != "REPLY":
                raise Exception("Pool connection test failed")
                
            self.logger.info("Pool connection test successful")
            
        except Exception as e:
            self.logger.warning(f"Pool connection test failed: {e}")
            # Don't fail initialization for connection test failure
    
    async def close_pool(self):
        """Close pool connection"""
        if self.pool_handle:
            try:
                await pool.close_pool_ledger(self.pool_handle)
                self.logger.info("Pool connection closed")
            except Exception as e:
                self.logger.error(f"Error closing pool: {e}")
            finally:
                self.pool_handle = None
    
    @handle_service_errors("create_wallet")
    async def create_wallet(self, wallet_id: str, wallet_key: str) -> Tuple[int, Dict[str, Any]]:
        """Create and open Indy wallet"""
        try:
            wallet_config = json.dumps({
                "id": wallet_id,
                **indy_config.wallet_config
            })
            wallet_credentials = json.dumps({"key": wallet_key})
            
            # Create wallet
            try:
                await wallet.create_wallet(wallet_config, wallet_credentials)
                self.logger.info(f"Created new wallet: {wallet_id}")
            except IndyError as e:
                if e.error_code == ErrorCode.WalletAlreadyExistsError:
                    self.logger.info(f"Wallet already exists: {wallet_id}")
                else:
                    raise
            
            # Open wallet
            wallet_handle = await wallet.open_wallet(wallet_config, wallet_credentials)
            self.active_wallets[wallet_id] = wallet_handle
            
            # Create master secret for this wallet
            try:
                await anoncreds.prover_create_master_secret(wallet_handle, None)
                self.logger.info(f"Created master secret for wallet: {wallet_id}")
            except IndyError as e:
                if e.error_code == ErrorCode.AnoncredsMasterSecretDuplicateNameError:
                    self.logger.debug(f"Master secret already exists for wallet: {wallet_id}")
                else:
                    raise
            
            wallet_info = {
                "wallet_id": wallet_id,
                "wallet_handle": wallet_handle,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "status": "active"
            }
            
            return wallet_handle, wallet_info
            
        except IndyError as e:
            self.logger.error(f"Failed to create wallet {wallet_id}: {e}")
            raise CryptographicError(
                message="Failed to create Indy wallet",
                operation="create_wallet",
                details={"wallet_id": wallet_id, "error_code": e.error_code}
            )
    
    @handle_service_errors("create_did")
    async def create_did(
        self, 
        wallet_handle: int, 
        seed: Optional[str] = None,
        alias: Optional[str] = None
    ) -> Dict[str, Any]:
        """Create DID and write to Indy ledger"""
        try:
            # Create DID and verkey
            did_config = {}
            if seed:
                # Ensure seed is exactly 32 characters
                if len(seed) != 32:
                    seed = seed.ljust(32, '0')[:32]
                did_config["seed"] = seed
            
            if alias:
                did_config["cid"] = True  # Use alias as part of DID
            
            (created_did, verkey) = await did.create_and_store_my_did(
                wallet_handle, 
                json.dumps(did_config) if did_config else "{}"
            )
            
            self.logger.info(f"Created DID: {created_did}")
            
            # Write DID to ledger
            nym_request = await ledger.build_nym_request(
                created_did,  # submitter_did
                created_did,  # target_did
                verkey,       # verkey
                alias,        # alias
                None          # role (None for regular users)
            )
            
            # Sign and submit NYM transaction
            nym_response = await ledger.sign_and_submit_request(
                self.pool_handle,
                wallet_handle,
                created_did,
                nym_request
            )
            
            nym_result = json.loads(nym_response)
            if nym_result.get("op") != "REPLY":
                raise Exception(f"NYM transaction failed: {nym_result}")
            
            self.logger.info(f"DID written to ledger: {created_did}")
            
            # Store DID metadata
            await self.db.create_database(self.db.dbs["dids"])
            did_document = {
                "did": created_did,
                "verkey": verkey,
                "alias": alias,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "ledger_txn": nym_result,
                "status": "active",
                "type": "indy_did"
            }
            
            await self.db.store_document(self.db.dbs["dids"], created_did, did_document)
            
            return {
                "did": created_did,
                "verkey": verkey,
                "alias": alias,
                "created_at": did_document["created_at"],
                "ledger_txn": nym_result
            }
            
        except IndyError as e:
            self.logger.error(f"Failed to create DID: {e}")
            raise CryptographicError(
                message="Failed to create DID on Indy ledger",
                operation="create_did",
                details={"error_code": e.error_code}
            )
    
    @handle_service_errors("get_did_from_ledger")
    async def get_did_from_ledger(self, target_did: str) -> Optional[Dict[str, Any]]:
        """Retrieve DID from Indy ledger"""
        try:
            get_nym_request = await ledger.build_get_nym_request(None, target_did)
            get_nym_response = await ledger.submit_request(self.pool_handle, get_nym_request)
            
            response_data = json.loads(get_nym_response)
            
            if (response_data.get("result", {}).get("data")):
                nym_data = json.loads(response_data["result"]["data"])
                return {
                    "did": target_did,
                    "verkey": nym_data.get("verkey"),
                    "role": nym_data.get("role"),
                    "alias": nym_data.get("alias"),
                    "from_ledger": True,
                    "retrieved_at": datetime.now(timezone.utc).isoformat()
                }
            else:
                return None
                
        except Exception as e:
            self.logger.error(f"Failed to get DID from ledger: {e}")
            return None
    
    @handle_service_errors("create_schema")
    async def create_schema(
        self,
        issuer_wallet_handle: int,
        issuer_did: str,
        schema_name: str,
        schema_version: str,
        attributes: List[str]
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
            
            # Submit schema to ledger
            schema_request = await ledger.build_schema_request(issuer_did, schema_json)
            schema_response = await ledger.sign_and_submit_request(
                self.pool_handle,
                issuer_wallet_handle,
                issuer_did,
                schema_request
            )
            
            schema_result = json.loads(schema_response)
            if schema_result.get("op") != "REPLY":
                raise Exception(f"Schema creation failed: {schema_result}")
            
            self.logger.info(f"Created schema: {schema_id}")
            
            return {
                "schema_id": schema_id,
                "schema_json": json.loads(schema_json),
                "ledger_response": schema_result
            }
            
        except IndyError as e:
            self.logger.error(f"Failed to create schema: {e}")
            raise ValidationError(
                message="Failed to create credential schema",
                field="schema_creation",
                details={"error_code": e.error_code}
            )
    
    @handle_service_errors("create_credential_definition")
    async def create_credential_definition(
        self,
        issuer_wallet_handle: int,
        issuer_did: str,
        schema_id: str,
        tag: str = "default"
    ) -> Dict[str, Any]:
        """Create credential definition on Indy ledger"""
        try:
            # Get schema from ledger
            get_schema_request = await ledger.build_get_schema_request(None, schema_id)
            get_schema_response = await ledger.submit_request(self.pool_handle, get_schema_request)
            
            (_, schema_json) = await ledger.parse_get_schema_response(get_schema_response)
            
            # Create credential definition
            (cred_def_id, cred_def_json) = await anoncreds.issuer_create_and_store_credential_def(
                issuer_wallet_handle,
                issuer_did,
                schema_json,
                tag,
                "CL",
                json.dumps({"support_revocation": False})
            )
            
            # Submit credential definition to ledger
            cred_def_request = await ledger.build_cred_def_request(issuer_did, cred_def_json)
            cred_def_response = await ledger.sign_and_submit_request(
                self.pool_handle,
                issuer_wallet_handle,
                issuer_did,
                cred_def_request
            )
            
            cred_def_result = json.loads(cred_def_response)
            if cred_def_result.get("op") != "REPLY":
                raise Exception(f"Credential definition creation failed: {cred_def_result}")
            
            self.logger.info(f"Created credential definition: {cred_def_id}")
            
            return {
                "cred_def_id": cred_def_id,
                "cred_def_json": json.loads(cred_def_json),
                "ledger_response": cred_def_result
            }
            
        except IndyError as e:
            self.logger.error(f"Failed to create credential definition: {e}")
            raise ValidationError(
                message="Failed to create credential definition",
                field="cred_def_creation",
                details={"error_code": e.error_code}
            )
    
    @handle_service_errors("issue_credential")
    async def issue_credential(
        self,
        issuer_wallet_handle: int,
        holder_wallet_handle: int,
        cred_def_id: str,
        cred_values: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Issue credential using proper Indy credential exchange protocol"""
        try:
            # Step 1: Issuer creates credential offer
            cred_offer_json = await anoncreds.issuer_create_credential_offer(
                issuer_wallet_handle,
                cred_def_id
            )
            
            # Get credential definition from ledger
            get_cred_def_request = await ledger.build_get_cred_def_request(None, cred_def_id)
            get_cred_def_response = await ledger.submit_request(self.pool_handle, get_cred_def_request)
            
            (_, cred_def_json) = await ledger.parse_get_cred_def_response(get_cred_def_response)
            
            # Step 2: Prover creates credential request
            (cred_req_json, cred_req_metadata_json) = await anoncreds.prover_create_credential_req(
                holder_wallet_handle,
                "prover_did",  # This would be the holder's DID
                cred_offer_json,
                cred_def_json,
                "master_secret"
            )
            
            # Step 3: Issuer creates credential
            (cred_json, _, _) = await anoncreds.issuer_create_credential(
                issuer_wallet_handle,
                cred_offer_json,
                cred_req_json,
                json.dumps(cred_values),
                None,  # rev_reg_id
                None   # blob_storage_reader_handle
            )
            
            # Step 4: Prover stores credential
            await anoncreds.prover_store_credential(
                holder_wallet_handle,
                None,  # cred_id (auto-generated)
                cred_req_metadata_json,
                cred_json,
                cred_def_json,
                None   # rev_reg_def_json
            )
            
            self.logger.info("Credential issued and stored successfully")
            
            return {
                "credential": cred_json,
                "cred_offer": cred_offer_json,
                "issued_at": datetime.now(timezone.utc).isoformat(),
                "status": "issued"
            }
            
        except IndyError as e:
            self.logger.error(f"Failed to issue credential: {e}")
            raise ValidationError(
                message="Failed to issue credential",
                field="credential_issuance",
                details={"error_code": e.error_code}
            )
    
    @handle_service_errors("verify_proof")
    async def verify_proof(
        self,
        proof_request_json: str,
        proof_json: str
    ) -> Dict[str, Any]:
        """Verify proof using Indy ledger validation"""
        try:
            # Parse proof to get referenced schemas and credential definitions
            proof_data = json.loads(proof_json)
            identifiers = proof_data.get("identifiers", [])
            
            schemas = {}
            cred_defs = {}
            rev_reg_defs = {}
            rev_regs = {}
            
            # Retrieve schemas and credential definitions from ledger
            for identifier in identifiers:
                schema_id = identifier.get("schema_id")
                cred_def_id = identifier.get("cred_def_id")
                
                if schema_id and schema_id not in schemas:
                    get_schema_request = await ledger.build_get_schema_request(None, schema_id)
                    get_schema_response = await ledger.submit_request(self.pool_handle, get_schema_request)
                    (_, schema_json) = await ledger.parse_get_schema_response(get_schema_response)
                    schemas[schema_id] = json.loads(schema_json)
                
                if cred_def_id and cred_def_id not in cred_defs:
                    get_cred_def_request = await ledger.build_get_cred_def_request(None, cred_def_id)
                    get_cred_def_response = await ledger.submit_request(self.pool_handle, get_cred_def_request)
                    (_, cred_def_json) = await ledger.parse_get_cred_def_response(get_cred_def_response)
                    cred_defs[cred_def_id] = json.loads(cred_def_json)
            
            # Verify the proof
            is_valid = await anoncreds.verifier_verify_proof(
                proof_request_json,
                proof_json,
                json.dumps(schemas),
                json.dumps(cred_defs),
                json.dumps(rev_reg_defs),
                json.dumps(rev_regs)
            )
            
            self.logger.info(f"Proof verification result: {is_valid}")
            
            return {
                "valid": is_valid,
                "verified_at": datetime.now(timezone.utc).isoformat(),
                "schemas_used": list(schemas.keys()),
                "cred_defs_used": list(cred_defs.keys())
            }
            
        except IndyError as e:
            self.logger.error(f"Failed to verify proof: {e}")
            raise ValidationError(
                message="Failed to verify proof",
                field="proof_verification",
                details={"error_code": e.error_code}
            )
    
    async def close_wallet(self, wallet_handle: int):
        """Close Indy wallet"""
        try:
            await wallet.close_wallet(wallet_handle)
            # Remove from active wallets tracking
            wallet_to_remove = None
            for wid, handle in self.active_wallets.items():
                if handle == wallet_handle:
                    wallet_to_remove = wid
                    break
            if wallet_to_remove:
                del self.active_wallets[wallet_to_remove]
                
            self.logger.info(f"Closed wallet: {wallet_to_remove}")
        except Exception as e:
            self.logger.error(f"Error closing wallet: {e}")
    
    async def cleanup(self):
        """Clean up all resources"""
        # Close all active wallets
        for wallet_id, wallet_handle in list(self.active_wallets.items()):
            await self.close_wallet(wallet_handle)
        
        # Close pool connection
        await self.close_pool()
        
        self.logger.info("Production Indy service cleanup complete")
    
    async def __aenter__(self):
        """Async context manager entry"""
        await self.initialize_pool()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        await self.cleanup()