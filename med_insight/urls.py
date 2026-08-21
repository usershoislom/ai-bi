from django.contrib import admin
from django.urls import include, path

from api.debug_views import NetworkDiagnosticsView
from api.views import (
    # chat_stream,
    index,
    ChatStreamAPIView,
    ChatAPIView,
    ChatListAPIView,
    ChatHistoryAPIView,
    ClearAllChatsAPIView,
    ClearSessionAPIView,
    ExportChartsAPIView,
    HealthAPIView,
)

urlpatterns = [
    # Root: API-only backend → bounce to the SPA in dev (avoids a bare 404).
    path("", index, name="index"),
    # ── OneID / DHP SSO (apps/sso): /api/auth/token|refresh|logout|me/ ──
    # Path matches the frontend's VITE_SSO_*_ENDPOINT defaults (/api/auth/...).
    path("api/", include("apps.sso.urls")),
    # ── Team's chat API ──
    path("api/v1/health/", HealthAPIView.as_view(), name="health"),
    path("api/v1/chat/", ChatAPIView.as_view(), name="chat"),
    path("api/v1/chat/list/", ChatListAPIView.as_view(), name="chat-list"),
    path(
        "api/v1/chat/history/<str:session_id>/",
        ChatHistoryAPIView.as_view(),
        name="chat-history",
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
    path(
        "api/v1/chat/export/<int:message_id>/<str:file_format>/",
        ExportChartsAPIView.as_view(),
        name="chat-export",
    ),
    path("api/v1/debug/network/", NetworkDiagnosticsView.as_view()),
    path(
        "api/v1/chat/stream/", ChatStreamAPIView.as_view(), name="chat-stream"
    ),
    path("admin/", admin.site.urls),
]
