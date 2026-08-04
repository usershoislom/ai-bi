"""
views.py — OneID / DHP SSO backend for the SPA, issuing real local JWTs.

Contract with the frontend (see frontend/src/lib/auth.ts + .env.example):

  POST /api/auth/token/    {code, code_verifier, redirect_uri}
       -> backend exchanges the code with OneID (server-side, uses
          client_secret), reads the verified identity from /userinfo,
          provisions/updates a local Django user, and returns OUR OWN
          JWT pair (rest_framework_simplejwt): {access, refresh, user}.

  POST /api/auth/refresh/  {refresh_token}   (or {refresh})
       -> purely local SimpleJWT refresh. OneID is NOT contacted again.
          Returns {access, refresh}.

  POST /api/auth/logout/   {refresh_token}   -> blacklists the refresh token.
  GET  /api/auth/me/                          -> current user (local JWT auth).

The OneID tokens never leave the backend — the SPA only ever holds our local
JWTs, so every other API call is verified locally with JWTAuthentication.
"""

import logging

import requests
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from apps.sso import client as sso
from apps.sso.serializers import (
    LogoutSerializer,
    RefreshSerializer,
    TokenExchangeSerializer,
)
from apps.sso.services import (
    issue_tokens_for_user,
    provision_user,
    serialize_user,
)

logger = logging.getLogger(__name__)


class TokenExchangeView(APIView):
    """POST /api/auth/token/  {code, code_verifier, redirect_uri} -> {access, refresh, user}"""

    authentication_classes: list = []  # obtaining a token needs no prior auth
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = TokenExchangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        code = serializer.validated_data["code"]
        code_verifier = serializer.validated_data["code_verifier"]
        redirect_uri = serializer.validated_data["redirect_uri"]

        # 1. Swap the one-time code for OneID tokens (confidential exchange).
        try:
            oneid_tokens = sso.exchange_code(code, code_verifier, redirect_uri)
        except requests.HTTPError as exc:
            body = exc.response.text if exc.response is not None else str(exc)
            logger.error("[sso.token] code exchange rejected: %s", body)
            return Response(
                {"error": "SSO token exchange failed.", "details": body},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except requests.RequestException as exc:
            logger.error("[sso.token] SSO unreachable: %s", exc)
            return Response(
                {"error": "SSO service unreachable."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        access_token = oneid_tokens.get("access_token")
        if not access_token:
            logger.error("[sso.token] no access_token in OneID response")
            return Response(
                {"error": "SSO did not return an access token."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 2. Read the verified identity (PNFL, name, ...) from OneID.
        try:
            userinfo = sso.fetch_userinfo(access_token)
        except requests.RequestException as exc:
            logger.error("[sso.token] userinfo fetch failed: %s", exc)
            return Response(
                {"error": "Failed to fetch SSO user profile."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 3. The OneID tokens have served their only purpose (userinfo above) —
        # revoke them at the SSO so they can't be replayed for the rest of
        # their lifetime. Revoking the refresh token also kills its access
        # tokens; without one, revoke the access token directly. Best-effort:
        # a failed revoke is logged inside revoke_token() and never blocks login.
        oneid_refresh = oneid_tokens.get("refresh_token")
        if oneid_refresh:
            sso.revoke_token(oneid_refresh, token_type_hint="refresh_token")
        else:
            sso.revoke_token(access_token, token_type_hint="access_token")

        # 4. Provision the local user and mint OUR OWN JWT pair.
        try:
            user = provision_user(userinfo)
        except ValueError as exc:
            logger.error("[sso.token] provisioning failed: %s", exc)
            return Response(
                {"error": "User provisioning failed.", "details": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        tokens = issue_tokens_for_user(user)
        logger.info("[sso.token] login ok | username=%s", user.username)
        return Response(
            {**tokens, "user": serialize_user(user)},
            status=status.HTTP_200_OK,
        )


class RefreshView(APIView):
    """POST /api/auth/refresh/  {refresh_token} -> {access, refresh} (local, no OneID)."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RefreshSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token_str = serializer.validated_data["token"]

        # Delegate to SimpleJWT's own serializer so rotation + blacklist behave
        # exactly per SIMPLE_JWT settings. It expects the key `refresh`.
        jwt_serializer = TokenRefreshSerializer(data={"refresh": token_str})
        try:
            jwt_serializer.is_valid(raise_exception=True)
        except (TokenError, InvalidToken) as exc:
            logger.info("[sso.refresh] invalid refresh token: %s", exc)
            return Response(
                {"error": "Invalid or expired refresh token."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        # validated_data has {access, refresh?} — refresh present when rotation is on.
        return Response(
            jwt_serializer.validated_data, status=status.HTTP_200_OK
        )


class LogoutView(APIView):
    """POST /api/auth/logout/  {refresh_token} -> 204.

    AllowAny on purpose: a user whose access token has already expired must
    still be able to log out. Blacklisting is keyed on the refresh token from
    the body, which is proof of possession in itself — no Bearer needed.
    """

    authentication_classes: list = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token_str = serializer.validated_data["token"]

        username = "anon"
        if token_str:
            try:
                token = RefreshToken(token_str)
                username = f"user_id={token.get('user_id', '?')}"
                token.blacklist()
            except TokenError as exc:
                logger.warning(
                    "[sso.logout] could not blacklist token: %s", exc
                )

        logger.info("[sso.logout] %s", username)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    """GET /api/auth/me/ -> current user's profile (local JWT auth)."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(
            serialize_user(request.user), status=status.HTTP_200_OK
        )
