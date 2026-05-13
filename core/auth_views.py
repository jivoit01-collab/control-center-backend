from __future__ import annotations

import logging

from django.contrib.auth import authenticate, login, logout
from django.http import HttpRequest
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .http import api_error, api_response, request_payload

logger = logging.getLogger(__name__)


def auth_user_payload(user) -> dict[str, object]:
    display_name = user.get_full_name() or user.username
    is_admin = bool(user.is_staff or user.is_superuser)

    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "display_name": display_name,
        "is_staff": user.is_staff,
        "is_superuser": user.is_superuser,
        "role": "admin" if is_admin else "user",
        "can_edit": is_admin,
        "type_filter": "",
    }


@require_GET
def session_view(request: HttpRequest):
    if not request.user.is_authenticated:
        return api_response({"authenticated": False, "user": None})

    return api_response({"authenticated": True, "user": auth_user_payload(request.user)})


@csrf_exempt
@require_POST
def login_view(request: HttpRequest):
    try:
        payload = request_payload(request)
        username = str(payload.get("username", "")).strip()
        password = str(payload.get("password", ""))

        if not username or not password:
            return api_response({"status": "error", "message": "Username and password are required"}, status=400)

        user = authenticate(request, username=username, password=password)
        if user is None:
            return api_response({"status": "error", "message": "Invalid username or password"}, status=401)

        login(request, user)
        return api_response({"status": "ok", "authenticated": True, "user": auth_user_payload(user)})
    except Exception as exc:
        logger.exception("Control Center login failed: %s", exc)
        return api_error("Control Center login failed", status=500, detail=str(exc))


@csrf_exempt
@require_POST
def logout_view(request: HttpRequest):
    logout(request)
    return api_response({"status": "ok", "authenticated": False, "user": None})
