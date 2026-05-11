from __future__ import annotations

from decimal import Decimal
from math import ceil
from typing import Any

from django.db.models import Max, Q, Sum

from .models import (
    SapBatchStock,
    SapCompany,
    SapItem,
    SapItemWarehouseStock,
    SapInventoryAgingSnapshot,
    SapInventoryMovement,
    SapInventoryValuation,
    SapSyncRun,
    SapWarehouse,
)
from .sap_config import get_sap_config


def number(value: Any) -> float:
    if value is None:
        return 0
    if isinstance(value, Decimal):
        return float(value)
    return float(value)


def iso(value: Any) -> str | None:
    return value.isoformat() if value else None


class InventoryCacheService:
    def __init__(self) -> None:
        self.config = get_sap_config()

    def summary(self, company_key: str | None = None) -> dict[str, Any]:
        companies = self._companies(company_key)
        company_rows = [self._company_summary(company) for company in companies]

        totals = {
            "companies": len(company_rows),
            "items": sum(row["items"] for row in company_rows),
            "warehouses": sum(row["warehouses"] for row in company_rows),
            "stock_rows_cached": sum(row["stock_rows_cached"] for row in company_rows),
            "stock_rows_expected": sum(row["stock_rows_expected"] for row in company_rows),
            "batch_rows_cached": sum(row["batch_rows_cached"] for row in company_rows),
            "movement_rows_cached": sum(row["movement_rows_cached"] for row in company_rows),
            "valuation_rows_cached": sum(row["valuation_rows_cached"] for row in company_rows),
            "aging_rows_cached": sum(row["aging_rows_cached"] for row in company_rows),
            "inventory_value": sum(row["inventory_value"] for row in company_rows),
        }
        totals["stock_cache_percent"] = self._percent(
            totals["stock_rows_cached"], totals["stock_rows_expected"]
        )

        latest_run = (
            SapSyncRun.objects.select_related("company")
            .filter(module="inventory")
            .order_by("-started_at")
            .first()
        )

        return {
            "totals": totals,
            "companies": company_rows,
            "latest_run": self._sync_run_payload(latest_run),
        }

    def dashboard(self, company_key: str | None = None) -> dict[str, Any]:
        companies = self._companies(company_key)
        summaries = [self._company_dashboard(company) for company in companies]

        totals = {
            "item_count": sum(row["item_count"] for row in summaries),
            "warehouse_count": sum(row["warehouse_count"] for row in summaries),
            "stock_rows": sum(row["stock_rows"] for row in summaries),
            "on_hand": sum(row["on_hand"] for row in summaries),
            "committed": sum(row["committed"] for row in summaries),
            "ordered": sum(row["ordered"] for row in summaries),
            "inventory_value": sum(row["inventory_value"] for row in summaries),
            "low_stock_rows": sum(row["low_stock_rows"] for row in summaries),
            "out_of_stock_rows": sum(row["out_of_stock_rows"] for row in summaries),
            "negative_stock_rows": sum(row["negative_stock_rows"] for row in summaries),
            "batch_count": sum(row["batch_count"] for row in summaries),
        }

        warehouses = []
        for company in companies:
            warehouses.extend(self.warehouses(company.key, limit=10)["results"])

        return {
            "source": "cache",
            "totals": totals,
            "companies": summaries,
            "warehouse_values": sorted(
                warehouses,
                key=lambda row: row.get("inventory_value") or 0,
                reverse=True,
            )[:20],
        }

    def items(
        self,
        company_key: str | None,
        search: str | None,
        warehouse: str | None,
        item_group: str | None,
        stock_status: str | None,
        page: int,
        page_size: int,
    ) -> dict[str, Any]:
        company = self._company(company_key)
        page, page_size, offset = self._pagination(page, page_size)
        queryset = SapItem.objects.filter(company=company)

        if search:
            queryset = queryset.filter(Q(item_code__icontains=search) | Q(item_name__icontains=search))

        if item_group:
            queryset = queryset.filter(item_group_code=item_group)

        if stock_status:
            queryset = queryset.filter(stock_status=stock_status)

        if warehouse:
            item_codes = SapItemWarehouseStock.objects.filter(
                company=company,
                warehouse_code=warehouse,
            ).values("item_code")
            queryset = queryset.filter(item_code__in=item_codes)

        total = queryset.count()
        rows = queryset.order_by("item_code")[offset : offset + page_size]

        return {
            "source": "cache",
            "company": self._company_payload(company),
            "page": page,
            "page_size": page_size,
            "total": total,
            "page_count": ceil(total / page_size) if page_size else 0,
            "results": [self._item_payload(row) for row in rows],
        }

    def item_detail(self, company_key: str, item_code: str) -> dict[str, Any]:
        company = self._company(company_key)
        item = SapItem.objects.filter(company=company, item_code=item_code).first()
        if not item:
            raise LookupError(f"Cached item '{item_code}' was not found in {company.label}.")

        return {
            "source": "cache",
            "company": self._company_payload(company),
            "item": self._item_payload(item),
            "source_reference": {
                "system": "LOCAL_CACHE",
                "company_db": company.database,
                "table": "inventory_sapitem",
                "key": item.item_code,
            },
        }

    def item_warehouses(self, company_key: str, item_code: str) -> dict[str, Any]:
        company = self._company(company_key)
        rows = SapItemWarehouseStock.objects.filter(
            company=company,
            item_code=item_code,
        ).order_by("-inventory_value", "warehouse_code")

        return {
            "source": "cache",
            "company": self._company_payload(company),
            "results": [self._stock_payload(row) for row in rows],
        }

    def item_batches(self, company_key: str, item_code: str) -> dict[str, Any]:
        company = self._company(company_key)
        rows = SapBatchStock.objects.filter(
            company=company,
            item_code=item_code,
        ).order_by("expiry_date", "batch_number", "warehouse_code")

        return {
            "source": "cache",
            "company": self._company_payload(company),
            "results": [self._batch_payload(row) for row in rows],
        }

    def stock(
        self,
        company_key: str | None,
        warehouse_code: str | None,
        search: str | None,
        stock_status: str | None,
        page: int,
        page_size: int,
    ) -> dict[str, Any]:
        company = self._company(company_key)
        page, page_size, offset = self._pagination(page, page_size)
        queryset = SapItemWarehouseStock.objects.filter(company=company)

        if warehouse_code:
            queryset = queryset.filter(warehouse_code=warehouse_code)
        if stock_status:
            queryset = queryset.filter(stock_status=stock_status)
        if search:
            queryset = queryset.filter(
                Q(item_code__icontains=search)
                | Q(item_name__icontains=search)
                | Q(item_group_name__icontains=search)
            )

        total = queryset.count()
        totals = queryset.aggregate(
            on_hand=Sum("on_hand"),
            committed=Sum("committed"),
            ordered=Sum("ordered"),
            available=Sum("available"),
            inventory_value=Sum("inventory_value"),
        )
        rows = queryset.order_by("-inventory_value", "item_code", "warehouse_code")[
            offset : offset + page_size
        ]

        return {
            "source": "cache",
            "company": self._company_payload(company),
            "totals": {
                "on_hand": number(totals["on_hand"]),
                "committed": number(totals["committed"]),
                "ordered": number(totals["ordered"]),
                "available": number(totals["available"]),
                "inventory_value": number(totals["inventory_value"]),
            },
            "page": page,
            "page_size": page_size,
            "total": total,
            "page_count": ceil(total / page_size) if page_size else 0,
            "results": [self._stock_payload(row) for row in rows],
        }

    def batches(
        self,
        company_key: str | None,
        warehouse_code: str | None,
        search: str | None,
        page: int,
        page_size: int,
    ) -> dict[str, Any]:
        company = self._company(company_key)
        page, page_size, offset = self._pagination(page, page_size)
        queryset = SapBatchStock.objects.filter(company=company)

        if warehouse_code:
            queryset = queryset.filter(warehouse_code=warehouse_code)
        if search:
            queryset = queryset.filter(
                Q(item_code__icontains=search)
                | Q(item_name__icontains=search)
                | Q(batch_number__icontains=search)
            )

        total = queryset.count()
        totals = queryset.aggregate(
            batch_balance=Sum("batch_balance"),
            warehouse_quantity=Sum("warehouse_quantity"),
            committed_quantity=Sum("committed_quantity"),
        )
        rows = queryset.order_by("expiry_date", "batch_number", "item_code", "warehouse_code")[
            offset : offset + page_size
        ]

        return {
            "source": "cache",
            "company": self._company_payload(company),
            "totals": {
                "batch_balance": number(totals["batch_balance"]),
                "warehouse_quantity": number(totals["warehouse_quantity"]),
                "committed_quantity": number(totals["committed_quantity"]),
            },
            "page": page,
            "page_size": page_size,
            "total": total,
            "page_count": ceil(total / page_size) if page_size else 0,
            "results": [self._batch_payload(row) for row in rows],
        }

    def warehouses(self, company_key: str | None, limit: int | None = None) -> dict[str, Any]:
        company = self._company(company_key)
        queryset = SapWarehouse.objects.filter(company=company).order_by("-inventory_value")
        if limit:
            queryset = queryset[: int(limit)]

        return {
            "source": "cache",
            "company": self._company_payload(company),
            "results": [self._warehouse_payload(row) for row in queryset],
        }

    def movements(
        self,
        company_key: str | None,
        item_code: str | None,
        warehouse_code: str | None,
        movement_type: str | None,
        date_from: str | None,
        date_to: str | None,
        page: int,
        page_size: int,
    ) -> dict[str, Any]:
        company = self._company(company_key)
        page, page_size, offset = self._pagination(page, page_size)
        queryset = SapInventoryMovement.objects.filter(company=company)

        if item_code:
            queryset = queryset.filter(item_code=item_code)
        if warehouse_code:
            queryset = queryset.filter(
                Q(warehouse_code=warehouse_code)
                | Q(from_warehouse_code=warehouse_code)
                | Q(to_warehouse_code=warehouse_code)
            )
        if movement_type:
            queryset = queryset.filter(movement_type=movement_type)
        if date_from:
            queryset = queryset.filter(doc_date__gte=date_from)
        if date_to:
            queryset = queryset.filter(doc_date__lte=date_to)

        total = queryset.count()
        rows = queryset.order_by("-doc_date", "-doc_entry", "line_num")[offset : offset + page_size]
        return {
            "source": "cache",
            "company": self._company_payload(company),
            "page": page,
            "page_size": page_size,
            "total": total,
            "page_count": ceil(total / page_size) if page_size else 0,
            "results": [self._movement_payload(row) for row in rows],
        }

    def valuation(
        self,
        company_key: str | None,
        warehouse_code: str | None,
        item_group: str | None,
        page: int,
        page_size: int,
    ) -> dict[str, Any]:
        company = self._company(company_key)
        page, page_size, offset = self._pagination(page, page_size)
        queryset = SapInventoryValuation.objects.filter(company=company)

        if warehouse_code:
            queryset = queryset.filter(warehouse_code=warehouse_code)
        if item_group:
            item_codes = SapItem.objects.filter(
                company=company,
                item_group_code=item_group,
            ).values("item_code")
            queryset = queryset.filter(item_code__in=item_codes)

        total = queryset.count()
        totals = queryset.aggregate(
            on_hand=Sum("open_stock"),
            inventory_value=Sum("price"),
        )
        rows = queryset.order_by("-doc_date", "-trans_seq")[offset : offset + page_size]
        return {
            "source": "cache",
            "company": self._company_payload(company),
            "totals": {
                "on_hand": number(totals["on_hand"]),
                "inventory_value": number(totals["inventory_value"]),
            },
            "page": page,
            "page_size": page_size,
            "total": total,
            "page_count": ceil(total / page_size) if page_size else 0,
            "results": [self._valuation_payload(row) for row in rows],
        }

    def aging(
        self,
        company_key: str | None,
        warehouse_code: str | None,
        page: int,
        page_size: int,
    ) -> dict[str, Any]:
        company = self._company(company_key)
        page, page_size, offset = self._pagination(page, page_size)
        queryset = SapInventoryAgingSnapshot.objects.filter(company=company)

        if warehouse_code:
            queryset = queryset.filter(warehouse_code=warehouse_code)

        total = queryset.count()
        rows = queryset.order_by("-days_since_movement", "-inventory_value")[offset : offset + page_size]
        return {
            "source": "cache",
            "company": self._company_payload(company),
            "page": page,
            "page_size": page_size,
            "total": total,
            "page_count": ceil(total / page_size) if page_size else 0,
            "results": [self._aging_payload(row) for row in rows],
        }

    def _company_summary(self, company: SapCompany) -> dict[str, Any]:
        item_summary = SapItem.objects.filter(company=company).aggregate(
            inventory_value=Sum("inventory_value"),
            on_hand=Sum("on_hand"),
            latest_item_sync=Max("last_synced_at"),
        )
        warehouse_summary = SapWarehouse.objects.filter(company=company).aggregate(
            stock_rows_expected=Sum("stock_rows"),
            latest_warehouse_sync=Max("last_synced_at"),
        )
        stock_rows_cached = SapItemWarehouseStock.objects.filter(company=company).count()
        batch_rows_cached = SapBatchStock.objects.filter(company=company).count()
        latest_run = (
            SapSyncRun.objects.filter(company=company, module="inventory")
            .order_by("-started_at")
            .first()
        )
        stock_rows_expected = int(warehouse_summary["stock_rows_expected"] or 0)

        return {
            "company": company.key,
            "label": company.label,
            "database": company.database,
            "items": SapItem.objects.filter(company=company).count(),
            "warehouses": SapWarehouse.objects.filter(company=company).count(),
            "stock_rows_cached": stock_rows_cached,
            "stock_rows_expected": stock_rows_expected,
            "stock_cache_percent": self._percent(stock_rows_cached, stock_rows_expected),
            "batch_rows_cached": batch_rows_cached,
            "movement_rows_cached": SapInventoryMovement.objects.filter(company=company).count(),
            "valuation_rows_cached": SapInventoryValuation.objects.filter(company=company).count(),
            "aging_rows_cached": SapInventoryAgingSnapshot.objects.filter(company=company).count(),
            "inventory_value": number(item_summary["inventory_value"]),
            "on_hand": number(item_summary["on_hand"]),
            "latest_item_sync": iso(item_summary["latest_item_sync"]),
            "latest_warehouse_sync": iso(warehouse_summary["latest_warehouse_sync"]),
            "latest_run": self._sync_run_payload(latest_run),
        }

    def _company_dashboard(self, company: SapCompany) -> dict[str, Any]:
        items = SapItem.objects.filter(company=company)
        item_summary = items.aggregate(
            on_hand=Sum("on_hand"),
            committed=Sum("committed"),
            ordered=Sum("ordered"),
            inventory_value=Sum("inventory_value"),
        )

        return {
            "company": company.key,
            "label": company.label,
            "database": company.database,
            "item_count": items.count(),
            "warehouse_count": SapWarehouse.objects.filter(company=company).count(),
            "stock_rows": SapItemWarehouseStock.objects.filter(company=company).count(),
            "on_hand": number(item_summary["on_hand"]),
            "committed": number(item_summary["committed"]),
            "ordered": number(item_summary["ordered"]),
            "inventory_value": number(item_summary["inventory_value"]),
            "low_stock_rows": items.filter(stock_status="low_stock").count(),
            "out_of_stock_rows": items.filter(stock_status="out_of_stock").count(),
            "negative_stock_rows": items.filter(stock_status="negative").count(),
            "batch_count": SapBatchStock.objects.filter(company=company).count(),
        }

    def _companies(self, company_key: str | None) -> list[SapCompany]:
        if company_key:
            return [self._company(company_key)]
        return list(SapCompany.objects.order_by("label"))

    def _company(self, company_key: str | None) -> SapCompany:
        runtime_company = self.config.company_for_key(company_key)
        company = SapCompany.objects.filter(key=runtime_company.key).first()
        if not company:
            raise LookupError(f"Company '{runtime_company.label}' has not been synced into the cache yet.")
        return company

    @staticmethod
    def _pagination(page: int, page_size: int) -> tuple[int, int, int]:
        page = max(1, int(page or 1))
        page_size = min(250, max(1, int(page_size or 50)))
        return page, page_size, (page - 1) * page_size

    @staticmethod
    def _percent(value: int, total: int) -> float:
        if total <= 0:
            return 0
        return round((value / total) * 100, 2)

    @staticmethod
    def _company_payload(company: SapCompany) -> dict[str, str]:
        return {"key": company.key, "label": company.label, "database": company.database}

    @staticmethod
    def _item_payload(item: SapItem) -> dict[str, Any]:
        return {
            "item_code": item.item_code,
            "item_name": item.item_name,
            "item_group_code": item.item_group_code,
            "item_group_name": item.item_group_name,
            "default_warehouse": item.default_warehouse,
            "on_hand": number(item.on_hand),
            "committed": number(item.committed),
            "ordered": number(item.ordered),
            "available": number(item.available),
            "projected_available": number(item.projected_available),
            "inventory_value": number(item.inventory_value),
            "stock_status": item.stock_status,
            "avg_price": number(item.avg_price),
            "min_stock": number(item.min_level),
            "last_synced_at": iso(item.last_synced_at),
        }

    @staticmethod
    def _warehouse_payload(warehouse: SapWarehouse) -> dict[str, Any]:
        return {
            "company": warehouse.company.key,
            "company_label": warehouse.company.label,
            "warehouse_code": warehouse.warehouse_code,
            "warehouse_name": warehouse.warehouse_name,
            "city": warehouse.city,
            "state": warehouse.state,
            "stock_rows": warehouse.stock_rows,
            "sku_count": warehouse.sku_count,
            "on_hand": number(warehouse.on_hand),
            "committed": number(warehouse.committed),
            "ordered": number(warehouse.ordered),
            "inventory_value": number(warehouse.inventory_value),
            "low_stock_rows": warehouse.low_stock_rows,
            "out_of_stock_rows": warehouse.out_of_stock_rows,
            "last_synced_at": iso(warehouse.last_synced_at),
        }

    @staticmethod
    def _stock_payload(stock: SapItemWarehouseStock) -> dict[str, Any]:
        return {
            "warehouse_code": stock.warehouse_code,
            "warehouse_name": stock.warehouse_name,
            "item_code": stock.item_code,
            "item_name": stock.item_name,
            "item_group_name": stock.item_group_name,
            "on_hand": number(stock.on_hand),
            "committed": number(stock.committed),
            "ordered": number(stock.ordered),
            "available": number(stock.available),
            "projected_available": number(stock.projected_available),
            "min_stock": number(stock.min_stock),
            "max_stock": number(stock.max_stock),
            "avg_price": number(stock.avg_price),
            "inventory_value": number(stock.inventory_value),
            "stock_status": stock.stock_status,
            "last_synced_at": iso(stock.last_synced_at),
        }

    @staticmethod
    def _batch_payload(batch: SapBatchStock) -> dict[str, Any]:
        return {
            "item_code": batch.item_code,
            "item_name": batch.item_name,
            "system_number": batch.system_number,
            "batch_number": batch.batch_number,
            "warehouse_code": batch.warehouse_code,
            "warehouse_name": batch.warehouse_name,
            "manufacturing_date": iso(batch.manufacturing_date),
            "expiry_date": iso(batch.expiry_date),
            "admission_date": iso(batch.admission_date),
            "status": batch.status,
            "batch_quantity": number(batch.batch_quantity),
            "batch_balance": number(batch.batch_balance),
            "warehouse_quantity": number(batch.warehouse_quantity),
            "committed_quantity": number(batch.committed_quantity),
            "last_synced_at": iso(batch.last_synced_at),
        }

    @staticmethod
    def _movement_payload(movement: SapInventoryMovement) -> dict[str, Any]:
        return {
            "movement_type": movement.movement_type,
            "doc_entry": movement.doc_entry,
            "doc_num": movement.doc_num,
            "doc_date": iso(movement.doc_date),
            "doc_status": movement.doc_status,
            "card_code": movement.card_code,
            "card_name": movement.card_name,
            "journal_trans_id": movement.journal_trans_id,
            "comments": movement.comments,
            "line_num": movement.line_num,
            "item_code": movement.item_code,
            "item_name": movement.item_name,
            "warehouse_code": movement.warehouse_code,
            "from_warehouse_code": movement.from_warehouse_code,
            "to_warehouse_code": movement.to_warehouse_code,
            "quantity_in": number(movement.quantity_in),
            "quantity_out": number(movement.quantity_out),
            "unit_price": number(movement.unit_price),
            "line_total": number(movement.line_total),
            "last_synced_at": iso(movement.last_synced_at),
        }

    @staticmethod
    def _valuation_payload(valuation: SapInventoryValuation) -> dict[str, Any]:
        return {
            "trans_seq": valuation.trans_seq,
            "trans_type": valuation.trans_type,
            "created_by": valuation.created_by,
            "base_ref": valuation.base_ref,
            "doc_line_num": valuation.doc_line_num,
            "doc_date": iso(valuation.doc_date),
            "create_date": iso(valuation.create_date),
            "item_code": valuation.item_code,
            "warehouse_code": valuation.warehouse_code,
            "in_qty": number(valuation.in_qty),
            "out_qty": number(valuation.out_qty),
            "price": number(valuation.price),
            "currency": valuation.currency,
            "rate": number(valuation.rate),
            "open_stock": number(valuation.open_stock),
            "inventory_account": valuation.inventory_account,
            "cost_account": valuation.cost_account,
            "cost_method": valuation.cost_method,
            "message_id": valuation.message_id,
            "trans_num": valuation.trans_num,
            "layer_id": valuation.layer_id,
            "root_id": valuation.root_id,
            "last_synced_at": iso(valuation.last_synced_at),
        }

    @staticmethod
    def _aging_payload(aging: SapInventoryAgingSnapshot) -> dict[str, Any]:
        return {
            "item_code": aging.item_code,
            "item_name": aging.item_name,
            "warehouse_code": aging.warehouse_code,
            "warehouse_name": aging.warehouse_name,
            "on_hand": number(aging.on_hand),
            "inventory_value": number(aging.inventory_value),
            "last_movement_date": iso(aging.last_movement_date),
            "days_since_movement": aging.days_since_movement,
            "aging_bucket": aging.aging_bucket,
            "last_synced_at": iso(aging.last_synced_at),
        }

    @staticmethod
    def _sync_run_payload(run: SapSyncRun | None) -> dict[str, Any] | None:
        if not run:
            return None
        return {
            "id": run.id,
            "company": run.company.key if run.company else None,
            "company_label": run.company.label if run.company else None,
            "status": run.status,
            "sections": run.sections,
            "records_read": run.records_read,
            "records_upserted": run.records_upserted,
            "started_at": iso(run.started_at),
            "finished_at": iso(run.finished_at),
            "errors": run.errors,
        }
