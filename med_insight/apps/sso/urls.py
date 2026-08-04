from django.urls import path

from apps.sso.views import LogoutView, MeView, RefreshView, TokenExchangeView

# Mounted under /api/ (see med_insight/urls.py) to match the frontend's
# VITE_SSO_TOKEN_ENDPOINT=/api/auth/token/ etc.
urlpatterns = [
    path("auth/token/", TokenExchangeView.as_view(), name="sso-token"),
    path("auth/refresh/", RefreshView.as_view(), name="sso-refresh"),
    path("auth/logout/", LogoutView.as_view(), name="sso-logout"),
    path("auth/me/", MeView.as_view(), name="sso-me"),
]
