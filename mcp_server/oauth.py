"""OAuth-protected MCP resource server for Trợ lý phần cứng AI.

Requires an EXTERNAL OAuth 2.1 authorization server, e.g. a properly configured
IdP that supports the ChatGPT OAuth authorization-code + PKCE flow and issues
RS256 JWT access tokens for this EXACT resource.
"""
import asyncio
import os
import urllib.parse

import jwt
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings

def _https(name: str, value: str) -> str:
    if not value or urllib.parse.urlsplit(value).scheme != "https":
        raise RuntimeError(f"{name} must be set to a valid https:// URL")
    if not urllib.parse.urlsplit(value).netloc or urllib.parse.urlsplit(value).username:
        raise RuntimeError(f"{name} must be a HTTPS URL without credentials")
    return value

def settings_from_env() -> tuple[str, str, str]:
    issuer = _https("ARIES_OAUTH_ISSUER", os.environ.get("ARIES_OAUTH_ISSUER", ""))
    mcp_url = _https("ARIES_MCP_URL", os.environ.get("ARIES_MCP_URL", ""))
    jwks_url = _https("ARIES_OAUTH_JWKS_URL", os.environ.get("ARIES_OAUTH_JWKS_URL", ""))
    if not mcp_url.endswith("/mcp"):
        raise RuntimeError("ARIES_MCP_URL must be the full public URL ending in /mcp")
    return issuer, mcp_url, jwks_url

class JWTTokenVerifier(TokenVerifier):
    def __init__(self, issuer: str, audience: str, jwks_uri: str):
        self.issuer = issuer
        self.audience = audience
        self.jwks_client = jwt.PyJWKClient(jwks_uri, cache_jwk_set=True, lifespan=300, timeout=5)

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            # JWKS fetch can block, so perform in thread. RS256 only (no "none"/HS256).
            signing_key = await asyncio.to_thread(self.jwks_client.get_signing_key_from_jwt, token)
            claims = jwt.decode(
                token, signing_key.key, algorithms=["RS256"],
                issuer=self.issuer, audience=self.audience, leeway=30,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
            subject = claims.get("sub")
            if not isinstance(subject, str) or not subject:
                return None
            scope = claims.get("scope", "")
            if not isinstance(scope, str):
                return None
            scopes = scope.split()
            if "boardview:read" not in scopes:
                return None
            return AccessToken(
                token=token,
                client_id=claims.get("client_id") or claims.get("azp") or "unknown",
                scopes=scopes,
                expires_at=int(claims["exp"]),
                resource=self.audience,
                subject=subject,
                claims=claims,
            )
        except jwt.PyJWKClientConnectionError:
            # Never silently accept tokens if the identity provider is unavailable.
            return None
        except (jwt.PyJWTError, ValueError, TypeError, KeyError):
            return None

def make_auth():
    issuer, mcp_url, jwks = settings_from_env()
    return JWTTokenVerifier(issuer, mcp_url, jwks), AuthSettings.model_validate({
        "issuer_url": issuer,
        "resource_server_url": mcp_url,
        "required_scopes": ["boardview:read"],
        "validate_token_resource": True,
    })
