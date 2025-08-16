"""
Issuer Service for Verifiable Credential Management
Handles credential issuance, verification, and revocation
"""
from typing import Optional, Dict, Any, List
import uuid
import logging
from datetime import datetime, timezone, timedelta
from .did_service import DIDService
from .couchdb_service import CouchDBService
from ..utils.auth import DIDAuthenticator, sanitize_error_message
from ..utils.error_handler import handle_service_errors, validate_input, check_authentication
from ..utils.exceptions import ValidationError, AuthenticationError, NotFoundError, CredentialError


class IssuerService:
    """Service for issuing and managing verifiable credentials"""
    
    def __init__(self):
        self.db = CouchDBService()
        self.did_service = DIDService()
        self.did_auth = DIDAuthenticator()
        self.logger = logging.getLogger(__name__)
    
    def _generate_credential_id(self) -> str:
        """Generate unique credential ID"""
        return f"cred_{uuid.uuid4().hex}"
    
    def _validate_credential_schema(self, credential: Dict[str, Any]) -> bool:
        """Validate credential follows W3C Verifiable Credential standard"""
        required_fields = ["@context", "type", "credentialSubject", "issuer"]
        
        for field in required_fields:
            if field not in credential:
                return False
        
        # Basic type validation
        if not isinstance(credential.get("type"), list):
            return False
            
        if "VerifiableCredential" not in credential["type"]:
            return False
            
        return True
    
    @handle_service_errors("create_credential_proof")
    async def _create_credential_proof(self, credential: Dict[str, Any], issuer_private_key: str) -> Dict[str, Any]:
        """Create cryptographic proof for credential"""
        # Create proof object
        proof = {
            "type": "Ed25519Signature2020",
            "created": datetime.now(timezone.utc).isoformat(),
            "verificationMethod": credential["issuer"],
            "proofPurpose": "assertionMethod"
        }
        
        # Create message to sign (simplified - in production use proper canonicalization)
        message = f"{credential['credentialSubject']}|{credential['issuer']}|{proof['created']}"
        
        # Sign the message
        signature = await self.did_service.sign_message(
            did=credential["issuer"],
            message=message,
            private_key=issuer_private_key
        )
        
        if signature:
            proof["proofValue"] = signature
            return proof
        else:
            raise CredentialError(
                message="Failed to create proof signature",
                operation="create_credential_proof"
            )

    @handle_service_errors("issue_credential")
    async def issue_credential(
        self,
        issuer_did: str,
        issuer_signature: str,
        issuer_message: str,
        subject_did: str,
        credential_data: Dict[str, Any],
        issuer_private_key: str,
        expiration_days: Optional[int] = None
    ) -> Dict[str, Any]:
        """Issue a verifiable credential"""
        # Authenticate issuer DID
        auth_result = await self.did_auth.authenticate_did(issuer_did, issuer_signature, issuer_message)
        check_authentication(auth_result, issuer_did)
        
        # Validate subject DID exists
        if not await self.did_auth.verify_did_exists(subject_did):
            raise NotFoundError(
                message="Subject DID not found",
                resource_type="DID",
                resource_id=subject_did
            )
        
        # Generate credential ID
        credential_id = self._generate_credential_id()
        
        # Create W3C Verifiable Credential
        now = datetime.now(timezone.utc)
        credential = {
            "@context": [
                "https://www.w3.org/2018/credentials/v1",
                "https://www.w3.org/2018/credentials/examples/v1"
            ],
            "id": credential_id,
            "type": ["VerifiableCredential"],
            "issuer": issuer_did,
            "issuanceDate": now.isoformat(),
            "credentialSubject": {
                "id": subject_did,
                **credential_data
            }
        }
        
        # Add expiration if specified
        if expiration_days:
            expiration_date = now + timedelta(days=expiration_days)
            credential["expirationDate"] = expiration_date.isoformat()
        
        # Validate credential schema
        validate_input("credential", credential, self._validate_credential_schema)
        
        # Create cryptographic proof
        proof = await self._create_credential_proof(credential, issuer_private_key)
        credential["proof"] = proof
        
        # Store credential in database
        await self.db.create_database(self.db.dbs["credentials"])
        
        credential_doc = {
            "credential_id": credential_id,
            "issuer_did": issuer_did,
            "subject_did": subject_did,
            "credential": credential,
            "status": "active",
            "issued_at": now.isoformat(),
            "type": "issued_credential"
        }
        
        success = await self.db.store_document(
            self.db.dbs["credentials"],
            credential_id,
            credential_doc
        )
        
        if not success:
            raise Exception("Failed to store issued credential")
        
        # Also store for subject DID (for quick retrieval)
        subject_success = await self.did_service.store_credential(subject_did, credential)
        if not subject_success:
            self.logger.warning("Failed to store credential for subject DID")
        
        self.logger.info("Credential issued successfully")
        
        return {
            "credential_id": credential_id,
            "credential": credential,
            "issued_at": now.isoformat(),
            "issuer": issuer_did,
            "subject": subject_did,
            "status": "active"
        }

    @handle_service_errors("verify_credential")
    async def verify_credential(self, credential: Dict[str, Any]) -> Dict[str, Any]:
        """Verify a verifiable credential"""
        # Validate credential schema
        if not self._validate_credential_schema(credential):
            return {
                "valid": False,
                "reason": "Invalid credential schema"
            }
        
        # Check if credential is expired
        if "expirationDate" in credential:
            expiration = datetime.fromisoformat(credential["expirationDate"].replace("Z", "+00:00"))
            if datetime.now(timezone.utc) > expiration:
                return {
                    "valid": False,
                    "reason": "Credential has expired"
                }
        
        # Verify issuer DID exists
        issuer_did = credential["issuer"]
        if not await self.did_auth.verify_did_exists(issuer_did):
            return {
                "valid": False,
                "reason": "Issuer DID not found"
            }
        
        # Verify cryptographic proof if present
        if "proof" in credential:
            proof = credential["proof"]
            
            # Recreate message that was signed
            message = f"{credential['credentialSubject']}|{credential['issuer']}|{proof['created']}"
            
            # Verify signature
            is_valid = await self.did_service.verify_did_ownership(
                did=issuer_did,
                signature=proof["proofValue"],
                message=message
            )
            
            if not is_valid:
                return {
                    "valid": False,
                    "reason": "Invalid cryptographic proof"
                }
        
        # Check credential status (not revoked)
        credential_id = credential.get("id")
        if credential_id:
            status_result = await self.get_credential_status(credential_id)
            if status_result.get("status") == "revoked":
                return {
                    "valid": False,
                    "reason": "Credential has been revoked"
                }
        
        self.logger.info("Credential verification successful")
        return {
            "valid": True,
            "issuer": issuer_did,
            "subject": credential["credentialSubject"]["id"],
            "issued_at": credential.get("issuanceDate"),
            "expires_at": credential.get("expirationDate")
        }

    @handle_service_errors("revoke_credential")
    async def revoke_credential(
        self,
        issuer_did: str,
        issuer_signature: str,
        issuer_message: str,
        credential_id: str,
        reason: str = "unspecified"
    ) -> bool:
        """Revoke an issued credential"""
        # Authenticate issuer DID
        auth_result = await self.did_auth.authenticate_did(issuer_did, issuer_signature, issuer_message)
        check_authentication(auth_result, issuer_did)
        
        # Get credential document
        credential_doc = await self.db.get_document(self.db.dbs["credentials"], credential_id)
        if not credential_doc:
            raise NotFoundError(
                message="Credential not found",
                resource_type="credential",
                resource_id=credential_id
            )
        
        # Verify issuer owns this credential
        if credential_doc["issuer_did"] != issuer_did:
            raise AuthenticationError(
                message="Access denied: Only issuer can revoke credential",
                did=issuer_did
            )
        
        # Update credential status
        credential_doc["status"] = "revoked"
        credential_doc["revoked_at"] = datetime.now(timezone.utc).isoformat()
        credential_doc["revocation_reason"] = reason
        
        # Store updated document
        success = await self.db.store_document(
            self.db.dbs["credentials"],
            credential_id,
            credential_doc
        )
        
        if success:
            self.logger.info("Credential revoked successfully")
            return True
        else:
            raise Exception("Failed to update credential status")

    @handle_service_errors("get_credential_status")
    async def get_credential_status(self, credential_id: str) -> Dict[str, Any]:
        """Get the current status of a credential"""
        credential_doc = await self.db.get_document(self.db.dbs["credentials"], credential_id)
        
        if not credential_doc:
            return {"status": "not_found"}
        
        return {
            "credential_id": credential_id,
            "status": credential_doc["status"],
            "issued_at": credential_doc["issued_at"],
            "revoked_at": credential_doc.get("revoked_at"),
            "revocation_reason": credential_doc.get("revocation_reason")
        }

    @handle_service_errors("get_issued_credentials")
    async def get_issued_credentials(
        self,
        issuer_did: str,
        issuer_signature: str,
        issuer_message: str
    ) -> List[Dict[str, Any]]:
        """Get all credentials issued by a DID"""
        # Authenticate issuer DID
        auth_result = await self.did_auth.authenticate_did(issuer_did, issuer_signature, issuer_message)
        check_authentication(auth_result, issuer_did)
        
        # Query credentials by issuer
        await self.db.create_database(self.db.dbs["credentials"])
        
        # Get all credentials for this issuer (would need a proper view in production)
        docs = await self.db.get_documents_by_view(
            self.db.dbs["credentials"],
            "by_issuer",  # Would need to create this view
            issuer_did
        )
        
        credentials = []
        for doc in docs:
            if doc.get("value", {}).get("type") == "issued_credential":
                cred_data = doc["value"]
                credentials.append({
                    "credential_id": cred_data["credential_id"],
                    "subject_did": cred_data["subject_did"],
                    "status": cred_data["status"],
                    "issued_at": cred_data["issued_at"],
                    "revoked_at": cred_data.get("revoked_at")
                })
        
        self.logger.info(f"Retrieved {len(credentials)} issued credentials")
        return credentials

    @handle_service_errors("create_credential_template")
    async def create_credential_template(
        self,
        issuer_did: str,
        issuer_signature: str,
        issuer_message: str,
        template_name: str,
        schema: Dict[str, Any]
    ) -> str:
        """Create a reusable credential template"""
        # Authenticate issuer DID
        auth_result = await self.did_auth.authenticate_did(issuer_did, issuer_signature, issuer_message)
        check_authentication(auth_result, issuer_did)
        
        template_id = f"template_{uuid.uuid4().hex}"
        
        template_doc = {
            "template_id": template_id,
            "template_name": template_name,
            "issuer_did": issuer_did,
            "schema": schema,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "type": "credential_template"
        }
        
        await self.db.create_database(self.db.dbs["credentials"])
        success = await self.db.store_document(
            self.db.dbs["credentials"],
            template_id,
            template_doc
        )
        
        if success:
            self.logger.info("Credential template created successfully")
            return template_id
        else:
            raise Exception("Failed to store credential template")