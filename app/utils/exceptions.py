"""
Custom Exception Classes for ChainVerify API
Provides structured error handling with proper HTTP status codes
"""
from typing import Dict, Any, Optional
from fastapi import HTTPException, status


class ChainVerifyException(Exception):
    """Base exception for all ChainVerify errors"""
    
    def __init__(
        self,
        message: str,
        error_code: str = "GENERIC_ERROR",
        details: Optional[Dict[str, Any]] = None
    ):
        self.message = message
        self.error_code = error_code
        self.details = details or {}
        super().__init__(self.message)


class ValidationError(ChainVerifyException):
    """Raised when input validation fails"""
    
    def __init__(
        self,
        message: str,
        field: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        self.field = field
        super().__init__(
            message=message,
            error_code="VALIDATION_ERROR",
            details=details
        )


class AuthenticationError(ChainVerifyException):
    """Raised when DID authentication fails"""
    
    def __init__(
        self,
        message: str = "Authentication failed",
        did: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        self.did = did
        super().__init__(
            message=message,
            error_code="AUTHENTICATION_ERROR",
            details=details
        )


class AuthorizationError(ChainVerifyException):
    """Raised when authorization fails (access denied)"""
    
    def __init__(
        self,
        message: str = "Access denied",
        resource: Optional[str] = None,
        required_permission: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        self.resource = resource
        self.required_permission = required_permission
        super().__init__(
            message=message,
            error_code="AUTHORIZATION_ERROR",
            details=details
        )


class NotFoundError(ChainVerifyException):
    """Raised when requested resource is not found"""
    
    def __init__(
        self,
        message: str,
        resource_type: Optional[str] = None,
        resource_id: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        self.resource_type = resource_type
        self.resource_id = resource_id
        super().__init__(
            message=message,
            error_code="NOT_FOUND_ERROR",
            details=details
        )


class ConflictError(ChainVerifyException):
    """Raised when operation conflicts with current state"""
    
    def __init__(
        self,
        message: str,
        conflicting_resource: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        self.conflicting_resource = conflicting_resource
        super().__init__(
            message=message,
            error_code="CONFLICT_ERROR",
            details=details
        )


class DatabaseError(ChainVerifyException):
    """Raised when database operations fail"""
    
    def __init__(
        self,
        message: str = "Database operation failed",
        operation: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        self.operation = operation
        super().__init__(
            message=message,
            error_code="DATABASE_ERROR",
            details=details
        )


class CryptographicError(ChainVerifyException):
    """Raised when cryptographic operations fail"""
    
    def __init__(
        self,
        message: str = "Cryptographic operation failed",
        operation: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        self.operation = operation
        super().__init__(
            message=message,
            error_code="CRYPTOGRAPHIC_ERROR",
            details=details
        )


class CredentialError(ChainVerifyException):
    """Raised when credential operations fail"""
    
    def __init__(
        self,
        message: str,
        credential_id: Optional[str] = None,
        operation: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        self.credential_id = credential_id
        self.operation = operation
        super().__init__(
            message=message,
            error_code="CREDENTIAL_ERROR",
            details=details
        )


class WalletError(ChainVerifyException):
    """Raised when wallet operations fail"""
    
    def __init__(
        self,
        message: str,
        wallet_id: Optional[str] = None,
        operation: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        self.wallet_id = wallet_id
        self.operation = operation
        super().__init__(
            message=message,
            error_code="WALLET_ERROR",
            details=details
        )


class ExternalServiceError(ChainVerifyException):
    """Raised when external service calls fail"""
    
    def __init__(
        self,
        message: str = "External service error",
        service_name: Optional[str] = None,
        status_code: Optional[int] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        self.service_name = service_name
        self.status_code = status_code
        super().__init__(
            message=message,
            error_code="EXTERNAL_SERVICE_ERROR",
            details=details
        )


class RateLimitError(ChainVerifyException):
    """Raised when rate limits are exceeded"""
    
    def __init__(
        self,
        message: str = "Rate limit exceeded",
        retry_after: Optional[int] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        self.retry_after = retry_after
        super().__init__(
            message=message,
            error_code="RATE_LIMIT_ERROR",
            details=details
        )


class LedgerError(ChainVerifyException):
    """Raised when ledger operations fail"""
    
    def __init__(
        self,
        message: str,
        transaction_id: Optional[str] = None,
        operation: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        self.transaction_id = transaction_id
        self.operation = operation
        super().__init__(
            message=message,
            error_code="LEDGER_ERROR",
            details=details
        )


# Exception to HTTP status code mapping
EXCEPTION_STATUS_MAP = {
    ValidationError: status.HTTP_400_BAD_REQUEST,
    AuthenticationError: status.HTTP_401_UNAUTHORIZED,
    AuthorizationError: status.HTTP_403_FORBIDDEN,
    NotFoundError: status.HTTP_404_NOT_FOUND,
    ConflictError: status.HTTP_409_CONFLICT,
    RateLimitError: status.HTTP_429_TOO_MANY_REQUESTS,
    DatabaseError: status.HTTP_500_INTERNAL_SERVER_ERROR,
    CryptographicError: status.HTTP_500_INTERNAL_SERVER_ERROR,
    CredentialError: status.HTTP_422_UNPROCESSABLE_ENTITY,
    WalletError: status.HTTP_422_UNPROCESSABLE_ENTITY,
    LedgerError: status.HTTP_500_INTERNAL_SERVER_ERROR,
    ExternalServiceError: status.HTTP_502_BAD_GATEWAY,
    ChainVerifyException: status.HTTP_500_INTERNAL_SERVER_ERROR,
}