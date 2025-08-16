"""
Production API routes using real von-network integration
Handles actual Indy ledger operations with proper error handling
"""
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from typing import Dict, Any, List, Optional
import logging
import json

from ..services.indy_production import ProductionIndyService
from ..utils.exceptions import ValidationError, CryptographicError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/production", tags=["production"])

# Pydantic models for production API
class CreateDIDRequest(BaseModel):
    user_id: str = Field(..., description="Unique user identifier")
    wallet_key: str = Field(..., description="Secure wallet encryption key")
    seed: Optional[str] = Field(None, description="32-character DID seed (optional)")
    alias: Optional[str] = Field(None, description="Human-readable alias for DID")

class CreateDIDResponse(BaseModel):
    did: str
    verkey: str
    alias: Optional[str]
    created_at: str
    wallet_handle: int

class IssueKYCCredentialRequest(BaseModel):
    issuer_wallet_id: str = Field(..., description="Issuer wallet identifier")
    issuer_wallet_key: str = Field(..., description="Issuer wallet key")
    holder_did: str = Field(..., description="Holder's DID")
    holder_wallet_id: str = Field(..., description="Holder wallet identifier") 
    holder_wallet_key: str = Field(..., description="Holder wallet key")
    full_name: str = Field(..., description="Verified full name")
    kyc_level: str = Field(..., description="KYC compliance level")
    verification_date: str = Field(..., description="Date of KYC verification")
    jurisdiction: str = Field(default="US", description="Regulatory jurisdiction")

class VerifyPaymentRequest(BaseModel):
    holder_did: str = Field(..., description="Payer's DID")
    transaction_amount: float = Field(..., description="Payment amount in USD")
    proof_json: str = Field(..., description="Indy proof JSON")
    merchant_id: str = Field(..., description="Merchant identifier")

class ProductionHealthResponse(BaseModel):
    status: str
    von_network_connected: bool
    active_wallets: int
    service_version: str

# Global service instance
production_service: Optional[ProductionIndyService] = None

async def get_production_service():
    """Dependency to get production service instance"""
    global production_service
    if not production_service:
        production_service = ProductionIndyService()
        await production_service.initialize_pool()
    return production_service

@router.get("/health", response_model=ProductionHealthResponse)
async def health_check(service: ProductionIndyService = Depends(get_production_service)):
    """Check production service health and von-network connectivity"""
    try:
        return ProductionHealthResponse(
            status="healthy",
            von_network_connected=service.pool_handle is not None,
            active_wallets=len(service.active_wallets),
            service_version="1.0.0"
        )
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        raise HTTPException(status_code=503, detail="Service unhealthy")

@router.post("/did/create", response_model=CreateDIDResponse)
async def create_production_did(
    request: CreateDIDRequest,
    service: ProductionIndyService = Depends(get_production_service)
):
    """Create DID on real von-network with production security"""
    try:
        # Create wallet for the user
        wallet_handle, wallet_info = await service.create_wallet(
            request.user_id, 
            request.wallet_key
        )
        
        # Create DID and write to von-network ledger
        did_result = await service.create_did(
            wallet_handle,
            seed=request.seed,
            alias=request.alias
        )
        
        logger.info(f"Created production DID for user {request.user_id}: {did_result['did']}")
        
        return CreateDIDResponse(
            did=did_result["did"],
            verkey=did_result["verkey"],
            alias=did_result.get("alias"),
            created_at=did_result["created_at"],
            wallet_handle=wallet_handle
        )
        
    except CryptographicError as e:
        logger.error(f"DID creation failed: {e}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Unexpected error creating DID: {e}")
        raise HTTPException(status_code=500, detail="Internal service error")

@router.post("/credentials/issue-kyc")
async def issue_production_kyc_credential(
    request: IssueKYCCredentialRequest,
    service: ProductionIndyService = Depends(get_production_service)
):
    """Issue KYC credential using real von-network infrastructure"""
    try:
        # Open issuer wallet
        issuer_wallet_handle, _ = await service.create_wallet(
            request.issuer_wallet_id,
            request.issuer_wallet_key
        )
        
        # Open holder wallet  
        holder_wallet_handle, _ = await service.create_wallet(
            request.holder_wallet_id,
            request.holder_wallet_key
        )
        
        # Create KYC schema if it doesn't exist
        kyc_schema = await service.create_schema(
            issuer_wallet_handle,
            request.holder_did,  # Use holder DID as issuer for demo
            "kyc_credential",
            "1.0",
            ["full_name", "kyc_level", "verification_date", "jurisdiction"]
        )
        
        # Create credential definition
        cred_def = await service.create_credential_definition(
            issuer_wallet_handle,
            request.holder_did,
            kyc_schema["schema_id"]
        )
        
        # Issue credential with KYC data
        credential_result = await service.issue_credential(
            issuer_wallet_handle,
            holder_wallet_handle,
            cred_def["cred_def_id"],
            {
                "full_name": {"raw": request.full_name, "encoded": request.full_name},
                "kyc_level": {"raw": request.kyc_level, "encoded": request.kyc_level}, 
                "verification_date": {"raw": request.verification_date, "encoded": request.verification_date},
                "jurisdiction": {"raw": request.jurisdiction, "encoded": request.jurisdiction}
            }
        )
        
        logger.info(f"Issued KYC credential to {request.holder_did}")
        
        return {
            "status": "issued",
            "schema_id": kyc_schema["schema_id"],
            "cred_def_id": cred_def["cred_def_id"],
            "credential_data": credential_result,
            "issued_at": credential_result["issued_at"]
        }
        
    except ValidationError as e:
        logger.error(f"Credential issuance failed: {e}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Unexpected error issuing credential: {e}")
        raise HTTPException(status_code=500, detail="Internal service error")

@router.post("/verify/payment-authorization")
async def verify_production_payment(
    request: VerifyPaymentRequest,
    service: ProductionIndyService = Depends(get_production_service)
):
    """Verify payment authorization using real Indy proof verification"""
    try:
        # Create proof request for payment authorization
        proof_request = {
            "name": "payment_authorization_proof",
            "version": "1.0",
            "requested_attributes": {
                "kyc_level": {
                    "name": "kyc_level",
                    "restrictions": []
                },
                "full_name": {
                    "name": "full_name", 
                    "restrictions": []
                }
            },
            "requested_predicates": {}
        }
        
        # Verify the proof using von-network
        verification_result = await service.verify_proof(
            json.dumps(proof_request),
            request.proof_json
        )
        
        if not verification_result["valid"]:
            logger.warning(f"Invalid proof for payment authorization: {request.holder_did}")
            raise HTTPException(status_code=401, detail="Invalid credentials proof")
        
        # Extract KYC level from verified proof
        proof_data = json.loads(request.proof_json)
        revealed_attrs = proof_data.get("requested_proof", {}).get("revealed_attrs", {})
        kyc_level = revealed_attrs.get("kyc_level", {}).get("raw", "basic")
        
        # Apply payment limits based on KYC level
        payment_limits = {
            "basic": 1000.0,
            "enhanced": 10000.0,
            "premium": 100000.0
        }
        
        max_amount = payment_limits.get(kyc_level, 1000.0)
        
        if request.transaction_amount > max_amount:
            logger.warning(f"Payment amount ${request.transaction_amount} exceeds limit ${max_amount} for KYC level {kyc_level}")
            raise HTTPException(
                status_code=403, 
                detail=f"Payment amount exceeds limit for KYC level {kyc_level}"
            )
        
        logger.info(f"Payment authorized for {request.holder_did}: ${request.transaction_amount}")
        
        return {
            "authorized": True,
            "kyc_level": kyc_level,
            "transaction_amount": request.transaction_amount,
            "max_allowed_amount": max_amount,
            "merchant_id": request.merchant_id,
            "verification_result": verification_result,
            "authorized_at": verification_result["verified_at"]
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Payment verification failed: {e}")
        raise HTTPException(status_code=500, detail="Payment verification error")

@router.get("/did/{did_id}")
async def get_production_did(
    did_id: str,
    service: ProductionIndyService = Depends(get_production_service)
):
    """Get DID information from von-network ledger"""
    try:
        did_info = await service.get_did_from_ledger(did_id)
        
        if not did_info:
            raise HTTPException(status_code=404, detail="DID not found on ledger")
        
        return did_info
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to retrieve DID {did_id}: {e}")
        raise HTTPException(status_code=500, detail="DID retrieval error")

@router.on_event("shutdown")
async def cleanup_production_service():
    """Clean up production service resources on shutdown"""
    global production_service
    if production_service:
        await production_service.cleanup()
        production_service = None