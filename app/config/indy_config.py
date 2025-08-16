"""
Production Indy configuration for ChainVerify
Manages von-network connection and Indy pool settings
"""
import os
import json
from pathlib import Path
from typing import Dict, Any

class IndyNetworkConfig:
    """Configuration for Indy network connections"""
    
    def __init__(self, env: str = "development"):
        self.env = env
        self.base_dir = Path(__file__).parent.parent.parent
        
    @property
    def pool_name(self) -> str:
        return f"chainverify_pool_{self.env}"
    
    @property
    def genesis_file_path(self) -> str:
        """Path to von-network genesis file"""
        if self.env == "production":
            # Production would use a stable genesis file
            return str(self.base_dir / "config" / "genesis_mainnet.txn")
        else:
            # Development uses local von-network
            return str(self.base_dir / "von-network" / "genesis" / "pool_transactions_genesis")
    
    @property
    def pool_config(self) -> Dict[str, Any]:
        """Pool configuration for Indy ledger connection"""
        return {
            "genesis_txn": self.genesis_file_path,
            "timeout": 30,
            "extended_timeout": 60,
            "preordered_nodes": [],
            "number_read_nodes": 2
        }
    
    @property
    def wallet_config(self) -> Dict[str, str]:
        """Default wallet configuration"""
        return {
            "storage_type": "default",
            "storage_config": json.dumps({
                "path": str(self.base_dir / "data" / "wallets")
            })
        }
    
    def get_issuer_config(self, issuer_name: str) -> Dict[str, Any]:
        """Get issuer-specific configuration"""
        return {
            "issuer_name": issuer_name,
            "wallet_id": f"{issuer_name.lower()}_wallet",
            "did_seed": os.getenv(f"{issuer_name.upper()}_SEED"),
            "role": "TRUST_ANCHOR"
        }
    
    def validate_genesis_file(self) -> bool:
        """Validate that genesis file exists and is readable"""
        try:
            genesis_path = Path(self.genesis_file_path)
            if not genesis_path.exists():
                print(f"Genesis file not found: {genesis_path}")
                return False
            
            with open(genesis_path, 'r') as f:
                # Try to read first transaction
                first_line = f.readline().strip()
                if not first_line:
                    print("Genesis file is empty")
                    return False
                
                # Validate JSON format
                json.loads(first_line)
                return True
                
        except Exception as e:
            print(f"Genesis file validation failed: {e}")
            return False

# Global configuration instance
indy_config = IndyNetworkConfig(
    env=os.getenv("CHAINVERIFY_ENV", "development")
)