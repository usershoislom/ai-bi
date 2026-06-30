"""
auth_views.py — MyID / DHP SSO login, callback, and logout.

These are sync views on purpose: the OAuth code exchange is a couple of
blocking server-to-server HTTP calls, and Django's session login helpers
(login/logout) are sync. The chat endpoints stay async and independent.
"""

from django.conf import settings
from django.contrib.auth import login, logout
from django.contrib.auth.models import User
from django.http import (
    HttpResponseBadRequest,
    HttpResponseForbidden,
    JsonResponse,
)
from django.shortcuts import redirect
from django.views.decorators.csrf import ensure_csrf_cookie

from api import sso

# Session keys for the per-login one-time secrets.
_SK_STATE = "myid_state"
_SK_NONCE = "myid_nonce"
_SK_VERIFIER = "myid_code_verifier"


def myid_login(request):
    """
    Kick off the Authorization Code + PKCE flow: generate PKCE/state/nonce,
    stash them in the session, and redirect to the SSO authorize page.
    """
    verifier, challenge = sso.generate_pkce()
    state = sso.random_token()
    nonce = sso.random_token()

    request.session[_SK_STATE] = state
    request.session[_SK_NONCE] = nonce
    request.session[_SK_VERIFIER] = verifier

    return redirect(sso.build_authorize_url(state, nonce, challenge))


def myid_callback(request):
    """
    Handle the redirect back from the SSO. Validate state, exchange the code,
    verify the id_token, fetch userinfo, then provision + log in the user.
    """
    # SSO may redirect back with an error instead of a code.
    if "error" in request.GET:
        return HttpResponseBadRequest(
            f"SSO error: {request.GET.get('error')} — "
            f"{request.GET.get('error_description', '')}"
        )

    code = request.GET.get("code")
    returned_state = request.GET.get("state")

    # CSRF defense: the state must match what we issued at login time.
    expected_state = request.session.pop(_SK_STATE, None)
    nonce = request.session.pop(_SK_NONCE, None)
    verifier = request.session.pop(_SK_VERIFIER, None)

    if not code or not returned_state or returned_state != expected_state:
        return HttpResponseBadRequest("Invalid or missing state/code.")

    # 3. Exchange code → tokens.
    tokens = sso.exchange_code(code, verifier)

    # 4. Verify the id_token (signature + nonce), if present.
    if tokens.get("id_token"):
        sso.verify_id_token(tokens["id_token"], nonce)

    # 5. Pull profile claims.
    userinfo = sso.fetch_userinfo(tokens["access_token"])

    # ── Provision: turn the MyID identity into a Django user. ──
    user = provision_user(userinfo, tokens)

    login(request, user)
    return redirect(settings.LOGIN_REDIRECT_URL)


def myid_logout(request):
    """Clear the local session. Optionally bounce through the SSO logout."""
    logout(request)
    return redirect(settings.LOGOUT_REDIRECT_URL)


@ensure_csrf_cookie
def myid_me(request):
    """
    Lightweight auth-status endpoint for the SPA.

    The React app calls this on load to decide between the login screen and the
    chat. @ensure_csrf_cookie also seeds the `csrftoken` cookie here, since the
    SPA's HTML is served by Vite (not by Django's @ensure_csrf_cookie index),
    so this GET is the SPA's first chance to obtain a CSRF token.
    """
    user = request.user
    return JsonResponse(
        {
            "authenticated": user.is_authenticated,
            "username": user.get_username() if user.is_authenticated else None,
            "full_name": (
                user.get_full_name() if user.is_authenticated else None
            ),
            "debug": settings.DEBUG,
            "dev_login": bool(
                settings.DEBUG and getattr(settings, "MYID_DEV_LOGIN", False)
            ),
        }
    )


def myid_dev_login(request):
    """
    DEV ONLY: log in as a fake MyID user WITHOUT contacting the real SSO.

    Use this while real client_id/client_secret are not yet issued. It builds a
    fake `userinfo` and runs it through the same provision_user() as the real
    callback, so the dev path mirrors production exactly. Guarded twice: refuses
    unless DEBUG is on AND MYID_DEV_LOGIN is enabled.
    """
    if not (settings.DEBUG and getattr(settings, "MYID_DEV_LOGIN", False)):
        return HttpResponseForbidden("Dev login is disabled.")

    fake_userinfo = {
        "sub": "dev-user-0001",
        "given_name": "Dev",
        "family_name": "User",
        "middle_name": "",
        "identifier_value": "00000000000000",
        "identifier_code": "PINFL",
    }
    user = provision_user(fake_userinfo, {"access_token": "dev-fake-token"})
    login(request, user)
    return redirect(settings.LOGIN_REDIRECT_URL)


# ─────────────────────────────────────────────────────────────────────
# TODO(you): implement provision_user — the bridge from MyID → Django user.
# ─────────────────────────────────────────────────────────────────────
def provision_user(userinfo: dict, tokens: dict) -> User:
    """
    Map a verified MyID identity onto a Django User (create on first login,
    update on subsequent logins), and return it.

    `userinfo` contains the OIDC claims, e.g.:
        {
          "sub": "8f3c...-uuid",          # stable unique MyID id
          "given_name": "Olim",
          "family_name": "Karimov",
          "middle_name": "Akmalovich",
          "identifier_value": "12345678901234",   # PINFL (may be absent)
          "identifier_code": "PINFL",
        }
    `tokens` is the raw token response (access_token, id_token, ...) in case
    you want to persist anything.

    Decisions that are YOURS to make (this is the meaningful 5-10 lines):
      • Which claim is the stable unique key? `sub` (always present, a UUID) is
        the safe OAuth choice; PINFL is human-meaningful but can be missing and
        could change. What should `User.username` actually hold?
      • First-login behavior: auto-create the user, or reject anyone not
        pre-registered (allow-list)? med-insight serves clinicians — does every
        MyID holder get in, or only known ones?
      • Which name fields do you store, and do you refresh them every login?

    Default policy below: key on `sub` (auto-create on first login), and refresh
    the name fields from the latest claims on every login.
    """
    user, _ = User.objects.get_or_create(
        username=userinfo["sub"],
        defaults={
            "first_name": userinfo.get("given_name", ""),
            "last_name": userinfo.get("family_name", ""),
        },
    )
    # Keep names in sync with MyID on each login.
    user.first_name = userinfo.get("given_name", "")
    user.last_name = userinfo.get("family_name", "")
    user.save(update_fields=["first_name", "last_name"])
    return user
