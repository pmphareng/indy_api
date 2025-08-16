from typing import Optional, Dict, Any, List
import uuid
import logging
from datetime import datetime, timezone
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.primitives.serialization import Encoding, PrivateFormat, PublicFormat, NoEncryption
import base58
import secrets
from .couchdb_service import CouchDBService
from ..utils.auth import sanitize_error_message


class DIDService:
    def __init__(self):
        self.db = CouchDBService()
        self.logger = logging.getLogger(__name__)
        
    def _validate_did_format(self, did: str) -> bool:
        """Validate DID format according to W3C DID specification"""
        if not did or not isinstance(did, str):
            return False
        
        # Basic DID format: did:method:method-specific-id
        parts = did.split(':')
        if len(parts) < 3 or parts[0] != 'did':
            return False
            
        return True
    
    def _generate_did_key(self, seed: Optional[str] = None) -> Dict[str, str]:
        """Generate Ed25519 DID key pair with proper cryptography"""
        if seed:
            # Generate deterministic key from seed using HKDF
            digest = hashes.Hash(hashes.SHA256())
            digest.update(seed.encode())
            key_material = digest.finalize()
            private_key = ed25519.Ed25519PrivateKey.from_private_bytes(key_material[:32])
        else:
            # Generate random key pair
            private_key = ed25519.Ed25519PrivateKey.generate()
        
        public_key = private_key.public_key()
        
        # Serialize keys
        private_bytes = private_key.private_bytes(
            encoding=Encoding.Raw,
            format=PrivateFormat.Raw,
            encryption_algorithm=NoEncryption()
        )
        
        public_bytes = public_key.public_bytes(
            encoding=Encoding.Raw,
            format=PublicFormat.Raw
        )
        
        # Encode in base58
        public_key_b58 = base58.b58encode(public_bytes).decode()
        private_key_b58 = base58.b58encode(private_bytes).decode()
        
        # Generate did:key identifier according to spec
        # Multicodec prefix for Ed25519: 0xed01
        multicodec_public_key = b'\xed\x01' + public_bytes
        did_identifier = f"did:key:z{base58.b58encode(multicodec_public_key).decode()}"
        
        return {
            "did": did_identifier,
            "public_key": public_key_b58,
            "private_key": private_key_b58,
            "key_type": "Ed25519"
        }

    async def create_did(self, seed: Optional[str] = None, alias: Optional[str] = None) -> Dict[str, Any]:
        """Generate DID and keypair"""
        try:
            if not seed:
                seed = secrets.token_hex(32)
            
            if not alias:
                alias = f"DID-{uuid.uuid4().hex[:8]}"
            
            # Generate cryptographic keys and DID
            did_keys = self._generate_did_key(seed)
            
            # Store DID document in database (NO SENSITIVE DATA)
            await self.db.create_database(self.db.dbs["dids"])
            did_document = {
                "did": did_keys["did"],
                "alias": alias,
                "public_key": did_keys["public_key"],
                "created_at": datetime.now(timezone.utc).isoformat(),
                "status": "active",
                "type": "did_document",
                "key_type": "Ed25519"
            }
            
            success = await self.db.store_document(
                self.db.dbs["dids"],
                did_keys["did"],
                did_document
            )
            
            if not success:
                raise Exception("Failed to store DID document")
                
            self.logger.info("DID created successfully")
            
            # WARNING: Private key returned ONLY during creation
            # Client MUST store this securely - it will not be stored server-side
            return {
                "did": did_keys["did"],
                "alias": alias,
                "public_key": did_keys["public_key"],
                "private_key": did_keys["private_key"],  # ONLY returned here!
                "created_at": did_document["created_at"],
                "warning": "Store private_key securely - server does not retain it"
            }
            
        except Exception as e:
            self.logger.error(f"Failed to create DID: {sanitize_error_message(e)}")
            raise
    
    async def store_credential(self, did: str, credential: Dict[str, Any]) -> bool:
        """Store verifiable credential for DID"""
        try:
            # Validate DID format
            if not self._validate_did_format(did):
                self.logger.error(f"Invalid DID format: {did}")
                return False
                
            # Verify DID exists
            did_doc = await self.get_did_document(did)
            if not did_doc:
                self.logger.error(f"DID not found: {did}")
                return False
                
            await self.db.create_database(self.db.dbs["credentials"])
            cred_id = f"{did}_{credential.get('credential_id', uuid.uuid4().hex)}"
            
            credential_doc = {
                "did": did,
                "credential": credential,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "status": "active",
                "type": "verifiable_credential"
            }
            
            success = await self.db.store_document(
                self.db.dbs["credentials"], 
                cred_id, 
                credential_doc
            )
            
            if success:
                self.logger.info("Stored credential successfully")
            else:
                self.logger.error("Failed to store credential")
                
            return success
            
        except Exception as e:
            self.logger.error(f"Error storing credential: {sanitize_error_message(e)}")
            return False
    
    async def get_credentials(self, did: str) -> List[Dict[str, Any]]:
        """Retrieve credentials for DID"""
        try:
            if not self._validate_did_format(did):
                self.logger.error(f"Invalid DID format: {did}")
                return []
                
            await self.db.create_database(self.db.dbs["credentials"])
            docs = await self.db.get_documents_by_view(
                self.db.dbs["credentials"], 
                "by_did", 
                did
            )
            
            credentials = [doc["value"] for doc in docs if doc.get("value", {}).get("status") == "active"]
            self.logger.info(f"Retrieved {len(credentials)} credentials")
            return credentials
            
        except Exception as e:
            self.logger.error(f"Error retrieving credentials: {sanitize_error_message(e)}")
            return []
    
    async def get_did_document(self, did: str) -> Optional[Dict[str, Any]]:
        """Retrieve DID document"""
        try:
            if not self._validate_did_format(did):
                return None
                
            await self.db.create_database(self.db.dbs["dids"])
            doc = await self.db.get_document(self.db.dbs["dids"], did)
            return doc
            
        except Exception as e:
            self.logger.error(f"Error retrieving DID document: {sanitize_error_message(e)}")
            return None
    
    async def verify_did_ownership(self, did: str, signature: str, message: str) -> bool:
        """Verify DID ownership through Ed25519 signature verification"""
        try:
            did_doc = await self.get_did_document(did)
            if not did_doc:
                return False
                
            # Decode public key from base58
            public_key_bytes = base58.b58decode(did_doc['public_key'])
            public_key = ed25519.Ed25519PublicKey.from_public_bytes(public_key_bytes)
            
            # Decode signature from base58
            signature_bytes = base58.b58decode(signature)
            
            # Verify signature
            try:
                public_key.verify(signature_bytes, message.encode())
                self.logger.info("DID ownership verified successfully")
                return True
            except Exception:
                self.logger.warning("Invalid signature provided")
                return False
                
        except Exception as e:
            self.logger.error(f"Error verifying DID ownership: {sanitize_error_message(e)}")
            return False
    
    async def sign_message(self, did: str, message: str, private_key: str) -> Optional[str]:
        """Sign a message with DID's private key"""
        try:
            # Decode private key from base58
            private_key_bytes = base58.b58decode(private_key)
            private_key_obj = ed25519.Ed25519PrivateKey.from_private_bytes(private_key_bytes)
            
            # Sign the message
            signature = private_key_obj.sign(message.encode())
            
            # Return base58-encoded signature
            signature_b58 = base58.b58encode(signature).decode()
            self.logger.info("Message signed successfully")
            return signature_b58
            
        except Exception as e:
            self.logger.error(f"Error signing message: {sanitize_error_message(e)}")
            return None
    
    async def revoke_credential(self, did: str, credential_id: str) -> bool:
        """Revoke a credential"""
        try:
            if not self._validate_did_format(did):
                return False
                
            cred_doc_id = f"{did}_{credential_id}"
            credential = await self.db.get_document(self.db.dbs["credentials"], cred_doc_id)
            
            if not credential:
                self.logger.error("Credential not found")
                return False
                
            credential["status"] = "revoked"
            credential["revoked_at"] = datetime.now(timezone.utc).isoformat()
            
            success = await self.db.store_document(
                self.db.dbs["credentials"],
                cred_doc_id,
                credential
            )
            
            if success:
                self.logger.info("Credential revoked successfully")
                
            return success
            
        except Exception as e:
            self.logger.error(f"Error revoking credential: {sanitize_error_message(e)}")
            return False