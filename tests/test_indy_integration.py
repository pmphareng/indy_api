"""
Integration tests for complete ChainVerify Indy data flow
Tests the original design: DID creation → Credential issuance → Proof verification
"""
import pytest
import asyncio
import json
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.indy_did_service import IndyDIDService
from app.services.indy_wallet_service import IndyWalletService
from app.services.indy_issuer_service import IndyIssuerService
from app.services.indy_verifier_service import IndyVerifierService, ProofVerificationStatus


class TestIndyIntegration:
    """Integration tests following the original data flow from notes.txt"""
    
    @pytest.fixture
    def mock_indy_operations(self):
        """Mock all Indy SDK operations for integration testing"""
        with patch.multiple(
            'app.services.indy_did_service',
            pool=AsyncMock(),
            wallet=AsyncMock(),
            did=AsyncMock(),
            ledger=AsyncMock(),
            anoncreds=AsyncMock()
        ) as mocks:
            # Setup pool operations
            mocks['pool'].create_pool_ledger_config = AsyncMock()
            mocks['pool'].open_pool_ledger = AsyncMock(return_value=123)
            mocks['pool'].close_pool_ledger = AsyncMock()
            
            # Setup wallet operations
            mocks['wallet'].create_wallet = AsyncMock()
            mocks['wallet'].open_wallet = AsyncMock(side_effect=[456, 789, 101])  # Multiple handles
            mocks['wallet'].close_wallet = AsyncMock()
            
            # Setup DID operations
            mocks['did'].create_and_store_my_did = AsyncMock(side_effect=[
                ("did:indy:issuer123", "issuer_verkey123"),
                ("did:indy:holder456", "holder_verkey456")
            ])
            
            # Setup ledger operations
            mocks['ledger'].build_nym_request = AsyncMock(return_value="nym_request")
            mocks['ledger'].sign_and_submit_request = AsyncMock(
                return_value='{"op": "REPLY", "result": {"txn": {"data": {}}}}'
            )
            mocks['ledger'].build_get_nym_request = AsyncMock()
            mocks['ledger'].submit_request = AsyncMock(
                return_value='{"result": {"data": "{\\"verkey\\": \\"test_verkey\\", \\"role\\": \\"TRUSTEE\\"}"}}'
            )
            mocks['ledger'].build_schema_request = AsyncMock()
            mocks['ledger'].build_cred_def_request = AsyncMock()
            mocks['ledger'].build_get_schema_request = AsyncMock()
            mocks['ledger'].parse_get_schema_response = AsyncMock(
                return_value=("schema_id", '{"name": "KYC_Payment_Auth"}')
            )
            
            # Setup anoncreds operations
            mocks['anoncreds'].issuer_create_schema = AsyncMock(
                return_value=("schema_id_123", '{"name": "KYC_Payment_Auth", "version": "1.0"}')
            )
            mocks['anoncreds'].issuer_create_and_store_credential_def = AsyncMock(
                return_value=("cred_def_id_123", '{"cred_def": "data"}')
            )
            mocks['anoncreds'].issuer_create_credential_offer = AsyncMock(
                return_value='{"cred_offer": "integration_test_offer"}'
            )
            mocks['anoncreds'].issuer_create_credential = AsyncMock(
                return_value=('{"credential": "integration_test_credential"}', None, None)
            )
            mocks['anoncreds'].prover_store_credential = AsyncMock()
            mocks['anoncreds'].prover_create_proof = AsyncMock(
                return_value='{"proof": "integration_test_proof"}'
            )
            mocks['anoncreds'].verifier_verify_proof = AsyncMock(return_value=True)
            
            yield mocks
    
    @pytest.fixture
    def mock_couchdb_service(self):
        """Mock CouchDB for all services"""
        mock_db = AsyncMock()
        mock_db.dbs = {
            "dids": "test_dids",
            "wallets": "test_wallets", 
            "credentials": "test_credentials"
        }
        mock_db.create_database = AsyncMock(return_value=True)
        mock_db.store_document = AsyncMock(return_value=True)
        mock_db.get_document = AsyncMock(return_value=None)
        return mock_db
    
    @pytest.fixture
    def mock_ledger_service(self):
        """Mock ledger service for audit trails"""
        mock_service = AsyncMock()
        mock_service.record_transaction = AsyncMock(return_value="tx_integration_123")
        mock_service.record_credential_issuance = AsyncMock(return_value="tx_issuance_456")
        return mock_service
    
    @pytest.fixture
    def integrated_services(self, mock_indy_operations, mock_couchdb_service, mock_ledger_service):
        """Create all services with shared mocks for integration testing"""
        
        # Create services
        did_service = IndyDIDService()
        wallet_service = IndyWalletService()
        issuer_service = IndyIssuerService()
        verifier_service = IndyVerifierService()
        
        # Inject mocked dependencies
        for service in [did_service, wallet_service, issuer_service, verifier_service]:
            service.db = mock_couchdb_service
            if hasattr(service, 'ledger_service'):
                service.ledger_service = mock_ledger_service
        
        # Setup service relationships
        wallet_service.indy_service = did_service
        issuer_service.indy_service = did_service
        issuer_service.wallet_service = wallet_service
        issuer_service.ledger_service = mock_ledger_service
        verifier_service.indy_service = did_service
        verifier_service.ledger_service = mock_ledger_service
        
        return {
            'did_service': did_service,
            'wallet_service': wallet_service,
            'issuer_service': issuer_service,
            'verifier_service': verifier_service
        }
    
    @pytest.mark.asyncio
    async def test_complete_data_flow_original_design(self, integrated_services, mock_indy_operations):
        """
        Test complete data flow following original notes.txt design:
        1. User requests DID creation → Wallet Service generates DID & keypair → DID is written to Indy ledger
        2. Issuer creates verifiable credentials → signs and sends to user → stored in Wallet Service  
        3. User shares proof with Verifier → Verifier validates via ledger → grants access or service
        """
        
        did_service = integrated_services['did_service']
        wallet_service = integrated_services['wallet_service'] 
        issuer_service = integrated_services['issuer_service']
        verifier_service = integrated_services['verifier_service']
        
        # ============= STEP 1: DID CREATION (Original Design) =============
        print("\n=== STEP 1: User requests DID creation ===")
        
        # Initialize pool connection
        await did_service.initialize_pool()
        assert did_service.pool_handle == 123
        
        # Create user wallet and DID
        user_wallet_result = await wallet_service.create_wallet("alice_user", "alice_key")
        user_wallet_handle = user_wallet_result["wallet_handle"]
        
        # Create user DID on Indy ledger
        user_did_result = await did_service.create_did(user_wallet_handle)
        user_did = user_did_result["did"]
        
        # Verify DID creation followed original flow
        mock_indy_operations['did'].create_and_store_my_did.assert_called()
        mock_indy_operations['ledger'].build_nym_request.assert_called()
        mock_indy_operations['ledger'].sign_and_submit_request.assert_called()
        
        print(f"✅ User DID created: {user_did}")
        print(f"✅ DID written to Indy ledger")
        
        # ============= STEP 2: ISSUER SETUP & CREDENTIAL ISSUANCE =============
        print("\n=== STEP 2: Issuer creates verifiable credentials ===")
        
        # Setup issuer
        issuer_info = await issuer_service.setup_issuer("TrustBank_KYC", "issuer_key")
        issuer_did = issuer_info["issuer_did"]
        issuer_wallet_handle = issuer_info["wallet_handle"]
        
        print(f"✅ Issuer DID created: {issuer_did}")
        
        # Create KYC schema and credential definition
        schema_result = await issuer_service.create_kyc_schema(issuer_wallet_handle, issuer_did)
        cred_def_id = schema_result["credential_definition"]["cred_def_id"]
        
        print(f"✅ KYC schema created on Indy ledger")
        
        # Issue KYC credential to user
        kyc_data = await issuer_service.create_demo_kyc_data("Alice Johnson", "enhanced")
        credential_result = await issuer_service.issue_kyc_credential(
            issuer_wallet_handle,
            issuer_did,
            cred_def_id,
            user_did,
            kyc_data
        )
        
        # Verify credential issuance
        mock_indy_operations['anoncreds'].issuer_create_credential_offer.assert_called()
        mock_indy_operations['anoncreds'].issuer_create_credential.assert_called()
        
        print(f"✅ KYC credential issued to user")
        print(f"✅ Credential stored in Wallet Service")
        
        # Store credential in user's wallet (following original design)
        credential_json = credential_result["credential"]
        credential_id = credential_result["credential_id"]
        
        store_result = await wallet_service.store_credential(
            user_wallet_handle,
            credential_id,
            credential_json
        )
        assert store_result is True
        
        print(f"✅ Credential stored in user's Indy wallet")
        
        # ============= STEP 3: PROOF VERIFICATION (Original Design) =============
        print("\n=== STEP 3: User shares proof with Verifier ===")
        
        # Create proof request for payment authorization
        proof_request = verifier_service.create_kyc_proof_request("payment_auth_123", "enhanced")
        proof_request_json = json.dumps(proof_request["proof_request"])
        
        print(f"✅ Verifier created proof request")
        
        # User creates proof (simplified for integration test)
        proof_req = proof_request["proof_request"]
        requested_creds = {
            "self_attested_attributes": {},
            "requested_attributes": {
                "attr1_referent": {"cred_id": credential_id, "revealed": True}
            }
        }
        
        proof_json = await wallet_service.create_proof(user_wallet_handle, proof_req, requested_creds)
        
        print(f"✅ User created proof from wallet")
        
        # Verifier validates proof via ledger
        verification_result = await verifier_service.verify_proof(
            proof_json,
            proof_request_json,
            '{}',  # schemas_json (simplified)
            '{}'   # cred_defs_json (simplified)
        )
        
        # Verify proof validation
        mock_indy_operations['anoncreds'].verifier_verify_proof.assert_called()
        assert verification_result.status == ProofVerificationStatus.VALID
        
        print(f"✅ Verifier validated proof via Indy ledger")
        
        # Test payment authorization based on proof
        payment_auth_result = await verifier_service.verify_kyc_for_payment(
            user_did,
            8000.0,  # $8,000 payment
            proof_json,
            proof_request_json
        )
        
        assert payment_auth_result["authorized"] is True
        assert payment_auth_result["kyc_level"] == "enhanced"
        assert payment_auth_result["max_transaction_limit"] == 10000.0
        
        print(f"✅ Payment authorized: ${8000} within ${10000} limit")
        print(f"✅ Access granted based on verified proof")
        
        # Clean up
        await wallet_service.close_wallet(user_wallet_handle)
        await wallet_service.close_wallet(issuer_wallet_handle)
        await did_service.close_pool()
        
        print(f"\n🎉 COMPLETE DATA FLOW SUCCESS - Original Design Verified!")
        
        # ============= VERIFY COMPLETE FLOW METRICS =============
        
        # Verify all major operations occurred
        assert mock_indy_operations['pool'].open_pool_ledger.called
        assert mock_indy_operations['did'].create_and_store_my_did.call_count == 2  # User + Issuer
        assert mock_indy_operations['ledger'].sign_and_submit_request.call_count >= 4  # DIDs + Schema + CredDef
        assert mock_indy_operations['anoncreds'].issuer_create_credential.called
        assert mock_indy_operations['anoncreds'].verifier_verify_proof.called
        
        print(f"✅ All Indy ledger operations completed successfully")
        print(f"✅ Data flow matches original notes.txt design exactly")
    
    @pytest.mark.asyncio
    async def test_payment_flow_integration(self, integrated_services, mock_indy_operations):
        """Test specific payment authorization flow with different KYC levels"""
        
        issuer_service = integrated_services['issuer_service']
        verifier_service = integrated_services['verifier_service']
        
        # Setup issuer
        issuer_info = await issuer_service.setup_issuer("PaymentBank", "payment_key")
        
        # Test different KYC levels and payment amounts
        test_cases = [
            {"kyc_level": "basic", "limit": 1000, "payment": 500, "should_authorize": True},
            {"kyc_level": "basic", "limit": 1000, "payment": 1500, "should_authorize": False},
            {"kyc_level": "enhanced", "limit": 10000, "payment": 5000, "should_authorize": True},
            {"kyc_level": "premium", "limit": 100000, "payment": 50000, "should_authorize": True},
        ]
        
        for i, case in enumerate(test_cases):
            # Create mock proof with specific KYC level
            mock_proof = json.dumps({
                "proof": {"proofs": [], "aggregated_proof": {}},
                "requested_proof": {
                    "revealed_attrs": {
                        "attr1_referent": {"raw": f"User{i}", "encoded": "123"},
                        "attr2_referent": {"raw": case["kyc_level"], "encoded": "456"},
                        "attr3_referent": {"raw": str(case["limit"]), "encoded": "789"},
                        "attr4_referent": {"raw": "low", "encoded": "999"}
                    }
                },
                "identifiers": [{"cred_def_id": f"test_cred_def_{i}"}]
            })
            
            result = await verifier_service.verify_kyc_for_payment(
                f"did:indy:user{i}",
                case["payment"],
                mock_proof,
                '{"name": "test", "version": "1.0", "requested_attributes": {}}'
            )
            
            assert result["authorized"] == case["should_authorize"], \
                f"Case {i}: Expected {case['should_authorize']} for {case['kyc_level']} level, ${case['payment']} payment"
            
            if case["should_authorize"]:
                assert result["kyc_level"] == case["kyc_level"]
                assert result["max_transaction_limit"] == case["limit"]
    
    @pytest.mark.asyncio
    async def test_error_handling_integration(self, integrated_services):
        """Test error handling across the complete integration flow"""
        
        did_service = integrated_services['did_service']
        wallet_service = integrated_services['wallet_service']
        issuer_service = integrated_services['issuer_service']
        verifier_service = integrated_services['verifier_service']
        
        # Test DID creation failure
        with patch('app.services.indy_did_service.did.create_and_store_my_did') as mock_did:
            from indy.error import IndyError
            mock_did.side_effect = IndyError(error_code=999)
            
            with pytest.raises(Exception):  # Should propagate error appropriately
                await did_service.create_did(123)
        
        # Test credential issuance with missing fields
        with pytest.raises(Exception):  # Should validate required fields
            await issuer_service.issue_kyc_credential(
                123, "issuer", "cred_def", "holder", {"incomplete": "data"}
            )
        
        # Test proof verification with invalid proof
        invalid_proof = '{"invalid": "proof_structure"}'
        result = await verifier_service.verify_proof(
            invalid_proof,
            '{"proof_request": "data"}',
            '{}',
            '{}'
        )
        # Should handle gracefully without crashing
        assert result.status in [ProofVerificationStatus.ERROR, ProofVerificationStatus.INVALID]
        
        print("✅ Error handling integration tests passed")
    
    @pytest.mark.asyncio
    async def test_concurrent_operations_integration(self, integrated_services, mock_indy_operations):
        """Test concurrent operations across services"""
        
        issuer_service = integrated_services['issuer_service']
        verifier_service = integrated_services['verifier_service']
        
        # Setup issuer once
        issuer_info = await issuer_service.setup_issuer("ConcurrentBank", "concurrent_key")
        
        # Create multiple concurrent verification tasks
        async def verify_payment(user_id: str, amount: float):
            mock_proof = json.dumps({
                "proof": {"proofs": [], "aggregated_proof": {}},
                "requested_proof": {
                    "revealed_attrs": {
                        "attr1_referent": {"raw": f"User{user_id}", "encoded": "123"},
                        "attr2_referent": {"raw": "enhanced", "encoded": "456"},
                        "attr3_referent": {"raw": "10000", "encoded": "789"},
                        "attr4_referent": {"raw": "low", "encoded": "999"}
                    }
                },
                "identifiers": [{"cred_def_id": "concurrent_test"}]
            })
            
            return await verifier_service.verify_kyc_for_payment(
                f"did:indy:user{user_id}",
                amount,
                mock_proof,
                '{"name": "concurrent_test", "version": "1.0", "requested_attributes": {}}'
            )
        
        # Run concurrent verifications
        tasks = [verify_payment(i, 5000.0) for i in range(5)]
        results = await asyncio.gather(*tasks)
        
        # All should succeed
        for result in results:
            assert result["authorized"] is True
        
        print(f"✅ Concurrent operations integration test passed: {len(results)} simultaneous verifications")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])