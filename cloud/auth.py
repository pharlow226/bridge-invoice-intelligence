#!/usr/bin/env python3
"""
Authentication Module for Release 3 (Cloud Edition)

Supports:
- API key authentication (sk_live_xxx / sk_test_xxx)
- JWT tokens
- OAuth 2.0 (future)
"""

import hashlib
import secrets
import jwt
from datetime import datetime, timedelta
from typing import Optional, Tuple
from fastapi import HTTPException, status


class APIKeyManager:
    """Manage API keys for workspace authentication"""

    @staticmethod
    def generate_key(workspace_id: str) -> Tuple[str, str]:
        """
        Generate new API key

        Returns:
            (full_key, key_hash)
        """
        # Generate random key: sk_live_<32 random chars>
        random_part = secrets.token_urlsafe(32)
        full_key = f"sk_live_{random_part}"

        # Hash for storage
        key_hash = hashlib.sha256(full_key.encode()).hexdigest()

        return full_key, key_hash

    @staticmethod
    def hash_key(key: str) -> str:
        """Hash API key for comparison"""
        return hashlib.sha256(key.encode()).hexdigest()

    @staticmethod
    def validate_key_format(key: str) -> bool:
        """Check if key has valid format"""
        return key.startswith("sk_live_") or key.startswith("sk_test_")


class JWTManager:
    """Manage JWT tokens for authentication"""

    def __init__(self, secret_key: str, algorithm: str = "HS256"):
        """Initialize JWT manager"""
        self.secret_key = secret_key
        self.algorithm = algorithm

    def create_token(
        self, user_id: str, workspace_id: str, expires_in_hours: int = 24
    ) -> str:
        """
        Create JWT token

        Args:
            user_id: User ID
            workspace_id: Workspace ID
            expires_in_hours: Token expiry

        Returns:
            JWT token
        """
        payload = {
            "sub": user_id,
            "workspace_id": workspace_id,
            "iat": datetime.utcnow(),
            "exp": datetime.utcnow() + timedelta(hours=expires_in_hours),
        }

        token = jwt.encode(payload, self.secret_key, algorithm=self.algorithm)
        return token

    def verify_token(self, token: str) -> dict:
        """
        Verify JWT token

        Args:
            token: JWT token

        Returns:
            Payload if valid

        Raises:
            HTTPException: If token invalid
        """
        try:
            payload = jwt.decode(token, self.secret_key, algorithms=[self.algorithm])
            return payload
        except jwt.ExpiredSignatureError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token expired",
            )
        except jwt.InvalidTokenError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token",
            )


class PasswordManager:
    """Manage password hashing"""

    @staticmethod
    def hash_password(password: str) -> str:
        """Hash password with bcrypt"""
        try:
            import bcrypt

            return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
        except ImportError:
            # Fallback: use SHA-256 (less secure, for demo only)
            return hashlib.sha256(password.encode()).hexdigest()

    @staticmethod
    def verify_password(password: str, password_hash: str) -> bool:
        """Verify password against hash"""
        try:
            import bcrypt

            return bcrypt.checkpw(password.encode(), password_hash.encode())
        except ImportError:
            # Fallback comparison
            return hashlib.sha256(password.encode()).hexdigest() == password_hash


# Example usage
if __name__ == "__main__":
    # Generate API key
    full_key, key_hash = APIKeyManager.generate_key("workspace_123")
    print(f"Full key (show once): {full_key}")
    print(f"Hash (store in DB): {key_hash}")
    print()

    # Verify key
    test_hash = APIKeyManager.hash_key(full_key)
    print(f"Key valid: {test_hash == key_hash}")
    print()

    # JWT token
    jwt_manager = JWTManager(secret_key="your-secret-key-here")
    token = jwt_manager.create_token("user_123", "workspace_123")
    print(f"Token: {token[:50]}...")

    payload = jwt_manager.verify_token(token)
    print(f"Token valid, user: {payload['sub']}")
