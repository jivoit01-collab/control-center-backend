from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import Any

from django.http import HttpRequest, JsonResponse

logger = logging.getLogger(__name__)


def api_response(payload: Any, status: int = 200) -> JsonResponse:
    return JsonResponse(payload, safe=False, status=status)


def api_error(message: str, status: int = 400, detail: str | None = None) -> JsonResponse:
    payload = {"error": message}
    if detail:
        payload["detail"] = detail
    return JsonResponse(payload, status=status)


def api_handler(
    handler: Callable[[], Any],
    *,
    error_message: str,
    not_found_exceptions: tuple[type[Exception], ...] = (LookupError,),
) -> JsonResponse:
    try:
        return api_response(handler())
    except not_found_exceptions as exc:
        return api_error(str(exc), status=404)
    except ValueError as exc:
        return api_error(str(exc), status=400)
    except Exception as exc:
        logger.exception("%s: %s", error_message, exc)
        return api_error(error_message, status=500, detail=str(exc))


def int_query_param(request: HttpRequest, name: str, default: int, *, minimum: int | None = None, maximum: int | None = None) -> int:
    try:
        value = int(request.GET.get(name) or default)
    except (TypeError, ValueError):
        value = default

    if minimum is not None:
        value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


def request_payload(request: HttpRequest) -> dict[str, Any]:
    if request.content_type and "application/json" in request.content_type:
        return json.loads(request.body.decode("utf-8") or "{}")
    return request.POST.dict()
