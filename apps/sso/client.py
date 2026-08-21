"""
client.py — OneID / DHP SSO server-to-server helpers (confidential client).

In this project the SPA owns the PKCE flow: the frontend generates the
code_verifier/code_challenge, redirects the browser to OneID, and receives the
one-time `code`. The backend's only job with OneID is:

  1. exchange_code()  -> trade the code (+ the frontend's code_verifier + our
     client_secret) for OneID tokens.
  2. fetch_userinfo() -> use the OneID access_token to read the verified
     identity (sub, PNFL, name, ...).

After that the backend mints its OWN local JWTs (see services.py) and forgets
the OneID tokens — subsequent API calls are authenticated locally.
"""

import logging

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

_TIMEOUT = 15  # seconds for server-to-server calls


def _cfg():
    return settings.SSO_CONFIG


def _url(path: str) -> str:
    return _cfg()["BASE_URL"].rstrip("/") + path


def token_url() -> str:
    return _url("/oauth/token")


def userinfo_url() -> str:
    return _url("/oauth/userinfo")


def revoke_url() -> str:
    return _url("/oauth/revoke")


def _raise_for_token_error(resp: requests.Response) -> None:
    """
    Like resp.raise_for_status(), but include the SSO's response body in the
    error. OAuth /token errors carry a machine-readable reason (e.g.
    {"error": "invalid_grant"}) that raise_for_status() would otherwise drop.
    """
    if resp.ok:
        return
    raise requests.HTTPError(
        f"{resp.status_code} from {resp.url}: {resp.text}", response=resp
    )


def exchange_code(code: str, code_verifier: str, redirect_uri: str) -> dict:
    """
    POST /oauth/token with grant_type=authorization_code.

    `code_verifier` is the PKCE secret the frontend generated; `redirect_uri`
    MUST match the one the frontend used at /authorize. Returns the OneID token
    response (access_token, id_token, refresh_token, expires_in, ...).
    Raises requests.HTTPError on failure.
    """
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "code_verifier": code_verifier,
        "client_id": _cfg()["CLIENT_ID"],
        "client_secret": _cfg()["CLIENT_SECRET"],
    }
    # DIAGNOSTIC: DHP returns a generic invalid_grant that lumps together
    # "bad PKCE / redirect mismatch / wrong client_secret". Log the outgoing
    # params (secret MASKED) so a single login pinpoints which one it is.
    secret = data["client_secret"] or ""
    logger.debug(
        "[sso.exchange_code] POST %s | client_id=%s | redirect_uri=%s | "
        "code_len=%d | code_verifier_len=%d | client_secret_present=%s (len=%d)",
        token_url(),
        data["client_id"],
        redirect_uri,
        len(code or ""),
        len(code_verifier or ""),
        bool(secret),
        len(secret),
    )
    resp = requests.post(
        token_url(),
        data=data,
        headers={"Accept": "application/json"},
        timeout=_TIMEOUT,
    )
    logger.debug(
        "[sso.exchange_code] HTTP %s | ok=%s", resp.status_code, resp.ok
    )
    _raise_for_token_error(resp)
    return resp.json()


def revoke_token(token: str, token_type_hint: str = "refresh_token") -> bool:
    """
    POST /oauth/revoke — best-effort revocation of a OneID token.

    Per the DHP docs, revoking a refresh_token also revokes all access tokens
    linked to it. We call this right after /userinfo: the backend mints its own
    local JWTs and never uses the OneID tokens again, so leaving them alive on
    the SSO side for their full lifetime is pure risk with no benefit.

    Best-effort by design: returns True/False and never raises, so a flaky
    revoke can't break a successful login.
    """
    if not token:
        return False
    data = {
        "token": token,
        "token_type_hint": token_type_hint,
        "client_id": _cfg()["CLIENT_ID"],
        "client_secret": _cfg()["CLIENT_SECRET"],
    }
    try:
        resp = requests.post(
            revoke_url(),
            data=data,
            headers={"Accept": "application/json"},
            timeout=_TIMEOUT,
        )
    except requests.RequestException as exc:
        logger.warning(
            "[sso.revoke_token] request failed (%s): %s", token_type_hint, exc
        )
        return False

    if resp.ok:
        logger.info(
            "[sso.revoke_token] revoked %s | HTTP %s",
            token_type_hint,
            resp.status_code,
        )
        return True
    logger.warning(
        "[sso.revoke_token] SSO rejected revoke (%s) | HTTP %s: %s",
        token_type_hint,
        resp.status_code,
        resp.text[:200],
    )
    return False


def fetch_userinfo(access_token: str) -> dict:
    """GET /oauth/userinfo with the OneID Bearer access token → profile claims."""
    resp = requests.get(
        userinfo_url(),
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=_TIMEOUT,
    )
    resp.raise_for_status()
    data = resp.json()

    logger.info(
        "[sso.fetch_userinfo] userinfo received | sub=%s", data.get("sub")
    )
    return data
