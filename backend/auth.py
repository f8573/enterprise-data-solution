"""
Authentication Module
=====================
JWT-based authentication for the Northstar Access Platform.
Demo mode - accepts any credentials but signs tokens properly.
"""

import os
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from dataclasses import dataclass

from jose import JWTError, jwt
from passlib.context import CryptContext


# Configuration
JWT_SECRET = os.environ.get("JWT_SECRET", "northstar-demo-secret-key-change-in-production")
JWT_ALGORITHM = "HS256"
JWT_EXPIRATION_HOURS = int(os.environ.get("JWT_EXPIRATION_HOURS", "24"))

# Password hashing (not used in demo mode but kept for future)
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


@dataclass
class TokenPayload:
    """JWT token payload."""
    sub: str  # user id
    email: str
    roles: list
    exp: datetime
    iat: datetime


def create_access_token(data: Dict[str, Any]) -> str:
    """
    Create a JWT access token.
    
    Args:
        data: Dictionary containing user data (sub, email, roles)
        
    Returns:
        Encoded JWT token string
    """
    to_encode = data.copy()
    
    # Add timestamps
    now = datetime.utcnow()
    expire = now + timedelta(hours=JWT_EXPIRATION_HOURS)
    
    to_encode.update({
        "iat": now,
        "exp": expire,
        "type": "access"
    })
    
    encoded_jwt = jwt.encode(to_encode, JWT_SECRET, algorithm=JWT_ALGORITHM)
    return encoded_jwt


def verify_token(token: str) -> Optional[TokenPayload]:
    """
    Verify and decode a JWT token.
    
    Args:
        token: JWT token string
        
    Returns:
        TokenPayload if valid, None otherwise
    """
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        
        # Validate required fields
        if "sub" not in payload or "email" not in payload:
            return None
        
        return TokenPayload(
            sub=payload["sub"],
            email=payload["email"],
            roles=payload.get("roles", []),
            exp=datetime.fromtimestamp(payload["exp"]),
            iat=datetime.fromtimestamp(payload["iat"])
        )
    except JWTError:
        return None
    except Exception:
        return None


def has_role(payload: TokenPayload, role: str) -> bool:
    """Check if the user has a specific role."""
    return role in payload.roles


# Demo user store (in-memory, for demo purposes only)
DEMO_USERS = {}


def create_demo_user(email: str, experience: str = "enterprise") -> Dict[str, Any]:
    """Create a demo user."""
    user_id = f"demo_{hash(email) % 100000:05d}"
    user = {
        "id": user_id,
        "email": email,
        "roles": ["enterprise"] if experience == "enterprise" else ["public"],
        "created_at": datetime.utcnow().isoformat(),
    }
    DEMO_USERS[user_id] = user
    return user
