from __future__ import annotations

from django.http import HttpRequest, JsonResponse

from core.http import api_handler, int_query_param

from .services import EximReportService


def dashboard(request: HttpRequest) -> JsonResponse:
    days = int_query_param(request, "days", 15, minimum=1, maximum=120)
    return api_handler(
        lambda: EximReportService().dashboard(days=days),
        error_message="Unable to load EXIM dashboard",
    )


def daily_prices(request: HttpRequest) -> JsonResponse:
    days = int_query_param(request, "days", 15, minimum=1, maximum=120)
    return api_handler(
        lambda: EximReportService().daily_prices(days=days),
        error_message="Unable to load EXIM daily prices",
    )


def jivo_rates(request: HttpRequest) -> JsonResponse:
    days = int_query_param(request, "days", 15, minimum=1, maximum=120)
    return api_handler(
        lambda: EximReportService().jivo_rates(days=days),
        error_message="Unable to load EXIM Jivo rates",
    )


def tank_monitoring(_request: HttpRequest) -> JsonResponse:
    return api_handler(
        lambda: EximReportService().tank_monitoring(),
        error_message="Unable to load EXIM tank monitoring",
    )


def in_tank_items(_request: HttpRequest) -> JsonResponse:
    return api_handler(
        lambda: {"results": EximReportService().in_tank_items()},
        error_message="Unable to load EXIM in-tank items",
    )


def item_wise_average(request: HttpRequest) -> JsonResponse:
    item_code = request.GET.get("item_code", "")
    return api_handler(
        lambda: EximReportService().item_wise_average(item_code),
        error_message="Unable to load EXIM item-wise average",
    )


def vehicle_report(_request: HttpRequest) -> JsonResponse:
    return api_handler(
        lambda: EximReportService().vehicle_report(),
        error_message="Unable to load EXIM vehicle report",
    )
