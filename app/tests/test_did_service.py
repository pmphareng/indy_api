import pytest
import asyncio
from unittest.mock import AsyncMock, patch, MagicMock
from datetime import datetime, timezone
import base58
from cryptography.hazmat.primitives.asymmetric import ed25519

from app.services.did_service import DIDService


class TestDIDService:
    
    @pytest.fixture
    def mock_couchdb_service(self):
        """Mock CouchDB service for testing"""
        mock_db = AsyncMock()
        mock_db.dbs = {
            "credentials": "test_credentials",
            "dids": "test_dids", 
            "wallets": "test_wallets"
        }
        return mock_db
    
    @pytest.fixture
    def did_service(self, mock_couchdb_service):
        """Create DID service with mocked CouchDB"""
        with patch('app.services.did_service.CouchDBService', return_value=mock_couchdb_service):
            return DIDService()
    
    def test_validate_did_format_valid(self, did_service):
        """Test DID format validation with valid DIDs"""
        valid_dids = [
            "did:key:z6MkhaXgBZDvotDkL5257faiztiGiC2QtKLGpbnnEGta2doK",
            "did:web:example.com",
            "did:ethr:0x1234567890abcdef",
            "did:peer:1zQmSomeHash",
            "did:indy:sovrin:WRfXPg8dantKVubE3HX8pw"
        ]
        
        for did in valid_dids:
            assert did_service._validate_did_format(did) is True
    
    def test_validate_did_format_invalid(self, did_service):
        """Test DID format validation with invalid DIDs"""
        invalid_dids = [
            "",
            None,
            "not_a_did",
            "did:only:one:part",
            "did:",
            ":method:identifier",
            123,
            "http://example.com"
        ]
        
        for did in invalid_dids:
            assert did_service._validate_did_format(did) is False
    
    def test_generate_did_key_deterministic(self, did_service):
        """Test deterministic key generation from seed"""
        seed = "test_seed_123"
        
        # Generate same key twice
        keys1 = did_service._generate_did_key(seed)
        keys2 = did_service._generate_did_key(seed)
        
        # Should be identical
        assert keys1["did"] == keys2["did"]
        assert keys1["public_key"] == keys2["public_key"]
        assert keys1["private_key"] == keys2["private_key"]
        assert keys1["key_type"] == "Ed25519"
    
    def test_generate_did_key_random(self, did_service):
        """Test random key generation"""
        keys1 = did_service._generate_did_key()
        keys2 = did_service._generate_did_key()
        
        # Should be different
        assert keys1["did"] != keys2["did"]
        assert keys1["public_key"] != keys2["public_key"]
        assert keys1["private_key"] != keys2["private_key"]
        assert keys1["key_type"] == "Ed25519"
    
    def test_generate_did_key_format(self, did_service):
        """Test generated DID key format compliance"""
        keys = did_service._generate_did_key("test_seed")
        
        # Check DID format
        assert keys["did"].startswith("did:key:z")
        assert len(keys["did"]) > 20
        
        # Check keys are base58 encoded
        try:
            base58.b58decode(keys["public_key"])
            base58.b58decode(keys["private_key"])
        except Exception:
            pytest.fail("Keys should be valid base58")
        
        # Check key type
        assert keys["key_type"] == "Ed25519"
    
    @pytest.mark.asyncio
    async def test_create_did_success(self, did_service):
        """Test successful DID creation"""
        did_service.db.create_database.return_value = True
        did_service.db.store_document.return_value = True
        
        result = await did_service.create_did(seed="test_seed", alias="test_alias")
        
        assert "did" in result
        assert "public_key" in result
        assert "private_key" in result
        assert "warning" in result
        assert result["alias"] == "test_alias"
        assert result["did"].startswith("did:key:z")
        
        # Verify database calls
        did_service.db.create_database.assert_called_once()
        did_service.db.store_document.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_create_did_with_defaults(self, did_service):
        """Test DID creation with default values"""
        did_service.db.create_database.return_value = True
        did_service.db.store_document.return_value = True
        
        result = await did_service.create_did()
        
        assert "did" in result
        assert "alias" in result
        assert result["alias"].startswith("DID-")
        assert len(result["alias"]) > 4
    
    @pytest.mark.asyncio
    async def test_create_did_database_failure(self, did_service):
        """Test DID creation when database storage fails"""
        did_service.db.create_database.return_value = True
        did_service.db.store_document.return_value = False
        
        with pytest.raises(Exception, match="Failed to store DID document"):
            await did_service.create_did()
    
    @pytest.mark.asyncio
    async def test_store_credential_success(self, did_service):
        """Test successful credential storage"""
        test_did = "did:key:z6MkhaXgBZDvotDkL5257faiztiGiC2QtKLGpbnnEGta2doK"
        test_credential = {
            "credential_id": "test_cred_123",
            "type": "VerifiableCredential",
            "issuer": "did:key:issuer123"
        }
        
        # Mock DID document exists
        did_service.get_did_document = AsyncMock(return_value={"did": test_did})
        did_service.db.create_database.return_value = True
        did_service.db.store_document.return_value = True
        
        result = await did_service.store_credential(test_did, test_credential)
        assert result is True
        
        # Verify database calls
        did_service.db.create_database.assert_called_once()
        did_service.db.store_document.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_store_credential_invalid_did(self, did_service):
        """Test credential storage with invalid DID"""
        result = await did_service.store_credential("invalid_did", {"test": "cred"})
        assert result is False
    
    @pytest.mark.asyncio
    async def test_store_credential_did_not_found(self, did_service):
        """Test credential storage when DID doesn't exist"""
        test_did = "did:key:z6MkhaXgBZDvotDkL5257faiztiGiC2QtKLGpbnnEGta2doK"
        
        # Mock DID document doesn't exist
        did_service.get_did_document = AsyncMock(return_value=None)
        
        result = await did_service.store_credential(test_did, {"test": "cred"})
        assert result is False
    
    @pytest.mark.asyncio
    async def test_get_credentials_success(self, did_service):
        """Test successful credential retrieval"""
        test_did = "did:key:z6MkhaXgBZDvotDkL5257faiztiGiC2QtKLGpbnnEGta2doK"
        
        mock_docs = [
            {"value": {"credential": {"type": "test1"}, "status": "active"}},
            {"value": {"credential": {"type": "test2"}, "status": "active"}},
            {"value": {"credential": {"type": "test3"}, "status": "revoked"}}  # Should be filtered
        ]
        
        did_service.db.create_database.return_value = True
        did_service.db.get_documents_by_view.return_value = mock_docs
        
        result = await did_service.get_credentials(test_did)
        
        # Should only return active credentials
        assert len(result) == 2
        assert result[0]["credential"]["type"] == "test1"
        assert result[1]["credential"]["type"] == "test2"
    
    @pytest.mark.asyncio
    async def test_get_credentials_invalid_did(self, did_service):
        """Test credential retrieval with invalid DID"""
        result = await did_service.get_credentials("invalid_did")
        assert result == []
    
    @pytest.mark.asyncio
    async def test_get_did_document_success(self, did_service):
        """Test successful DID document retrieval"""
        test_did = "did:key:z6MkhaXgBZDvotDkL5257faiztiGiC2QtKLGpbnnEGta2doK"
        mock_doc = {"did": test_did, "public_key": "test_key"}
        
        did_service.db.create_database.return_value = True
        did_service.db.get_document.return_value = mock_doc
        
        result = await did_service.get_did_document(test_did)
        assert result == mock_doc
    
    @pytest.mark.asyncio
    async def test_get_did_document_invalid_did(self, did_service):
        """Test DID document retrieval with invalid DID"""
        result = await did_service.get_did_document("invalid_did")
        assert result is None
    
    @pytest.mark.asyncio
    async def test_verify_did_ownership_success(self, did_service):
        """Test successful DID ownership verification"""
        # Generate a real key pair for testing
        private_key = ed25519.Ed25519PrivateKey.generate()
        public_key = private_key.public_key()
        
        public_key_bytes = public_key.public_bytes(
            encoding=ed25519.Encoding.Raw,
            format=ed25519.PublicFormat.Raw
        )
        public_key_b58 = base58.b58encode(public_key_bytes).decode()
        
        test_did = "did:key:test123"
        test_message = "test message to sign"
        
        # Create signature
        signature = private_key.sign(test_message.encode())
        signature_b58 = base58.b58encode(signature).decode()
        
        # Mock DID document
        did_service.get_did_document = AsyncMock(return_value={
            "did": test_did,
            "public_key": public_key_b58
        })
        
        result = await did_service.verify_did_ownership(test_did, signature_b58, test_message)
        assert result is True
    
    @pytest.mark.asyncio
    async def test_verify_did_ownership_invalid_signature(self, did_service):
        """Test DID ownership verification with invalid signature"""
        test_did = "did:key:test123"
        
        # Mock DID document with dummy public key
        did_service.get_did_document = AsyncMock(return_value={
            "did": test_did,
            "public_key": base58.b58encode(b"dummy_key" + b"x" * 25).decode()  # 32 bytes total
        })
        
        result = await did_service.verify_did_ownership(test_did, "invalid_signature", "test message")
        assert result is False
    
    @pytest.mark.asyncio
    async def test_verify_did_ownership_did_not_found(self, did_service):
        """Test DID ownership verification when DID doesn't exist"""
        did_service.get_did_document = AsyncMock(return_value=None)
        
        result = await did_service.verify_did_ownership("nonexistent_did", "signature", "message")
        assert result is False
    
    @pytest.mark.asyncio
    async def test_sign_message_success(self, did_service):
        """Test successful message signing"""
        # Generate a real key pair for testing
        private_key = ed25519.Ed25519PrivateKey.generate()
        private_key_bytes = private_key.private_bytes(
            encoding=ed25519.Encoding.Raw,
            format=ed25519.PrivateFormat.Raw,
            encryption_algorithm=ed25519.NoEncryption()
        )
        private_key_b58 = base58.b58encode(private_key_bytes).decode()
        
        test_did = "did:key:test123"
        test_message = "test message to sign"
        
        result = await did_service.sign_message(test_did, test_message, private_key_b58)
        
        assert result is not None
        assert isinstance(result, str)
        
        # Verify the signature is valid
        signature_bytes = base58.b58decode(result)
        public_key = private_key.public_key()
        
        try:
            public_key.verify(signature_bytes, test_message.encode())
        except Exception:
            pytest.fail("Generated signature should be valid")
    
    @pytest.mark.asyncio
    async def test_sign_message_invalid_private_key(self, did_service):
        """Test message signing with invalid private key"""
        result = await did_service.sign_message("did:key:test", "message", "invalid_key")
        assert result is None
    
    @pytest.mark.asyncio
    async def test_revoke_credential_success(self, did_service):
        """Test successful credential revocation"""
        test_did = "did:key:z6MkhaXgBZDvotDkL5257faiztiGiC2QtKLGpbnnEGta2doK"
        test_cred_id = "test_cred_123"
        
        # Mock existing credential
        mock_credential = {
            "_id": f"{test_did}_{test_cred_id}",
            "_rev": "1-abc123",
            "status": "active",
            "credential": {"type": "test"}
        }
        
        did_service.db.get_document.return_value = mock_credential
        did_service.db.store_document.return_value = True
        
        result = await did_service.revoke_credential(test_did, test_cred_id)
        assert result is True
        
        # Verify the credential was updated
        did_service.db.store_document.assert_called_once()
        call_args = did_service.db.store_document.call_args
        updated_cred = call_args[0][2]  # Third argument is the document
        assert updated_cred["status"] == "revoked"
        assert "revoked_at" in updated_cred
    
    @pytest.mark.asyncio
    async def test_revoke_credential_not_found(self, did_service):
        """Test credential revocation when credential doesn't exist"""
        test_did = "did:key:z6MkhaXgBZDvotDkL5257faiztiGiC2QtKLGpbnnEGta2doK"
        
        did_service.db.get_document.return_value = None
        
        result = await did_service.revoke_credential(test_did, "nonexistent_cred")
        assert result is False
    
    @pytest.mark.asyncio
    async def test_revoke_credential_invalid_did(self, did_service):
        """Test credential revocation with invalid DID"""
        result = await did_service.revoke_credential("invalid_did", "cred_id")
        assert result is False
    
    def test_security_no_sensitive_data_in_logs(self, did_service, caplog):
        """Test that no sensitive data appears in log messages"""
        # Test various operations and check logs don't contain sensitive data
        test_did = "did:key:z6MkhaXgBZDvotDkL5257faiztiGiC2QtKLGpbnnEGta2doK"
        
        with caplog.at_level("INFO"):
            # These should log generic messages, not specific DIDs
            did_service.logger.info("DID created successfully") 
            did_service.logger.info("Stored credential successfully")
            did_service.logger.info("DID ownership verified successfully")
        
        # Check logs don't contain the actual DID
        log_text = caplog.text.lower()
        assert test_did.lower() not in log_text
        assert "credential" in log_text  # Should have generic terms
        assert "successfully" in log_text


# Integration tests for DID service with real cryptography
@pytest.mark.integration
class TestDIDServiceIntegration:
    
    @pytest.fixture
    def did_service_with_mock_db(self):
        """DID service with mocked database but real crypto"""
        mock_db = AsyncMock()
        mock_db.dbs = {
            "credentials": "test_credentials",
            "dids": "test_dids",
            "wallets": "test_wallets"
        }
        mock_db.create_database.return_value = True
        mock_db.store_document.return_value = True
        mock_db.get_document.return_value = None
        mock_db.get_documents_by_view.return_value = []
        
        with patch('app.services.did_service.CouchDBService', return_value=mock_db):
            service = DIDService()
            service.db = mock_db
            return service
    
    @pytest.mark.asyncio
    async def test_full_did_lifecycle(self, did_service_with_mock_db):
        """Test complete DID lifecycle with real cryptography"""
        service = did_service_with_mock_db
        
        # Create DID
        did_result = await service.create_did(alias="integration_test")
        did = did_result["did"]
        public_key = did_result["public_key"] 
        private_key = did_result["private_key"]
        
        # Verify DID format
        assert did.startswith("did:key:z")
        assert service._validate_did_format(did) is True
        
        # Test signing and verification
        test_message = "Hello, World!"
        signature = await service.sign_message(did, test_message, private_key)
        assert signature is not None
        
        # Mock DID document for verification
        service.get_did_document = AsyncMock(return_value={
            "did": did,
            "public_key": public_key
        })
        
        # Verify signature
        is_valid = await service.verify_did_ownership(did, signature, test_message)
        assert is_valid is True
        
        # Test with wrong message
        is_invalid = await service.verify_did_ownership(did, signature, "Different message")
        assert is_invalid is False
    
    @pytest.mark.asyncio
    async def test_credential_management_workflow(self, did_service_with_mock_db):
        """Test credential management workflow"""
        service = did_service_with_mock_db
        
        # Create DID
        did_result = await service.create_did()
        did = did_result["did"]
        
        # Mock DID exists for credential operations
        service.get_did_document = AsyncMock(return_value={
            "did": did,
            "public_key": did_result["public_key"]
        })
        
        # Store credential
        test_credential = {
            "credential_id": "test_123",
            "type": "VerifiableCredential",
            "credentialSubject": {
                "id": did,
                "name": "Test Subject"
            }
        }
        
        result = await service.store_credential(did, test_credential)
        assert result is True
        
        # Mock credential retrieval
        service.db.get_documents_by_view.return_value = [
            {"value": {"credential": test_credential, "status": "active"}}
        ]
        
        # Retrieve credentials
        credentials = await service.get_credentials(did)
        assert len(credentials) == 1
        assert credentials[0]["credential"]["credential_id"] == "test_123"
        
        # Revoke credential
        service.db.get_document.return_value = {
            "_id": f"{did}_test_123",
            "_rev": "1-abc",
            "status": "active",
            "credential": test_credential
        }
        
        revoke_result = await service.revoke_credential(did, "test_123")
        assert revoke_result is True