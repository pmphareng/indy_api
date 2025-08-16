"""
Indy Verifier Service for proof verification using Hyperledger Indy
Replaces W3C VC verification with proper Indy proof verification
"""
from typing import Optional, Dict, Any, List
import json
import logging
from datetime import datetime, timezone
from enum import Enum

try:
    import indy
    from indy import anoncreds, ledger
    from indy.error import IndyError
    INDY_AVAILABLE = True
except ImportError:
    INDY_AVAILABLE = False

from .indy_did_service import IndyDIDService
# TransactionType moved to indy_did_service for direct Indy operations
from ..utils.error_handler import handle_service_errors
from ..utils.exceptions import ValidationError, CryptographicError


class ProofVerificationStatus(str, Enum):
    VALID = "valid"
    INVALID = "invalid"
    EXPIRED = "expired"
    REVOKED = "revoked"
    INSUFFICIENT = "insufficient"
    ERROR = "error"


class IndyVerificationResult:
    def __init__(
        self,
        status: ProofVerificationStatus,
        proof_request_id: Optional[str] = None,
        holder_did: Optional[str] = None,
        verified_attributes: Optional[Dict[str, Any]] = None,
        reason: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        self.status = status
        self.proof_request_id = proof_request_id
        self.holder_did = holder_did
        self.verified_attributes = verified_attributes or {}
        self.reason = reason
        self.details = details or {}
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status.value,
            "valid": self.status == ProofVerificationStatus.VALID,
            "proof_request_id": self.proof_request_id,
            "holder_did": self.holder_did,
            "verified_attributes": self.verified_attributes,
            "reason": self.reason,
            "details": self.details
        }


class IndyVerifierService:
    def __init__(self):
        self.indy_service = None  # Initialize lazily
        self.logger = logging.getLogger(__name__)
        
        if not INDY_AVAILABLE:
            self.logger.warning("Indy SDK not available. Some operations will be mocked.")
    
    @handle_service_errors("verify_indy_proof")
    async def verify_proof(
        self,
        proof_json: str,
        proof_request_json: str,
        schemas_json: str,
        cred_defs_json: str,
        rev_reg_defs_json: str = "{}",
        rev_regs_json: str = "{}"
    ) -> IndyVerificationResult:
        """Verify Indy proof against ledger"""
        
        try:
            # Parse proof to get holder DID
            proof_data = json.loads(proof_json)
            holder_did = proof_data.get("identifiers", [{}])[0].get("cred_def_id", "").split(":")[0]
            
            # Verify proof using Indy
            valid = await anoncreds.verifier_verify_proof(
                proof_request_json,
                proof_json,
                schemas_json,
                cred_defs_json,
                rev_reg_defs_json,
                rev_regs_json
            )
            
            if valid:
                # Extract revealed attributes
                revealed_attrs = proof_data.get("requested_proof", {}).get("revealed_attrs", {})
                verified_attributes = {}
                
                for attr_name, attr_data in revealed_attrs.items():
                    verified_attributes[attr_name] = attr_data.get("raw")
                
                result = IndyVerificationResult(
                    status=ProofVerificationStatus.VALID,
                    holder_did=holder_did,
                    verified_attributes=verified_attributes,
                    details={
                        "verification_timestamp": datetime.now(timezone.utc).isoformat()
                    }
                )
                
                # Record successful verification
                self.logger.info(f"Credential verified for {verification_result.holder_did}")
                
                self.logger.info(f"Proof verified successfully for DID: {holder_did}")
                
            else:
                result = IndyVerificationResult(
                    status=ProofVerificationStatus.INVALID,
                    holder_did=holder_did,
                    reason="Proof verification failed"
                )
                
                # Record failed verification
                self.logger.warning(f"Invalid proof verification for {holder_did}")
            
            return result
            
        except IndyError as e:
            self.logger.error(f"Indy proof verification error: {e}")
            return IndyVerificationResult(
                status=ProofVerificationStatus.ERROR,
                reason=f"Verification error: {str(e)}"
            )
        except Exception as e:
            self.logger.error(f"General proof verification error: {e}")
            return IndyVerificationResult(
                status=ProofVerificationStatus.ERROR,
                reason=f"Unexpected error: {str(e)}"
            )
    
    @handle_service_errors("verify_kyc_for_payment")
    async def verify_kyc_for_payment(
        self,
        holder_did: str,
        transaction_amount: float,
        proof_json: str,
        proof_request_json: str
    ) -> Dict[str, Any]:
        """Verify KYC proof specifically for payment authorization"""
        
        try:
            await self.indy_service.initialize_pool()
            
            # Get schemas and cred defs from ledger (simplified for hackathon)
            # In production, these would be fetched based on proof request
            schemas_json = "{}"  # Would fetch actual schemas
            cred_defs_json = "{}"  # Would fetch actual credential definitions
            
            # Verify the proof
            verification_result = await self.verify_proof(
                proof_json,
                proof_request_json, 
                schemas_json,
                cred_defs_json
            )
            
            if verification_result.status != ProofVerificationStatus.VALID:
                return {
                    "authorized": False,
                    "reason": verification_result.reason,
                    "verification_result": verification_result.to_dict()
                }
            
            # Check if KYC level sufficient for transaction amount
            verified_attrs = verification_result.verified_attributes
            kyc_level = verified_attrs.get("kyc_level", "none")
            max_limit = float(verified_attrs.get("max_transaction_limit", "0"))
            
            if transaction_amount > max_limit:
                return {
                    "authorized": False,
                    "reason": f"Transaction amount ${transaction_amount} exceeds KYC limit ${max_limit}",
                    "required_kyc_level": self._get_required_kyc_level(transaction_amount),
                    "current_kyc_level": kyc_level,
                    "verification_result": verification_result.to_dict()
                }
            
            # Check risk score
            risk_score = verified_attrs.get("risk_score", "high")
            if risk_score == "high" and transaction_amount > 5000:
                return {
                    "authorized": False,
                    "reason": "High-risk profile requires manual review for large transactions",
                    "verification_result": verification_result.to_dict()
                }
            
            # All checks passed
            return {
                "authorized": True,
                "kyc_level": kyc_level,
                "max_transaction_limit": max_limit,
                "risk_score": risk_score,
                "verification_result": verification_result.to_dict()
            }
            
        except Exception as e:
            self.logger.error(f"Payment authorization error: {e}")
            return {
                "authorized": False,
                "reason": f"Verification system error: {str(e)}"
            }
    
    def create_kyc_proof_request(
        self,
        request_id: str = None,
        min_kyc_level: str = "basic"
    ) -> Dict[str, Any]:
        """Create proof request for KYC verification"""
        
        if not request_id:
            request_id = f"kyc_proof_{int(datetime.now().timestamp())}"
        
        proof_request = {
            "name": "KYC Payment Authorization",
            "version": "1.0",
            "nonce": str(datetime.now().timestamp()).replace(".", ""),
            "requested_attributes": {
                "attr1_referent": {
                    "name": "full_name",
                    "restrictions": []
                },
                "attr2_referent": {
                    "name": "kyc_level", 
                    "restrictions": []
                },
                "attr3_referent": {
                    "name": "max_transaction_limit",
                    "restrictions": []
                },
                "attr4_referent": {
                    "name": "risk_score",
                    "restrictions": []
                },
                "attr5_referent": {
                    "name": "verification_date",
                    "restrictions": []
                }
            },
            "requested_predicates": {}
        }
        
        return {
            "proof_request_id": request_id,
            "proof_request": proof_request
        }
    
    def _get_required_kyc_level(self, transaction_amount: float) -> str:
        """Determine required KYC level based on transaction amount"""
        if transaction_amount <= 1000:
            return "basic"
        elif transaction_amount <= 10000:
            return "enhanced" 
        else:
            return "premium"
    
    @handle_service_errors("batch_verify_proofs")
    async def batch_verify_proofs(
        self,
        proofs: List[Dict[str, Any]],
        verifier_did: str
    ) -> Dict[str, Any]:
        """Batch verify multiple Indy proofs"""
        
        results = []
        valid_count = 0
        
        for i, proof_data in enumerate(proofs):
            try:
                result = await self.verify_proof(
                    proof_data["proof_json"],
                    proof_data["proof_request_json"],
                    proof_data.get("schemas_json", "{}"),
                    proof_data.get("cred_defs_json", "{}")
                )
                
                results.append({
                    "index": i,
                    "proof_request_id": proof_data.get("proof_request_id"),
                    "verification": result.to_dict()
                })
                
                if result.status == ProofVerificationStatus.VALID:
                    valid_count += 1
                    
            except Exception as e:
                results.append({
                    "index": i,
                    "proof_request_id": proof_data.get("proof_request_id"),
                    "verification": {
                        "status": "error",
                        "valid": False,
                        "reason": str(e)
                    }
                })
        
        return {
            "batch_valid": valid_count == len(proofs),
            "total_proofs": len(proofs),
            "valid_proofs": valid_count,
            "success_rate": valid_count / len(proofs) if proofs else 0,
            "verification_timestamp": datetime.now(timezone.utc).isoformat(),
            "verifier_did": verifier_did,
            "results": results
        }
    
    async def get_verification_history(
        self,
        holder_did: str,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Get verification history for a DID from ledger"""
        
        # Simplified for production - would query actual ledger transactions
        # For now, return empty list as this is mainly for audit purposes
        return []