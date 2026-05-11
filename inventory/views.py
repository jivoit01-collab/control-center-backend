from __future__ import annotations

import threading
from typing import Any, Callable

from django.core.management import call_command
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .cache_service import InventoryCacheService
from .models import SapSyncRun
from .services import InventoryService


def _int_param(value: str | None, default: int) -> int:
    try:
        return int(value or default)
    except (TypeError, ValueError):
        return default


def _json(handler: Callable[[], Any]) -> JsonResponse:
    try:
        return JsonResponse(handler(), safe=False)
    except LookupError as exc:
        return JsonResponse({"error": str(exc)}, status=404)
    except Exception as exc:
        return JsonResponse({"error": "SAP inventory request failed", "detail": str(exc)}, status=500)


@require_GET
def companies(_request):
    return _json(lambda: {"results": InventoryService().companies()})


@require_GET
def sap_health(_request):
    return _json(lambda: InventoryService().sap_health())


@require_GET
def cache_summary(request):
    return _json(lambda: InventoryCacheService().summary(request.GET.get("company")))


@require_GET
def dashboard(request):
    if request.GET.get("source") == "cache":
        return _json(lambda: InventoryCacheService().dashboard(request.GET.get("company")))
    return _json(lambda: InventoryService().dashboard(request.GET.get("company")))


@require_GET
def items(request):
    service = InventoryCacheService() if request.GET.get("source") == "cache" else InventoryService()
    return _json(
        lambda: service.items(
            company_key=request.GET.get("company"),
            search=request.GET.get("search"),
            warehouse=request.GET.get("warehouse"),
            item_group=request.GET.get("item_group"),
            stock_status=request.GET.get("stock_status"),
            page=_int_param(request.GET.get("page"), 1),
            page_size=_int_param(request.GET.get("page_size"), 50),
        )
    )


@require_GET
def item_detail(request, company_key: str, item_code: str):
    service = InventoryCacheService() if request.GET.get("source") == "cache" else InventoryService()
    return _json(lambda: service.item_detail(company_key, item_code))


@require_GET
def item_warehouses(request, company_key: str, item_code: str):
    service = InventoryCacheService() if request.GET.get("source") == "cache" else InventoryService()
    return _json(lambda: service.item_warehouses(company_key, item_code))


@require_GET
def item_batches(request, company_key: str, item_code: str):
    service = InventoryCacheService() if request.GET.get("source") == "cache" else InventoryService()
    return _json(lambda: service.item_batches(company_key, item_code))


@require_GET
def stock(request):
    if request.GET.get("source") != "cache":
        return JsonResponse({"error": "Stock table is available from the local cache."}, status=400)
    return _json(
        lambda: InventoryCacheService().stock(
            company_key=request.GET.get("company"),
            warehouse_code=request.GET.get("warehouse"),
            search=request.GET.get("search"),
            stock_status=request.GET.get("stock_status"),
            page=_int_param(request.GET.get("page"), 1),
            page_size=_int_param(request.GET.get("page_size"), 50),
        )
    )


@require_GET
def item_movements(request, company_key: str, item_code: str):
    service = InventoryCacheService() if request.GET.get("source") == "cache" else InventoryService()
    return _json(
        lambda: service.movements(
            company_key=company_key,
            item_code=item_code,
            warehouse_code=request.GET.get("warehouse"),
            movement_type=request.GET.get("movement_type"),
            date_from=request.GET.get("date_from"),
            date_to=request.GET.get("date_to"),
            page=_int_param(request.GET.get("page"), 1),
            page_size=_int_param(request.GET.get("page_size"), 50),
        )
    )


@require_GET
def warehouses(request):
    service = InventoryCacheService() if request.GET.get("source") == "cache" else InventoryService()
    return _json(lambda: service.warehouses(request.GET.get("company")))


@require_GET
def warehouse_stock(request, company_key: str, warehouse_code: str):
    if request.GET.get("source") == "cache":
        return _json(
            lambda: InventoryCacheService().stock(
                company_key=company_key,
                warehouse_code=warehouse_code,
                search=request.GET.get("search"),
                stock_status=request.GET.get("stock_status"),
                page=_int_param(request.GET.get("page"), 1),
                page_size=_int_param(request.GET.get("page_size"), 50),
            )
        )
    return _json(
        lambda: InventoryService().warehouse_stock(
            company_key=company_key,
            warehouse_code=warehouse_code,
            search=request.GET.get("search"),
            page=_int_param(request.GET.get("page"), 1),
            page_size=_int_param(request.GET.get("page_size"), 50),
        )
    )


@require_GET
def batches(request):
    if request.GET.get("source") != "cache":
        return JsonResponse({"error": "Batch table is available from the local cache."}, status=400)
    return _json(
        lambda: InventoryCacheService().batches(
            company_key=request.GET.get("company"),
            warehouse_code=request.GET.get("warehouse"),
            search=request.GET.get("search"),
            page=_int_param(request.GET.get("page"), 1),
            page_size=_int_param(request.GET.get("page_size"), 50),
        )
    )


@require_GET
def movements(request):
    service = InventoryCacheService() if request.GET.get("source") == "cache" else InventoryService()
    return _json(
        lambda: service.movements(
            company_key=request.GET.get("company"),
            item_code=request.GET.get("item_code"),
            warehouse_code=request.GET.get("warehouse"),
            movement_type=request.GET.get("movement_type"),
            date_from=request.GET.get("date_from"),
            date_to=request.GET.get("date_to"),
            page=_int_param(request.GET.get("page"), 1),
            page_size=_int_param(request.GET.get("page_size"), 50),
        )
    )


@require_GET
def valuation(request):
    service = InventoryCacheService() if request.GET.get("source") == "cache" else InventoryService()
    return _json(
        lambda: service.valuation(
            company_key=request.GET.get("company"),
            warehouse_code=request.GET.get("warehouse"),
            item_group=request.GET.get("item_group"),
            page=_int_param(request.GET.get("page"), 1),
            page_size=_int_param(request.GET.get("page_size"), 50),
        )
    )


@require_GET
def aging(request):
    service = InventoryCacheService() if request.GET.get("source") == "cache" else InventoryService()
    return _json(
        lambda: service.aging(
            company_key=request.GET.get("company"),
            warehouse_code=request.GET.get("warehouse"),
            page=_int_param(request.GET.get("page"), 1),
            page_size=_int_param(request.GET.get("page_size"), 50),
        )
    )


@require_GET
def sync_runs(request):
    limit = min(100, max(1, _int_param(request.GET.get("limit"), 25)))
    runs = SapSyncRun.objects.select_related("company").order_by("-started_at")[:limit]

    return JsonResponse(
        {
            "results": [
                {
                    "id": run.id,
                    "company": run.company.key if run.company else None,
                    "company_label": run.company.label if run.company else None,
                    "module": run.module,
                    "status": run.status,
                    "sections": run.sections,
                    "records_read": run.records_read,
                    "records_upserted": run.records_upserted,
                    "errors": run.errors,
                    "started_at": run.started_at.isoformat() if run.started_at else None,
                    "finished_at": run.finished_at.isoformat() if run.finished_at else None,
                }
                for run in runs
            ]
        }
    )


@csrf_exempt
@require_POST
def trigger_inventory_sync(request):
    companies = request.POST.getlist("company") or request.GET.getlist("company")
    sections = request.POST.getlist("section") or request.GET.getlist("section")
    limit_stock = request.POST.get("limit_stock") or request.GET.get("limit_stock")
    limit_batches = request.POST.get("limit_batches") or request.GET.get("limit_batches")
    limit_movements = request.POST.get("limit_movements") or request.GET.get("limit_movements")
    limit_valuation = request.POST.get("limit_valuation") or request.GET.get("limit_valuation")
    limit_aging = request.POST.get("limit_aging") or request.GET.get("limit_aging")
    foreground = (request.POST.get("foreground") or request.GET.get("foreground")) == "1"

    command_kwargs: dict[str, Any] = {
        "companies": companies or None,
        "sections": sections or None,
        "limit_stock": int(limit_stock) if limit_stock else None,
        "limit_batches": int(limit_batches) if limit_batches else None,
        "limit_movements": int(limit_movements) if limit_movements else None,
        "limit_valuation": int(limit_valuation) if limit_valuation else None,
        "limit_aging": int(limit_aging) if limit_aging else None,
    }

    if foreground:
        call_command("sync_sap_inventory", **command_kwargs)
        return JsonResponse({"status": "completed"})

    def run_sync() -> None:
        call_command("sync_sap_inventory", **command_kwargs)

    threading.Thread(target=run_sync, daemon=True).start()
    return JsonResponse({"status": "accepted"}, status=202)
