"""
Ledger API Routes
Provides endpoints for transaction logging, integrity verification, and audit trails
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
import logging

from ..services.ledger_service import LedgerService, TransactionType
from ..utils.exceptions import ValidationError, AuthenticationError, NotFoundError, LedgerError

router = APIRouter(prefix="/ledger", tags=["Ledger"])
logger = logging.getLogger(__name__)


# Pydantic models for request/response
class TransactionRequest(BaseModel):
    """Request model for recording transactions"""
    transaction_type: TransactionType
    actor_did: Optional[str] = None
    target_resource: Optional[str] = None
    data: Optional[Dict[str, Any]] = None
    signature: Optional[str] = None
    message: Optional[str] = None

class TransactionResponse(BaseModel):
    """Response model for transaction operations"""
    success: bool
    transaction_id: Optional[str] = None
    message: str

class TransactionDetailResponse(BaseModel):
    """Response model for transaction details"""
    success: bool
    transaction: Optional[Dict[str, Any]] = None
    message: str

class IntegrityCheckResponse(BaseModel):
    """Response model for integrity verification"""
    success: bool
    transaction_id: str
    valid: bool
    stored_hash: Optional[str] = None
    calculated_hash: Optional[str] = None
    reason: Optional[str] = None

class AuditTrailRequest(BaseModel):
    """Request model for audit trail creation"""
    resource_id: str = Field(..., description="ID of the resource to audit")
    resource_type: str = Field(..., description="Type of resource (e.g., 'credential', 'wallet')")
    requester_did: str = Field(..., description="DID of the audit requester")
    signature: str = Field(..., description="Digital signature for authentication")
    message: str = Field(..., description="Message that was signed")

class LedgerStatsRequest(BaseModel):
    """Request model for ledger statistics"""
    requester_did: str = Field(..., description="DID of the requester")
    signature: str = Field(..., description="Digital signature for authentication") 
    message: str = Field(..., description="Message that was signed")


# Dependency injection
def get_ledger_service() -> LedgerService:
    """Dependency to get LedgerService instance"""
    return LedgerService()


@router.post("/transactions", response_model=TransactionResponse)
async def record_transaction(
    request: TransactionRequest,
    ledger_service: LedgerService = Depends(get_ledger_service)
) -> TransactionResponse:
    """
    Record a new transaction in the ledger
    
    This endpoint allows recording of various types of transactions including
    DID operations, credential management, wallet operations, and system events.
    """
    try:
        transaction_id = await ledger_service.record_transaction(
            transaction_type=request.transaction_type,
            actor_did=request.actor_did,
            target_resource=request.target_resource,
            data=request.data,
            signature=request.signature,
            message=request.message
        )
        
        return TransactionResponse(
            success=True,
            transaction_id=transaction_id,
            message="Transaction recorded successfully"
        )
        
    except (ValidationError, AuthenticationError, LedgerError) as e:
        # These are handled by error middleware, but we can also handle them here
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/transactions/{transaction_id}", response_model=TransactionDetailResponse)
async def get_transaction(
    transaction_id: str,
    ledger_service: LedgerService = Depends(get_ledger_service)
) -> TransactionDetailResponse:
    """
    Retrieve a specific transaction by ID
    
    Returns the complete transaction details including hash, timestamp,
    actor information, and transaction data.
    """
    try:
        transaction = await ledger_service.get_transaction(transaction_id)
        
        if transaction:
            return TransactionDetailResponse(
                success=True,
                transaction=transaction,
                message="Transaction retrieved successfully"
            )
        else:
            return TransactionDetailResponse(
                success=False,
                message="Transaction not found"
            )
            
    except Exception as e:
        raise HTTPException(status_code=500, detail="Failed to retrieve transaction")


@router.get("/transactions/actor/{actor_did}")
async def get_transactions_by_actor(
    actor_did: str,
    signature: str = Query(..., description="Digital signature for authentication"),
    message: str = Query(..., description="Message that was signed"),
    limit: int = Query(100, le=1000, description="Maximum number of transactions to return"),
    transaction_type: Optional[str] = Query(None, description="Filter by transaction type"),
    ledger_service: LedgerService = Depends(get_ledger_service)
):
    """
    Get all transactions for a specific actor DID (authenticated)
    
    Returns a list of transactions where the specified DID was the actor.
    Requires authentication via signature verification.
    """
    try:
        # Convert string to TransactionType if provided
        tx_type = None
        if transaction_type:
            try:
                tx_type = TransactionType(transaction_type)
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid transaction type")
        
        transactions = await ledger_service.get_transactions_by_actor(
            actor_did=actor_did,
            signature=signature,
            message=message,
            limit=limit,
            transaction_type=tx_type
        )
        
        return {
            "success": True,
            "actor_did": actor_did,
            "transaction_count": len(transactions),
            "transactions": transactions,
            "message": "Transactions retrieved successfully"
        }
        
    except AuthenticationError as e:
        raise HTTPException(status_code=401, detail=str(e))


@router.get("/transactions/resource/{resource_id}")
async def get_transactions_by_resource(
    resource_id: str,
    requester_did: str = Query(..., description="DID of the requester"),
    signature: str = Query(..., description="Digital signature for authentication"),
    message: str = Query(..., description="Message that was signed"),
    limit: int = Query(100, le=1000, description="Maximum number of transactions to return"),
    ledger_service: LedgerService = Depends(get_ledger_service)
):
    """
    Get all transactions related to a specific resource
    
    Returns a list of transactions that reference the specified resource.
    Requires authentication via signature verification.
    """
    try:
        transactions = await ledger_service.get_transactions_by_resource(
            resource_id=resource_id,
            requester_did=requester_did,
            signature=signature,
            message=message,
            limit=limit
        )
        
        return {
            "success": True,
            "resource_id": resource_id,
            "transaction_count": len(transactions),
            "transactions": transactions,
            "message": "Resource transactions retrieved successfully"
        }
        
    except AuthenticationError as e:
        raise HTTPException(status_code=401, detail=str(e))


@router.get("/transactions/{transaction_id}/verify", response_model=IntegrityCheckResponse)
async def verify_transaction_integrity(
    transaction_id: str,
    ledger_service: LedgerService = Depends(get_ledger_service)
) -> IntegrityCheckResponse:
    """
    Verify the integrity of a transaction
    
    Checks that the transaction has not been tampered with by
    recalculating and comparing cryptographic hashes.
    """
    try:
        result = await ledger_service.verify_transaction_integrity(transaction_id)
        
        return IntegrityCheckResponse(
            success=True,
            transaction_id=transaction_id,
            valid=result["valid"],
            stored_hash=result.get("stored_hash"),
            calculated_hash=result.get("calculated_hash"),
            reason=result.get("reason")
        )
        
    except NotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/audit-trail")
async def create_audit_trail(
    request: AuditTrailRequest,
    ledger_service: LedgerService = Depends(get_ledger_service)
):
    """
    Create a complete audit trail for a resource
    
    Returns all transactions related to a specific resource in chronological order,
    providing a complete audit history. Requires authentication.
    """
    try:
        audit_trail = await ledger_service.create_audit_trail(
            resource_id=request.resource_id,
            resource_type=request.resource_type,
            requester_did=request.requester_did,
            signature=request.signature,
            message=request.message
        )
        
        return {
            "success": True,
            "audit_trail": audit_trail,
            "message": "Audit trail created successfully"
        }
        
    except AuthenticationError as e:
        raise HTTPException(status_code=401, detail=str(e))


@router.post("/stats")
async def get_ledger_statistics(
    request: LedgerStatsRequest,
    ledger_service: LedgerService = Depends(get_ledger_service)
):
    """
    Get ledger statistics and health information
    
    Returns aggregate information about the ledger including transaction counts,
    recent activity, and system health metrics. Requires authentication.
    """
    try:
        stats = await ledger_service.get_ledger_stats(
            requester_did=request.requester_did,
            signature=request.signature,
            message=request.message
        )
        
        return {
            "success": True,
            "stats": stats,
            "message": "Ledger statistics retrieved successfully"
        }
        
    except AuthenticationError as e:
        raise HTTPException(status_code=401, detail=str(e))


# Convenience endpoints for common transaction types
@router.post("/transactions/did-creation")
async def record_did_creation(
    did: str = Query(..., description="The DID that was created"),
    creator: Optional[str] = Query(None, description="DID of the creator (optional)"),
    ledger_service: LedgerService = Depends(get_ledger_service)
):
    """
    Convenience endpoint for recording DID creation
    """
    try:
        transaction_id = await ledger_service.record_did_creation(did, creator)
        
        return TransactionResponse(
            success=True,
            transaction_id=transaction_id,
            message="DID creation transaction recorded"
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/transactions/credential-issuance")
async def record_credential_issuance(
    credential_id: str = Query(..., description="ID of the issued credential"),
    issuer_did: str = Query(..., description="DID of the issuer"),
    subject_did: str = Query(..., description="DID of the credential subject"),
    signature: str = Query(..., description="Issuer's digital signature"),
    message: str = Query(..., description="Message that was signed"),
    ledger_service: LedgerService = Depends(get_ledger_service)
):
    """
    Convenience endpoint for recording credential issuance
    """
    try:
        transaction_id = await ledger_service.record_credential_issuance(
            credential_id=credential_id,
            issuer_did=issuer_did,
            subject_did=subject_did,
            signature=signature,
            message=message
        )
        
        return TransactionResponse(
            success=True,
            transaction_id=transaction_id,
            message="Credential issuance transaction recorded"
        )
        
    except AuthenticationError as e:
        raise HTTPException(status_code=401, detail=str(e))


@router.post("/transactions/wallet-creation")
async def record_wallet_creation(
    wallet_id: str = Query(..., description="ID of the created wallet"),
    owner_did: str = Query(..., description="DID of the wallet owner"),
    signature: str = Query(..., description="Owner's digital signature"),
    message: str = Query(..., description="Message that was signed"),
    ledger_service: LedgerService = Depends(get_ledger_service)
):
    """
    Convenience endpoint for recording wallet creation
    """
    try:
        transaction_id = await ledger_service.record_wallet_creation(
            wallet_id=wallet_id,
            owner_did=owner_did,
            signature=signature,
            message=message
        )
        
        return TransactionResponse(
            success=True,
            transaction_id=transaction_id,
            message="Wallet creation transaction recorded"
        )
        
    except AuthenticationError as e:
        raise HTTPException(status_code=401, detail=str(e))


@router.get("/health")
async def ledger_health_check():
    """
    Health check endpoint for ledger service
    """
    return {
        "status": "healthy",
        "service": "ledger",
        "timestamp": datetime.utcnow().isoformat(),
        "message": "Ledger service is operational"
    }