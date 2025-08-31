"""Security utilities for password hashing and token generation"""

import secrets
import string
from typing import Any, Dict, Optional, Tuple
from datetime import datetime, timedelta
import bcrypt
import jwt
from jwt.exceptions import InvalidTokenError

from ..config import settings

def hash_password(password: str) -> str:
    """Hash a password using bcrypt"""
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
    return hashed.decode('utf-8')

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against its hash"""
    return bcrypt.checkpw(
        plain_password.encode('utf-8'),
        hashed_password.encode('utf-8')
    )

def generate_token(length: int = 32) -> str:
    """Generate a secure random token"""
    return secrets.token_urlsafe(length)

def generate_temp_password(length: int = 12) -> str:
    """Generate a temporary password"""
    # Use a mix of letters, digits, and special characters
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
    # Ensure at least one of each type
    password = [
        secrets.choice(string.ascii_lowercase),
        secrets.choice(string.ascii_uppercase),
        secrets.choice(string.digits),
        secrets.choice("!@#$%^&*")
    ]
    # Fill the rest randomly
    for _ in range(length - 4):
        password.append(secrets.choice(alphabet))

    # Shuffle to avoid predictable patterns
    secrets.SystemRandom().shuffle(password)
    return ''.join(password)

def create_jwt_token(
    subject: str,
    token_type: str = "access",
    expires_delta: Optional[timedelta] = None
) -> str:
    """Create a JWT token"""
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(hours=24)

    payload = {
        "sub": subject,
        "type": token_type,
        "exp": expire,
        "iat": datetime.utcnow(),
        "jti": secrets.token_hex(16)  # JWT ID for revocation
    }

    return jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM
    )

def decode_jwt_token(token: str) -> Dict[str, Any]:
    """Decode and validate a JWT token"""
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM]
        )
        return payload
    except jwt.ExpiredSignatureError:
        raise InvalidTokenError("Token has expired")
    except jwt.InvalidTokenError as e:
        raise InvalidTokenError(f"Invalid token: {str(e)}")

def create_verification_token(email: str) -> str:
    """Create an email verification token"""
    return create_jwt_token(
        subject=email,
        token_type="email_verification",
        expires_delta=timedelta(hours=48)
    )

def create_reset_token(email: str) -> str:
    """Create a password reset token"""
    return create_jwt_token(
        subject=email,
        token_type="password_reset",
        expires_delta=timedelta(hours=1)
    )

"""
Security utilities for file encryption and other security operations.
"""

import os
import base64
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from typing import Optional


# Global encryption key (in production, this should come from environment/secure storage)
_ENCRYPTION_KEY = None


def get_encryption_key() -> bytes:
    """Get or generate encryption key"""
    global _ENCRYPTION_KEY
    
    if _ENCRYPTION_KEY is None:
        # Try to get from environment first
        env_key = os.environ.get('FILE_ENCRYPTION_KEY')
        if env_key:
            _ENCRYPTION_KEY = base64.urlsafe_b64decode(env_key)
        else:
            # Generate new key (not recommended for production)
            _ENCRYPTION_KEY = Fernet.generate_key()
            print(f"WARNING: Generated new encryption key. Set FILE_ENCRYPTION_KEY environment variable for production.")
    
    return _ENCRYPTION_KEY


def derive_key_from_password(password: str, salt: Optional[bytes] = None) -> Tuple[bytes, bytes]:
    """
    Derive encryption key from password using PBKDF2.
    
    Args:
        password: Password string
        salt: Optional salt bytes (generated if not provided)
    
    Returns:
        Tuple of (key, salt)
    """
    if salt is None:
        salt = os.urandom(16)
    
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=100000,
    )
    
    key = base64.urlsafe_b64encode(kdf.derive(password.encode()))
    return key, salt


def encrypt_file(file_content: bytes, key: Optional[bytes] = None) -> bytes:
    """
    Encrypt file content using Fernet symmetric encryption.
    
    Args:
        file_content: Raw file content to encrypt
        key: Encryption key (uses default if not provided)
    
    Returns:
        Encrypted file content
    """
    if key is None:
        key = get_encryption_key()
    
    fernet = Fernet(key)
    return fernet.encrypt(file_content)


def decrypt_file(encrypted_content: bytes, key: Optional[bytes] = None) -> bytes:
    """
    Decrypt file content using Fernet symmetric encryption.
    
    Args:
        encrypted_content: Encrypted file content
        key: Encryption key (uses default if not provided)
    
    Returns:
        Decrypted file content
    """
    if key is None:
        key = get_encryption_key()
    
    fernet = Fernet(key)
    return fernet.decrypt(encrypted_content)


def encrypt_file_with_password(file_content: bytes, password: str, salt: Optional[bytes] = None) -> Tuple[bytes, bytes]:
    """
    Encrypt file content using password-derived key.
    
    Args:
        file_content: Raw file content to encrypt
        password: Password for encryption
        salt: Optional salt (generated if not provided)
    
    Returns:
        Tuple of (encrypted_content, salt)
    """
    key, salt = derive_key_from_password(password, salt)
    encrypted_content = encrypt_file(file_content, key)
    return encrypted_content, salt


def decrypt_file_with_password(encrypted_content: bytes, password: str, salt: bytes) -> bytes:
    """
    Decrypt file content using password-derived key.
    
    Args:
        encrypted_content: Encrypted file content
        password: Password for decryption
        salt: Salt used during encryption
    
    Returns:
        Decrypted file content
    """
    key, _ = derive_key_from_password(password, salt)
    return decrypt_file(encrypted_content, key)


def generate_secure_filename(original_filename: str, max_length: int = 50) -> str:
    """
    Generate a secure, random filename.
    
    Args:
        original_filename: Original filename to preserve extension
        max_length: Maximum length of generated filename
    
    Returns:
        Secure random filename
    """
    import secrets
    import string
    
    # Get file extension
    _, ext = os.path.splitext(original_filename)
    
    # Generate random string
    alphabet = string.ascii_letters + string.digits
    random_part = ''.join(secrets.choice(alphabet) for _ in range(max_length - len(ext)))
    
    return random_part + ext


def hash_file_content(content: bytes, algorithm: str = 'sha256') -> str:
    """
    Generate hash of file content.
    
    Args:
        content: File content to hash
        algorithm: Hash algorithm ('md5', 'sha1', 'sha256', 'sha512')
    
    Returns:
        Hexadecimal hash string
    """
    import hashlib
    
    hash_obj = hashlib.new(algorithm)
    hash_obj.update(content)
    return hash_obj.hexdigest()


def verify_file_integrity(content: bytes, expected_hash: str, algorithm: str = 'sha256') -> bool:
    """
    Verify file integrity by comparing hash.
    
    Args:
        content: File content to verify
        expected_hash: Expected hash value
        algorithm: Hash algorithm used
    
    Returns:
        True if hash matches, False otherwise
    """
    actual_hash = hash_file_content(content, algorithm)
    return actual_hash.lower() == expected_hash.lower()


def secure_delete_file(file_path: str, passes: int = 3) -> bool:
    """
    Securely delete file by overwriting with random data before deletion.
    
    Args:
        file_path: Path to file to delete
        passes: Number of overwrite passes
    
    Returns:
        True if successful, False otherwise
    """
    try:
        if not os.path.exists(file_path):
            return True
        
        file_size = os.path.getsize(file_path)
        
        # Overwrite file multiple times with random data
        for _ in range(passes):
            with open(file_path, 'wb') as f:
                # Write random data
                f.write(os.urandom(file_size))
                f.flush()
                os.fsync(f.fileno())
        
        # Delete the file
        os.remove(file_path)
        return True
        
    except Exception:
        return False


def get_file_permissions(file_path: str) -> Dict[str, Any]:
    """
    Get file permissions and security information.
    
    Args:
        file_path: Path to file
    
    Returns:
        Dictionary with permission information
    """
    try:
        stat = os.stat(file_path)
        
        return {
            "mode": oct(stat.st_mode),
            "uid": stat.st_uid,
            "gid": stat.st_gid,
            "readable": os.access(file_path, os.R_OK),
            "writable": os.access(file_path, os.W_OK),
            "executable": os.access(file_path, os.X_OK),
            "size": stat.st_size,
            "modified": stat.st_mtime
        }
    except Exception:
        return {}


def set_secure_file_permissions(file_path: str, mode: int = 0o600) -> bool:
    """
    Set secure file permissions (owner read/write only by default).
    
    Args:
        file_path: Path to file
        mode: Permission mode (default: 0o600 = owner read/write only)
    
    Returns:
        True if successful, False otherwise
    """
    try:
        os.chmod(file_path, mode)
        return True
    except Exception:
        return False
