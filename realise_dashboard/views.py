from __future__ import annotations

import logging
from datetime import datetime

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.views.decorators.clickjacking import xframe_options_exempt
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from core.http import api_error, api_response, request_payload

from .permissions import require_realise_user, require_target_editor, user_context
from .serializers import (
    parse_date_range,
    parse_drill_down,
    parse_month_year,
    parse_targets,
)
from .services import RealiseSalesService
from .target_service import RealiseTargetService, targets_for_sales

logger = logging.getLogger(__name__)


@require_GET
@xframe_options_exempt
def dashboard_page(request: HttpRequest) -> HttpResponse:
    return render(request, "realise_dashboard/dashboard.html")


@require_GET
def session_view(request: HttpRequest):
    context = user_context(request)
    return api_response({"authenticated": context is not None, "user": context.as_payload() if context else None})


@csrf_exempt
@require_POST
def verify_pin(request: HttpRequest):
    try:
        require_target_editor(request)
        payload = request_payload(request)
        pin = str(payload.get("pin", ""))
        configured_pin = getattr(settings, "REALISE_DASHBOARD_EDIT_PIN", "")
        verified = bool(configured_pin) and pin == configured_pin
        return api_response({"status": "ok" if verified else "error", "verified": verified, "message": "" if verified else "Incorrect PIN"})
    except PermissionError as exc:
        return api_error(str(exc), status=403)


@require_GET
def health(_request: HttpRequest):
    try:
        return api_response(RealiseSalesService().health())
    except Exception as exc:
        logger.warning("Realise dashboard HANA health failed: %s", exc)
        return api_response({"status": "error", "sap_connected": False, "error": str(exc)}, status=200)


@csrf_exempt
@require_POST
def sales_data(request: HttpRequest):
    try:
        context = require_realise_user(request)
        params = parse_date_range(request_payload(request))
        month, year = _month_year_for_targets(params.end_date)
        targets = targets_for_sales(month, year)
        payload = RealiseSalesService().sales_data(params, targets)
        payload["data"] = _filter_rows_by_type(payload["data"], context.type_filter)
        payload["count"] = len(payload["data"])
        payload["grouped_rows"] = len(payload["data"])
        return api_response(payload)
    except PermissionError as exc:
        return api_error(str(exc), status=403)
    except LookupError as exc:
        return api_error(str(exc), status=404)
    except ValueError as exc:
        return api_error(str(exc), status=400)
    except Exception as exc:
        logger.exception("Realise sales data failed: %s", exc)
        return api_response({"status": "error", "error": str(exc), "data": []}, status=500)


@csrf_exempt
@require_POST
def historical_realise(request: HttpRequest):
    try:
        context = require_realise_user(request)
        params = parse_date_range(request_payload(request))
        payload = RealiseSalesService().historical_realise(params)
        payload["data"] = _filter_keyed_payload_by_type(payload["data"], context.type_filter)
        payload["drill_data"] = _filter_keyed_payload_by_type(payload["drill_data"], context.type_filter)
        return api_response(payload)
    except PermissionError as exc:
        return api_error(str(exc), status=403)
    except ValueError as exc:
        return api_error(str(exc), status=400)
    except Exception as exc:
        logger.exception("Realise historical realise failed: %s", exc)
        return api_error("Realise historical realise failed", status=500, detail=str(exc))


@csrf_exempt
@require_POST
def drill_down(request: HttpRequest):
    try:
        context = require_realise_user(request)
        params = parse_drill_down(request_payload(request))
        if context.type_filter and params.u_type != context.type_filter:
            return api_error("This user cannot access the requested product type", status=403)
        return api_response(RealiseSalesService().drill_down(params))
    except PermissionError as exc:
        return api_error(str(exc), status=403)
    except LookupError as exc:
        return api_error(str(exc), status=400)
    except ValueError as exc:
        return api_error(str(exc), status=400)
    except Exception as exc:
        logger.exception("Realise drill-down failed: %s", exc)
        return api_error("Realise drill-down failed", status=500, detail=str(exc))


@require_GET
def export_raw_csv(request: HttpRequest):
    try:
        context = require_realise_user(request)
        filename, content = RealiseSalesService().export_raw_csv(context.type_filter)
        response = HttpResponse(content, content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response
    except PermissionError as exc:
        return api_error(str(exc), status=403)
    except LookupError as exc:
        return api_error(str(exc), status=400)


@require_GET
def targets(request: HttpRequest):
    try:
        context = require_realise_user(request)
        return api_response(_filter_keyed_payload_by_type(RealiseTargetService().legacy_targets(), context.type_filter))
    except PermissionError as exc:
        return api_error(str(exc), status=403)


@csrf_exempt
@require_POST
def save_targets(request: HttpRequest):
    try:
        context = require_target_editor(request)
        saved = RealiseTargetService().save_legacy_targets(parse_targets(request_payload(request)), context.username)
        return api_response({"status": "ok", "saved": saved})
    except PermissionError as exc:
        return api_error(str(exc), status=403)
    except ValueError as exc:
        return api_error(str(exc), status=400)


@require_GET
def targets_v2(request: HttpRequest):
    try:
        context = require_realise_user(request)
        month, year = parse_month_year(month=request.GET.get("month"), year=request.GET.get("year"))
        data = RealiseTargetService().monthly_targets(month, year)
        return api_response({"status": "ok", "month": month, "year": year, "data": _filter_keyed_payload_by_type(data, context.type_filter)})
    except PermissionError as exc:
        return api_error(str(exc), status=403)
    except ValueError as exc:
        return api_error(str(exc), status=400)


@csrf_exempt
@require_POST
def save_targets_v2(request: HttpRequest):
    try:
        context = require_target_editor(request)
        saved = RealiseTargetService().save_monthly_targets(parse_targets(request_payload(request)), context.username)
        return api_response({"status": "ok", "saved": saved})
    except PermissionError as exc:
        return api_error(str(exc), status=403)
    except ValueError as exc:
        return api_error(str(exc), status=400)


@csrf_exempt
@require_POST
def migrate_targets(request: HttpRequest):
    try:
        context = require_target_editor(request)
        month, year = parse_month_year(request_payload(request))
        result = RealiseTargetService().migrate_defaults(month, year, context.username)
        return api_response({"status": "ok", "month": month, "year": year, **result})
    except PermissionError as exc:
        return api_error(str(exc), status=403)
    except ValueError as exc:
        return api_error(str(exc), status=400)


@csrf_exempt
@require_http_methods(["GET", "POST"])
def unsupported_legacy_root(_request: HttpRequest):
    return api_error("Use /api/realise endpoints for the Realise dashboard.", status=404)


def _filter_rows_by_type(rows: list[dict[str, object]], type_filter: str) -> list[dict[str, object]]:
    if not type_filter:
        return rows
    return [row for row in rows if row.get("u_type") == type_filter]


def _filter_keyed_payload_by_type(payload: dict[str, object], type_filter: str) -> dict[str, object]:
    if not type_filter:
        return payload
    return {key: value for key, value in payload.items() if key.startswith(f"{type_filter}|")}


def _month_year_for_targets(end_date: str) -> tuple[int, int]:
    parsed = datetime.strptime(end_date, "%Y-%m-%d")
    return parsed.month, parsed.year
