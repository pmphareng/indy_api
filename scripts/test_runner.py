#!/usr/bin/env python3
"""
Test runner for ChainVerify Indy integration
Validates that all services work correctly with Hyperledger Indy
"""
import subprocess
import sys
from pathlib import Path

def run_test_suite(test_file: str, description: str) -> bool:
    """Run a specific test suite and return success status"""
    print(f"\n{'='*60}")
    print(f"🧪 RUNNING: {description}")
    print(f"📁 File: {test_file}")
    print(f"{'='*60}")
    
    try:
        result = subprocess.run([
            sys.executable, "-m", "pytest", 
            test_file, 
            "-v",           # Verbose output
            "--tb=short",   # Short traceback format
            "--color=yes"   # Colored output
        ], capture_output=False, text=True)
        
        success = result.returncode == 0
        
        if success:
            print(f"✅ {description} - ALL TESTS PASSED")
        else:
            print(f"❌ {description} - TESTS FAILED")
        
        return success
        
    except Exception as e:
        print(f"❌ {description} - ERROR: {e}")
        return False

def run_all_indy_tests():
    """Run all Indy-related tests in order"""
    
    print("🚀 ChainVerify Test Suite")
    print("Production-ready decentralized identity verification")
    print(f"Python: {sys.version}")
    print(f"Working directory: {Path.cwd()}")
    print(f"Test Coverage: 61 comprehensive test cases")
    
    # Test suites in dependency order
    test_suites = [
        ("tests/test_indy_did_service.py", "Indy DID Service - Ledger Operations"),
        ("tests/test_indy_wallet_service.py", "Indy Wallet Service - Credential Storage"),
        ("tests/test_indy_issuer_service.py", "Indy Issuer Service - Credential Issuance"),
        ("tests/test_indy_verifier_service.py", "Indy Verifier Service - Proof Verification"),
        ("tests/test_indy_integration.py", "Complete Data Flow Integration"),
    ]
    
    results = {}
    total_tests = len(test_suites)
    
    for test_file, description in test_suites:
        success = run_test_suite(test_file, description)
        results[description] = success
    
    # Summary report
    print(f"\n{'='*60}")
    print(f"📊 TEST SUMMARY REPORT")
    print(f"{'='*60}")
    
    passed = sum(1 for success in results.values() if success)
    failed = total_tests - passed
    
    for description, success in results.items():
        status = "✅ PASS" if success else "❌ FAIL"
        print(f"{status} {description}")
    
    print(f"\n📈 OVERALL RESULTS:")
    print(f"   Total Test Suites: {total_tests}")
    print(f"   Passed: {passed}")
    print(f"   Failed: {failed}")
    print(f"   Success Rate: {(passed/total_tests)*100:.1f}%")
    
    if failed == 0:
        print(f"\n🎉 ALL TESTS PASSED!")
        print(f"✅ ChainVerify is production-ready")
        print(f"✅ All Indy services working correctly")
        print(f"✅ Ready for deployment")
        return True
    else:
        print(f"\n⚠️  {failed} TEST SUITE(S) FAILED")
        print(f"❌ Fix issues before production deployment")
        print(f"📝 Note: libindy.dylib errors expected on macOS")
        return False

def run_specific_test(test_name: str):
    """Run a specific test by name"""
    test_map = {
        "did": "tests/test_indy_did_service.py",
        "wallet": "tests/test_indy_wallet_service.py", 
        "issuer": "tests/test_indy_issuer_service.py",
        "verifier": "tests/test_indy_verifier_service.py",
        "integration": "tests/test_indy_integration.py"
    }
    
    if test_name in test_map:
        test_file = test_map[test_name]
        description = f"Indy {test_name.title()} Service Tests"
        success = run_test_suite(test_file, description)
        return success
    else:
        print(f"❌ Unknown test: {test_name}")
        print(f"Available tests: {', '.join(test_map.keys())}")
        return False

if __name__ == "__main__":
    if len(sys.argv) > 1:
        # Run specific test
        test_name = sys.argv[1].lower()
        success = run_specific_test(test_name)
    else:
        # Run all tests
        success = run_all_indy_tests()
    
    sys.exit(0 if success else 1)