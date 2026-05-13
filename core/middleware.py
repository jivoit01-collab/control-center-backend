from __future__ import annotations

from django.http import HttpRequest, HttpResponse

from .http import api_error


class RequireApiLoginMiddleware:
    """Require the shared Control Center session for application API routes."""

    public_api_prefixes = ("/api/auth/",)

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if self._requires_login(request) and not request.user.is_authenticated:
            return api_error("Control Center login required", status=403)

        return self.get_response(request)

    def _requires_login(self, request: HttpRequest) -> bool:
        if not request.path.startswith("/api/"):
            return False

        return not any(request.path.startswith(prefix) for prefix in self.public_api_prefixes)
