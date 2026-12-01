"""Supabase JWT verification (HS256 via SUPABASE_JWT_SECRET or asymmetric via SUPABASE_JWKS_URL)."""

import os
import ssl
from typing import Optional

import certifi
import jwt
from jwt import PyJWKClient


class AuthError(Exception):
    """Raised when Bearer token is missing, malformed, expired, or invalid."""

    def __init__(self, message: str = "Invalid or expired authentication credentials."):
        super().__init__(message)
        self.message = message


_jwks_client: Optional[PyJWKClient] = None
_jwks_url_cached: Optional[str] = None


def _get_jwks_client(jwks_url: str) -> PyJWKClient:
    global _jwks_client, _jwks_url_cached
    if _jwks_client is None or _jwks_url_cached != jwks_url:
        ssl_context = ssl.create_default_context(cafile=certifi.where())
        _jwks_client = PyJWKClient(jwks_url, ssl_context=ssl_context)
        _jwks_url_cached = jwks_url
    return _jwks_client


def verify_bearer_token(authorization: Optional[str]) -> str:
    """Verify Authorization: Bearer <JWT> and return user_id (sub claim)."""
    if not authorization or not authorization.startswith("Bearer "):
        raise AuthError()

    token = authorization[len("Bearer "):].strip()
    if not token:
        raise AuthError()

    jwt_secret = os.getenv("SUPABASE_JWT_SECRET", "").strip()
    jwks_url = os.getenv("SUPABASE_JWKS_URL", "").strip()

    try:
        if jwt_secret:
            payload = jwt.decode(
                token,
                jwt_secret,
                algorithms=["HS256"],
                audience="authenticated",
                options={"require": ["exp", "sub"]},
            )
        elif jwks_url:
            client = _get_jwks_client(jwks_url)
            signing_key = client.get_signing_key_from_jwt(token)
            payload = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256", "ES256"],
                audience="authenticated",
                options={"require": ["exp", "sub"]},
            )
        else:
            raise AuthError()
    except jwt.PyJWTError:
        raise AuthError()

    sub = payload.get("sub")
    if not sub or not isinstance(sub, str):
        raise AuthError()
    return sub
