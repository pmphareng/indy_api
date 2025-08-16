"""
Production configuration management for ChainVerify
Handles environment-specific settings and security configuration
"""
import os
import json
from pathlib import Path
from typing import Dict, Any, Optional
from dataclasses import dataclass

@dataclass
class DatabaseConfig:
    """Database configuration"""
    host: str = "localhost"
    port: int = 5984
    username: str = "admin"
    password: str = "chainverify_2024"
    ssl: bool = False
    
    @property
    def url(self) -> str:
        protocol = "https" if self.ssl else "http"
        auth = f"{self.username}:{self.password}@" if self.username else ""
        return f"{protocol}://{auth}{self.host}:{self.port}"

@dataclass
class SecurityConfig:
    """Security configuration"""
    jwt_secret: str = "your-super-secret-jwt-key-change-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expiration: int = 3600
    wallet_key_length: int = 32
    did_seed_length: int = 32
    
    def generate_wallet_key(self) -> str:
        """Generate secure wallet key"""
        import secrets
        return secrets.token_urlsafe(self.wallet_key_length)
    
    def generate_did_seed(self) -> str:
        """Generate secure DID seed"""
        import secrets
        return secrets.token_hex(16)  # 32 chars

@dataclass
class VonNetworkConfig:
    """von-network configuration"""
    host: str = "localhost"
    port: int = 9000
    web_port: int = 9000
    genesis_url: str = "http://localhost:9000/genesis"
    
    @property
    def status_url(self) -> str:
        return f"http://{self.host}:{self.web_port}/status"
    
    @property
    def ledger_url(self) -> str:
        return f"http://{self.host}:{self.port}"

@dataclass
class APIConfig:
    """API server configuration"""
    host: str = "0.0.0.0"
    port: int = 8000
    workers: int = 1
    reload: bool = False
    log_level: str = "info"
    cors_origins: list = None
    
    def __post_init__(self):
        if self.cors_origins is None:
            self.cors_origins = ["*"] if os.getenv("CHAINVERIFY_ENV") != "production" else []

class ProductionConfig:
    """Production configuration manager"""
    
    def __init__(self, env: str = None):
        self.env = env or os.getenv("CHAINVERIFY_ENV", "development")
        self.base_dir = Path(__file__).parent.parent.parent
        self._load_config()
    
    def _load_config(self):
        """Load configuration from environment and config files"""
        
        # Database configuration
        self.database = DatabaseConfig(
            host=os.getenv("COUCHDB_HOST", "localhost"),
            port=int(os.getenv("COUCHDB_PORT", 5984)),
            username=os.getenv("COUCHDB_USERNAME", "admin"),
            password=os.getenv("COUCHDB_PASSWORD", "chainverify_2024"),
            ssl=os.getenv("COUCHDB_SSL", "false").lower() == "true"
        )
        
        # Security configuration
        self.security = SecurityConfig(
            jwt_secret=os.getenv("JWT_SECRET", "your-super-secret-jwt-key-change-in-production"),
            jwt_algorithm=os.getenv("JWT_ALGORITHM", "HS256"),
            jwt_expiration=int(os.getenv("JWT_EXPIRATION", 3600))
        )
        
        # von-network configuration
        self.von_network = VonNetworkConfig(
            host=os.getenv("VON_NETWORK_HOST", "localhost"),
            port=int(os.getenv("VON_NETWORK_PORT", 9000)),
            web_port=int(os.getenv("VON_NETWORK_WEB_PORT", 9000))
        )
        
        # API configuration
        self.api = APIConfig(
            host=os.getenv("API_HOST", "0.0.0.0"),
            port=int(os.getenv("API_PORT", 8000)),
            workers=int(os.getenv("API_WORKERS", 1)),
            reload=os.getenv("API_RELOAD", "false").lower() == "true",
            log_level=os.getenv("LOG_LEVEL", "info")
        )
        
        # Load environment-specific overrides
        self._load_env_overrides()
    
    def _load_env_overrides(self):
        """Load environment-specific configuration overrides"""
        env_config_file = self.base_dir / f"config/{self.env}.json"
        
        if env_config_file.exists():
            try:
                with open(env_config_file, 'r') as f:
                    env_config = json.load(f)
                
                # Apply database overrides
                if "database" in env_config:
                    for key, value in env_config["database"].items():
                        if hasattr(self.database, key):
                            setattr(self.database, key, value)
                
                # Apply security overrides  
                if "security" in env_config:
                    for key, value in env_config["security"].items():
                        if hasattr(self.security, key):
                            setattr(self.security, key, value)
                
                # Apply von-network overrides
                if "von_network" in env_config:
                    for key, value in env_config["von_network"].items():
                        if hasattr(self.von_network, key):
                            setattr(self.von_network, key, value)
                
                # Apply API overrides
                if "api" in env_config:
                    for key, value in env_config["api"].items():
                        if hasattr(self.api, key):
                            setattr(self.api, key, value)
                            
            except Exception as e:
                print(f"Warning: Failed to load {env_config_file}: {e}")
    
    def get_data_dir(self) -> Path:
        """Get data directory path"""
        data_dir = self.base_dir / "data"
        data_dir.mkdir(exist_ok=True)
        return data_dir
    
    def get_wallets_dir(self) -> Path:
        """Get wallets directory path"""
        wallets_dir = self.get_data_dir() / "wallets"
        wallets_dir.mkdir(exist_ok=True)
        return wallets_dir
    
    def get_logs_dir(self) -> Path:
        """Get logs directory path"""
        logs_dir = self.get_data_dir() / "logs"
        logs_dir.mkdir(exist_ok=True)
        return logs_dir
    
    def validate_config(self) -> bool:
        """Validate configuration for production readiness"""
        issues = []
        
        # Security validations
        if self.env == "production":
            if self.security.jwt_secret == "your-super-secret-jwt-key-change-in-production":
                issues.append("JWT_SECRET must be changed for production")
            
            if not self.database.password or self.database.password == "chainverify_2024":
                issues.append("Database password must be secure for production")
            
            if self.api.reload:
                issues.append("API reload should be disabled in production")
                
            if "*" in self.api.cors_origins:
                issues.append("CORS should be restricted in production")
        
        # Required directories
        required_dirs = [
            self.get_data_dir(),
            self.get_wallets_dir(), 
            self.get_logs_dir()
        ]
        
        for directory in required_dirs:
            if not directory.exists():
                issues.append(f"Required directory missing: {directory}")
        
        if issues:
            print("⚠️ Configuration Issues Found:")
            for issue in issues:
                print(f"  - {issue}")
            return False
        
        print("✅ Configuration validation passed")
        return True
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert configuration to dictionary"""
        return {
            "env": self.env,
            "database": {
                "host": self.database.host,
                "port": self.database.port,
                "ssl": self.database.ssl
            },
            "von_network": {
                "host": self.von_network.host,
                "port": self.von_network.port,
                "web_port": self.von_network.web_port
            },
            "api": {
                "host": self.api.host,
                "port": self.api.port,
                "workers": self.api.workers,
                "log_level": self.api.log_level
            }
        }
    
    def export_env_file(self, filename: str = None) -> Path:
        """Export configuration as environment file"""
        if not filename:
            filename = f".env.{self.env}"
        
        env_file = self.base_dir / filename
        
        with open(env_file, 'w') as f:
            f.write(f"# ChainVerify {self.env} Environment Configuration\n")
            f.write(f"CHAINVERIFY_ENV={self.env}\n")
            f.write(f"PYTHONPATH={self.base_dir}\n\n")
            
            f.write("# Database Configuration\n")
            f.write(f"COUCHDB_HOST={self.database.host}\n")
            f.write(f"COUCHDB_PORT={self.database.port}\n") 
            f.write(f"COUCHDB_USERNAME={self.database.username}\n")
            f.write(f"COUCHDB_PASSWORD={self.database.password}\n")
            f.write(f"COUCHDB_SSL={str(self.database.ssl).lower()}\n\n")
            
            f.write("# von-network Configuration\n")
            f.write(f"VON_NETWORK_HOST={self.von_network.host}\n")
            f.write(f"VON_NETWORK_PORT={self.von_network.port}\n")
            f.write(f"VON_NETWORK_WEB_PORT={self.von_network.web_port}\n\n")
            
            f.write("# API Configuration\n")
            f.write(f"API_HOST={self.api.host}\n")
            f.write(f"API_PORT={self.api.port}\n")
            f.write(f"API_WORKERS={self.api.workers}\n")
            f.write(f"LOG_LEVEL={self.api.log_level}\n\n")
            
            f.write("# Security Configuration (CHANGE IN PRODUCTION!)\n")
            f.write(f"JWT_SECRET={self.security.jwt_secret}\n")
            f.write(f"JWT_ALGORITHM={self.security.jwt_algorithm}\n")
            f.write(f"JWT_EXPIRATION={self.security.jwt_expiration}\n")
        
        print(f"✅ Environment file exported: {env_file}")
        return env_file

# Global configuration instance
production_config = ProductionConfig()

if __name__ == "__main__":
    # CLI for configuration management
    import sys
    
    if len(sys.argv) > 1:
        if sys.argv[1] == "validate":
            production_config.validate_config()
        elif sys.argv[1] == "export":
            env_file = sys.argv[2] if len(sys.argv) > 2 else None
            production_config.export_env_file(env_file)
        elif sys.argv[1] == "info":
            import pprint
            pprint.pprint(production_config.to_dict())
        else:
            print("Usage: python production_config.py [validate|export|info]")
    else:
        print("ChainVerify Production Configuration")
        print(f"Environment: {production_config.env}")
        print(f"Database: {production_config.database.host}:{production_config.database.port}")
        print(f"von-network: {production_config.von_network.host}:{production_config.von_network.port}")
        print(f"API: {production_config.api.host}:{production_config.api.port}")