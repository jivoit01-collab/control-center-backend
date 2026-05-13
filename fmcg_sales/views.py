from __future__ import annotations

from django.conf import settings
from django.core.cache import cache
from django.http import HttpRequest, JsonResponse
from django.views.decorators.http import require_GET

from core.http import api_handler

from .dtos import FmcgDashboardFilters
from .services import FmcgSalesDashboardService, architecture_payload


def _cached(namespace: str, filters: FmcgDashboardFilters, loader):
    ttl = int(getattr(settings, "FMCG_DASHBOARD_CACHE_SECONDS", 300))
    key = filters.cache_key(namespace)
    cached = cache.get(key)
    if cached is not None:
        return {**cached, "cache": {"hit": True, "ttl_seconds": ttl}}

    payload = loader()
    cache.set(key, payload, ttl)
    return {**payload, "cache": {"hit": False, "ttl_seconds": ttl}}


@require_GET
def dashboard(request: HttpRequest) -> JsonResponse:
    filters = FmcgDashboardFilters.from_query(request.GET)
    return api_handler(
        lambda: _cached("dashboard", filters, lambda: FmcgSalesDashboardService().full_dashboard(filters)),
        error_message="Unable to load FMCG sales dashboard",
    )


@require_GET
def executive(request: HttpRequest) -> JsonResponse:
    filters = FmcgDashboardFilters.from_query(request.GET)
    return api_handler(
        lambda: _cached("executive", filters, lambda: FmcgSalesDashboardService().executive(filters)),
        error_message="Unable to load FMCG executive dashboard",
    )


@require_GET
def gt(request: HttpRequest) -> JsonResponse:
    filters = FmcgDashboardFilters.from_query(request.GET)
    return api_handler(
        lambda: _cached("gt", filters, lambda: FmcgSalesDashboardService().gt(filters)),
        error_message="Unable to load FMCG GT dashboard",
    )


@require_GET
def mt(request: HttpRequest) -> JsonResponse:
    filters = FmcgDashboardFilters.from_query(request.GET)
    return api_handler(
        lambda: _cached("mt", filters, lambda: FmcgSalesDashboardService().mt(filters)),
        error_message="Unable to load FMCG MT dashboard",
    )


@require_GET
def ecommerce(request: HttpRequest) -> JsonResponse:
    filters = FmcgDashboardFilters.from_query(request.GET)
    return api_handler(
        lambda: _cached("ecommerce", filters, lambda: FmcgSalesDashboardService().ecommerce(filters)),
        error_message="Unable to load FMCG ecommerce dashboard",
    )


@require_GET
def inventory(request: HttpRequest) -> JsonResponse:
    filters = FmcgDashboardFilters.from_query(request.GET)
    return api_handler(
        lambda: _cached("inventory", filters, lambda: FmcgSalesDashboardService().inventory(filters)),
        error_message="Unable to load FMCG inventory dashboard",
    )


@require_GET
def forecast(request: HttpRequest) -> JsonResponse:
    filters = FmcgDashboardFilters.from_query(request.GET)
    return api_handler(
        lambda: _cached("forecast", filters, lambda: FmcgSalesDashboardService().forecast(filters)),
        error_message="Unable to load FMCG forecast dashboard",
    )


@require_GET
def architecture(_request: HttpRequest) -> JsonResponse:
    return api_handler(
        architecture_payload,
        error_message="Unable to load FMCG architecture payload",
    )

