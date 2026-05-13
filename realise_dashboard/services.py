from __future__ import annotations

import csv
import io
import logging
import threading
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.utils import timezone

from database_connections.services.query_service import DatabaseQueryService

from .constants import ALLOWED_SUB_GROUPS, DRILL_COLUMNS, MONTHS_ORDER, RECLASSIFY_RULES
from .serializers import DateRangeInput, DrillDownInput

logger = logging.getLogger(__name__)


class RealiseCache:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.raw_data: list[dict[str, Any]] = []
        self.columns: list[str] = []
        self.start_date: str | None = None
        self.end_date: str | None = None
        self.fetched_at: str | None = None
        self.historical_raw_data: list[dict[str, Any]] = []
        self.historical_end_date: str | None = None
        self.historical_fetched_at: str | None = None

    def store_sales(self, rows: list[dict[str, Any]], columns: list[str], start_date: str, end_date: str) -> None:
        with self.lock:
            self.raw_data = rows
            self.columns = columns
            self.start_date = start_date
            self.end_date = end_date
            self.fetched_at = timezone.now().isoformat()

    def store_historical(self, rows: list[dict[str, Any]], end_date: str) -> None:
        with self.lock:
            self.historical_raw_data = rows
            self.historical_end_date = end_date
            self.historical_fetched_at = timezone.now().isoformat()


cache = RealiseCache()


class RealiseSalesService:
    def __init__(
        self,
        query_service: DatabaseQueryService | None = None,
        connection_key: str | None = None,
        schema: str | None = None,
    ) -> None:
        self.query_service = query_service or DatabaseQueryService()
        self.connection_key = connection_key or getattr(settings, "REALISE_DASHBOARD_CONNECTION_KEY", "jivooilhanadb")
        self.schema = schema or getattr(settings, "REALISE_DASHBOARD_SCHEMA", "JIVO_OIL_HANADB")

    def health(self) -> dict[str, Any]:
        rows = self.query_service.execute(self.connection_key, 'select current_timestamp as "sap_time" from dummy')
        return {
            "status": "ok",
            "sap_connected": True,
            "sap_time": rows[0].get("sap_time") if rows else None,
            "connection_key": self.connection_key,
            "schema": self.schema,
        }

    def sales_data(self, params: DateRangeInput, targets: dict[str, dict[str, Any]]) -> dict[str, Any]:
        rows = self._fetch_sales_rows(params.start_date, params.end_date)
        columns = list(rows[0].keys()) if rows else []
        cache.store_sales(rows, columns, params.start_date, params.end_date)

        grouped: dict[str, dict[str, Any]] = {}
        for row in rows:
            product = self._product_from_row(row)
            if product is None:
                continue

            month, year = parse_doc_date(row.get("DocDate", ""))
            if not month or not year:
                continue

            base_key = f"{product['u_type']}|{product['u_sub_group']}"
            group_key = f"{base_key}|{month}|{year}"
            if group_key not in grouped:
                target = targets.get(base_key, {"target_sale": 0, "target_realise": 0})
                grouped[group_key] = {
                    "u_type": product["u_type"],
                    "u_sub_group": product["u_sub_group"],
                    "month": month,
                    "year": year,
                    "litres": 0.0,
                    "linetotal": 0.0,
                    "target_sale": number(target.get("target_sale", target.get("tgt_ltrs", 0))),
                    "target_realise": number(target.get("target_realise", target.get("tgt_rate", 0))),
                    "row_key": group_key,
                }
            grouped[group_key]["litres"] += number(row.get("Liter"))
            grouped[group_key]["linetotal"] += number(row.get("LineTotal"))

        result = []
        for item in grouped.values():
            item["litres"] = round(item["litres"], 2)
            item["linetotal"] = round(item["linetotal"], 2)
            item["realise"] = round(item["linetotal"] / item["litres"], 2) if item["litres"] > 0 else 0
            result.append(item)

        result.sort(key=lambda item: (0 if item["u_type"] == "PREMIUM" else 1, -item.get("target_sale", 0), item["u_sub_group"], item["month"]))
        logger.info("Realise sales data grouped %s raw rows into %s rows", len(rows), len(result))

        if cache.historical_end_date != params.end_date or not cache.historical_raw_data:
            try:
                self.fetch_historical_data(params.end_date)
            except Exception:
                logger.exception("Realise historical background refresh failed")

        return {"status": "ok", "count": len(result), "data": result, "grouped_rows": len(result)}

    def historical_realise(self, params: DateRangeInput) -> dict[str, Any]:
        end_dt = datetime.strptime(params.end_date, "%Y-%m-%d").date()
        period = params.period or "12m"
        if cache.historical_end_date != params.end_date or not cache.historical_raw_data:
            self.fetch_historical_data(params.end_date)

        start_dt, period_end = historical_window(period, end_dt)
        aggregates: dict[str, dict[str, float]] = {}
        drill_aggregates: dict[str, dict[str, float]] = {}

        for row in cache.historical_raw_data:
            month, year = parse_doc_date(row.get("DocDate", ""))
            if not month or not year:
                continue
            try:
                row_date = date(int(year), MONTHS_ORDER.index(month) + 1, 1)
            except (ValueError, TypeError):
                continue
            if row_date < start_dt.replace(day=1) or row_date > period_end:
                continue

            product = self._product_from_row(row)
            if product is None:
                continue

            base_key = f"{product['u_type']}|{product['u_sub_group']}"
            accumulate(aggregates, base_key, row)

            for drill_col in DRILL_COLUMNS:
                value = str(row.get(drill_col, "") or "").strip().upper()
                if not value:
                    continue
                accumulate(drill_aggregates, f"{base_key}|{drill_col}|{value}", row)

        result = {key: realise(value) for key, value in aggregates.items()}
        drill_result = {key: realise(value) for key, value in drill_aggregates.items()}
        return {"status": "ok", "data": result, "drill_data": drill_result, "period": period}

    def drill_down(self, params: DrillDownInput) -> dict[str, Any]:
        if not cache.raw_data:
            raise LookupError("No cached data. Fetch Realise sales data first.")

        drill_column = resolve_column(params.drill_by, cache.columns)
        if drill_column is None:
            raise ValueError(f"Column '{params.drill_by}' not found")

        results: dict[str, dict[str, Any]] = {}
        for row in cache.raw_data:
            product = self._product_from_row(row)
            if product is None:
                continue
            if product["u_type"] != params.u_type.upper() or product["u_sub_group"] != params.u_sub_group.upper():
                continue

            if params.month or params.year:
                month, year = parse_doc_date(row.get("DocDate", ""))
                if params.month and month != params.month:
                    continue
                if params.year and year != params.year:
                    continue

            if params.filters and not row_matches_filters(row, params.filters, cache.columns):
                continue

            dimension = str(row.get(drill_column, "") or "UNKNOWN").strip() or "UNKNOWN"
            if dimension not in results:
                results[dimension] = {"dimension": dimension, "litres": 0.0, "linetotal": 0.0}
            results[dimension]["litres"] += number(row.get("Liter"))
            results[dimension]["linetotal"] += number(row.get("LineTotal"))

        data = sorted(results.values(), key=lambda item: item["litres"], reverse=True)
        return {"data": data}

    def export_raw_csv(self, type_filter: str = "") -> tuple[str, str]:
        if not cache.raw_data or not cache.columns:
            raise LookupError("No raw data available. Fetch Realise sales data first.")

        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(cache.columns)
        for row in cache.raw_data:
            if type_filter:
                product = self._product_from_row(row)
                if product is None or product["u_type"] != type_filter:
                    continue
            writer.writerow([csv_value(row.get(column, "")) for column in cache.columns])

        start_date = cache.start_date or "from"
        end_date = cache.end_date or "to"
        return f"Sales_RAW_{start_date}_{end_date}.csv", buffer.getvalue()

    def fetch_historical_data(self, end_date: str) -> None:
        end_dt = datetime.strptime(end_date, "%Y-%m-%d").date()
        start_dt = add_months(end_dt, -12)
        rows = self._fetch_sales_rows(start_dt.isoformat(), end_dt.isoformat())
        cache.store_historical(rows, end_date)
        logger.info("Realise historical cache refreshed with %s rows", len(rows))

    def _fetch_sales_rows(self, start_date: str, end_date: str) -> list[dict[str, Any]]:
        start_dt = datetime.strptime(start_date, "%Y-%m-%d").date()
        end_dt = datetime.strptime(end_date, "%Y-%m-%d").date()
        sql = f'CALL "{self.schema}"."REPORT_SALES_ANALYSIS"(?, ?)'
        return self.query_service.execute(self.connection_key, sql, [start_dt, end_dt])

    def _product_from_row(self, row: dict[str, Any]) -> dict[str, str] | None:
        u_type = str(row.get("U_TYPE", "") or "").strip().upper()
        u_sub_group = str(row.get("U_Sub_Group", "") or "").strip().upper()
        item_name = str(row.get("ItemName", "") or "").strip().upper()
        u_type, u_sub_group = reclassify_item(u_type, u_sub_group, item_name)
        if u_sub_group not in ALLOWED_SUB_GROUPS:
            return None
        return {"u_type": u_type, "u_sub_group": u_sub_group}


def parse_doc_date(doc_date: Any) -> tuple[str, str]:
    if isinstance(doc_date, datetime):
        return doc_date.strftime("%b").upper(), str(doc_date.year)
    if isinstance(doc_date, date):
        return doc_date.strftime("%b").upper(), str(doc_date.year)
    if isinstance(doc_date, str) and doc_date.strip():
        value = doc_date.strip()
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%Y/%m/%d", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S"):
            try:
                parsed = datetime.strptime(value[: len(fmt)], fmt)
                return parsed.strftime("%b").upper(), str(parsed.year)
            except ValueError:
                continue
        try:
            parsed = datetime.fromisoformat(value[:19])
            return parsed.strftime("%b").upper(), str(parsed.year)
        except ValueError:
            pass
    return "", ""


def reclassify_item(u_type: str, u_sub_group: str, item_name: str) -> tuple[str, str]:
    for keyword, new_type, new_group in RECLASSIFY_RULES:
        if keyword in item_name or keyword in u_sub_group:
            return new_type, new_group
    return u_type, u_sub_group


def number(value: Any) -> float:
    if value is None:
        return 0.0
    if isinstance(value, Decimal):
        return float(value)
    return float(value or 0)


def accumulate(target: dict[str, dict[str, float]], key: str, row: dict[str, Any]) -> None:
    if key not in target:
        target[key] = {"litres": 0.0, "linetotal": 0.0}
    target[key]["litres"] += number(row.get("Liter"))
    target[key]["linetotal"] += number(row.get("LineTotal"))


def realise(values: dict[str, float]) -> float:
    return round(values["linetotal"] / values["litres"], 2) if values["litres"] > 0 else 0


def resolve_column(requested: str, columns: list[str]) -> str | None:
    requested_upper = requested.upper()
    for column in columns:
        if column.upper() == requested_upper or column == requested:
            return column
    return None


def row_matches_filters(row: dict[str, Any], filters: dict[str, Any], columns: list[str]) -> bool:
    for key, expected in filters.items():
        column = resolve_column(key, columns)
        if column is None:
            return False
        if str(row.get(column, "")).strip().upper() != str(expected).upper():
            return False
    return True


def add_months(value: date, months: int) -> date:
    month = value.month - 1 + months
    year = value.year + month // 12
    month = month % 12 + 1
    day = min(value.day, 28)
    return date(year, month, day)


def historical_window(period: str, end_dt: date) -> tuple[date, date]:
    if period == "6m":
        return add_months(end_dt, -6), end_dt
    if period == "3m":
        return add_months(end_dt, -3), end_dt
    if period == "last_month":
        first_current = end_dt.replace(day=1)
        previous_end = first_current - timedelta(days=1)
        return previous_end.replace(day=1), previous_end
    return add_months(end_dt, -12), end_dt


def csv_value(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value
