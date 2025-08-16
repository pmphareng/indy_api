from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from typing import Dict, Any, List, Optional
import logging
from ..services.did_service import DIDService
from ..utils.auth import sanitize_error_message

router = APIRouter(prefix="/did", tags=["did"])
did_service = DIDService()
logger = logging.getLogger(__name__)


# Request Models
class CreateDIDRequest(BaseModel):
    """Request model for DID creation"""
    seed: Optional[str] = Field(None, description="Optional seed for deterministic key generation")
    alias: Optional[str] = Field(None, description="Optional alias for the DID")


class StoreCredentialRequest(BaseModel):
    """Request model for storing credentials"""
    did: str = Field(..., description="DID identifier")
    signature: str = Field(..., description="Signature proving DID ownership")
    message: str = Field(..., description="Message that was signed")
    credential: Dict[str, Any] = Field(..., description="Verifiable credential data")


class GetCredentialsRequest(BaseModel):
    """Request model for retrieving credentials"""
    did: str = Field(..., description="DID identifier")
    signature: str = Field(..., description="Signature proving DID ownership")
    message: str = Field(..., description="Message that was signed")


class VerifyOwnershipRequest(BaseModel):
    """Request model for DID ownership verification"""
    did: str = Field(..., description="DID identifier")
    signature: str = Field(..., description="Signature to verify")
    message: str = Field(..., description="Message that was signed")


class SignMessageRequest(BaseModel):
    """Request model for message signing"""
    did: str = Field(..., description="DID identifier")
    message: str = Field(..., description="Message to sign")
    private_key: str = Field(..., description="Private key for signing")


class RevokeCredentialRequest(BaseModel):
    """Request model for credential revocation"""
    did: str = Field(..., description="DID identifier")
    signature: str = Field(..., description="Signature proving DID ownership")
    message: str = Field(..., description="Message that was signed")
    credential_id: str = Field(..., description="ID of credential to revoke")


# Response Models
class DIDResponse(BaseModel):
    """Standardized DID response"""
    success: bool
    data: Dict[str, Any] = None
    error: str = None
    message: str = None


class CredentialListResponse(BaseModel):
    """Response model for credential listing"""
    success: bool
    credentials: List[Dict[str, Any]] = []
    count: int = 0
    did: str = None
    error: str = None


class VerificationResponse(BaseModel):
    """Response model for verification operations"""
    success: bool
    verified: bool = False
    did: str = None
    error: str = None
    message: str = None


class SignatureResponse(BaseModel):
    """Response model for signing operations"""
    success: bool
    signature: str = None
    did: str = None
    error: str = None
    message: str = None


# Routes
@router.post("/create", response_model=DIDResponse)
async def create_did(request: CreateDIDRequest) -> DIDResponse:
    """Create a new DID with cryptographic keys"""
    try:
        logger.info("DID creation request received")
        
        result = await did_service.create_did(
            seed=request.seed,
            alias=request.alias
        )
        
        logger.info("DID created successfully")
        return DIDResponse(
            success=True,
            data=result,
            message="DID created successfully"
        )
        
    except Exception as e:
        logger.error(f"DID creation error: {sanitize_error_message(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="DID creation failed"
        )


@router.post("/credentials/store", response_model=DIDResponse)
async def store_credential(request: StoreCredentialRequest) -> DIDResponse:
    """Store a verifiable credential for a DID"""
    try:
        logger.info("Credential storage request received")
        
        result = await did_service.store_credential(
            did=request.did,
            credential=request.credential
        )
        
        if result:
            logger.info("Credential stored successfully")
            return DIDResponse(
                success=True,
                data={"stored": True, "did": request.did},
                message="Credential stored successfully"
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to store credential"
            )
        
    except ValueError as e:
        logger.warning(f"Credential storage validation error: {sanitize_error_message(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Credential storage error: {sanitize_error_message(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to store credential"
        )


@router.post("/credentials", response_model=CredentialListResponse)
async def get_credentials(request: GetCredentialsRequest) -> CredentialListResponse:
    """Get all credentials for a DID"""
    try:
        logger.info("Credential retrieval request received")
        
        credentials = await did_service.get_credentials(request.did)
        
        logger.info(f"Retrieved {len(credentials)} credentials")
        return CredentialListResponse(
            success=True,
            credentials=credentials,
            count=len(credentials),
            did=request.did
        )
        
    except ValueError as e:
        logger.warning(f"Credential retrieval validation error: {sanitize_error_message(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Credential retrieval error: {sanitize_error_message(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve credentials"
        )


@router.get("/document/{did}", response_model=DIDResponse)
async def get_did_document(did: str) -> DIDResponse:
    """Get DID document (public information only)"""
    try:
        logger.info("DID document retrieval request received")
        
        document = await did_service.get_did_document(did)
        
        if document:
            # Remove private information before returning
            public_doc = {
                "did": document.get("did"),
                "alias": document.get("alias"),
                "public_key": document.get("public_key"),
                "created_at": document.get("created_at"),
                "status": document.get("status"),
                "key_type": document.get("key_type")
            }
            
            logger.info("DID document retrieved successfully")
            return DIDResponse(
                success=True,
                data=public_doc,
                message="DID document retrieved successfully"
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="DID not found"
            )
        
    except ValueError as e:
        logger.warning(f"DID document validation error: {sanitize_error_message(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"DID document retrieval error: {sanitize_error_message(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve DID document"
        )


@router.post("/verify", response_model=VerificationResponse)
async def verify_ownership(request: VerifyOwnershipRequest) -> VerificationResponse:
    """Verify DID ownership through signature verification"""
    try:
        logger.info("DID ownership verification request received")
        
        is_valid = await did_service.verify_did_ownership(
            did=request.did,
            signature=request.signature,
            message=request.message
        )
        
        logger.info(f"DID ownership verification result: {is_valid}")
        return VerificationResponse(
            success=True,
            verified=is_valid,
            did=request.did,
            message="Verification completed" if is_valid else "Verification failed"
        )
        
    except ValueError as e:
        logger.warning(f"DID verification validation error: {sanitize_error_message(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"DID verification error: {sanitize_error_message(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Verification failed"
        )


@router.post("/sign", response_model=SignatureResponse)
async def sign_message(request: SignMessageRequest) -> SignatureResponse:
    """Sign a message with DID's private key"""
    try:
        logger.info("Message signing request received")
        
        signature = await did_service.sign_message(
            did=request.did,
            message=request.message,
            private_key=request.private_key
        )
        
        if signature:
            logger.info("Message signed successfully")
            return SignatureResponse(
                success=True,
                signature=signature,
                did=request.did,
                message="Message signed successfully"
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to sign message"
            )
        
    except ValueError as e:
        logger.warning(f"Message signing validation error: {sanitize_error_message(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Message signing error: {sanitize_error_message(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to sign message"
        )


@router.post("/credentials/revoke", response_model=DIDResponse)
async def revoke_credential(request: RevokeCredentialRequest) -> DIDResponse:
    """Revoke a credential"""
    try:
        logger.info("Credential revocation request received")
        
        result = await did_service.revoke_credential(
            did=request.did,
            credential_id=request.credential_id
        )
        
        if result:
            logger.info("Credential revoked successfully")
            return DIDResponse(
                success=True,
                data={
                    "revoked": True,
                    "did": request.did,
                    "credential_id": request.credential_id
                },
                message="Credential revoked successfully"
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to revoke credential"
            )
        
    except ValueError as e:
        logger.warning(f"Credential revocation validation error: {sanitize_error_message(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Credential revocation error: {sanitize_error_message(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to revoke credential"
        )


@router.get("/health")
async def health_check():
    """Health check endpoint for DID service"""
    return {
        "status": "healthy",
        "service": "did",
        "version": "1.0.0"
    }