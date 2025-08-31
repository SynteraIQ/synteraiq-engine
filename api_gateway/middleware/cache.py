"""
Cache Middleware - HTTP caching headers for performance

Implements intelligent caching strategies based on endpoint type.
"""

from fastapi import Request, Response
from typing import Optional, Dict
import hashlib
import json
from datetime import datetime, timezone
from api_gateway.constants import (
    CACHE_TTL_SHORT,
    CACHE_TTL_MEDIUM,
    CACHE_TTL_LONG
)


class CacheControl:
    """Cache control header utilities."""
    
    @staticmethod
    def public(max_age: int = CACHE_TTL_MEDIUM) -> str:
        """
        Public cache control (can be cached by CDN/proxy).
        
        Args:
            max_age: Cache duration in seconds
            
        Returns:
            Cache-Control header value
        """
        return f"public, max-age={max_age}"
    
    @staticmethod
    def private(max_age: int = CACHE_TTL_SHORT) -> str:
        """
        Private cache control (only browser cache).
        
        Args:
            max_age: Cache duration in seconds
            
        Returns:
            Cache-Control header value
        """
        return f"private, max-age={max_age}"
    
    @staticmethod
    def no_cache() -> str:
        """
        No cache - always revalidate.
        
        Returns:
            Cache-Control header value
        """
        return "no-cache, no-store, must-revalidate"
    
    @staticmethod
    def immutable(max_age: int = CACHE_TTL_LONG) -> str:
        """
        Immutable content (versioned assets).
        
        Args:
            max_age: Cache duration in seconds
            
        Returns:
            Cache-Control header value
        """
        return f"public, max-age={max_age}, immutable"


def generate_etag(content: any) -> str:
    """
    Generate ETag for content.
    
    Args:
        content: Content to hash
        
    Returns:
        ETag value
    """
    if isinstance(content, dict):
        content = json.dumps(content, sort_keys=True)
    elif not isinstance(content, (str, bytes)):
        content = str(content)
    
    if isinstance(content, str):
        content = content.encode('utf-8')
    
    return f'"{hashlib.md5(content).hexdigest()}"'


def add_cache_headers(
    response: Response,
    cache_control: Optional[str] = None,
    etag: Optional[str] = None,
    last_modified: Optional[datetime] = None,
    vary: Optional[str] = "Accept-Encoding"
):
    """
    Add cache headers to response.
    
    Args:
        response: FastAPI response object
        cache_control: Cache-Control header value
        etag: ETag value
        last_modified: Last modified timestamp
        vary: Vary header value
    """
    if cache_control:
        response.headers["Cache-Control"] = cache_control
    
    if etag:
        response.headers["ETag"] = etag
    
    if last_modified:
        response.headers["Last-Modified"] = last_modified.strftime(
            "%a, %d %b %Y %H:%M:%S GMT"
        )
    
    if vary:
        response.headers["Vary"] = vary
    
    # Security headers (always include)
    response.headers["X-Content-Type-Options"] = "nosniff"


class CacheMiddleware:
    """
    Intelligent caching middleware.
    
    Automatically adds appropriate cache headers based on:
    - Request method (GET only)
    - Endpoint path
    - Response status
    - Content type
    """
    
    def __init__(self, app, cache_public_paths=None, cache_private_paths=None, no_cache_paths=None) -> None:
        self.app = app
        self.cache_public_paths = cache_public_paths or []
        self.cache_private_paths = cache_private_paths or []
        self.no_cache_paths = no_cache_paths or []
    
    # Cache rules by path pattern
    CACHE_RULES = {
        # Static assets - long cache
        r"/static/": (CacheControl.immutable, CACHE_TTL_LONG),
        r"/assets/": (CacheControl.immutable, CACHE_TTL_LONG),
        
        # API documentation - medium cache
        r"/docs": (CacheControl.public, CACHE_TTL_MEDIUM),
        r"/openapi.json": (CacheControl.public, CACHE_TTL_MEDIUM),
        
        # Health checks - short cache
        r"/health": (CacheControl.public, CACHE_TTL_SHORT),
        r"/api/v1/health": (CacheControl.public, CACHE_TTL_SHORT),
        
        # List endpoints - short cache
        r"/api/v1/.*/list": (CacheControl.private, CACHE_TTL_SHORT),
        r"/api/v1/.*\?": (CacheControl.private, CACHE_TTL_SHORT),
        
        # Individual resources - medium cache with ETag
        r"/api/v1/.*/[a-f0-9-]{36}$": (CacheControl.private, CACHE_TTL_MEDIUM),
    }
    
    async def __call__(self, scope, receive, send) -> None:
        """
        ASGI middleware implementation for cache headers.
        """
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        
        from starlette.requests import Request
        from starlette.responses import Response
        
        request = Request(scope, receive)
        
        # Only cache GET requests
        if request.method != "GET":
            await self.app(scope, receive, send)
            return
        
        # Check for no-cache request  
        if request.headers.get("Cache-Control") == "no-cache":
            await self.app(scope, receive, send)
            return
        
        # Create response capture
        response_started = False
        status_code = 200
        headers = []
        
        async def send_wrapper(message) -> None:
            nonlocal response_started, status_code, headers
            
            if message["type"] == "http.response.start":
                response_started = True
                status_code = message["status"]
                headers = message.get("headers", [])
                
                # Only cache successful responses
                if status_code == 200:
                    # Determine cache strategy based on path
                    path = request.url.path
                    cache_control = None
                    
                    # Check no-cache paths first
                    for no_cache_path in self.no_cache_paths:
                        if path.startswith(no_cache_path):
                            cache_control = CacheControl.no_cache()
                            break
                    
                    if not cache_control:
                        # Check public cache paths
                        for public_path in self.cache_public_paths:
                            if path.startswith(public_path):
                                cache_control = CacheControl.public(CACHE_TTL_SHORT)
                                break
                    
                    if not cache_control:
                        # Check private cache paths
                        for private_path in self.cache_private_paths:
                            if path.startswith(private_path):
                                cache_control = CacheControl.private(CACHE_TTL_SHORT)
                                break
                    
                    if not cache_control:
                        # Check static cache rules
                        for pattern, (cache_func, ttl) in self.CACHE_RULES.items():
                            if pattern in path:
                                cache_control = cache_func(ttl)
                                break
                    
                    # Default cache strategy
                    if not cache_control:
                        # Authenticated endpoints - private cache
                        if "authorization" in [h[0].decode().lower() for h in headers]:
                            cache_control = CacheControl.private(CACHE_TTL_SHORT)
                        else:
                            # Public endpoints - public cache  
                            cache_control = CacheControl.public(CACHE_TTL_SHORT)
                    
                    # Add cache headers
                    if cache_control:
                        headers.append((b"cache-control", cache_control.encode()))
                        headers.append((b"vary", b"Accept, Authorization, Accept-Encoding"))
                        headers.append((b"x-content-type-options", b"nosniff"))
                
                # Update message with new headers
                message["headers"] = headers
            
            await send(message)
        
        await self.app(scope, receive, send_wrapper)


def cache_key_builder(
    namespace: str,
    request: Request,
    **kwargs
) -> str:
    """
    Build cache key for request.
    
    Args:
        namespace: Cache namespace
        request: FastAPI request
        **kwargs: Additional key components
        
    Returns:
        Cache key string
    """
    components = [
        namespace,
        request.method,
        str(request.url.path)
    ]
    
    # Add query parameters
    if request.query_params:
        params = sorted(request.query_params.items())
        components.append(str(params))
    
    # Add user context if authenticated
    if hasattr(request.state, "user_id"):
        components.append(str(request.state.user_id))
    
    # Add additional components
    for key, value in sorted(kwargs.items()):
        components.append(f"{key}:{value}")
    
    # Generate hash of components
    key_string = ":".join(components)
    return hashlib.md5(key_string.encode()).hexdigest()