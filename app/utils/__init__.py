from .auth import DIDAuthenticator
from .error_handler import ErrorHandler, create_service_error_handler
from .exceptions import *

__all__ = [
    "DIDAuthenticator",
    "ErrorHandler", 
    "create_service_error_handler",
    "ChainVerifyException",
    "ValidationError",
    "AuthenticationError",
    "AuthorizationError",
    "NotFoundError",
    "ConflictError",
    "DatabaseError",
    "CryptographicError",
    "CredentialError",
    "WalletError",
    "ExternalServiceError",
    "RateLimitError"
]