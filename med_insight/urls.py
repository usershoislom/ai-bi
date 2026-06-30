from django.contrib import admin
from django.urls import path

from api.debug_views import NetworkDiagnosticsView
from api.views import (
    index,
    ChatAPIView,
    ChatHistoryAPIView,
    ClearAllChatsAPIView,
    ClearSessionAPIView,
    HealthAPIView,
)
from api.sso_views import (
    sso_token_exchange,
    sso_refresh,
    sso_me,
    sso_logout,
)

urlpatterns = [
    # Root: API-only backend → bounce to the SPA in dev (avoids a bare 404).
    path("", index, name="index"),
    # ── Team's chat API ──
    path("api/v1/health/", HealthAPIView.as_view(), name="health"),
    path("api/v1/chat/", ChatAPIView.as_view(), name="chat"),
    path(
        "api/v1/chat/history/<str:session_id>/", ChatHistoryAPIView.as_view()
    ),
    path(
        "api/v1/chat/clear-all/",
        ClearAllChatsAPIView.as_view(),
        name="chat-clear-all",
    ),
    path(
        "api/v1/chat/clear/<str:session_id>/",
        ClearSessionAPIView.as_view(),
        name="chat-clear-session",
    ),
    # ── MyID / DHP SSO (token flow used by the SPA frontend) ──
    # Frontend POSTs {code, code_verifier, redirect_uri} → tokens.
    path("api/auth/token/", sso_token_exchange, name="sso_token"),
    path("api/auth/refresh/", sso_refresh, name="sso_refresh"),
    path("api/auth/me/", sso_me, name="sso_me"),
    path("api/auth/logout/", sso_logout, name="sso_logout"),
    path("api/v1/debug/network/", NetworkDiagnosticsView.as_view()),
    path("admin/", admin.site.urls),
]
