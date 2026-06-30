"""
sso_auth.py — DRF Bearer authentication backed by MyID/DHP SSO.

The SPA stores the MyID access_token and sends it as `Authorization: Bearer
<token>` on every API call. This class validates that token by calling the SSO
`/userinfo` endpoint (the standard way to verify an opaque/JWT access token
without the signing keys), provisions/refreshes the Django user, and caches the
token→user mapping briefly so we don't hit /userinfo on every request.
"""

import hashlib

from django.contrib.auth.models import User
from django.core.cache import cache
from rest_framework import authentication, exceptions

from api import sso

# token → user_id cache window (seconds). Keep short: it bounds how long a
# revoked token still works locally.
TOKEN_CACHE_TTL = 300


def provision_user(userinfo: dict) -> User:
    """
    Map a verified MyID identity onto a Django User (create on first login,
    refresh names on later logins).

    Keyed on PNFL (`identifier_value`) when present — the human-stable id the
    team uses — otherwise on `sub` (always present). Adjust here if you later
    add an allow-list or store PNFL/roles on a custom user model.
    """
    key = (
        userinfo.get("identifier_value") or userinfo.get("sub") or ""
    ).strip()
    if not key:
        raise exceptions.AuthenticationFailed(
            "SSO userinfo has no sub/identifier."
        )

    user, _ = User.objects.get_or_create(
        username=key,
        defaults={
            "first_name": userinfo.get("given_name", ""),
            "last_name": userinfo.get("family_name", ""),
        },
    )
    user.first_name = userinfo.get("given_name", "") or user.first_name
    user.last_name = userinfo.get("family_name", "") or user.last_name
    if not user.is_active:
        user.is_active = True
    user.save(update_fields=["first_name", "last_name", "is_active"])
    return user


class SSOTokenAuthentication(authentication.BaseAuthentication):
    """Validate `Authorization: Bearer <MyID access_token>` and return a User."""

    keyword = "Bearer"

    def authenticate(self, request):
        header = authentication.get_authorization_header(request)
        if not header:
            return None
        try:
            prefix, token = header.decode("utf-8").split()
        except (UnicodeDecodeError, ValueError):
            raise exceptions.AuthenticationFailed(
                "Invalid Authorization header."
            )
        if prefix.lower() != self.keyword.lower():
            return None
        return self._authenticate_token(token)

    def authenticate_header(self, request):
        return self.keyword

    def _authenticate_token(self, token: str):
        cache_key = (
            "sso:uid:" + hashlib.sha256(token.encode()).hexdigest()[:24]
        )
        cached_uid = cache.get(cache_key)
        if cached_uid:
            try:
                return (User.objects.get(pk=cached_uid, is_active=True), token)
            except User.DoesNotExist:
                cache.delete(cache_key)

        # Validate the token against the SSO by fetching the profile it grants.
        try:
            userinfo = sso.fetch_userinfo(token)
        except Exception:
            raise exceptions.AuthenticationFailed("Token invalid or expired.")

        user = provision_user(userinfo)
        cache.set(cache_key, user.pk, TOKEN_CACHE_TTL)
        return (user, token)
