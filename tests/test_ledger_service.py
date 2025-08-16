"""
Test suite for LedgerService
Tests transaction recording, integrity verification, and audit trails
"""
import pytest
import asyncio
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch
import hashlib
import json

from app.services.ledger_service import LedgerService, TransactionType
from app.utils.exceptions import ValidationError, AuthenticationError, NotFoundError, LedgerError


class TestLedgerService:
    """Test cases for LedgerService"""

    @pytest.fixture
    def mock_couchdb_service(self):
        """Mock CouchDB service"""
        mock_db = AsyncMock()
        mock_db.dbs = {
            "credentials": "test_credentials",
            "dids": "test_dids", 
            "wallets": "test_wallets"
        }
        mock_db.create_database = AsyncMock(return_value=True)
        mock_db.store_document = AsyncMock(return_value=True)
        mock_db.get_document = AsyncMock(return_value=None)
        return mock_db

    @pytest.fixture
    def mock_did_authenticator(self):
        """Mock DID authenticator"""
        mock_auth = AsyncMock()
        mock_auth.authenticate_did = AsyncMock(return_value={"authenticated": True})
        return mock_auth

    @pytest.fixture
    def ledger_service(self, mock_couchdb_service, mock_did_authenticator):
        """Create LedgerService with mocked dependencies"""
        service = LedgerService()
        service.db = mock_couchdb_service
        service.did_auth = mock_did_authenticator
        return service

    @pytest.mark.asyncio
    async def test_generate_transaction_id(self, ledger_service):
        """Test transaction ID generation"""
        tx_id = ledger_service._generate_transaction_id()
        
        assert tx_id.startswith("tx_")
        assert len(tx_id) == 35  # "tx_" + 32 hex chars
        
        # Generate another and ensure they're different
        tx_id2 = ledger_service._generate_transaction_id()
        assert tx_id != tx_id2

    def test_calculate_hash(self, ledger_service):
        """Test transaction hash calculation"""
        transaction = {
            "transaction_id": "tx_test123",
            "type": "test_transaction",
            "actor_did": "did:key:test123",
            "timestamp": "2024-01-01T00:00:00Z",
            "data": {"test": "data"}
        }
        
        hash1 = ledger_service._calculate_hash(transaction)
        hash2 = ledger_service._calculate_hash(transaction)
        
        # Same transaction should produce same hash
        assert hash1 == hash2
        assert len(hash1) == 64  # SHA-256 hex string
        
        # Modified transaction should produce different hash
        transaction["data"]["test"] = "modified"
        hash3 = ledger_service._calculate_hash(transaction)
        assert hash1 != hash3

    def test_validate_transaction_type(self, ledger_service):
        """Test transaction type validation"""
        assert ledger_service._validate_transaction_type("did_created") is True
        assert ledger_service._validate_transaction_type("credential_issued") is True
        assert ledger_service._validate_transaction_type("invalid_type") is False

    @pytest.mark.asyncio
    async def test_record_transaction_success(self, ledger_service):
        """Test successful transaction recording"""
        
        transaction_id = await ledger_service.record_transaction(
            TransactionType.DID_CREATED,
            actor_did="did:key:test123",
            target_resource="did:key:target123",
            data={"test": "data"}
        )
        
        # Verify transaction ID format
        assert transaction_id.startswith("tx_")
        
        # Verify database calls
        ledger_service.db.create_database.assert_called_once()
        ledger_service.db.store_document.assert_called_once()
        
        # Get the stored document
        call_args = ledger_service.db.store_document.call_args
        stored_doc = call_args[0][2]  # Third argument is the document
        
        assert stored_doc["type"] == "did_created"
        assert stored_doc["actor_did"] == "did:key:test123"
        assert stored_doc["target_resource"] == "did:key:target123"
        assert stored_doc["status"] == "confirmed"
        assert "hash" in stored_doc
        assert "timestamp" in stored_doc

    @pytest.mark.asyncio
    async def test_record_transaction_with_authentication(self, ledger_service):
        """Test transaction recording with DID authentication"""
        
        transaction_id = await ledger_service.record_transaction(
            TransactionType.CREDENTIAL_ISSUED,
            actor_did="did:key:issuer123",
            signature="test_signature",
            message="test_message",
            data={"credential": "test"}
        )
        
        # Verify authentication was called
        ledger_service.did_auth.authenticate_did.assert_called_once_with(
            "did:key:issuer123", "test_signature", "test_message"
        )
        
        assert transaction_id.startswith("tx_")

    @pytest.mark.asyncio
    async def test_record_transaction_authentication_failure(self, ledger_service):
        """Test transaction recording with failed authentication"""
        
        ledger_service.did_auth.authenticate_did = AsyncMock(
            return_value={"authenticated": False, "error": "Invalid signature"}
        )
        
        with pytest.raises(AuthenticationError):
            await ledger_service.record_transaction(
                TransactionType.CREDENTIAL_ISSUED,
                actor_did="did:key:issuer123",
                signature="invalid_signature",
                message="test_message"
            )

    @pytest.mark.asyncio
    async def test_record_transaction_invalid_type(self, ledger_service):
        """Test transaction recording with invalid type"""
        
        with pytest.raises(ValidationError):
            await ledger_service.record_transaction(
                "invalid_transaction_type",
                actor_did="did:key:test123"
            )

    @pytest.mark.asyncio
    async def test_record_transaction_storage_failure(self, ledger_service):
        """Test transaction recording when storage fails"""
        
        ledger_service.db.store_document = AsyncMock(return_value=False)
        
        with pytest.raises(LedgerError):
            await ledger_service.record_transaction(
                TransactionType.DID_CREATED,
                actor_did="did:key:test123"
            )

    @pytest.mark.asyncio
    async def test_get_transaction_success(self, ledger_service):
        """Test successful transaction retrieval"""
        
        mock_transaction = {
            "transaction_id": "tx_test123",
            "type": "did_created",
            "type_doc": "ledger_transaction",
            "actor_did": "did:key:test123"
        }
        
        ledger_service.db.get_document = AsyncMock(return_value=mock_transaction)
        
        result = await ledger_service.get_transaction("tx_test123")
        
        assert result == mock_transaction
        ledger_service.db.get_document.assert_called_once_with(
            ledger_service.db.dbs["credentials"], "tx_test123"
        )

    @pytest.mark.asyncio
    async def test_get_transaction_not_found(self, ledger_service):
        """Test transaction retrieval when transaction doesn't exist"""
        
        ledger_service.db.get_document = AsyncMock(return_value=None)
        
        result = await ledger_service.get_transaction("tx_nonexistent")
        
        assert result is None

    @pytest.mark.asyncio
    async def test_get_transaction_wrong_type(self, ledger_service):
        """Test transaction retrieval for non-ledger document"""
        
        mock_doc = {
            "transaction_id": "tx_test123",
            "type_doc": "not_ledger_transaction"
        }
        
        ledger_service.db.get_document = AsyncMock(return_value=mock_doc)
        
        result = await ledger_service.get_transaction("tx_test123")
        
        assert result is None

    @pytest.mark.asyncio
    async def test_get_transactions_by_actor(self, ledger_service):
        """Test getting transactions by actor DID"""
        
        result = await ledger_service.get_transactions_by_actor(
            "did:key:actor123",
            "test_signature",
            "test_message",
            limit=50
        )
        
        # Verify authentication
        ledger_service.did_auth.authenticate_did.assert_called_once_with(
            "did:key:actor123", "test_signature", "test_message"
        )
        
        # For now, returns empty list (implementation placeholder)
        assert isinstance(result, list)

    @pytest.mark.asyncio
    async def test_verify_transaction_integrity_valid(self, ledger_service):
        """Test transaction integrity verification for valid transaction"""
        
        # Create a transaction with proper hash
        transaction = {
            "transaction_id": "tx_test123",
            "type": "did_created",
            "actor_did": "did:key:test123",
            "timestamp": "2024-01-01T00:00:00Z",
            "data": {"test": "data"},
            "type_doc": "ledger_transaction"
        }
        
        # Calculate the expected hash
        expected_hash = ledger_service._calculate_hash(transaction)
        transaction["hash"] = expected_hash
        
        ledger_service.db.get_document = AsyncMock(return_value=transaction)
        
        result = await ledger_service.verify_transaction_integrity("tx_test123")
        
        assert result["valid"] is True
        assert result["transaction_id"] == "tx_test123"
        assert result["stored_hash"] == expected_hash
        assert result["calculated_hash"] == expected_hash

    @pytest.mark.asyncio
    async def test_verify_transaction_integrity_invalid(self, ledger_service):
        """Test transaction integrity verification for tampered transaction"""
        
        transaction = {
            "transaction_id": "tx_test123",
            "type": "did_created",
            "actor_did": "did:key:test123",
            "timestamp": "2024-01-01T00:00:00Z",
            "data": {"test": "data"},
            "hash": "invalid_hash",
            "type_doc": "ledger_transaction"
        }
        
        ledger_service.db.get_document = AsyncMock(return_value=transaction)
        
        result = await ledger_service.verify_transaction_integrity("tx_test123")
        
        assert result["valid"] is False
        assert "reason" in result
        assert "hash mismatch" in result["reason"]

    @pytest.mark.asyncio
    async def test_verify_transaction_integrity_no_hash(self, ledger_service):
        """Test transaction integrity verification for transaction without hash"""
        
        transaction = {
            "transaction_id": "tx_test123",
            "type": "did_created",
            "type_doc": "ledger_transaction"
        }
        
        ledger_service.db.get_document = AsyncMock(return_value=transaction)
        
        result = await ledger_service.verify_transaction_integrity("tx_test123")
        
        assert result["valid"] is False
        assert "No integrity hash found" in result["reason"]

    @pytest.mark.asyncio
    async def test_verify_transaction_integrity_not_found(self, ledger_service):
        """Test transaction integrity verification for non-existent transaction"""
        
        ledger_service.db.get_document = AsyncMock(return_value=None)
        
        with pytest.raises(NotFoundError):
            await ledger_service.verify_transaction_integrity("tx_nonexistent")

    @pytest.mark.asyncio
    async def test_get_ledger_stats(self, ledger_service):
        """Test getting ledger statistics"""
        
        result = await ledger_service.get_ledger_stats(
            "did:key:admin123",
            "test_signature", 
            "test_message"
        )
        
        # Verify authentication
        ledger_service.did_auth.authenticate_did.assert_called_once()
        
        # Verify stats structure
        assert "total_transactions" in result
        assert "transactions_by_type" in result
        assert "recent_activity" in result
        assert "ledger_health" in result

    @pytest.mark.asyncio
    async def test_create_audit_trail(self, ledger_service):
        """Test creating audit trail for a resource"""
        
        # Mock the get_transactions_by_resource method
        with patch.object(ledger_service, 'get_transactions_by_resource', 
                         return_value=[]) as mock_get_transactions:
            
            result = await ledger_service.create_audit_trail(
                "resource123",
                "credential",
                "did:key:auditor123",
                "test_signature",
                "test_message"
            )
            
            # Verify authentication and resource query
            ledger_service.did_auth.authenticate_did.assert_called()
            mock_get_transactions.assert_called_once()
            
            # Verify audit trail structure
            assert len(result) == 1
            audit_trail = result[0]
            assert audit_trail["resource_id"] == "resource123"
            assert audit_trail["resource_type"] == "credential"
            assert audit_trail["audit_requested_by"] == "did:key:auditor123"

    @pytest.mark.asyncio
    async def test_convenience_methods(self, ledger_service):
        """Test convenience methods for common transaction types"""
        
        # Test DID creation recording
        tx_id1 = await ledger_service.record_did_creation(
            "did:key:new123", 
            "did:key:creator123"
        )
        assert tx_id1.startswith("tx_")
        
        # Test credential issuance recording  
        tx_id2 = await ledger_service.record_credential_issuance(
            "cred123",
            "did:key:issuer123",
            "did:key:subject123", 
            "signature",
            "message"
        )
        assert tx_id2.startswith("tx_")
        
        # Test wallet creation recording
        tx_id3 = await ledger_service.record_wallet_creation(
            "wallet123",
            "did:key:owner123",
            "signature", 
            "message"
        )
        assert tx_id3.startswith("tx_")
        
        # Test authentication recording
        tx_id4 = await ledger_service.record_authentication(
            "did:key:user123",
            True,
            {"ip": "127.0.0.1"}
        )
        assert tx_id4.startswith("tx_")

    @pytest.mark.asyncio
    async def test_record_transaction_without_actor(self, ledger_service):
        """Test recording system transactions without actor DID"""
        
        tx_id = await ledger_service.record_transaction(
            TransactionType.SYSTEM_EVENT,
            data={"event": "system_startup"}
        )
        
        assert tx_id.startswith("tx_")
        
        # Verify no authentication was attempted
        ledger_service.did_auth.authenticate_did.assert_not_called()

    def test_transaction_type_enum(self):
        """Test TransactionType enum values"""
        
        expected_types = [
            "did_created", "did_updated", "credential_issued", 
            "credential_verified", "credential_revoked",
            "wallet_created", "wallet_accessed", "wallet_deleted",
            "authentication", "system_event"
        ]
        
        actual_types = [t.value for t in TransactionType]
        
        for expected in expected_types:
            assert expected in actual_types

    @pytest.mark.asyncio 
    async def test_error_handling_propagation(self, ledger_service):
        """Test that service errors are properly handled by decorators"""
        
        # Mock database to raise an exception
        ledger_service.db.create_database = AsyncMock(side_effect=Exception("Database error"))
        
        with pytest.raises(Exception):
            await ledger_service.record_transaction(TransactionType.DID_CREATED)


if __name__ == "__main__":
    pytest.main([__file__])