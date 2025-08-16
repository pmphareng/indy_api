#!/usr/bin/env python3
"""
Production deployment script for ChainVerify with von-network
Sets up complete production environment with real Indy ledger integration
"""
import asyncio
import subprocess
import sys
import json
import os
import time
from pathlib import Path
from typing import Dict, Any, Optional

class ProductionDeployer:
    """Handles production deployment of ChainVerify with von-network"""
    
    def __init__(self):
        self.base_dir = Path(__file__).parent.parent
        self.von_network_dir = self.base_dir / "von-network"
        self.genesis_file = self.von_network_dir / "genesis" / "pool_transactions_genesis"
        
    def log(self, message: str, level: str = "INFO"):
        """Log deployment messages"""
        print(f"[{level}] {message}")
    
    def run_command(self, command: str, cwd: Optional[Path] = None) -> tuple[bool, str]:
        """Run shell command and return success status and output"""
        try:
            result = subprocess.run(
                command,
                shell=True,
                cwd=cwd or self.base_dir,
                capture_output=True,
                text=True,
                timeout=300  # 5 minute timeout
            )
            
            if result.returncode == 0:
                return True, result.stdout
            else:
                return False, result.stderr
                
        except subprocess.TimeoutExpired:
            return False, "Command timed out"
        except Exception as e:
            return False, str(e)
    
    def check_prerequisites(self) -> bool:
        """Check if all prerequisites are installed"""
        self.log("Checking prerequisites...")
        
        prerequisites = {
            "docker": "docker --version",
            "docker-compose": "docker-compose --version", 
            "python3": "python3 --version",
            "pip": "pip --version"
        }
        
        all_good = True
        for name, command in prerequisites.items():
            success, output = self.run_command(command)
            if success:
                version = output.strip().split('\n')[0]
                self.log(f"✅ {name}: {version}")
            else:
                self.log(f"❌ {name} not found", "ERROR")
                all_good = False
        
        return all_good
    
    def setup_von_network(self) -> bool:
        """Set up and start von-network"""
        self.log("Setting up von-network...")
        
        # Clone von-network if it doesn't exist
        if not self.von_network_dir.exists():
            self.log("Cloning von-network repository...")
            success, output = self.run_command(
                "git clone https://github.com/bcgov/von-network.git"
            )
            if not success:
                self.log(f"Failed to clone von-network: {output}", "ERROR")
                return False
        
        # Build von-network
        self.log("Building von-network containers...")
        success, output = self.run_command("./manage build", cwd=self.von_network_dir)
        if not success:
            self.log(f"Failed to build von-network: {output}", "ERROR")
            return False
        
        # Start von-network
        self.log("Starting von-network...")
        success, output = self.run_command("./manage start", cwd=self.von_network_dir)
        if not success:
            self.log(f"Failed to start von-network: {output}", "ERROR")
            return False
        
        # Wait for von-network to be ready
        self.log("Waiting for von-network to initialize...")
        for i in range(30):  # Wait up to 30 seconds
            time.sleep(1)
            if self.genesis_file.exists():
                self.log("✅ von-network genesis file created")
                break
        else:
            self.log("❌ von-network failed to create genesis file", "ERROR")
            return False
        
        # Verify von-network is accessible
        success, _ = self.run_command("curl -s http://localhost:9000/status")
        if success:
            self.log("✅ von-network web interface accessible at http://localhost:9000")
        else:
            self.log("⚠️ von-network web interface not accessible", "WARN")
        
        return True
    
    def install_python_dependencies(self) -> bool:
        """Install Python dependencies including Indy SDK"""
        self.log("Installing Python dependencies...")
        
        # Install production requirements
        requirements_files = [
            "requirements_indy.txt",
            "requirements.txt"
        ]
        
        for req_file in requirements_files:
            req_path = self.base_dir / req_file
            if req_path.exists():
                self.log(f"Installing {req_file}...")
                success, output = self.run_command(f"pip install -r {req_file}")
                if not success:
                    self.log(f"Failed to install {req_file}: {output}", "ERROR")
                    return False
            else:
                self.log(f"⚠️ {req_file} not found", "WARN")
        
        # Test Indy SDK installation
        self.log("Testing Indy SDK installation...")
        test_command = "python3 -c 'import indy; print(\"Indy SDK imported successfully\")'"
        success, output = self.run_command(test_command)
        if success:
            self.log("✅ Indy SDK installed and working")
        else:
            self.log("❌ Indy SDK not working. Install with: pip install python3-indy", "ERROR")
            return False
        
        return True
    
    def setup_configuration(self) -> bool:
        """Set up production configuration"""
        self.log("Setting up production configuration...")
        
        # Create data directories
        data_dirs = ["data", "data/wallets", "data/logs"]
        for dir_name in data_dirs:
            dir_path = self.base_dir / dir_name
            dir_path.mkdir(exist_ok=True)
            self.log(f"Created directory: {dir_path}")
        
        # Set environment variables
        env_vars = {
            "CHAINVERIFY_ENV": "production",
            "PYTHONPATH": str(self.base_dir)
        }
        
        env_file = self.base_dir / ".env.production"
        with open(env_file, "w") as f:
            for key, value in env_vars.items():
                f.write(f"{key}={value}\n")
        
        self.log(f"Created production environment file: {env_file}")
        return True
    
    def test_integration(self) -> bool:
        """Test the complete integration"""
        self.log("Testing production integration...")
        
        # Test von-network connectivity
        test_script = """
import asyncio
import sys
import os
sys.path.insert(0, os.getcwd())

async def test_production():
    try:
        from app.services.indy_production import ProductionIndyService
        
        service = ProductionIndyService()
        await service.initialize_pool()
        print("✅ Successfully connected to von-network")
        
        # Test wallet creation
        wallet_handle, wallet_info = await service.create_wallet("test_wallet", "test_key")
        print("✅ Successfully created test wallet")
        
        # Test DID creation
        did_result = await service.create_did(wallet_handle, alias="test_did")
        print(f"✅ Successfully created DID: {did_result['did']}")
        
        # Cleanup
        await service.close_wallet(wallet_handle)
        await service.close_pool()
        print("✅ All tests passed - production setup successful!")
        
    except Exception as e:
        print(f"❌ Test failed: {e}")
        sys.exit(1)

asyncio.run(test_production())
"""
        
        # Write and run test script
        test_file = self.base_dir / "test_production_setup.py"
        with open(test_file, "w") as f:
            f.write(test_script)
        
        success, output = self.run_command("python3 test_production_setup.py")
        test_file.unlink()  # Clean up test file
        
        if success:
            self.log("✅ Production integration test passed")
            return True
        else:
            self.log(f"❌ Production integration test failed: {output}", "ERROR")
            return False
    
    def generate_startup_script(self):
        """Generate startup script for production"""
        startup_script = """#!/bin/bash
# ChainVerify Production Startup Script
set -e

echo "🚀 Starting ChainVerify Production Environment"

# Check von-network status
if ! curl -s http://localhost:9000/status > /dev/null; then
    echo "❌ von-network not running. Start it with:"
    echo "   cd von-network && ./manage start"
    exit 1
fi

echo "✅ von-network is running"

# Set environment
export CHAINVERIFY_ENV=production
export PYTHONPATH=$(pwd)

# Start application
echo "🎯 Starting ChainVerify API server..."
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
"""
        
        script_path = self.base_dir / "start_production.sh"
        with open(script_path, "w") as f:
            f.write(startup_script)
        
        # Make executable
        os.chmod(script_path, 0o755)
        self.log(f"Created startup script: {script_path}")
    
    def deploy(self) -> bool:
        """Run complete production deployment"""
        self.log("🚀 Starting ChainVerify production deployment")
        self.log("=" * 60)
        
        steps = [
            ("Prerequisites check", self.check_prerequisites),
            ("von-network setup", self.setup_von_network),
            ("Python dependencies", self.install_python_dependencies),
            ("Configuration setup", self.setup_configuration),
            ("Integration testing", self.test_integration),
        ]
        
        for step_name, step_func in steps:
            self.log(f"\n📋 Step: {step_name}")
            if not step_func():
                self.log(f"❌ Deployment failed at step: {step_name}", "ERROR")
                return False
        
        # Generate startup script
        self.generate_startup_script()
        
        self.log("\n" + "=" * 60)
        self.log("🎉 Production deployment completed successfully!")
        self.log("\n🔗 Quick Links:")
        self.log("   von-network:     http://localhost:9000")
        self.log("   ChainVerify API: http://localhost:8000/docs")
        
        self.log("\n🚀 To start ChainVerify:")
        self.log("   ./start_production.sh")
        
        return True

def main():
    """Main deployment function"""
    deployer = ProductionDeployer()
    
    if len(sys.argv) > 1 and sys.argv[1] == "--test-only":
        # Run integration test only
        if deployer.test_integration():
            print("✅ Integration test passed")
            sys.exit(0)
        else:
            print("❌ Integration test failed") 
            sys.exit(1)
    else:
        # Full deployment
        if deployer.deploy():
            sys.exit(0)
        else:
            sys.exit(1)

if __name__ == "__main__":
    main()