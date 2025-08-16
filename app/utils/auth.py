"""
DID Authentication and Authorization Utilities
"""
from typing import Optional, Dict, Any
import logging
import re
from functools import wraps
from ..services.did_service import DIDService


class DIDAuthenticator:
    """Centralized DID authentication and authorization utilities"""
    
    def __init__(self):
        self.did_service = DIDService()
        self.logger = logging.getLogger(__name__)
    
    def validate_did_format(self, did: str) -> bool:
        """Validate DID format according to W3C DID specification"""
        if not did or not isinstance(did, str):
            return False
        
        # Basic DID format: did:method:method-specific-id
        parts = did.split(':')
        if len(parts) < 3 or parts[0] != 'did':
            return False
            
        return True
    
    async def verify_did_ownership(self, did: str, signature: str, message: str) -> bool:
        """Verify DID ownership through signature verification"""
        try:
            if not self.validate_did_format(did):
                self.logger.warning("Invalid DID format provided for verification")
                return False
            
            result = await self.did_service.verify_did_ownership(did, signature, message)
            
            if result:
                self.logger.info("DID ownership verification successful")
            else:
                self.logger.warning("DID ownership verification failed")
                
            return result
            
        except Exception as e:
            self.logger.error(f"DID ownership verification error: {str(e)}")
            return False
    
    async def verify_did_exists(self, did: str) -> bool:
        """Verify that DID exists in the system"""
        try:
            if not self.validate_did_format(did):
                return False
                
            did_doc = await self.did_service.get_did_document(did)
            return did_doc is not None
            
        except Exception as e:
            self.logger.error(f"DID existence check error: {str(e)}")
            return False
    
    async def authenticate_did(self, did: str, signature: str, message: str) -> Dict[str, Any]:
        """Complete DID authentication process"""
        try:
            # Validate DID format
            if not self.validate_did_format(did):
                return {
                    "authenticated": False,
                    "error": "Invalid DID format"
                }
            
            # Check if DID exists
            if not await self.verify_did_exists(did):
                return {
                    "authenticated": False,
                    "error": "DID not found"
                }
            
            # Verify ownership
            if not await self.verify_did_ownership(did, signature, message):
                return {
                    "authenticated": False,
                    "error": "DID ownership verification failed"
                }
            
            self.logger.info("DID authentication successful")
            return {
                "authenticated": True,
                "did": did,
                "verified_at": "now"
            }
            
        except Exception as e:
            self.logger.error(f"DID authentication error: {str(e)}")
            return {
                "authenticated": False,
                "error": "Authentication failed"
            }


class DIDAuthRequired:
    """Decorator for methods requiring DID authentication"""
    
    def __init__(self, authenticator: Optional[DIDAuthenticator] = None):
        self.authenticator = authenticator or DIDAuthenticator()
    
    def __call__(self, func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Extract DID authentication parameters
            did = kwargs.get('did')
            signature = kwargs.get('signature') 
            message = kwargs.get('message')
            
            if not all([did, signature, message]):
                raise ValueError("DID authentication parameters required: did, signature, message")
            
            # Authenticate
            auth_result = await self.authenticator.authenticate_did(did, signature, message)
            
            if not auth_result["authenticated"]:
                raise ValueError(f"Authentication failed: {auth_result.get('error', 'Unknown error')}")
            
            # Call original function
            return await func(*args, **kwargs)
        
        return wrapper


# Utility functions for common validations
def validate_wallet_name(wallet_name: str) -> bool:
    """Validate wallet name format"""
    if not wallet_name or not isinstance(wallet_name, str):
        return False
    # Allow alphanumeric, underscores, hyphens (3-50 chars)
    return bool(re.match(r'^[a-zA-Z0-9_-]{3,50}$', wallet_name))


def validate_wallet_key(wallet_key: str) -> bool:
    """Validate wallet key strength"""
    if not wallet_key or not isinstance(wallet_key, str):
        return False
    # Minimum 8 characters, at least one letter and one number
    return len(wallet_key) >= 8 and re.search(r'[a-zA-Z]', wallet_key) and re.search(r'[0-9]', wallet_key)


def sanitize_error_message(error: Exception) -> str:
    """Sanitize error messages to prevent information disclosure"""
    # Remove sensitive patterns
    sensitive_patterns = [
        r'did:key:[a-zA-Z0-9]+',
        r'wallet_id:\s*[a-zA-Z0-9-]+',
        r'credential_id:\s*[a-zA-Z0-9-]+',
        r'private[_\s]key',
        r'signature',
        r'password',
        r'secret'
    ]
    
    sanitized = str(error)
    for pattern in sensitive_patterns:
        sanitized = re.sub(pattern, '[REDACTED]', sanitized, flags=re.IGNORECASE)
    
    return sanitized


# Common auth instance for reuse
did_auth = DIDAuthenticator()