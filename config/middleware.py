from __future__ import annotations

from django.conf import settings
from django.http import HttpRequest, HttpResponse


class SimpleCorsMiddleware:
    """Small CORS layer for the prototype API without adding another package."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if request.method == "OPTIONS":
            response = HttpResponse(status=204)
        else:
            response = self.get_response(request)

        origin = request.headers.get("Origin")
        allowed_origins = getattr(settings, "CORS_ALLOWED_ORIGINS", [])

        if origin and (origin in allowed_origins or self._debug_local_origin(origin)):
            response["Access-Control-Allow-Origin"] = origin
            response["Vary"] = "Origin"
            response["Access-Control-Allow-Credentials"] = "true"
            response["Access-Control-Allow-Headers"] = (
                "Accept, Authorization, Content-Type, X-CSRFToken, X-Requested-With"
            )
            response["Access-Control-Allow-Methods"] = "DELETE, GET, PATCH, POST, OPTIONS"

        return response

    @staticmethod
    def _debug_local_origin(origin: str) -> bool:
        return settings.DEBUG and (
            origin.startswith("http://localhost:")
            or origin.startswith("http://127.0.0.1:")
        )
