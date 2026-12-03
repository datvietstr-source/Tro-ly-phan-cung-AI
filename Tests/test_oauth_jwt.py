"""OAuth logic tests. Run after `pip install -r requirements-http.txt pytest`."""
import asyncio
import os
import time
from unittest.mock import patch
from types import SimpleNamespace
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp_server.oauth import JWTTokenVerifier

ISSUER = "https://auth.example/"
AUD = "https://mcp.example/mcp"
JWKS = "https://auth.example/keys"

def test_jwt_validation():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    verifier = JWTTokenVerifier(ISSUER, AUD, JWKS)
    verifier.jwks_client.get_signing_key_from_jwt = lambda _: SimpleNamespace(key=key.public_key())
    def mint(aud=AUD, scope="boardview:read", expired=False):
        now = int(time.time())
        payload = {"iss": ISSUER, "aud":aud, "sub":"alice",
                   "iat":now-7200 if expired else now-1,
                   "exp":now-3600 if expired else now+3600,
                   "scope":scope}
        return jwt.encode(payload, key, algorithm="RS256", headers={"kid":"example"})
    assert asyncio.run(verifier.verify_token(mint())) is not None
    assert asyncio.run(verifier.verify_token(mint(aud="https://other.example/mcp"))) is None
    assert asyncio.run(verifier.verify_token(mint(scope="other"))) is None
    assert asyncio.run(verifier.verify_token(mint(expired=True))) is None
    assert asyncio.run(verifier.verify_token(mint()+"x")) is None
