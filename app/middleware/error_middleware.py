"""
Error Handling Middleware for FastAPI
Provides global exception handling and standardized error responses
"""
from typing import Callable
import logging
from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from ..utils.error_handler import ErrorHandler
from ..utils.exceptions import ChainVerifyException
from ..utils.common import sanitize_error_message


class ErrorHandlingMiddleware(BaseHTTPMiddleware):
    """Global error handling middleware"""
    
    def __init__(self, app, include_debug_info: bool = False):
        super().__init__(app)
        self.include_debug_info = include_debug_info
        self.error_handler = ErrorHandler()
        self.logger = logging.getLogger(__name__)
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Handle requests and catch exceptions"""
        try:
            response = await call_next(request)
            return response
            
        except ChainVerifyException as e:
            # Handle our custom exceptions
            return self.error_handler.handle_exception(
                exception=e,
                request=request,
                include_details=self.include_debug_info
            )
            
        except StarletteHTTPException as e:
            # Handle FastAPI/Starlette HTTP exceptions
            return JSONResponse(
                status_code=e.status_code,
                content={
                    "success": False,
                    "error": {
                        "code": "HTTP_ERROR",
                        "message": e.detail if isinstance(e.detail, str) else str(e.detail),
                        "type": "HTTPException",
                        "status_code": e.status_code
                    }
                }
            )
            
        except Exception as e:
            # Handle unexpected exceptions
            self.logger.error(
                f"Unhandled exception: {sanitize_error_message(e)}",
                extra={
                    "method": request.method,
                    "url": str(request.url),
                    "client_ip": getattr(request.client, "host", None) if hasattr(request, "client") else None
                },
                exc_info=True
            )
            
            return JSONResponse(
                status_code=500,
                content={
                    "success": False,
                    "error": {
                        "code": "INTERNAL_ERROR",
                        "message": "An internal server error occurred",
                        "type": "InternalError",
                        "status_code": 500
                    }
                }
            )