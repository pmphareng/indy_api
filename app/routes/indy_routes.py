"""
Indy API Routes for Hyperledger Indy integration
Aligns with original design using von-network
"""
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
import logging

from ..services.indy_did_service import IndyDIDService
from ..services.indy_wallet_service import IndyWalletService
from ..services.indy_issuer_service import IndyIssuerService
from ..services.indy_verifier_service import IndyVerifierService

router = APIRouter(prefix="/indy", tags=["Indy Integration"])
logger = logging.getLogger(__name__)


# Pydantic models
class CreateDIDRequest(BaseModel):
    user_id: str = Field(..., description="User identifier")
    wallet_key: Optional[str] = Field(None, description="Wallet encryption key")
    seed: Optional[str] = Field(None, description="DID seed (optional)")


class IssueKYCRequest(BaseModel):
    issuer_wallet_id: str = Field(..., description="Issuer wallet ID")
    issuer_wallet_key: str = Field(..., description="Issuer wallet key")
    issuer_did: str = Field(..., description="Issuer DID")
    holder_did: str = Field(..., description="Holder DID")
    full_name: str = Field(..., description="Full name")
    kyc_level: str = Field("basic", description="KYC level: basic, enhanced, premium")
    nationality: Optional[str] = Field("US", description="Nationality")
    jurisdiction: Optional[str] = Field("US", description="Jurisdiction")


class VerifyPaymentRequest(BaseModel):
    holder_did: str = Field(..., description="Holder DID")
    transaction_amount: float = Field(..., description="Payment amount")
    proof_json: str = Field(..., description="Indy proof JSON")
    proof_request_json: str = Field(..., description="Proof request JSON")


class CreateProofRequestRequest(BaseModel):
    min_kyc_level: str = Field("basic", description="Minimum KYC level required")


# Dependency injection
def get_indy_did_service() -> IndyDIDService:
    return IndyDIDService()

def get_indy_wallet_service() -> IndyWalletService:
    return IndyWalletService()

def get_indy_issuer_service() -> IndyIssuerService:
    return IndyIssuerService()

def get_indy_verifier_service() -> IndyVerifierService:
    return IndyVerifierService()


@router.post("/did/create")
async def create_did(
    request: CreateDIDRequest,
    indy_service: IndyDIDService = Depends(get_indy_did_service),
    wallet_service: IndyWalletService = Depends(get_indy_wallet_service)
):
    """Create DID and wallet using Hyperledger Indy"""
    try:
        # Initialize pool connection
        await indy_service.initialize_pool()
        
        # Create wallet
        wallet_result = await wallet_service.create_wallet(
            request.user_id, 
            request.wallet_key
        )
        
        # Create DID on Indy ledger
        did_result = await indy_service.create_did(
            wallet_result["wallet_handle"],
            request.seed
        )
        
        # Close wallet for security
        await wallet_service.close_wallet(wallet_result["wallet_handle"])
        
        return {
            "success": True,
            "did": did_result["did"],
            "verkey": did_result["verkey"],
            "wallet_id": wallet_result["wallet_id"],
            "wallet_key": wallet_result["wallet_key"],  # Only returned once!
            "message": "DID created and written to Indy ledger",
            "warning": "Store wallet_key securely - not stored server-side"
        }
        
    except Exception as e:
        logger.error(f"DID creation error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"DID creation failed: {str(e)}")
    finally:
        await indy_service.close_pool()


@router.post("/issuer/setup")
async def setup_issuer(
    issuer_name: str,
    wallet_key: Optional[str] = None,
    issuer_service: IndyIssuerService = Depends(get_indy_issuer_service)
):
    """Setup new credential issuer"""
    try:
        issuer_info = await issuer_service.setup_issuer(issuer_name, wallet_key)
        
        return {
            "success": True,
            "issuer": issuer_info,
            "message": "Issuer setup complete with DID on Indy ledger"
        }
        
    except Exception as e:
        logger.error(f"Issuer setup error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Issuer setup failed: {str(e)}")


@router.post("/issuer/create-kyc-schema")
async def create_kyc_schema(
    issuer_wallet_id: str,
    issuer_wallet_key: str,
    issuer_did: str,
    issuer_service: IndyIssuerService = Depends(get_indy_issuer_service),
    wallet_service: IndyWalletService = Depends(get_indy_wallet_service)
):
    """Create KYC credential schema on Indy ledger"""
    try:
        # Open issuer wallet
        wallet_handle = await wallet_service.open_wallet(issuer_wallet_id, issuer_wallet_key)
        
        # Create schema and credential definition
        schema_result = await issuer_service.create_kyc_schema(wallet_handle, issuer_did)
        
        # Close wallet
        await wallet_service.close_wallet(wallet_handle)
        
        return {
            "success": True,
            "schema": schema_result,
            "message": "KYC schema created on Indy ledger"
        }
        
    except Exception as e:
        logger.error(f"Schema creation error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Schema creation failed: {str(e)}")


@router.post("/credentials/issue-kyc")
async def issue_kyc_credential(
    request: IssueKYCRequest,
    issuer_service: IndyIssuerService = Depends(get_indy_issuer_service),
    wallet_service: IndyWalletService = Depends(get_indy_wallet_service)
):
    """Issue KYC credential to holder"""
    try:
        # Open issuer wallet
        wallet_handle = await wallet_service.open_wallet(
            request.issuer_wallet_id, 
            request.issuer_wallet_key
        )
        
        # Create KYC data
        kyc_data = await issuer_service.create_demo_kyc_data(
            request.full_name,
            request.kyc_level
        )
        kyc_data.update({
            "nationality": request.nationality,
            "jurisdiction": request.jurisdiction
        })
        
        # For demo, use a mock credential definition ID
        # In production, this would be retrieved from the schema creation
        cred_def_id = f"{request.issuer_did}:3:CL:123:kyc_payment"
        
        # Issue credential
        credential_result = await issuer_service.issue_kyc_credential(
            wallet_handle,
            request.issuer_did,
            cred_def_id,
            request.holder_did,
            kyc_data
        )
        
        # Close wallet
        await wallet_service.close_wallet(wallet_handle)
        
        return {
            "success": True,
            "credential": credential_result,
            "message": "KYC credential issued successfully"
        }
        
    except Exception as e:
        logger.error(f"Credential issuance error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Credential issuance failed: {str(e)}")


@router.post("/proof-requests/create")
async def create_proof_request(
    request: CreateProofRequestRequest,
    verifier_service: IndyVerifierService = Depends(get_indy_verifier_service)
):
    """Create proof request for KYC verification"""
    try:
        proof_request = verifier_service.create_kyc_proof_request(
            min_kyc_level=request.min_kyc_level
        )
        
        return {
            "success": True,
            "proof_request": proof_request,
            "message": "Proof request created"
        }
        
    except Exception as e:
        logger.error(f"Proof request creation error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Proof request creation failed: {str(e)}")


@router.post("/verify/payment-authorization")
async def verify_payment_authorization(
    request: VerifyPaymentRequest,
    verifier_service: IndyVerifierService = Depends(get_indy_verifier_service)
):
    """Verify KYC proof for payment authorization"""
    try:
        verification_result = await verifier_service.verify_kyc_for_payment(
            request.holder_did,
            request.transaction_amount,
            request.proof_json,
            request.proof_request_json
        )
        
        return {
            "success": True,
            "authorization": verification_result,
            "message": "Payment authorization completed"
        }
        
    except Exception as e:
        logger.error(f"Payment verification error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Payment verification failed: {str(e)}")


@router.get("/did/{did}/verify")
async def verify_did_exists(
    did: str,
    indy_service: IndyDIDService = Depends(get_indy_did_service)
):
    """Verify DID exists on Indy ledger"""
    try:
        await indy_service.initialize_pool()
        did_doc = await indy_service.get_did_from_ledger(did)
        
        return {
            "success": True,
            "exists": did_doc is not None,
            "did_document": did_doc,
            "message": "DID verification completed"
        }
        
    except Exception as e:
        logger.error(f"DID verification error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"DID verification failed: {str(e)}")
    finally:
        await indy_service.close_pool()


@router.get("/verification-history/{holder_did}")
async def get_verification_history(
    holder_did: str,
    limit: int = 50,
    verifier_service: IndyVerifierService = Depends(get_indy_verifier_service)
):
    """Get verification history for DID"""
    try:
        history = await verifier_service.get_verification_history(holder_did, limit)
        
        return {
            "success": True,
            "holder_did": holder_did,
            "verification_count": len(history),
            "verification_history": history,
            "message": "Verification history retrieved"
        }
        
    except Exception as e:
        logger.error(f"History retrieval error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"History retrieval failed: {str(e)}")


@router.get("/health")
async def indy_health_check():
    """Health check for Indy integration"""
    try:
        # Test pool connection
        indy_service = IndyDIDService()
        await indy_service.initialize_pool()
        await indy_service.close_pool()
        
        return {
            "status": "healthy",
            "service": "indy_integration",
            "von_network_connected": True,
            "message": "Indy services operational"
        }
        
    except Exception as e:
        return {
            "status": "unhealthy",
            "service": "indy_integration", 
            "von_network_connected": False,
            "error": str(e),
            "message": "Indy connection failed"
        }