# Authorization — MyID / DHP SSO

med-insight authenticates users through the **MyID / DHP Single Sign-On** service
using **OAuth 2.0 Authorization Code flow with PKCE**, layered with **OpenID
Connect (OIDC)** for identity. The backend is a *confidential client*: it never
sees the user's password — it delegates login to `sso.dhp.uz` and exchanges a
one-time code for tokens server-to-server.

---

## 1. The flow at a glance

```
Browser                    Django backend                 MyID SSO (sso.dhp.uz)
   |                             |                                  |
   |  GET /auth/login/           |                                  |
   |---------------------------->|  generate PKCE + state + nonce   |
   |                             |  store them in session           |
   |   302 → /oauth/authorize    |                                  |
   |<----------------------------|                                  |
   |                                                                |
   |  GET /oauth/authorize?... (user logs in at MyID) ------------->|
   |                                                                |
   |   302 → /auth/callback/?code=...&state=...                     |
   |<---------------------------------------------------------------|
   |                             |                                  |
   |  GET /auth/callback/?code   |                                  |
   |---------------------------->|  verify state                    |
   |                             |  POST /oauth/token (code+verifier)|--------->|
   |                             |<--- access_token, id_token -------|<---------|
   |                             |  verify id_token vs JWKS         |
   |                             |  GET /oauth/userinfo ------------>|--------->|
   |                             |<--- profile claims ---------------|<---------|
   |                             |  provision_user() + login()      |
   |   302 → /  (session cookie) |                                  |
   |<----------------------------|                                  |
```

---

## 2. Why each security element exists

| Element | Generated where | Protects against |
|---------|-----------------|------------------|
| **`state`** | `myid_login`, stored in session | CSRF on the callback — a forged callback has no matching stored state |
| **PKCE** (`code_verifier` / `code_challenge`) | `myid_login` | Authorization-code interception — only the client that started the flow can redeem the code |
| **`nonce`** | `myid_login`, checked in `verify_id_token` | id_token replay — ties the returned id_token to this specific login |
| **JWKS signature check** | `verify_id_token` | Forged id_tokens — the JWT must be signed (RS256) by MyID's published key |
| **single-use session secrets** | `session.pop()` in callback | Replayed callbacks — state/nonce/verifier are consumed on first use |

---

## 3. SSO endpoints

All derived from `MYID_SSO["BASE_URL"]` (default `https://sso.dhp.uz`).

| Purpose | Method | Path |
|---------|--------|------|
| Authorize (login page) | GET | `/oauth/authorize` |
| Token exchange | POST | `/oauth/token` |
| User profile | GET/POST | `/oauth/userinfo` |
| JWKS (public keys) | GET | `/.well-known/jwks.json` |
| Logout | GET | `/oauth/logout` |

---

## 4. Application routes

| Route | View | Purpose |
|-------|------|---------|
| `/auth/login/` | `myid_login` | Start the flow; redirect to MyID |
| `/auth/callback/` | `myid_callback` | Handle redirect; exchange code; log in |
| `/auth/logout/` | `myid_logout` | Clear the Django session |

Protected endpoints (`/chat/`, `/chat/stream/`) return **HTTP 401** unless the
request carries an authenticated session. Async views use `await request.auser()`
so the user can be loaded safely from within async code.

---

## 5. Source layout

| File | Responsibility |
|------|----------------|
| `api/sso.py` | OAuth primitives: PKCE, authorize URL, code exchange, id_token verification, userinfo |
| `api/auth_views.py` | `myid_login` / `myid_callback` / `myid_logout`, plus `provision_user` |
| `med_insight/settings.py` | `MYID_SSO` config block + `LOGIN_URL` / redirects |
| `med_insight/urls.py` | `/auth/*` route wiring |

---

## 6. Configuration

Configuration lives **directly in `med_insight/settings.py`** (no `.env`). Edit the
`MYID_SSO` dict:

```python
MYID_SSO = {
    "BASE_URL": "https://playground.dhp.uz",  # sso.dhp.uz for production
    "CLIENT_ID": "",       # ← from the SSO console (required)
    "CLIENT_SECRET": "",   # ← from the SSO console (required)
    "REDIRECT_URI": "http://localhost:8000/auth/callback/",
    "SCOPE": "openid profile",
}
```

| Key | Required | Notes |
|-----|----------|-------|
| `BASE_URL` | yes | `https://playground.dhp.uz` for testing, `https://sso.dhp.uz` for prod |
| `CLIENT_ID` | yes | Client identifier from the SSO console |
| `CLIENT_SECRET` | yes | Confidential client secret |
| `REDIRECT_URI` | yes | **Must exactly match** the value registered in the SSO console |
| `SCOPE` | yes | `openid` is mandatory; `profile` adds name claims |

> Login fails with `invalid_client` until `CLIENT_ID` / `CLIENT_SECRET` are filled.

---

## 7. Identity mapping (`provision_user`)

After tokens are verified, `provision_user(userinfo, tokens)` maps the MyID
identity onto a Django `User`. The OIDC claims look like:

```json
{
  "sub": "8f3c...-uuid",
  "given_name": "Olim",
  "family_name": "Karimov",
  "middle_name": "Akmalovich",
  "identifier_value": "12345678901234",
  "identifier_code": "PINFL"
}
```

Policy decisions implemented in that function:

- **Unique key** — `sub` (stable UUID, always present) vs PINFL (`identifier_value`).
- **First-login behavior** — auto-create vs allow-list / reject unknown users.
- **Profile sync** — whether name fields are refreshed on every login.

---

## 8. CSRF protection (same-origin model)

The deployment model is **same-origin**: the built SPA is served by Django (or
behind one host via a reverse proxy), so auth rides on the Django session cookie.

- `chat_view` / `chat_stream_view` are **no longer `@csrf_exempt`** — Django's
  `CsrfViewMiddleware` enforces a token on every POST. A request without a valid
  token gets **403** (verified).
- The `index` view is decorated with `@ensure_csrf_cookie`, so the `csrftoken`
  cookie is set on the SPA's first page load.
- **Frontend contract:** the SPA must read the `csrftoken` cookie and send it as
  the `X-CSRFToken` header on POSTs to `/chat/` and `/chat/stream/`, with
  `credentials: "same-origin"`.

> **Still to wire (same-origin build):** `frontend/templates/index.html` does not
> exist yet, so the `index` view can't render the SPA (and therefore can't issue
> the cookie) until the Vite build output is served by Django — point `TEMPLATES`
> at the built `index.html` and `STATICFILES_DIRS` at the built assets.

## 9. Known follow-ups

- **Token storage / refresh** — the access/refresh tokens are not persisted; only
  a Django session is created. Add storage + `refresh_token` handling if the app
  needs to call MyID-protected APIs on the user's behalf later.
- **Logout propagation** — `myid_logout` clears the local session only; use
  `sso.build_logout_url()` if a full SSO single-logout is required.
