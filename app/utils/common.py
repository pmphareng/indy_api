"""
Common utility functions
"""
import re


def sanitize_error_message(error: Exception) -> str:
    """Sanitize error messages to prevent information disclosure"""
    error_str = str(error)
    
    # Remove potential sensitive patterns
    sensitive_patterns = [
        r'password[^,\s]*',  # passwords
        r'secret[^,\s]*',    # secrets
        r'key[^,\s]*',       # keys
        r'token[^,\s]*',     # tokens
        r'auth[^,\s]*',      # auth tokens
    ]
    
    for pattern in sensitive_patterns:
        error_str = re.sub(pattern, '[SANITIZED]', error_str, flags=re.IGNORECASE)
    
    return error_str[:200]  # Limit length