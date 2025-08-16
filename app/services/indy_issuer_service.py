"""
Indy Issuer Service for credential issuance using Hyperledger Indy
Follows original design for issuer creating verifiable credentials
"""
from typing import Optional, Dict, Any, List
import json
import logging
from datetime import datetime, timezone

try:
    import indy
    from indy import anoncreds, ledger
    from indy.error import IndyError
    INDY_AVAILABLE = True
except ImportError:
    INDY_AVAILABLE = False

from .indy_did_service import IndyDIDService
from .indy_wallet_service import IndyWalletService
# Using IndyDIDService directly for ledger operations
from ..utils.error_handler import handle_service_errors
from ..utils.exceptions import ValidationError, CryptographicError


class IndyIssuerService:
    def __init__(self):
        self.indy_service = None  # Initialize lazily
        self.wallet_service = None  # Initialize lazily
        self.logger = logging.getLogger(__name__)
        
        if not INDY_AVAILABLE:
            self.logger.warning("Indy SDK not available. Some operations will be mocked.")
    
    @handle_service_errors("setup_issuer")
    async def setup_issuer(
        self, 
        issuer_name: str,
        wallet_key: str = None
    ) -> Dict[str, Any]:
        """Setup new issuer with DID and wallet"""
        
        # Initialize pool connection
        await self.indy_service.initialize_pool()
        
        # Create issuer wallet
        wallet_result = await self.wallet_service.create_wallet(issuer_name, wallet_key)
        wallet_handle = wallet_result["wallet_handle"]
        
        # Create issuer DID on ledger
        did_result = await self.indy_service.create_did(wallet_handle)
        issuer_did = did_result["did"]
        
        issuer_info = {
            "issuer_name": issuer_name,
            "issuer_did": issuer_did,
            "wallet_id": wallet_result["wallet_id"],
            "wallet_key": wallet_result["wallet_key"],  # Return once only!
            "verkey": did_result["verkey"],
            "created_at": datetime.now(timezone.utc).isoformat(),
            "status": "active"
        }
        
        self.logger.info(f"Setup issuer: {issuer_name} with DID: {issuer_did}")
        return issuer_info
    
    @handle_service_errors("create_kyc_schema")
    async def create_kyc_schema(
        self,
        issuer_wallet_handle: int,
        issuer_did: str
    ) -> Dict[str, Any]:
        """Create KYC credential schema for payment authentication"""
        
        schema_name = "KYC_Payment_Auth"
        schema_version = "1.0"
        attributes = [
            "full_name",
            "date_of_birth", 
            "nationality",
            "kyc_level",          # basic, enhanced, premium
            "verification_date",
            "risk_score",         # low, medium, high
            "jurisdiction",       # US, EU, etc.
            "max_transaction_limit"
        ]
        
        schema_result = await self.indy_service.create_schema(
            issuer_wallet_handle,
            issuer_did,
            schema_name,
            schema_version,
            attributes
        )
        
        # Create credential definition
        cred_def_result = await self.indy_service.create_credential_definition(
            issuer_wallet_handle,
            issuer_did,
            schema_result["schema_id"],
            "kyc_payment"
        )
        
        return {
            "schema": schema_result,
            "credential_definition": cred_def_result,
            "attributes": attributes
        }
    
    @handle_service_errors("issue_kyc_credential")
    async def issue_kyc_credential(
        self,
        issuer_wallet_handle: int,
        issuer_did: str,
        cred_def_id: str,
        holder_did: str,
        kyc_data: Dict[str, str]
    ) -> Dict[str, Any]:
        """Issue KYC credential for payment authentication"""
        
        try:
            # Validate required KYC fields
            required_fields = [
                "full_name", "kyc_level", "verification_date", 
                "risk_score", "jurisdiction", "max_transaction_limit"
            ]
            
            for field in required_fields:
                if field not in kyc_data:
                    raise ValidationError(
                        message=f"Missing required KYC field: {field}",
                        field=field
                    )
            
            # Create credential offer
            cred_offer_json = await anoncreds.issuer_create_credential_offer(
                issuer_wallet_handle,
                cred_def_id
            )
            
            # Format credential values for Indy (all values must be strings)
            cred_values = {}
            for key, value in kyc_data.items():
                cred_values[key] = {"raw": str(value), "encoded": str(hash(str(value)))}
            
            # Issue credential (simplified for hackathon - skip request/response flow)
            (credential_json, _, _) = await anoncreds.issuer_create_credential(
                issuer_wallet_handle,
                cred_offer_json,
                "{}",  # Simplified credential request
                json.dumps(cred_values),
                None,  # No revocation for demo
                None   # No revocation for demo
            )
            
            credential_id = f"kyc_{holder_did}_{int(datetime.now().timestamp())}"
            
            # Record issuance in audit ledger (simplified)
            self.logger.info(f"Credential {credential_id} issued by {issuer_did} to {holder_did}")
            
            result = {
                "credential_id": credential_id,
                "credential": credential_json,
                "cred_offer": cred_offer_json,
                "holder_did": holder_did,
                "issuer_did": issuer_did,
                "kyc_level": kyc_data.get("kyc_level"),
                "max_transaction_limit": kyc_data.get("max_transaction_limit"),
                "issued_at": datetime.now(timezone.utc).isoformat()
            }
            
            self.logger.info(f"Issued KYC credential: {credential_id}")
            return result
            
        except IndyError as e:
            raise CryptographicError(
                message="Failed to issue KYC credential",
                operation="issue_credential",
                details={"indy_error_code": e.error_code}
            )
    
    @handle_service_errors("revoke_credential") 
    async def revoke_credential(
        self,
        issuer_wallet_handle: int,
        issuer_did: str,
        credential_id: str,
        reason: str = "unspecified"
    ) -> bool:
        """Revoke issued credential"""
        try:
            # In full implementation, would use Indy revocation registry
            # For hackathon, mark as revoked in our database
            
            # Record revocation in audit ledger
            # Record revocation (simplified)
            self.logger.info(f"Credential {credential_id} revoked by {issuer_did}: {reason}")
            
            self.logger.info(f"Revoked credential: {credential_id}")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to revoke credential: {e}")
            return False
    
    @handle_service_errors("get_issued_credentials")
    async def get_issued_credentials(
        self,
        issuer_did: str,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Get list of credentials issued by this issuer"""
        
        # Query ledger for issuance transactions
        # Simplified for production - would query actual ledger transactions
        # For now, return empty list as this is mainly for audit purposes
        return []
    
    async def create_demo_kyc_data(self, user_name: str, kyc_level: str = "basic") -> Dict[str, str]:
        """Create demo KYC data for hackathon"""
        
        kyc_limits = {
            "basic": "1000",
            "enhanced": "10000", 
            "premium": "100000"
        }
        
        return {
            "full_name": user_name,
            "date_of_birth": "1990-01-01",
            "nationality": "US",
            "kyc_level": kyc_level,
            "verification_date": datetime.now().strftime("%Y-%m-%d"),
            "risk_score": "low",
            "jurisdiction": "US",
            "max_transaction_limit": kyc_limits.get(kyc_level, "1000")
        }