"""
Token Manager - Hybrid Redis/PostgreSQL token storage

Manages OAuth tokens for Connect IQ integrations:
- Access tokens: Stored in Redis (fast lookup, TTL-based expiry)
- Refresh tokens: Stored in PostgreSQL (persistent, encrypted with Fernet)
- Automatic token refresh when expired
- Token revocation on integration disconnect
"""

from typing import Optional, Dict, Any
from uuid import UUID
from datetime import datetime, timezone, timedelta
import json
import logging
import asyncio

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.ext.asyncio import AsyncSession
import redis.asyncio as redis
from redis.asyncio import ConnectionPool

from core_platform.config import settings
from core_platform.entities.integrations.integration_token import IntegrationToken
from core_platform.repositories.integrations.integration_token import IntegrationTokenRepository
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class TokenEncryptionError(Exception):
    """Raised when token encryption/decryption fails"""
    pass


class TokenManager:
    """
    Manages OAuth tokens with hybrid storage strategy.
    
    Storage Strategy:
    - Access tokens: Redis (TTL: 55 minutes, fast lookup)
    - Refresh tokens: PostgreSQL (encrypted, persistent)
    
    Features:
    - Automatic token refresh
    - Secure encryption (Fernet)
    - Token revocation
    - Expiry handling
    """
    
    def __init__(
        self,
        session: AsyncSession,
        redis_client: Optional[redis.Redis] = None
    ):
        """
        Initialize Token Manager.
        
        Args:
            session: Database session
            redis_client: Redis client (optional, creates if not provided)
        """
        self.session = session
        self.repository = IntegrationTokenRepository(session)
        
        # Redis client for access token caching
        self.redis = redis_client
        self.redis_pool: Optional[ConnectionPool] = None
        
        # Initialize Fernet encryption
        encryption_key = settings.INTEGRATION_TOKEN_ENCRYPTION_KEY
        if not encryption_key:
            raise ValueError(
                "INTEGRATION_TOKEN_ENCRYPTION_KEY not set. "
                "Generate with: python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
            )
        
        try:
            self.fernet = Fernet(encryption_key.encode() if isinstance(encryption_key, str) else encryption_key)
        except Exception as e:
            raise ValueError(f"Invalid INTEGRATION_TOKEN_ENCRYPTION_KEY: {e}")
        
        # Token TTL settings
        self.access_token_ttl = settings.INTEGRATION_ACCESS_TOKEN_TTL  # 55 minutes
        
        # Retry configuration for Redis operations
        self.redis_retry_attempts = 3
        self.redis_retry_delay = 0.1  # 100ms base delay
    
    async def _get_redis_client(self) -> redis.Redis:
        """
        Get or create Redis client with connection pooling.
        
        Uses connection pooling for better performance and reliability.
        Supports both redis:// and rediss:// (SSL) URLs.
        """
        if self.redis is None:
            # Create connection pool if not exists
            if self.redis_pool is None:
                # Use from_url to properly handle SSL/TLS (rediss://) and all connection params
                self.redis_pool = ConnectionPool.from_url(
                    settings.REDIS_URL,
                    max_connections=settings.REDIS_MAX_CONNECTIONS,
                    socket_timeout=settings.REDIS_SOCKET_TIMEOUT,
                    socket_connect_timeout=settings.REDIS_SOCKET_CONNECT_TIMEOUT,
                    decode_responses=True,
                    socket_keepalive=True,
                    health_check_interval=30,
                )
            
            # Create Redis client from pool
            self.redis = redis.Redis(connection_pool=self.redis_pool)
        
        return self.redis
    
    async def _execute_redis_with_retry(self, operation, *args, **kwargs):
        """
        Execute Redis operation with retry logic and exponential backoff.
        
        Args:
            operation: Redis operation to execute (coroutine function)
            *args, **kwargs: Arguments for the operation
            
        Returns:
            Operation result
            
        Raises:
            Exception: If all retry attempts fail
        """
        last_error: Optional[Exception] = None
        
        for attempt in range(self.redis_retry_attempts):
            try:
                return await operation(*args, **kwargs)
                
            except (redis.ConnectionError, redis.TimeoutError) as e:
                last_error = e
                
                if attempt < self.redis_retry_attempts - 1:
                    # Exponential backoff: 100ms, 200ms, 400ms
                    wait_time = self.redis_retry_delay * (2 ** attempt)
                    logger.warning(
                        f"Redis operation failed (attempt {attempt + 1}/{self.redis_retry_attempts}), "
                        f"retrying in {wait_time:.3f}s: {e}"
                    )
                    await asyncio.sleep(wait_time)
                    
                    # Reset connection on connection errors
                    if self.redis:
                        try:
                            await self.redis.close()
                        except:
                            pass
                        self.redis = None
                    
                    # Get fresh connection for retry
                    await self._get_redis_client()
                else:
                    logger.error(
                        f"Redis operation failed after {self.redis_retry_attempts} attempts: {e}"
                    )
                    
            except Exception as e:
                # Don't retry for non-connection errors
                last_error = e
                logger.error(f"Redis operation failed with non-retryable error: {e}")
                break
        
        # All retries failed, raise the last error
        if last_error:
            raise last_error
        else:
            # This should never happen, but provide a fallback
            raise redis.ConnectionError("Redis operation failed with unknown error")
    
    def _encrypt_token(self, token: str) -> str:
        """
        Encrypt token using Fernet.
        
        Args:
            token: Plain text token
            
        Returns:
            Encrypted token (base64 encoded)
            
        Raises:
            TokenEncryptionError: If encryption fails
        """
        try:
            encrypted = self.fernet.encrypt(token.encode())
            return encrypted.decode()
        except Exception as e:
            logger.error(f"Token encryption failed: {e}")
            raise TokenEncryptionError(f"Failed to encrypt token: {e}")
    
    def _decrypt_token(self, encrypted_token: str) -> str:
        """
        Decrypt token using Fernet.
        
        Args:
            encrypted_token: Encrypted token (base64 encoded)
            
        Returns:
            Plain text token
            
        Raises:
            TokenEncryptionError: If decryption fails
        """
        try:
            decrypted = self.fernet.decrypt(encrypted_token.encode())
            return decrypted.decode()
        except InvalidToken:
            logger.error("Token decryption failed - invalid token or wrong key")
            raise TokenEncryptionError("Invalid token or encryption key")
        except Exception as e:
            logger.error(f"Token decryption failed: {e}")
            raise TokenEncryptionError(f"Failed to decrypt token: {e}")
    
    def _get_redis_key(self, user_integration_id: UUID, token_type: str = "access") -> str:
        """Generate Redis key for token"""
        return f"connect_iq:token:{user_integration_id}:{token_type}"
    
    async def store_tokens(
        self,
        user_integration_id: UUID,
        account_id: UUID,
        access_token: str,
        refresh_token: Optional[str] = None,
        expires_in: Optional[int] = None,
        scopes: Optional[list] = None,
        token_metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, bool]:
        """
        Store access token in Redis and refresh token in PostgreSQL.
        
        Args:
            user_integration_id: User integration ID
            account_id: Account ID
            access_token: Access token to store in Redis
            refresh_token: Refresh token to store in PostgreSQL (encrypted)
            expires_in: Access token expiry in seconds
            scopes: Token scopes
            token_metadata: Additional token metadata
            
        Returns:
            Dict with storage status: {"access_stored": bool, "refresh_stored": bool}
        """
        result = {
            "access_stored": False,
            "refresh_stored": False
        }
        
        # Store access token in Redis with retry logic
        try:
            redis_client = await self._get_redis_client()
            redis_key = self._get_redis_key(user_integration_id, "access")
            
            # Store with TTL (default: 55 minutes)
            ttl = expires_in - 300 if expires_in else self.access_token_ttl  # 5 min buffer
            
            # Execute with retry logic
            await self._execute_redis_with_retry(
                redis_client.setex,
                redis_key,
                ttl,
                access_token
            )
            
            result["access_stored"] = True
            logger.info(f"Access token stored in Redis for integration {user_integration_id}")
            
        except Exception as e:
            logger.error(f"Failed to store access token in Redis after retries: {e}")
            # Continue anyway - we can still store refresh token
        
        # Store refresh token in PostgreSQL (if provided)
        if refresh_token:
            try:
                # Encrypt refresh token
                encrypted_token = self._encrypt_token(refresh_token)
                
                # Calculate expiry (refresh tokens typically don't expire, but track creation)
                expires_at = None  # Refresh tokens usually don't expire
                
                # Check if token already exists
                existing_token = await self.repository.get_by_user_integration(
                    user_integration_id,
                    token_type="refresh"
                )
                
                if existing_token:
                    # Update existing token
                    existing_token.encrypted_token = encrypted_token
                    existing_token.scopes = scopes or []
                    existing_token.token_metadata = token_metadata or {}
                    existing_token.updated_at = datetime.now(timezone.utc)
                    
                    await self.session.flush()
                else:
                    # Create new token
                    token = IntegrationToken(
                        user_integration_id=user_integration_id,
                        account_id=account_id,
                        token_type="refresh",
                        encrypted_token=encrypted_token,
                        expires_at=expires_at,
                        scopes=scopes or [],
                        token_metadata=token_metadata or {}
                    )
                    
                    self.session.add(token)
                    await self.session.flush()
                
                result["refresh_stored"] = True
                logger.info(f"Refresh token stored in PostgreSQL for integration {user_integration_id}")
                
            except TokenEncryptionError as e:
                logger.error(f"Token encryption failed: {e}")
                raise
            except Exception as e:
                logger.error(f"Failed to store refresh token in PostgreSQL: {e}")
                raise
        
        return result
    
    async def get_access_token(
        self,
        user_integration_id: UUID
    ) -> Optional[str]:
        """
        Get access token from Redis.
        
        Args:
            user_integration_id: User integration ID
            
        Returns:
            Access token or None if not found/expired
        """
        try:
            redis_client = await self._get_redis_client()
            redis_key = self._get_redis_key(user_integration_id, "access")
            
            # Execute with retry logic
            token = await self._execute_redis_with_retry(
                redis_client.get,
                redis_key
            )
            
            if token:
                logger.debug(f"Access token retrieved from Redis for integration {user_integration_id}")
                return token
            else:
                logger.debug(f"Access token not found in Redis for integration {user_integration_id}")
                return None
                
        except Exception as e:
            logger.error(f"Failed to retrieve access token from Redis after retries: {e}")
            return None
    
    async def get_refresh_token(
        self,
        user_integration_id: UUID
    ) -> Optional[str]:
        """
        Get refresh token from PostgreSQL (decrypted).
        
        Args:
            user_integration_id: User integration ID
            
        Returns:
            Decrypted refresh token or None if not found
        """
        try:
            token_entity = await self.repository.get_by_user_integration(
                user_integration_id,
                token_type="refresh"
            )
            
            if not token_entity:
                logger.debug(f"Refresh token not found in PostgreSQL for integration {user_integration_id}")
                return None
            
            # Check if expired (though refresh tokens usually don't expire)
            if token_entity.is_expired():
                logger.warning(f"Refresh token expired for integration {user_integration_id}")
                return None
            
            # Decrypt token
            decrypted_token = self._decrypt_token(token_entity.encrypted_token)
            logger.debug(f"Refresh token retrieved from PostgreSQL for integration {user_integration_id}")
            
            return decrypted_token
            
        except TokenEncryptionError as e:
            logger.error(f"Failed to decrypt refresh token: {e}")
            return None
        except Exception as e:
            logger.error(f"Failed to retrieve refresh token from PostgreSQL: {e}")
            return None
    
    async def revoke_access_token(
        self,
        user_integration_id: UUID
    ) -> bool:
        """
        Revoke only the access token from Redis (keeps refresh token).
        
        Use this when you want to force a token refresh on the next request,
        but keep the integration connected (e.g., when disconnecting a service
        but other services remain connected).
        
        Args:
            user_integration_id: User integration ID
            
        Returns:
            True if access token was revoked, False otherwise
        """
        try:
            redis_client = await self._get_redis_client()
            redis_key = self._get_redis_key(user_integration_id, "access")
            
            # Execute with retry logic
            deleted = await self._execute_redis_with_retry(
                redis_client.delete,
                redis_key
            )
            
            if deleted:
                logger.info(f"Access token revoked from Redis for integration {user_integration_id} (refresh token preserved)")
                return True
            else:
                logger.debug(f"No access token found in Redis for integration {user_integration_id}")
                return False
                
        except Exception as e:
            logger.error(f"Failed to revoke access token from Redis after retries: {e}")
            return False
    
    async def revoke_tokens(
        self,
        user_integration_id: UUID
    ) -> Dict[str, bool]:
        """
        Revoke all tokens for a user integration.
        
        Removes:
        - Access token from Redis
        - Refresh token from PostgreSQL
        
        Use this when fully disconnecting an integration.
        
        Args:
            user_integration_id: User integration ID
            
        Returns:
            Dict with revocation status: {"access_revoked": bool, "refresh_revoked": bool}
        """
        result = {
            "access_revoked": False,
            "refresh_revoked": False
        }
        
        # Revoke only the access token (keeps refresh token)
        result["access_revoked"] = await self.revoke_access_token(user_integration_id)
        
        # Remove refresh token from PostgreSQL
        try:
            deleted_count = await self.repository.delete_by_user_integration(
                user_integration_id
            )
            
            result["refresh_revoked"] = deleted_count > 0
            
            if deleted_count:
                logger.info(f"Refresh token revoked from PostgreSQL for integration {user_integration_id}")
                await self.session.flush()
                
        except Exception as e:
            logger.error(f"Failed to revoke refresh token from PostgreSQL: {e}")
        
        return result
    
    async def cleanup_expired_tokens(
        self,
        account_id: Optional[UUID] = None
    ) -> int:
        """
        Clean up expired tokens from PostgreSQL.
        
        Note: Redis handles access token expiry automatically via TTL.
        
        Args:
            account_id: Optional account ID to limit cleanup
            
        Returns:
            Number of tokens deleted
        """
        try:
            deleted_count = await self.repository.cleanup_expired_tokens(account_id)
            
            if deleted_count:
                logger.info(f"Cleaned up {deleted_count} expired tokens")
                await self.session.flush()
            
            return deleted_count
            
        except Exception as e:
            logger.error(f"Failed to cleanup expired tokens: {e}")
            return 0
    
    async def close(self):
        """Close Redis connection and pool"""
        try:
            if self.redis:
                await self.redis.close()
                self.redis = None
            if self.redis_pool:
                await self.redis_pool.disconnect()
                self.redis_pool = None
        except Exception as e:
            logger.error(f"Error closing Redis connection: {e}")

