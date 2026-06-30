"""
sso.py — MyID / DHP SSO OAuth2 (Authorization Code + PKCE) + OIDC helpers.

Flow:
  1. build_authorize_url()  → redirect the browser to the SSO login page.
  2. (user logs in at sso.dhp.uz, comes back to /auth/callback/?code=...&state=...)
  3. exchange_code()        → trade the one-time code for tokens.
  4. verify_id_token()      → validate the id_token JWT against the JWKS.
  5. fetch_userinfo()       → pull profile claims (sub, name, PINFL, ...).

All endpoints are derived from settings.MYID_SSO["BASE_URL"].
"""

import base64
import hashlib
import secrets

import jwt
import requests
from jwt import PyJWKClient
from django.conf import settings

_CFG = settings.MYID_SSO
_TIMEOUT = 15  # seconds for server-to-server calls


# ─── Endpoint URLs ───────────────────────────────────────────────────


def _url(path: str) -> str:
    return _CFG["BASE_URL"].rstrip("/") + path


AUTHORIZE_URL = _url("/oauth/authorize")
TOKEN_URL = _url("/oauth/token")
USERINFO_URL = _url("/oauth/userinfo")
LOGOUT_URL = _url("/oauth/logout")
JWKS_URL = _url("/.well-known/jwks.json")


# ─── PKCE + state/nonce generation ───────────────────────────────────


def generate_pkce() -> tuple[str, str]:
    """
    Return (code_verifier, code_challenge).

    The verifier is a random 43-128 char string we keep secret in the session.
    The challenge is base64url(SHA256(verifier)) — sent to /authorize. The SSO
    later re-hashes the verifier we present at /token and compares, proving the
    same client that started the flow is the one finishing it.
    """
    verifier = secrets.token_urlsafe(64)[:128]
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


def random_token() -> str:
    """Opaque random string for `state` and `nonce`."""
    return secrets.token_urlsafe(32)


# ─── Step 1: build the authorize redirect ────────────────────────────


def build_authorize_url(state: str, nonce: str, code_challenge: str) -> str:
    from urllib.parse import urlencode

    params = {
        "response_type": "code",
        "client_id": _CFG["CLIENT_ID"],
        "redirect_uri": _CFG["REDIRECT_URI"],
        "scope": _CFG["SCOPE"],
        "state": state,
        "nonce": nonce,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


# ─── Step 3: exchange the authorization code for tokens ──────────────


def exchange_code(
    code: str, code_verifier: str, redirect_uri: str | None = None
) -> dict:
    """
    POST /oauth/token with grant_type=authorization_code.

    `redirect_uri` MUST match the one the client used at /authorize. In the SPA
    flow the frontend supplies it; fall back to the configured value otherwise.

    Returns the token response dict (access_token, id_token, refresh_token,
    token_type, expires_in, scope). Raises requests.HTTPError on failure.
    """
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri or _CFG["REDIRECT_URI"],
        "code_verifier": code_verifier,
        "client_id": _CFG["CLIENT_ID"],
        "client_secret": _CFG["CLIENT_SECRET"],
    }
    resp = requests.post(
        TOKEN_URL,
        data=data,  # application/x-www-form-urlencoded
        headers={"Accept": "application/json"},
        timeout=_TIMEOUT,
    )
    _raise_for_token_error(resp)
    return resp.json()


def _raise_for_token_error(resp: requests.Response) -> None:
    """
    Like resp.raise_for_status(), but include the SSO's response body in the
    error. OAuth /token errors carry a machine-readable reason (e.g.
    {"error": "invalid_client"}) that raise_for_status() would otherwise drop.
    """
    if resp.ok:
        return
    raise requests.HTTPError(
        f"{resp.status_code} from {resp.url}: {resp.text}",
        response=resp,
    )


def refresh_token(refresh_token_str: str) -> dict:
    """POST /oauth/token with grant_type=refresh_token → a fresh token set."""
    data = {
        "grant_type": "refresh_token",
        "refresh_token": refresh_token_str,
        "client_id": _CFG["CLIENT_ID"],
        "client_secret": _CFG["CLIENT_SECRET"],
    }
    resp = requests.post(
        TOKEN_URL,
        data=data,
        headers={"Accept": "application/json"},
        timeout=_TIMEOUT,
    )
    _raise_for_token_error(resp)
    return resp.json()


# ─── Step 4: verify the id_token signature & claims ──────────────────

_jwk_client = PyJWKClient(JWKS_URL, cache_keys=True)


def verify_id_token(id_token: str, nonce: str) -> dict:
    """
    Verify the OIDC id_token (RS256) against the SSO's JWKS and check the nonce
    we generated at login time. Returns the decoded claims. Raises on any
    signature/claim mismatch.
    """
    signing_key = _jwk_client.get_signing_key_from_jwt(id_token)
    claims = jwt.decode(
        id_token,
        signing_key.key,
        algorithms=["RS256"],
        audience=_CFG["CLIENT_ID"],
        # Tolerate clock skew between this machine and the SSO server. Without
        # leeway, an id_token whose `iat`/`nbf` is a few seconds ahead of the
        # local clock raises ImmatureSignatureError ("not yet valid").
        leeway=120,
        options={"require": ["exp", "iat", "sub"]},
    )
    if nonce and claims.get("nonce") != nonce:
        raise jwt.InvalidTokenError("nonce mismatch — possible replay attack")
    return claims


# ─── Step 5: fetch profile claims from /userinfo ─────────────────────


def fetch_userinfo(access_token: str) -> dict:
    """GET /oauth/userinfo with the Bearer access token. Returns profile claims."""
    resp = requests.get(
        USERINFO_URL,
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=_TIMEOUT,
    )
    resp.raise_for_status()
    return resp.json()


# ─── Logout ──────────────────────────────────────────────────────────


def build_logout_url(redirect_to: str | None = None) -> str:
    from urllib.parse import urlencode

    if not redirect_to:
        return LOGOUT_URL
    return (
        f"{LOGOUT_URL}?{urlencode({'post_logout_redirect_uri': redirect_to})}"
    )
