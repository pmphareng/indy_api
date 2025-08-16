"""
Modular Error Handler for ChainVerify API
Provides centralized error handling, logging, and response formatting
"""
from typing import Dict, Any, Optional, Union, Type
import logging
import traceback
from fastapi import HTTPException, Request, status
from fastapi.responses import JSONResponse
from .exceptions import (
    ChainVerifyException, 
    EXCEPTION_STATUS_MAP,
    ValidationError,
    AuthenticationError,
    AuthorizationError,
    NotFoundError,
    DatabaseError,
    ExternalServiceError
)
from .common import sanitize_error_message


class ErrorHandler:
    """Centralized error handling and response formatting"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    def _get_http_status_code(self, exception: Exception) -> int:
        """Get appropriate HTTP status code for exception"""
        exception_type = type(exception)
        return EXCEPTION_STATUS_MAP.get(exception_type, status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def _create_error_response(
        self,
        exception: Exception,
        status_code: int,
        include_details: bool = False
    ) -> Dict[str, Any]:
        """Create standardized error response"""
        
        if isinstance(exception, ChainVerifyException):
            response = {
                "success": False,
                "error": {
                    "code": exception.error_code,
                    "message": exception.message,
                    "type": exception.__class__.__name__
                }
            }
            
            if include_details and exception.details:
                response["error"]["details"] = exception.details
                
        else:
            # Handle non-ChainVerify exceptions
            response = {
                "success": False,
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "An internal error occurred",
                    "type": "InternalError"
                }
            }
        
        response["error"]["status_code"] = status_code
        return response
    
    def _log_error(self, exception: Exception, context: Optional[Dict[str, Any]] = None):
        """Log error with appropriate level and context"""
        sanitized_message = sanitize_error_message(exception)
        
        if isinstance(exception, (ValidationError, AuthenticationError, NotFoundError)):
            # Client errors - log as warning
            self.logger.warning(f"Client error: {sanitized_message}", extra=context)
        elif isinstance(exception, (DatabaseError, ExternalServiceError)):
            # Server errors - log as error with traceback
            self.logger.error(
                f"Server error: {sanitized_message}",
                extra=context,
                exc_info=True
            )
        else:
            # Unknown errors - log as error
            self.logger.error(f"Unhandled error: {sanitized_message}", extra=context)
    
    def handle_exception(
        self,
        exception: Exception,
        request: Optional[Request] = None,
        include_details: bool = False
    ) -> JSONResponse:
        """Main error handling method"""
        
        # Create context for logging
        context = {}
        if request:
            context.update({
                "method": request.method,
                "url": str(request.url),
                "client_ip": getattr(request, "client", {}).get("host")
            })
        
        # Log the error
        self._log_error(exception, context)
        
        # Get HTTP status code
        status_code = self._get_http_status_code(exception)
        
        # Create error response
        error_response = self._create_error_response(exception, status_code, include_details)
        
        return JSONResponse(
            status_code=status_code,
            content=error_response
        )
    
    def create_http_exception(self, exception: ChainVerifyException) -> HTTPException:
        """Convert ChainVerifyException to FastAPI HTTPException"""
        status_code = self._get_http_status_code(exception)
        
        detail = {
            "code": exception.error_code,
            "message": exception.message,
            "type": exception.__class__.__name__
        }
        
        if exception.details:
            detail["details"] = exception.details
        
        return HTTPException(
            status_code=status_code,
            detail=detail
        )


# Context managers for error handling
class ErrorContext:
    """Context manager for handling errors in service methods"""
    
    def __init__(
        self,
        operation: str,
        error_handler: Optional[ErrorHandler] = None,
        logger: Optional[logging.Logger] = None,
        raise_on_error: bool = True
    ):
        self.operation = operation
        self.error_handler = error_handler or ErrorHandler()
        self.logger = logger or logging.getLogger(__name__)
        self.raise_on_error = raise_on_error
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is not None:
            # Log the error with operation context
            context = {"operation": self.operation}
            self.error_handler._log_error(exc_val, context)
            
            if self.raise_on_error:
                return False  # Re-raise the exception
            return True  # Suppress the exception


class ServiceErrorHandler:
    """Specialized error handler for service methods"""
    
    def __init__(self, service_name: str):
        self.service_name = service_name
        self.error_handler = ErrorHandler()
        self.logger = logging.getLogger(f"services.{service_name}")
    
    def wrap_database_error(self, operation: str):
        """Decorator for database operations"""
        def decorator(func):
            async def wrapper(*args, **kwargs):
                try:
                    return await func(*args, **kwargs)
                except Exception as e:
                    raise DatabaseError(
                        message=f"Database operation failed: {operation}",
                        operation=operation,
                        details={"original_error": str(e)}
                    )
            return wrapper
        return decorator
    
    def wrap_authentication_error(self, operation: str):
        """Decorator for authentication operations"""
        def decorator(func):
            async def wrapper(*args, **kwargs):
                try:
                    return await func(*args, **kwargs)
                except Exception as e:
                    if "authentication" in str(e).lower() or "signature" in str(e).lower():
                        raise AuthenticationError(
                            message="Authentication failed",
                            details={"operation": operation}
                        )
                    raise
            return wrapper
        return decorator
    
    def wrap_validation_error(self, operation: str):
        """Decorator for validation operations"""
        def decorator(func):
            async def wrapper(*args, **kwargs):
                try:
                    return await func(*args, **kwargs)
                except ValueError as e:
                    raise ValidationError(
                        message=str(e),
                        details={"operation": operation}
                    )
                except Exception as e:
                    if "invalid" in str(e).lower() or "validation" in str(e).lower():
                        raise ValidationError(
                            message=str(e),
                            details={"operation": operation}
                        )
                    raise
            return wrapper
        return decorator


# Factory function for creating service-specific error handlers
def create_service_error_handler(service_name: str) -> ServiceErrorHandler:
    """Factory function to create service-specific error handlers"""
    return ServiceErrorHandler(service_name)


# Global error handler instance
error_handler = ErrorHandler()


# Utility functions for common error patterns
def handle_database_error(operation: str, original_error: Exception) -> DatabaseError:
    """Create database error with context"""
    return DatabaseError(
        message=f"Database operation failed: {operation}",
        operation=operation,
        details={"original_error": sanitize_error_message(original_error)}
    )


def handle_authentication_error(did: Optional[str] = None, reason: str = "Invalid credentials") -> AuthenticationError:
    """Create authentication error with context"""
    return AuthenticationError(
        message=reason,
        did=did
    )


def handle_not_found_error(resource_type: str, resource_id: Optional[str] = None) -> NotFoundError:
    """Create not found error with context"""
    message = f"{resource_type} not found"
    if resource_id:
        message += f": {resource_id}"
    
    return NotFoundError(
        message=message,
        resource_type=resource_type,
        resource_id=resource_id
    )


def handle_validation_error(field: str, message: str, value: Any = None) -> ValidationError:
    """Create validation error with context"""
    details = {"field": field}
    if value is not None:
        details["provided_value"] = str(value)[:100]  # Limit value length
    
    return ValidationError(
        message=message,
        field=field,
        details=details
    )


# Concise error handling decorators
def handle_service_errors(operation: str):
    """Decorator that converts common exceptions to custom exceptions"""
    def decorator(func):
        async def wrapper(*args, **kwargs):
            try:
                return await func(*args, **kwargs)
            except (ValidationError, AuthenticationError, NotFoundError, DatabaseError, 
                   ExternalServiceError, ChainVerifyException):
                # Re-raise our custom exceptions
                raise
            except ValueError as e:
                if "invalid" in str(e).lower() or "format" in str(e).lower():
                    raise ValidationError(message=str(e), details={"operation": operation})
                elif "not found" in str(e).lower():
                    raise NotFoundError(message=str(e), resource_type="resource")
                elif "access denied" in str(e).lower() or "unauthorized" in str(e).lower():
                    raise AuthenticationError(message=str(e))
                else:
                    raise ValidationError(message=str(e), details={"operation": operation})
            except Exception as e:
                if "database" in str(e).lower() or "connection" in str(e).lower():
                    raise DatabaseError(message=str(e), operation=operation)
                elif "timeout" in str(e).lower():
                    raise ExternalServiceError(message=str(e), service="external")
                else:
                    raise Exception(str(e))  # Let middleware handle generic errors
        return wrapper
    return decorator


def validate_input(field: str, value: Any, validator_func):
    """Helper to validate input and raise ValidationError if invalid"""
    if not validator_func(value):
        raise ValidationError(
            message=f"Invalid {field}",
            field=field,
            details={"provided_value": str(value)[:100]}
        )


def check_authentication(auth_result: Dict[str, Any], did: str):
    """Helper to check authentication result and raise AuthenticationError if failed"""
    if not auth_result.get("authenticated"):
        raise AuthenticationError(
            message="Authentication failed",
            did=did,
            details=auth_result
        )