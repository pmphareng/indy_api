from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from typing import Dict, Any, List
import logging
from ..services.wallet_service import WalletService
from ..utils.auth import sanitize_error_message

router = APIRouter(prefix="/wallet", tags=["wallet"])
wallet_service = WalletService()
logger = logging.getLogger(__name__)


class DIDAuthRequest(BaseModel):
    """Base model for DID authentication"""
    did: str = Field(..., description="DID identifier")
    signature: str = Field(..., description="Signature proving DID ownership")
    message: str = Field(..., description="Message that was signed")


class CreateWalletRequest(DIDAuthRequest):
    """Request model for wallet creation"""
    wallet_name: str = Field(..., min_length=3, max_length=50, description="Wallet name")
    wallet_key: str = Field(..., min_length=8, description="Wallet encryption key")


class WalletOperationRequest(DIDAuthRequest):
    """Request model for wallet operations"""
    pass


class WalletResponse(BaseModel):
    """Standardized wallet response"""
    success: bool
    data: Dict[str, Any] = None
    error: str = None
    message: str = None


class WalletListResponse(BaseModel):
    """Response model for wallet listing"""
    success: bool
    wallets: List[Dict[str, Any]] = []
    count: int = 0
    did: str = None
    error: str = None


@router.post("/create", response_model=WalletResponse)
async def create_wallet(request: CreateWalletRequest) -> WalletResponse:
    """Create a new wallet with DID authentication"""
    try:
        logger.info("Wallet creation request received")
        
        result = await wallet_service.create_wallet(
            wallet_name=request.wallet_name,
            wallet_key=request.wallet_key,
            did=request.did,
            signature=request.signature,
            message=request.message
        )
        
        logger.info("Wallet created successfully")
        return WalletResponse(
            success=True,
            data=result,
            message="Wallet created successfully"
        )
        
    except ValueError as e:
        logger.warning(f"Wallet creation validation error: {sanitize_error_message(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Wallet creation error: {sanitize_error_message(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Wallet creation failed"
        )


@router.post("/{wallet_id}", response_model=WalletResponse)
async def get_wallet(wallet_id: str, request: WalletOperationRequest) -> WalletResponse:
    """Get wallet details with DID authentication"""
    try:
        logger.info("Wallet retrieval request received")
        
        result = await wallet_service.get_wallet(
            wallet_id=wallet_id,
            did=request.did,
            signature=request.signature,
            message=request.message
        )
        
        logger.info("Wallet retrieved successfully")
        return WalletResponse(
            success=True,
            data=result,
            message="Wallet retrieved successfully"
        )
        
    except ValueError as e:
        logger.warning(f"Wallet retrieval validation error: {sanitize_error_message(e)}")
        if "not found" in str(e).lower() or "access denied" in str(e).lower():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(e)
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Wallet retrieval error: {sanitize_error_message(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve wallet"
        )


@router.delete("/{wallet_id}", response_model=WalletResponse)
async def delete_wallet(wallet_id: str, request: WalletOperationRequest) -> WalletResponse:
    """Delete wallet with DID authentication"""
    try:
        logger.info("Wallet deletion request received")
        
        result = await wallet_service.delete_wallet(
            wallet_id=wallet_id,
            did=request.did,
            signature=request.signature,
            message=request.message
        )
        
        logger.info("Wallet deleted successfully")
        return WalletResponse(
            success=True,
            data=result,
            message="Wallet deleted successfully"
        )
        
    except ValueError as e:
        logger.warning(f"Wallet deletion validation error: {sanitize_error_message(e)}")
        if "not found" in str(e).lower() or "access denied" in str(e).lower():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(e)
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Wallet deletion error: {sanitize_error_message(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete wallet"
        )


@router.post("/list", response_model=WalletListResponse)
async def list_wallets(request: WalletOperationRequest) -> WalletListResponse:
    """List wallets owned by DID"""
    try:
        logger.info("Wallet list request received")
        
        result = await wallet_service.list_wallets(
            did=request.did,
            signature=request.signature,
            message=request.message
        )
        
        logger.info(f"Retrieved {result.get('count', 0)} wallets")
        return WalletListResponse(
            success=True,
            wallets=result.get("wallets", []),
            count=result.get("count", 0),
            did=result.get("did")
        )
        
    except ValueError as e:
        logger.warning(f"Wallet list validation error: {sanitize_error_message(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Wallet list error: {sanitize_error_message(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list wallets"
        )


@router.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "service": "wallet",
        "version": "1.0.0"
    }