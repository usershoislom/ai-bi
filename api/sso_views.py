"""
sso_views.py — token-based SSO API for the SPA (matches the team's frontend).

Flow (SPA public-client + PKCE, secret stays server-side):
  1. Frontend generates PKCE, redirects the user to MyID /authorize.
  2. MyID redirects back to the FRONTEND /auth/callback with ?code.
  3. Frontend POSTs {code, code_verifier, redirect_uri} to /api/auth/token/.
  4. Backend swaps the code for MyID tokens (with client_secret) and returns
     {access_token, refresh_token}. The frontend stores them and sends the
     access_token as `Authorization: Bearer ...` on every API call.
"""

import logging

from rest_framework import status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from api import sso
from api.sso_auth import SSOTokenAuthentication

logger = logging.getLogger(__name__)


@api_view(["POST"])
@authentication_classes([])  # no auth needed to obtain a token
@permission_classes([AllowAny])
def sso_token_exchange(request):
    """
    POST /api/auth/token/
    Body: {"code": "...", "code_verifier": "...", "redirect_uri": "..."}
    → {"access_token": "...", "refresh_token": "...", "expires_in": 3600}
    """
    code = request.data.get("code")
    code_verifier = request.data.get("code_verifier")
    redirect_uri = request.data.get("redirect_uri")

    if not code or not code_verifier or not redirect_uri:
        return Response(
            {"error": "code, code_verifier and redirect_uri are required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        tokens = sso.exchange_code(code, code_verifier, redirect_uri)
    except Exception as exc:
        logger.error("SSO token exchange failed: %s", exc)
        return Response(
            {"error": "Token exchange failed", "details": str(exc)},
            status=status.HTTP_400_BAD_REQUEST,
        )

    return Response(
        {
            "access_token": tokens.get("access_token"),
            "refresh_token": tokens.get("refresh_token"),
            "expires_in": tokens.get("expires_in", 3600),
            "token_type": tokens.get("token_type", "Bearer"),
        },
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def sso_refresh(request):
    """POST /api/auth/refresh/  Body: {"refresh_token": "..."} → new token set."""
    refresh = request.data.get("refresh_token") or request.data.get("refresh")
    if not refresh:
        return Response(
            {"error": "refresh_token is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        tokens = sso.refresh_token(refresh)
    except Exception as exc:
        logger.error("SSO refresh failed: %s", exc)
        return Response(
            {"error": "Invalid refresh token"},
            status=status.HTTP_401_UNAUTHORIZED,
        )
    return Response(
        {
            "access_token": tokens.get("access_token"),
            "refresh_token": tokens.get("refresh_token"),
            "expires_in": tokens.get("expires_in", 3600),
        },
        status=status.HTTP_200_OK,
    )


@api_view(["GET"])
@authentication_classes([SSOTokenAuthentication])
@permission_classes([IsAuthenticated])
def sso_me(request):
    """GET /api/auth/me/ — the authenticated user's profile."""
    u = request.user
    return Response(
        {
            "id": u.id,
            "username": u.get_username(),
            "first_name": u.first_name,
            "last_name": u.last_name,
            "full_name": u.get_full_name(),
        },
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@authentication_classes([SSOTokenAuthentication])
@permission_classes([IsAuthenticated])
def sso_logout(request):
    """POST /api/auth/logout/ — frontend drops its tokens; nothing to do server-side."""
    return Response(status=status.HTTP_204_NO_CONTENT)
