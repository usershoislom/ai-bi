"""
services.py — turn a verified OneID identity into a local Django user + JWT pair.

This is the piece that makes the JWT "real": after the SSO handshake in
views.CallbackView we mint our OWN access/refresh tokens (rest_framework_simplejwt)
signed with DJANGO_SECRET_KEY. From then on every API call is authenticated
locally (rest_framework_simplejwt.authentication.JWTAuthentication) — no
per-request round-trip to OneID, and refreshing is a purely local operation.
"""

import logging

from django.contrib.auth.models import User
from rest_framework_simplejwt.tokens import RefreshToken

from apps.sso.models import SsoProfile

logger = logging.getLogger(__name__)


def provision_user(claims: dict) -> User:
    """
    Map verified OneID claims onto a Django User (create on first login,
    refresh names on later logins).

    Keyed on PNFL (`identifier_value`) when present — the human-stable id —
    otherwise on `sub` (always present in the id_token/userinfo).
    """
    key = (claims.get("identifier_value") or claims.get("sub") or "").strip()
    if not key:
        raise ValueError("SSO claims have no identifier_value/sub.")

    user, created = User.objects.get_or_create(
        username=key,
        defaults={
            "first_name": claims.get("given_name", "") or "",
            "last_name": claims.get("family_name", "") or "",
            "email": claims.get("email", "") or "",
        },
    )
    user.first_name = claims.get("given_name") or user.first_name
    user.last_name = claims.get("family_name") or user.last_name
    user.email = claims.get("email") or user.email
    if not user.is_active:
        user.is_active = True
    user.save(update_fields=["first_name", "last_name", "email", "is_active"])

    SsoProfile.objects.update_or_create(
        user=user,
        defaults={
            "sub": claims.get("sub", "") or "",
            "identifier_value": claims.get("identifier_value", "") or "",
            "identifier_code": claims.get("identifier_code", "") or "",
            "middle_name": claims.get("middle_name", "") or "",
            "full_name": claims.get("name", "") or "",
            "gender": claims.get("gender", "") or "",
            "raw_claims": claims,
        },
    )

    logger.info(
        "[sso.provision_user] %s user | username=%s",
        "created" if created else "updated",
        user.username,
    )
    return user


def issue_tokens_for_user(user: User) -> dict:
    """Mint a local (Django-signed) JWT access/refresh pair for `user`."""
    refresh = RefreshToken.for_user(user)
    return {
        "access": str(refresh.access_token),
        "refresh": str(refresh),
    }


def serialize_user(user: User) -> dict:
    profile = getattr(user, "sso_profile", None)
    return {
        "id": user.id,
        "username": user.username,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "email": user.email,
        "middle_name": profile.middle_name if profile else "",
        "full_name": profile.full_name if profile else "",
        "gender": profile.gender if profile else "",
        "identifier_value": profile.identifier_value if profile else "",
    }
