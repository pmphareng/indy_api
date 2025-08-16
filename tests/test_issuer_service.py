import pytest
import asyncio
from unittest.mock import AsyncMock, patch, MagicMock
from datetime import datetime, timezone, timedelta
import uuid

from app.services.issuer_service import IssuerService


class TestIssuerService:
    
    @pytest.fixture
    def mock_dependencies(self):
        """Mock all service dependencies"""
        with patch('app.services.issuer_service.CouchDBService') as mock_couchdb, \
             patch('app.services.issuer_service.DIDService') as mock_did_service, \
             patch('app.services.issuer_service.DIDAuthenticator') as mock_auth:
            
            # Setup mocks
            mock_db = AsyncMock()
            mock_db.dbs = {"credentials": "test_credentials"}
            mock_couchdb.return_value = mock_db
            
            mock_did = AsyncMock()
            mock_did_service.return_value = mock_did
            
            mock_authenticator = AsyncMock()
            mock_auth.return_value = mock_authenticator
            
            yield {
                "db": mock_db,
                "did_service": mock_did,
                "authenticator": mock_authenticator
            }
    
    @pytest.fixture
    def issuer_service(self, mock_dependencies):
        """Create issuer service with mocked dependencies"""
        service = IssuerService()
        service.db = mock_dependencies["db"]
        service.did_service = mock_dependencies["did_service"]
        service.did_auth = mock_dependencies["authenticator"]
        return service
    
    def test_generate_credential_id(self, issuer_service):
        """Test credential ID generation"""
        cred_id = issuer_service._generate_credential_id()
        
        assert cred_id.startswith("cred_")
        assert len(cred_id) > 5
        
        # Generate another to ensure uniqueness
        cred_id2 = issuer_service._generate_credential_id()
        assert cred_id != cred_id2
    
    def test_validate_credential_schema_valid(self, issuer_service):
        """Test credential schema validation with valid credential"""
        valid_credential = {
            "@context": ["https://www.w3.org/2018/credentials/v1"],
            "type": ["VerifiableCredential"],
            "credentialSubject": {"id": "did:key:test", "name": "Test"},
            "issuer": "did:key:issuer"
        }
        
        assert issuer_service._validate_credential_schema(valid_credential) is True
    
    def test_validate_credential_schema_invalid(self, issuer_service):
        """Test credential schema validation with invalid credentials"""
        invalid_credentials = [
            {},  # Empty
            {"type": ["VerifiableCredential"]},  # Missing required fields
            {
                "@context": ["https://www.w3.org/2018/credentials/v1"],
                "type": "VerifiableCredential",  # Wrong type (should be list)
                "credentialSubject": {"id": "did:key:test"},
                "issuer": "did:key:issuer"
            },
            {
                "@context": ["https://www.w3.org/2018/credentials/v1"],
                "type": ["SomeOtherCredential"],  # Missing VerifiableCredential type
                "credentialSubject": {"id": "did:key:test"},
                "issuer": "did:key:issuer"
            }
        ]
        
        for invalid_cred in invalid_credentials:
            assert issuer_service._validate_credential_schema(invalid_cred) is False
    
    @pytest.mark.asyncio
    async def test_issue_credential_success(self, issuer_service):
        """Test successful credential issuance"""
        # Setup mocks
        issuer_service.did_auth.authenticate_did.return_value = {"authenticated": True}
        issuer_service.did_auth.verify_did_exists.return_value = True
        issuer_service.db.create_database.return_value = True
        issuer_service.db.store_document.return_value = True
        issuer_service.did_service.store_credential.return_value = True
        issuer_service.did_service.sign_message.return_value = "test_signature"
        
        # Test data
        issuer_did = "did:key:issuer123"
        subject_did = "did:key:subject456"
        credential_data = {"name": "Test Credential", "value": "123"}
        
        result = await issuer_service.issue_credential(
            issuer_did=issuer_did,
            issuer_signature="test_sig",
            issuer_message="test_msg",
            subject_did=subject_did,
            credential_data=credential_data,
            issuer_private_key="test_key"
        )
        
        # Assertions
        assert result["issuer"] == issuer_did
        assert result["subject"] == subject_did
        assert result["status"] == "active"
        assert "credential_id" in result
        assert "credential" in result
        assert result["credential"]["credentialSubject"]["id"] == subject_did
        assert result["credential"]["credentialSubject"]["name"] == "Test Credential"
        
        # Verify mocks were called
        issuer_service.did_auth.authenticate_did.assert_called_once()
        issuer_service.did_auth.verify_did_exists.assert_called_once_with(subject_did)
        issuer_service.db.store_document.assert_called()
    
    @pytest.mark.asyncio
    async def test_issue_credential_issuer_auth_fails(self, issuer_service):
        """Test credential issuance with failed issuer authentication"""
        issuer_service.did_auth.authenticate_did.return_value = {
            "authenticated": False,
            "error": "Invalid signature"
        }
        
        with pytest.raises(ValueError, match="Issuer authentication failed"):
            await issuer_service.issue_credential(
                issuer_did="did:key:issuer",
                issuer_signature="invalid_sig",
                issuer_message="test_msg",
                subject_did="did:key:subject",
                credential_data={"test": "data"},
                issuer_private_key="test_key"
            )
    
    @pytest.mark.asyncio
    async def test_issue_credential_subject_not_found(self, issuer_service):
        """Test credential issuance with non-existent subject DID"""
        issuer_service.did_auth.authenticate_did.return_value = {"authenticated": True}
        issuer_service.did_auth.verify_did_exists.return_value = False
        
        with pytest.raises(ValueError, match="Subject DID not found"):
            await issuer_service.issue_credential(
                issuer_did="did:key:issuer",
                issuer_signature="test_sig",
                issuer_message="test_msg",
                subject_did="did:key:nonexistent",
                credential_data={"test": "data"},
                issuer_private_key="test_key"
            )
    
    @pytest.mark.asyncio
    async def test_issue_credential_with_expiration(self, issuer_service):
        """Test credential issuance with expiration date"""
        issuer_service.did_auth.authenticate_did.return_value = {"authenticated": True}
        issuer_service.did_auth.verify_did_exists.return_value = True
        issuer_service.db.create_database.return_value = True
        issuer_service.db.store_document.return_value = True
        issuer_service.did_service.store_credential.return_value = True
        issuer_service.did_service.sign_message.return_value = "test_signature"
        
        result = await issuer_service.issue_credential(
            issuer_did="did:key:issuer",
            issuer_signature="test_sig",
            issuer_message="test_msg",
            subject_did="did:key:subject",
            credential_data={"test": "data"},
            issuer_private_key="test_key",
            expiration_days=30
        )
        
        assert "expirationDate" in result["credential"]
        
        # Check expiration date is approximately 30 days from now
        exp_date = datetime.fromisoformat(result["credential"]["expirationDate"].replace("Z", "+00:00"))
        expected_exp = datetime.now(timezone.utc) + timedelta(days=30)
        
        # Allow 1 minute tolerance
        assert abs((exp_date - expected_exp).total_seconds()) < 60
    
    @pytest.mark.asyncio
    async def test_verify_credential_valid(self, issuer_service):
        """Test verification of valid credential"""
        issuer_service.did_auth.verify_did_exists.return_value = True
        issuer_service.did_service.verify_did_ownership.return_value = True
        
        # Mock get_credential_status to return active
        issuer_service.get_credential_status = AsyncMock(return_value={"status": "active"})
        
        valid_credential = {
            "@context": ["https://www.w3.org/2018/credentials/v1"],
            "id": "cred_123",
            "type": ["VerifiableCredential"],
            "issuer": "did:key:issuer123",
            "issuanceDate": datetime.now(timezone.utc).isoformat(),
            "credentialSubject": {
                "id": "did:key:subject456",
                "name": "Test Subject"
            },
            "proof": {
                "type": "Ed25519Signature2020",
                "created": datetime.now(timezone.utc).isoformat(),
                "verificationMethod": "did:key:issuer123",
                "proofPurpose": "assertionMethod",
                "proofValue": "test_signature"
            }
        }
        
        result = await issuer_service.verify_credential(valid_credential)
        
        assert result["valid"] is True
        assert result["issuer"] == "did:key:issuer123"
        assert result["subject"] == "did:key:subject456"
    
    @pytest.mark.asyncio
    async def test_verify_credential_expired(self, issuer_service):
        """Test verification of expired credential"""
        expired_credential = {
            "@context": ["https://www.w3.org/2018/credentials/v1"],
            "type": ["VerifiableCredential"],
            "issuer": "did:key:issuer123",
            "credentialSubject": {"id": "did:key:subject456"},
            "expirationDate": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        }
        
        result = await issuer_service.verify_credential(expired_credential)
        
        assert result["valid"] is False
        assert result["reason"] == "Credential has expired"
    
    @pytest.mark.asyncio
    async def test_verify_credential_invalid_schema(self, issuer_service):
        """Test verification of credential with invalid schema"""
        invalid_credential = {
            "type": "NotAVerifiableCredential"  # Invalid schema
        }
        
        result = await issuer_service.verify_credential(invalid_credential)
        
        assert result["valid"] is False
        assert result["reason"] == "Invalid credential schema"
    
    @pytest.mark.asyncio
    async def test_verify_credential_revoked(self, issuer_service):
        """Test verification of revoked credential"""
        issuer_service.did_auth.verify_did_exists.return_value = True
        issuer_service.get_credential_status = AsyncMock(return_value={"status": "revoked"})
        
        revoked_credential = {
            "@context": ["https://www.w3.org/2018/credentials/v1"],
            "id": "cred_revoked",
            "type": ["VerifiableCredential"],
            "issuer": "did:key:issuer123",
            "credentialSubject": {"id": "did:key:subject456"}
        }
        
        result = await issuer_service.verify_credential(revoked_credential)
        
        assert result["valid"] is False
        assert result["reason"] == "Credential has been revoked"
    
    @pytest.mark.asyncio
    async def test_revoke_credential_success(self, issuer_service):
        """Test successful credential revocation"""
        issuer_service.did_auth.authenticate_did.return_value = {"authenticated": True}
        
        # Mock existing credential
        mock_credential = {
            "credential_id": "cred_123",
            "issuer_did": "did:key:issuer123",
            "status": "active"
        }
        issuer_service.db.get_document.return_value = mock_credential
        issuer_service.db.store_document.return_value = True
        
        result = await issuer_service.revoke_credential(
            issuer_did="did:key:issuer123",
            issuer_signature="test_sig",
            issuer_message="test_msg",
            credential_id="cred_123",
            reason="testing"
        )
        
        assert result is True
        
        # Verify document was updated
        issuer_service.db.store_document.assert_called()
        call_args = issuer_service.db.store_document.call_args[0]
        updated_doc = call_args[2]
        assert updated_doc["status"] == "revoked"
        assert updated_doc["revocation_reason"] == "testing"
        assert "revoked_at" in updated_doc
    
    @pytest.mark.asyncio
    async def test_revoke_credential_not_found(self, issuer_service):
        """Test revocation of non-existent credential"""
        issuer_service.did_auth.authenticate_did.return_value = {"authenticated": True}
        issuer_service.db.get_document.return_value = None
        
        with pytest.raises(ValueError, match="Credential not found"):
            await issuer_service.revoke_credential(
                issuer_did="did:key:issuer",
                issuer_signature="test_sig",
                issuer_message="test_msg",
                credential_id="nonexistent"
            )
    
    @pytest.mark.asyncio
    async def test_revoke_credential_wrong_issuer(self, issuer_service):
        """Test revocation by wrong issuer"""
        issuer_service.did_auth.authenticate_did.return_value = {"authenticated": True}
        
        # Mock credential with different issuer
        mock_credential = {
            "credential_id": "cred_123",
            "issuer_did": "did:key:different_issuer",
            "status": "active"
        }
        issuer_service.db.get_document.return_value = mock_credential
        
        with pytest.raises(ValueError, match="Access denied: Only issuer can revoke credential"):
            await issuer_service.revoke_credential(
                issuer_did="did:key:wrong_issuer",
                issuer_signature="test_sig",
                issuer_message="test_msg",
                credential_id="cred_123"
            )
    
    @pytest.mark.asyncio
    async def test_get_credential_status_active(self, issuer_service):
        """Test getting status of active credential"""
        mock_credential = {
            "credential_id": "cred_123",
            "status": "active",
            "issued_at": "2024-01-01T00:00:00Z"
        }
        issuer_service.db.get_document.return_value = mock_credential
        
        result = await issuer_service.get_credential_status("cred_123")
        
        assert result["credential_id"] == "cred_123"
        assert result["status"] == "active"
        assert result["issued_at"] == "2024-01-01T00:00:00Z"
        assert "revoked_at" not in result or result["revoked_at"] is None
    
    @pytest.mark.asyncio
    async def test_get_credential_status_revoked(self, issuer_service):
        """Test getting status of revoked credential"""
        mock_credential = {
            "credential_id": "cred_123",
            "status": "revoked",
            "issued_at": "2024-01-01T00:00:00Z",
            "revoked_at": "2024-01-15T00:00:00Z",
            "revocation_reason": "compromised"
        }
        issuer_service.db.get_document.return_value = mock_credential
        
        result = await issuer_service.get_credential_status("cred_123")
        
        assert result["status"] == "revoked"
        assert result["revoked_at"] == "2024-01-15T00:00:00Z"
        assert result["revocation_reason"] == "compromised"
    
    @pytest.mark.asyncio
    async def test_get_credential_status_not_found(self, issuer_service):
        """Test getting status of non-existent credential"""
        issuer_service.db.get_document.return_value = None
        
        result = await issuer_service.get_credential_status("nonexistent")
        
        assert result["status"] == "not_found"
    
    @pytest.mark.asyncio
    async def test_get_issued_credentials(self, issuer_service):
        """Test getting all credentials issued by a DID"""
        issuer_service.did_auth.authenticate_did.return_value = {"authenticated": True}
        
        # Mock database response
        mock_docs = [
            {
                "value": {
                    "credential_id": "cred_1",
                    "subject_did": "did:key:subject1",
                    "status": "active",
                    "issued_at": "2024-01-01T00:00:00Z",
                    "type": "issued_credential"
                }
            },
            {
                "value": {
                    "credential_id": "cred_2",
                    "subject_did": "did:key:subject2",
                    "status": "revoked",
                    "issued_at": "2024-01-02T00:00:00Z",
                    "revoked_at": "2024-01-15T00:00:00Z",
                    "type": "issued_credential"
                }
            }
        ]
        issuer_service.db.create_database.return_value = True
        issuer_service.db.get_documents_by_view.return_value = mock_docs
        
        result = await issuer_service.get_issued_credentials(
            issuer_did="did:key:issuer",
            issuer_signature="test_sig",
            issuer_message="test_msg"
        )
        
        assert len(result) == 2
        assert result[0]["credential_id"] == "cred_1"
        assert result[0]["status"] == "active"
        assert result[1]["credential_id"] == "cred_2"
        assert result[1]["status"] == "revoked"
        assert "revoked_at" in result[1]
    
    @pytest.mark.asyncio
    async def test_create_credential_template(self, issuer_service):
        """Test creating a credential template"""
        issuer_service.did_auth.authenticate_did.return_value = {"authenticated": True}
        issuer_service.db.create_database.return_value = True
        issuer_service.db.store_document.return_value = True
        
        template_schema = {
            "name": "string",
            "age": "number",
            "skills": "array"
        }
        
        template_id = await issuer_service.create_credential_template(
            issuer_did="did:key:issuer",
            issuer_signature="test_sig",
            issuer_message="test_msg",
            template_name="Employee Credential",
            schema=template_schema
        )
        
        assert template_id.startswith("template_")
        
        # Verify document was stored
        issuer_service.db.store_document.assert_called()
        call_args = issuer_service.db.store_document.call_args[0]
        stored_doc = call_args[2]
        assert stored_doc["template_name"] == "Employee Credential"
        assert stored_doc["schema"] == template_schema
        assert stored_doc["type"] == "credential_template"


# Integration tests
@pytest.mark.integration
class TestIssuerServiceIntegration:
    
    @pytest.fixture
    async def integration_service(self):
        """Service with real dependencies for integration testing"""
        # This would require actual database setup in real integration tests
        service = IssuerService()
        
        # Mock database for integration tests
        service.db = AsyncMock()
        service.db.dbs = {"credentials": "test_credentials"}
        service.db.create_database.return_value = True
        service.db.store_document.return_value = True
        service.db.get_document.return_value = None
        service.db.get_documents_by_view.return_value = []
        
        # Mock DID service
        service.did_service = AsyncMock()
        service.did_service.sign_message.return_value = "integration_signature"
        service.did_service.verify_did_ownership.return_value = True
        service.did_service.store_credential.return_value = True
        
        # Mock authenticator
        service.did_auth = AsyncMock()
        service.did_auth.authenticate_did.return_value = {"authenticated": True}
        service.did_auth.verify_did_exists.return_value = True
        
        return service
    
    @pytest.mark.asyncio
    async def test_full_credential_lifecycle(self, integration_service):
        """Test complete credential lifecycle"""
        # Issue credential
        result = await integration_service.issue_credential(
            issuer_did="did:key:integration_issuer",
            issuer_signature="test_sig",
            issuer_message="test_msg",
            subject_did="did:key:integration_subject",
            credential_data={"name": "Integration Test", "value": "success"},
            issuer_private_key="test_key"
        )
        
        credential = result["credential"]
        credential_id = result["credential_id"]
        
        # Verify credential
        verification_result = await integration_service.verify_credential(credential)
        assert verification_result["valid"] is True
        
        # Check status
        status_result = await integration_service.get_credential_status(credential_id)
        assert status_result["status"] == "not_found"  # Mock returns None
        
        # This would test actual revocation in real integration test
        # revocation_result = await integration_service.revoke_credential(...)
        # assert revocation_result is True