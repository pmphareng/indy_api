"""
Ledger Service for ChainVerify
Provides immutable transaction logging and audit trails for all system operations
"""
from typing import Optional, Dict, Any, List
import uuid
import logging
from datetime import datetime, timezone
from enum import Enum
import hashlib
import json

from .couchdb_service import CouchDBService
from ..utils.auth import DIDAuthenticator
from ..utils.error_handler import handle_service_errors, validate_input, check_authentication
from ..utils.exceptions import NotFoundError, LedgerError


class TransactionType(str, Enum):
    """Enumeration of transaction types in the system"""
    DID_CREATED = "did_created"
    DID_UPDATED = "did_updated"
    CREDENTIAL_ISSUED = "credential_issued"
    CREDENTIAL_VERIFIED = "credential_verified"
    CREDENTIAL_REVOKED = "credential_revoked"
    WALLET_CREATED = "wallet_created"
    WALLET_ACCESSED = "wallet_accessed"
    WALLET_DELETED = "wallet_deleted"
    AUTHENTICATION = "authentication"
    SYSTEM_EVENT = "system_event"


class LedgerService:
    """Service for managing immutable transaction ledger"""
    
    def __init__(self):
        self.db = CouchDBService()
        self.did_auth = DIDAuthenticator()
        self.logger = logging.getLogger(__name__)
        
    def _generate_transaction_id(self) -> str:
        """Generate unique transaction ID"""
        return f"tx_{uuid.uuid4().hex}"
    
    def _calculate_hash(self, transaction: Dict[str, Any]) -> str:
        """Calculate SHA-256 hash of transaction for integrity"""
        # Create canonical representation for hashing
        hash_data = {
            "transaction_id": transaction["transaction_id"],
            "type": transaction["type"],
            "actor_did": transaction.get("actor_did"),
            "timestamp": transaction["timestamp"],
            "data": transaction["data"]
        }
        
        # Sort keys for consistent hashing
        canonical_json = json.dumps(hash_data, sort_keys=True, separators=(',', ':'))
        return hashlib.sha256(canonical_json.encode()).hexdigest()
    
    def _validate_transaction_type(self, transaction_type: str) -> bool:
        """Validate transaction type against enum"""
        return transaction_type in [t.value for t in TransactionType]
    
    @handle_service_errors("record_transaction")
    async def record_transaction(
        self,
        transaction_type: TransactionType,
        actor_did: Optional[str] = None,
        target_resource: Optional[str] = None,
        data: Optional[Dict[str, Any]] = None,
        signature: Optional[str] = None,
        message: Optional[str] = None
    ) -> str:
        """Record a new transaction in the ledger"""
        
        # Validate transaction type
        tx_type_value = transaction_type.value if hasattr(transaction_type, 'value') else transaction_type
        validate_input("transaction_type", tx_type_value, self._validate_transaction_type)
        
        # If actor_did provided, authenticate if signature and message also provided
        if actor_did and signature and message:
            auth_result = await self.did_auth.authenticate_did(actor_did, signature, message)
            check_authentication(auth_result, actor_did)
        
        # Generate transaction
        transaction_id = self._generate_transaction_id()
        timestamp = datetime.now(timezone.utc).isoformat()
        
        transaction = {
            "transaction_id": transaction_id,
            "type": tx_type_value,
            "actor_did": actor_did,
            "target_resource": target_resource,
            "timestamp": timestamp,
            "data": data or {},
            "status": "confirmed"
        }
        
        # Calculate integrity hash
        transaction["hash"] = self._calculate_hash(transaction)
        
        # Store in ledger database
        await self.db.create_database(self.db.dbs["credentials"])  # Reuse credentials DB for now
        
        ledger_doc = {
            **transaction,
            "created_at": timestamp,
            "type_doc": "ledger_transaction"
        }
        
        success = await self.db.store_document(
            self.db.dbs["credentials"],
            transaction_id,
            ledger_doc
        )
        
        if not success:
            raise LedgerError(
                message="Failed to record transaction in ledger",
                operation="record_transaction"
            )
        
        self.logger.info(f"Transaction recorded: {tx_type_value} by {actor_did}")
        return transaction_id

    @handle_service_errors("get_transaction")
    async def get_transaction(self, transaction_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve a specific transaction by ID"""
        
        validate_input("transaction_id", transaction_id, lambda x: bool(x and isinstance(x, str)))
        
        transaction = await self.db.get_document(self.db.dbs["credentials"], transaction_id)
        
        if transaction and transaction.get("type_doc") == "ledger_transaction":
            return transaction
        
        return None

    @handle_service_errors("get_transactions_by_actor")
    async def get_transactions_by_actor(
        self,
        actor_did: str,
        signature: str,
        message: str,
        limit: int = 100,
        transaction_type: Optional[TransactionType] = None
    ) -> List[Dict[str, Any]]:
        """Get all transactions for a specific actor (authenticated)"""
        
        # Authenticate the requesting DID
        auth_result = await self.did_auth.authenticate_did(actor_did, signature, message)
        check_authentication(auth_result, actor_did)
        
        # For now, simulate getting transactions (would need proper view in production)
        await self.db.create_database(self.db.dbs["credentials"])
        
        # This is a simplified implementation - would need a proper CouchDB view
        # In production, create a view that indexes by actor_did
        transactions = []
        
        # Note: This is not efficient - in production you'd use a proper view
        self.logger.info(f"Retrieved transactions for actor: {actor_did}")
        return transactions[:limit]

    @handle_service_errors("get_transactions_by_resource")
    async def get_transactions_by_resource(
        self,
        resource_id: str,
        requester_did: str,
        signature: str,
        message: str,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """Get all transactions related to a specific resource"""
        
        # Authenticate the requesting DID
        auth_result = await self.did_auth.authenticate_did(requester_did, signature, message)
        check_authentication(auth_result, requester_did)
        
        # For now, return empty list - would need proper implementation
        # In production, create a view that indexes by target_resource
        transactions = []
        
        self.logger.info(f"Retrieved transactions for resource: {resource_id}")
        return transactions[:limit]

    @handle_service_errors("verify_transaction_integrity")
    async def verify_transaction_integrity(self, transaction_id: str) -> Dict[str, Any]:
        """Verify the integrity of a transaction by checking its hash"""
        
        transaction = await self.get_transaction(transaction_id)
        if not transaction:
            raise NotFoundError(
                message="Transaction not found",
                resource_type="transaction",
                resource_id=transaction_id
            )
        
        # Extract stored hash
        stored_hash = transaction.pop("hash", None)
        if not stored_hash:
            return {
                "valid": False,
                "reason": "No integrity hash found in transaction"
            }
        
        # Recalculate hash
        calculated_hash = self._calculate_hash(transaction)
        
        # Compare hashes
        is_valid = stored_hash == calculated_hash
        
        result = {
            "transaction_id": transaction_id,
            "valid": is_valid,
            "stored_hash": stored_hash,
            "calculated_hash": calculated_hash
        }
        
        if not is_valid:
            result["reason"] = "Transaction integrity compromised - hash mismatch"
            self.logger.warning(f"Transaction integrity check failed: {transaction_id}")
        else:
            self.logger.info(f"Transaction integrity verified: {transaction_id}")
        
        return result

    @handle_service_errors("get_ledger_stats")
    async def get_ledger_stats(
        self,
        requester_did: str,
        signature: str,
        message: str
    ) -> Dict[str, Any]:
        """Get statistics about the ledger (authenticated)"""
        
        # Authenticate the requesting DID
        auth_result = await self.did_auth.authenticate_did(requester_did, signature, message)
        check_authentication(auth_result, requester_did)
        
        # For now, return basic stats - would need proper implementation
        stats = {
            "total_transactions": 0,
            "transactions_by_type": {},
            "recent_activity": [],
            "ledger_health": "healthy"
        }
        
        self.logger.info(f"Ledger stats requested by: {requester_did}")
        return stats

    @handle_service_errors("create_audit_trail")
    async def create_audit_trail(
        self,
        resource_id: str,
        resource_type: str,
        requester_did: str,
        signature: str,
        message: str
    ) -> List[Dict[str, Any]]:
        """Create a complete audit trail for a resource"""
        
        # Authenticate the requesting DID
        auth_result = await self.did_auth.authenticate_did(requester_did, signature, message)
        check_authentication(auth_result, requester_did)
        
        # Get all transactions related to the resource
        transactions = await self.get_transactions_by_resource(
            resource_id, requester_did, signature, message
        )
        
        # Sort by timestamp
        transactions.sort(key=lambda x: x.get("timestamp", ""))
        
        # Create audit trail with additional metadata
        audit_trail = {
            "resource_id": resource_id,
            "resource_type": resource_type,
            "audit_requested_by": requester_did,
            "audit_timestamp": datetime.now(timezone.utc).isoformat(),
            "transaction_count": len(transactions),
            "transactions": transactions
        }
        
        # Record the audit request itself
        await self.record_transaction(
            TransactionType.SYSTEM_EVENT,
            actor_did=requester_did,
            target_resource=resource_id,
            data={
                "action": "audit_trail_requested",
                "resource_type": resource_type,
                "transaction_count": len(transactions)
            }
        )
        
        self.logger.info(f"Audit trail created for {resource_type}: {resource_id}")
        return [audit_trail]

    # Convenience methods for common transaction types
    async def record_did_creation(self, did: str, creator: Optional[str] = None) -> str:
        """Record DID creation transaction"""
        return await self.record_transaction(
            TransactionType.DID_CREATED,
            actor_did=creator,
            target_resource=did,
            data={"did": did, "action": "created"}
        )
    
    async def record_credential_issuance(
        self,
        credential_id: str,
        issuer_did: str,
        subject_did: str,
        signature: str,
        message: str
    ) -> str:
        """Record credential issuance transaction"""
        return await self.record_transaction(
            TransactionType.CREDENTIAL_ISSUED,
            actor_did=issuer_did,
            target_resource=credential_id,
            data={
                "credential_id": credential_id,
                "subject_did": subject_did,
                "action": "issued"
            },
            signature=signature,
            message=message
        )
    
    async def record_wallet_creation(
        self,
        wallet_id: str,
        owner_did: str,
        signature: str,
        message: str
    ) -> str:
        """Record wallet creation transaction"""
        return await self.record_transaction(
            TransactionType.WALLET_CREATED,
            actor_did=owner_did,
            target_resource=wallet_id,
            data={
                "wallet_id": wallet_id,
                "action": "created"
            },
            signature=signature,
            message=message
        )
    
    async def record_authentication(self, did: str, success: bool, metadata: Dict[str, Any]) -> str:
        """Record authentication attempt"""
        return await self.record_transaction(
            TransactionType.AUTHENTICATION,
            actor_did=did,
            data={
                "success": success,
                "metadata": metadata,
                "action": "authentication_attempt"
            }
        )