from __future__ import annotations

from django.urls import path

from . import auth_views

urlpatterns = [
    path("auth/session/", auth_views.session_view, name="auth-session"),
    path("auth/login/", auth_views.login_view, name="auth-login"),
    path("auth/logout/", auth_views.logout_view, name="auth-logout"),
]
