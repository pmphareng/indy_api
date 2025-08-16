"""
Test suite for IndyVerifierService
Tests proof verification, payment authorization, and proof requests
"""
import pytest
import asyncio
import json
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.indy_verifier_service import IndyVerifierService, ProofVerificationStatus, IndyVerificationResult
from app.utils.exceptions import ValidationError, CryptographicError


class TestIndyVerifierService:
    
    @pytest.fixture
    def mock_indy_anoncreds(self):
        """Mock Indy anoncreds operations"""
        with patch('app.services.indy_verifier_service.anoncreds') as mock_anoncreds:
            mock_anoncreds.verifier_verify_proof = AsyncMock(return_value=True)
            yield mock_anoncreds
    
    @pytest.fixture
    def mock_indy_did_service(self):
        """Mock IndyDIDService"""
        mock_service = AsyncMock()
        mock_service.initialize_pool = AsyncMock()
        return mock_service
    
    @pytest.fixture
    def mock_ledger_service(self):
        """Mock LedgerService"""
        mock_service = AsyncMock()
        mock_service.record_transaction = AsyncMock(return_value="tx_123")
        mock_service.get_transactions_by_actor = AsyncMock(return_value=[
            {
                "type": "credential_verified",
                "data": {
                    "verification_result": "valid",
                    "verified_attributes": {"name": "Alice", "kyc_level": "enhanced"}
                },
                "timestamp": "2024-01-01T00:00:00Z",
                "transaction_id": "tx_123"
            }
        ])
        return mock_service
    
    @pytest.fixture
    def verifier_service(self, mock_indy_did_service, mock_ledger_service):
        """Create IndyVerifierService with mocked dependencies"""
        service = IndyVerifierService()
        service.indy_service = mock_indy_did_service
        service.ledger_service = mock_ledger_service
        return service
    
    @pytest.fixture
    def sample_proof_json(self):
        """Sample Indy proof JSON"""
        return json.dumps({
            "proof": {
                "proofs": [],
                "aggregated_proof": {}
            },
            "requested_proof": {
                "revealed_attrs": {
                    "attr1_referent": {
                        "sub_proof_index": 0,
                        "raw": "Alice Johnson",
                        "encoded": "123456789"
                    },
                    "attr2_referent": {
                        "sub_proof_index": 0,
                        "raw": "enhanced",
                        "encoded": "987654321"
                    },
                    "attr3_referent": {
                        "sub_proof_index": 0,
                        "raw": "10000",
                        "encoded": "555666777"
                    },
                    "attr4_referent": {
                        "sub_proof_index": 0,
                        "raw": "low",
                        "encoded": "111222333"
                    }
                }
            },
            "identifiers": [
                {
                    "schema_id": "schema123",
                    "cred_def_id": "did:indy:holder123:3:CL:123:tag",
                    "rev_reg_id": None,
                    "timestamp": None
                }
            ]
        })
    
    @pytest.fixture
    def sample_proof_request_json(self):
        """Sample proof request JSON"""
        return json.dumps({
            "name": "KYC Payment Authorization",
            "version": "1.0",
            "nonce": "123456789",
            "requested_attributes": {
                "attr1_referent": {"name": "full_name"},
                "attr2_referent": {"name": "kyc_level"},
                "attr3_referent": {"name": "max_transaction_limit"},
                "attr4_referent": {"name": "risk_score"}
            }
        })
    
    @pytest.mark.asyncio
    async def test_verify_proof_success(
        self,
        verifier_service,
        mock_indy_anoncreds,
        mock_ledger_service,
        sample_proof_json,
        sample_proof_request_json
    ):
        """Test successful proof verification"""
        result = await verifier_service.verify_proof(
            sample_proof_json,
            sample_proof_request_json,
            "{}",  # schemas_json
            "{}"   # cred_defs_json
        )
        
        # Verify Indy verification was called
        mock_indy_anoncreds.verifier_verify_proof.assert_called_once()
        
        # Verify ledger recording
        mock_ledger_service.record_transaction.assert_called_once()
        
        # Verify result
        assert isinstance(result, IndyVerificationResult)
        assert result.status == ProofVerificationStatus.VALID
        assert result.verified_attributes["attr1_referent"] == "Alice Johnson"
        assert result.verified_attributes["attr2_referent"] == "enhanced"
        assert result.verified_attributes["attr3_referent"] == "10000"
        assert result.verified_attributes["attr4_referent"] == "low"
    
    @pytest.mark.asyncio
    async def test_verify_proof_invalid(
        self,
        verifier_service,
        mock_indy_anoncreds,
        mock_ledger_service,
        sample_proof_json,
        sample_proof_request_json
    ):
        """Test proof verification failure"""
        mock_indy_anoncreds.verifier_verify_proof.return_value = False
        
        result = await verifier_service.verify_proof(
            sample_proof_json,
            sample_proof_request_json,
            "{}",
            "{}"
        )
        
        # Verify result
        assert result.status == ProofVerificationStatus.INVALID
        assert result.reason == "Proof verification failed"
        
        # Verify failed verification was recorded
        mock_ledger_service.record_transaction.assert_called_once()
        call_args = mock_ledger_service.record_transaction.call_args
        assert call_args[1]["data"]["verification_result"] == "invalid"
    
    @pytest.mark.asyncio
    async def test_verify_proof_indy_error(
        self,
        verifier_service,
        mock_indy_anoncreds,
        sample_proof_json,
        sample_proof_request_json
    ):
        """Test proof verification with Indy error"""
        from indy.error import IndyError
        
        mock_indy_anoncreds.verifier_verify_proof.side_effect = IndyError(error_code=999)
        
        result = await verifier_service.verify_proof(
            sample_proof_json,
            sample_proof_request_json,
            "{}",
            "{}"
        )
        
        assert result.status == ProofVerificationStatus.ERROR
        assert "Verification error" in result.reason
    
    @pytest.mark.asyncio
    async def test_verify_kyc_for_payment_authorized(
        self,
        verifier_service,
        mock_indy_did_service,
        sample_proof_json,
        sample_proof_request_json
    ):
        """Test KYC verification for authorized payment"""
        
        result = await verifier_service.verify_kyc_for_payment(
            "did:indy:holder123",
            5000.0,  # transaction_amount
            sample_proof_json,
            sample_proof_request_json
        )
        
        # Verify pool initialization
        mock_indy_did_service.initialize_pool.assert_called_once()
        
        # Verify authorization
        assert result["authorized"] is True
        assert result["kyc_level"] == "enhanced"
        assert result["max_transaction_limit"] == 10000.0
        assert result["risk_score"] == "low"
        assert "verification_result" in result
    
    @pytest.mark.asyncio
    async def test_verify_kyc_for_payment_exceeds_limit(
        self,
        verifier_service,
        mock_indy_did_service,
        sample_proof_json,
        sample_proof_request_json
    ):
        """Test KYC verification when transaction exceeds limit"""
        
        result = await verifier_service.verify_kyc_for_payment(
            "did:indy:holder123",
            15000.0,  # Exceeds limit of 10000
            sample_proof_json,
            sample_proof_request_json
        )
        
        # Verify authorization denied
        assert result["authorized"] is False
        assert "exceeds KYC limit" in result["reason"]
        assert result["required_kyc_level"] == "premium"
        assert result["current_kyc_level"] == "enhanced"
    
    @pytest.mark.asyncio
    async def test_verify_kyc_for_payment_high_risk_large_amount(
        self,
        verifier_service,
        mock_indy_did_service
    ):
        """Test KYC verification with high risk profile and large amount"""
        
        # Create proof with high risk score
        high_risk_proof = json.dumps({
            "proof": {"proofs": [], "aggregated_proof": {}},
            "requested_proof": {
                "revealed_attrs": {
                    "attr1_referent": {"raw": "High Risk User", "encoded": "123"},
                    "attr2_referent": {"raw": "enhanced", "encoded": "456"},
                    "attr3_referent": {"raw": "10000", "encoded": "789"},
                    "attr4_referent": {"raw": "high", "encoded": "999"}  # High risk
                }
            },
            "identifiers": [{"cred_def_id": "did:indy:holder123:3:CL:123:tag"}]
        })
        
        result = await verifier_service.verify_kyc_for_payment(
            "did:indy:holder123",
            6000.0,  # Large amount with high risk
            high_risk_proof,
            json.dumps({"name": "test", "version": "1.0", "requested_attributes": {}})
        )
        
        # Verify authorization denied for high risk
        assert result["authorized"] is False
        assert "High-risk profile requires manual review" in result["reason"]
    
    @pytest.mark.asyncio
    async def test_verify_kyc_for_payment_invalid_proof(
        self,
        verifier_service,
        mock_indy_did_service,
        mock_indy_anoncreds
    ):
        """Test KYC verification with invalid proof"""
        
        mock_indy_anoncreds.verifier_verify_proof.return_value = False
        
        result = await verifier_service.verify_kyc_for_payment(
            "did:indy:holder123",
            1000.0,
            '{"invalid": "proof"}',
            '{"proof_request": "data"}'
        )
        
        assert result["authorized"] is False
        assert "Proof verification failed" in result["reason"]
    
    def test_create_kyc_proof_request(self, verifier_service):
        """Test KYC proof request creation"""
        proof_request = verifier_service.create_kyc_proof_request("test_request_123", "enhanced")
        
        assert proof_request["proof_request_id"] == "test_request_123"
        
        pr = proof_request["proof_request"]
        assert pr["name"] == "KYC Payment Authorization"
        assert pr["version"] == "1.0"
        assert "nonce" in pr
        
        # Verify required attributes
        attrs = pr["requested_attributes"]
        assert "attr1_referent" in attrs
        assert attrs["attr1_referent"]["name"] == "full_name"
        assert "attr2_referent" in attrs
        assert attrs["attr2_referent"]["name"] == "kyc_level"
        assert "attr3_referent" in attrs
        assert attrs["attr3_referent"]["name"] == "max_transaction_limit"
    
    def test_create_kyc_proof_request_auto_id(self, verifier_service):
        """Test KYC proof request creation with auto-generated ID"""
        proof_request = verifier_service.create_kyc_proof_request()
        
        assert proof_request["proof_request_id"].startswith("kyc_proof_")
        assert proof_request["proof_request"]["name"] == "KYC Payment Authorization"
    
    def test_get_required_kyc_level(self, verifier_service):
        """Test KYC level determination based on transaction amount"""
        assert verifier_service._get_required_kyc_level(500) == "basic"
        assert verifier_service._get_required_kyc_level(5000) == "enhanced"
        assert verifier_service._get_required_kyc_level(50000) == "premium"
    
    @pytest.mark.asyncio
    async def test_batch_verify_proofs_success(self, verifier_service, sample_proof_json, sample_proof_request_json):
        """Test successful batch proof verification"""
        proofs = [
            {
                "proof_json": sample_proof_json,
                "proof_request_json": sample_proof_request_json,
                "schemas_json": "{}",
                "cred_defs_json": "{}",
                "proof_request_id": "batch_1"
            },
            {
                "proof_json": sample_proof_json,
                "proof_request_json": sample_proof_request_json,
                "schemas_json": "{}",
                "cred_defs_json": "{}",
                "proof_request_id": "batch_2"
            }
        ]
        
        result = await verifier_service.batch_verify_proofs(proofs, "did:indy:verifier123")
        
        assert result["batch_valid"] is True
        assert result["total_proofs"] == 2
        assert result["valid_proofs"] == 2
        assert result["success_rate"] == 1.0
        assert len(result["results"]) == 2
        
        # Check individual results
        for i, proof_result in enumerate(result["results"]):
            assert proof_result["index"] == i
            assert proof_result["proof_request_id"] == f"batch_{i+1}"
            assert proof_result["verification"]["status"] == "valid"
    
    @pytest.mark.asyncio
    async def test_batch_verify_proofs_mixed_results(
        self,
        verifier_service,
        mock_indy_anoncreds,
        sample_proof_json,
        sample_proof_request_json
    ):
        """Test batch proof verification with mixed results"""
        
        # Mock one success, one failure
        mock_indy_anoncreds.verifier_verify_proof.side_effect = [True, False]
        
        proofs = [
            {
                "proof_json": sample_proof_json,
                "proof_request_json": sample_proof_request_json,
                "schemas_json": "{}",
                "cred_defs_json": "{}"
            },
            {
                "proof_json": sample_proof_json,
                "proof_request_json": sample_proof_request_json,
                "schemas_json": "{}",
                "cred_defs_json": "{}"
            }
        ]
        
        result = await verifier_service.batch_verify_proofs(proofs, "did:indy:verifier123")
        
        assert result["batch_valid"] is False
        assert result["total_proofs"] == 2
        assert result["valid_proofs"] == 1
        assert result["success_rate"] == 0.5
        
        # Check mixed results
        assert result["results"][0]["verification"]["valid"] is True
        assert result["results"][1]["verification"]["valid"] is False
    
    @pytest.mark.asyncio
    async def test_get_verification_history(self, verifier_service, mock_ledger_service):
        """Test verification history retrieval"""
        history = await verifier_service.get_verification_history("did:indy:holder123", 20)
        
        # Verify ledger query
        mock_ledger_service.get_transactions_by_actor.assert_called_once_with(
            "did:indy:holder123",
            "demo_signature",
            "demo_message",
            20
        )
        
        # Verify result structure
        assert len(history) == 1
        assert history[0]["verification_result"] == "valid"
        assert history[0]["verified_attributes"]["name"] == "Alice"
        assert history[0]["verified_attributes"]["kyc_level"] == "enhanced"
        assert "timestamp" in history[0]
        assert "transaction_id" in history[0]
    
    @pytest.mark.asyncio
    async def test_complete_verifier_workflow(
        self,
        verifier_service,
        mock_indy_did_service,
        sample_proof_json,
        sample_proof_request_json
    ):
        """Test complete verifier workflow"""
        
        # Step 1: Create proof request
        proof_request = verifier_service.create_kyc_proof_request("workflow_test", "enhanced")
        assert "proof_request_id" in proof_request
        
        # Step 2: Verify proof
        verification_result = await verifier_service.verify_proof(
            sample_proof_json,
            sample_proof_request_json,
            "{}",
            "{}"
        )
        assert verification_result.status == ProofVerificationStatus.VALID
        
        # Step 3: Check payment authorization
        payment_result = await verifier_service.verify_kyc_for_payment(
            "did:indy:holder123",
            8000.0,
            sample_proof_json,
            sample_proof_request_json
        )
        assert payment_result["authorized"] is True
        
        # Step 4: Get verification history
        history = await verifier_service.get_verification_history("did:indy:holder123")
        assert len(history) >= 0  # History from previous verifications


if __name__ == "__main__":
    pytest.main([__file__])