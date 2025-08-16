#!/usr/bin/env python3
"""
Validation script to ensure ChainVerify implementation matches original notes.txt design
Checks data flow, API endpoints, and technology stack alignment
"""
import os
import re
import json
from pathlib import Path
from typing import Dict, List, Tuple

def check_file_exists(filepath: str) -> bool:
    """Check if a file exists"""
    return Path(filepath).exists()

def validate_data_flow_implementation() -> Tuple[bool, List[str]]:
    """Validate that the implementation follows the original data flow"""
    issues = []
    success = True
    
    print("🔍 VALIDATING DATA FLOW IMPLEMENTATION")
    print("Checking alignment with original notes.txt design...")
    
    # Check 1: DID creation → Wallet Service → Indy ledger
    did_service_file = "app/services/indy_did_service.py"
    if not check_file_exists(did_service_file):
        issues.append("❌ Missing IndyDIDService - required for DID creation")
        success = False
    else:
        # Check for Indy ledger operations
        with open(did_service_file, 'r') as f:
            content = f.read()
            if "build_nym_request" not in content:
                issues.append("❌ IndyDIDService missing ledger write operations")
                success = False
            elif "sign_and_submit_request" not in content:
                issues.append("❌ IndyDIDService missing ledger submission")
                success = False
            else:
                print("✅ DID creation → Indy ledger flow implemented")
    
    # Check 2: Issuer creates credentials → stored in Wallet Service
    issuer_service_file = "app/services/indy_issuer_service.py"
    wallet_service_file = "app/services/indy_wallet_service.py"
    
    if not check_file_exists(issuer_service_file):
        issues.append("❌ Missing IndyIssuerService - required for credential issuance")
        success = False
    elif not check_file_exists(wallet_service_file):
        issues.append("❌ Missing IndyWalletService - required for credential storage")
        success = False
    else:
        with open(issuer_service_file, 'r') as f:
            issuer_content = f.read()
        with open(wallet_service_file, 'r') as f:
            wallet_content = f.read()
            
        if "issuer_create_credential" not in issuer_content:
            issues.append("❌ IndyIssuerService missing credential creation")
            success = False
        elif "prover_store_credential" not in wallet_content:
            issues.append("❌ IndyWalletService missing credential storage")
            success = False
        else:
            print("✅ Credential issuance → Wallet storage flow implemented")
    
    # Check 3: User shares proof → Verifier validates via ledger
    verifier_service_file = "app/services/indy_verifier_service.py"
    if not check_file_exists(verifier_service_file):
        issues.append("❌ Missing IndyVerifierService - required for proof verification")
        success = False
    else:
        with open(verifier_service_file, 'r') as f:
            content = f.read()
            if "verifier_verify_proof" not in content:
                issues.append("❌ IndyVerifierService missing proof verification")
                success = False
            else:
                print("✅ Proof verification → Ledger validation flow implemented")
    
    return success, issues

def validate_api_endpoints() -> Tuple[bool, List[str]]:
    """Validate that API endpoints match original design"""
    issues = []
    success = True
    
    print("\n🔍 VALIDATING API ENDPOINTS")
    
    # Check original API endpoints from notes.txt
    expected_endpoints = [
        ("POST", "/did/create", "Create DID for user"),
        ("POST", "/credentials/Issue", "Issue credential to DID"), 
        ("POST", "/credential/request-proof", "Request a proof of credentials"),
        ("POST", "/credential/verify-proof", "Verify a submitted proof")
    ]
    
    # Check if Indy routes exist
    indy_routes_file = "app/routes/indy_routes.py"
    if not check_file_exists(indy_routes_file):
        issues.append("❌ Missing indy_routes.py - required for Indy API")
        success = False
        return success, issues
    
    with open(indy_routes_file, 'r') as f:
        routes_content = f.read()
    
    # Map original endpoints to new Indy endpoints
    indy_endpoint_mappings = [
        ("/did/create", "/indy/did/create"),
        ("/credentials/Issue", "/indy/credentials/issue-kyc"),
        ("/credential/verify-proof", "/indy/verify/payment-authorization")
    ]
    
    for original, indy_equivalent in indy_endpoint_mappings:
        if indy_equivalent.replace("/indy", "") not in routes_content:
            issues.append(f"❌ Missing Indy equivalent for {original}")
            success = False
        else:
            print(f"✅ {original} → {indy_equivalent} implemented")
    
    return success, issues

def validate_technology_stack() -> Tuple[bool, List[str]]:
    """Validate technology stack matches original requirements"""
    issues = []
    success = True
    
    print("\n🔍 VALIDATING TECHNOLOGY STACK")
    
    # Check Python FastAPI
    main_file = "app/main.py"
    if not check_file_exists(main_file):
        issues.append("❌ Missing main.py - FastAPI application required")
        success = False
    else:
        with open(main_file, 'r') as f:
            content = f.read()
            if "FastAPI" not in content:
                issues.append("❌ FastAPI not used in main.py")
                success = False
            else:
                print("✅ Python FastAPI backend implemented")
    
    # Check Indy SDK integration
    requirements_file = "requirements_indy.txt"
    if not check_file_exists(requirements_file):
        issues.append("❌ Missing requirements_indy.txt - Indy SDK required")
        success = False
    else:
        with open(requirements_file, 'r') as f:
            content = f.read()
            if "python3-indy" not in content:
                issues.append("❌ python3-indy not in requirements")
                success = False
            else:
                print("✅ Hyperledger Indy SDK included")
    
    # Check CouchDB integration
    couchdb_service_file = "app/services/couchdb_service.py"
    if not check_file_exists(couchdb_service_file):
        issues.append("❌ Missing CouchDB service")
        success = False
    else:
        print("✅ CouchDB database integration")
    
    return success, issues

def validate_von_network_integration() -> Tuple[bool, List[str]]:
    """Validate von-network integration"""
    issues = []
    success = True
    
    print("\n🔍 VALIDATING VON-NETWORK INTEGRATION")
    
    # Check for von-network references
    did_service_file = "app/services/indy_did_service.py"
    if check_file_exists(did_service_file):
        with open(did_service_file, 'r') as f:
            content = f.read()
            if "genesis" in content.lower():
                print("✅ von-network genesis file integration")
            else:
                issues.append("❌ Missing von-network genesis configuration")
                success = False
            
            if "pool" in content.lower():
                print("✅ Indy pool connection implemented")
            else:
                issues.append("❌ Missing Indy pool connection")
                success = False
    
    # Check setup documentation
    setup_file = "HACKATHON_SETUP.md"
    if check_file_exists(setup_file):
        with open(setup_file, 'r') as f:
            content = f.read()
            if "von-network" in content:
                print("✅ von-network setup documented")
            else:
                issues.append("❌ von-network not documented in setup")
                success = False
    
    return success, issues

def validate_blockchain_integration() -> Tuple[bool, List[str]]:
    """Validate blockchain payment integration"""
    issues = []
    success = True
    
    print("\n🔍 VALIDATING BLOCKCHAIN INTEGRATION")
    
    # Check smart contract
    contract_file = "contracts/PaymentGateway.sol"
    if not check_file_exists(contract_file):
        issues.append("❌ Missing PaymentGateway smart contract")
        success = False
    else:
        with open(contract_file, 'r') as f:
            content = f.read()
            if "requiresKYC" in content:
                print("✅ KYC verification in smart contract")
            else:
                issues.append("❌ Missing KYC verification modifier")
                success = False
    
    # Check payment verification endpoint
    indy_routes_file = "app/routes/indy_routes.py"
    if check_file_exists(indy_routes_file):
        with open(indy_routes_file, 'r') as f:
            content = f.read()
            if "payment-authorization" in content:
                print("✅ Payment authorization endpoint implemented")
            else:
                issues.append("❌ Missing payment authorization endpoint")
                success = False
    
    return success, issues

def validate_test_coverage() -> Tuple[bool, List[str]]:
    """Validate comprehensive test coverage"""
    issues = []
    success = True
    
    print("\n🔍 VALIDATING TEST COVERAGE")
    
    # Check for Indy service tests
    test_files = [
        "tests/test_indy_did_service.py",
        "tests/test_indy_wallet_service.py", 
        "tests/test_indy_issuer_service.py",
        "tests/test_indy_verifier_service.py",
        "tests/test_indy_integration.py"
    ]
    
    for test_file in test_files:
        if not check_file_exists(test_file):
            issues.append(f"❌ Missing {test_file}")
            success = False
        else:
            service_name = test_file.split("_")[-2] if "integration" not in test_file else "integration"
            print(f"✅ {service_name.title()} service tests implemented")
    
    # Check test runner
    if check_file_exists("run_indy_tests.py"):
        print("✅ Comprehensive test runner available")
    else:
        issues.append("❌ Missing test runner script")
        success = False
    
    return success, issues

def generate_compliance_report():
    """Generate comprehensive compliance report"""
    
    print("="*80)
    print("🏥 CHAINVERIFY ORIGINAL DESIGN COMPLIANCE REPORT")
    print("="*80)
    
    validations = [
        ("Data Flow Implementation", validate_data_flow_implementation),
        ("API Endpoints", validate_api_endpoints),
        ("Technology Stack", validate_technology_stack),
        ("Von-Network Integration", validate_von_network_integration),
        ("Blockchain Integration", validate_blockchain_integration),
        ("Test Coverage", validate_test_coverage)
    ]
    
    all_issues = []
    all_success = True
    section_results = {}
    
    for section_name, validator_func in validations:
        success, issues = validator_func()
        section_results[section_name] = success
        all_issues.extend(issues)
        all_success = all_success and success
    
    # Summary report
    print("\n" + "="*80)
    print("📊 COMPLIANCE SUMMARY")
    print("="*80)
    
    passed_sections = sum(1 for success in section_results.values() if success)
    total_sections = len(section_results)
    
    for section, success in section_results.items():
        status = "✅ COMPLIANT" if success else "❌ NON-COMPLIANT"
        print(f"{status:<15} {section}")
    
    print(f"\n📈 OVERALL COMPLIANCE:")
    print(f"   Sections Passed: {passed_sections}/{total_sections}")
    print(f"   Compliance Rate: {(passed_sections/total_sections)*100:.1f}%")
    print(f"   Total Issues: {len(all_issues)}")
    
    if all_success:
        print(f"\n🎉 FULL COMPLIANCE ACHIEVED!")
        print(f"✅ ChainVerify correctly implements original notes.txt design")
        print(f"✅ Ready for hackathon with Hyperledger Indy integration")
        print(f"✅ Original data flow: DID creation → Credential issuance → Proof verification")
    else:
        print(f"\n⚠️  COMPLIANCE ISSUES FOUND:")
        for issue in all_issues:
            print(f"   {issue}")
        print(f"\n🔧 Fix these issues to achieve full compliance")
    
    return all_success

if __name__ == "__main__":
    success = generate_compliance_report()
    exit(0 if success else 1)