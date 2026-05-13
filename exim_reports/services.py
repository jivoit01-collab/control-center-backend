from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from django.conf import settings

from database_connections.services.query_service import DatabaseQueryService


def _json_value(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _json_value(inner) for key, inner in value.items()}
    if isinstance(value, list):
        return [_json_value(inner) for inner in value]
    return value


class EximReportService:
    def __init__(self, query_service: DatabaseQueryService | None = None):
        self.query_service = query_service or DatabaseQueryService()
        self.connection_key = getattr(settings, "EXIM_CONNECTION_KEY", "exim")

    def _execute(self, sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
        rows = self.query_service.execute(self.connection_key, sql, params or [])
        return _json_value(rows)

    def dashboard(self, *, days: int = 15) -> dict[str, Any]:
        days = max(1, min(days, 120))
        return {
            "connection_key": self.connection_key,
            "days": days,
            "director": self.director_summary(),
            "daily_price": self.daily_prices(days=days),
            "jivo_rates": self.jivo_rates(days=days),
            "tank_monitoring": self.tank_monitoring(),
            "vehicle_report": self.vehicle_report(),
            "shortages": self.shortage_report(days=days),
            "contracts": self.contract_summary(),
            "licenses": self.license_summary(),
        }

    def director_summary(self) -> dict[str, Any]:
        stock_rows = self._execute(
            """
            select
              count(*) as stock_rows,
              coalesce(sum(quantity), 0) as total_qty_kg,
              coalesce(sum(quantity_in_litre), 0) as total_qty_ltr,
              coalesce(sum(quantity * rate), 0) as total_value,
              coalesce(sum(quantity * rate) / nullif(sum(quantity), 0), 0) as avg_rate_kg
            from stock_status
            where deleted = false
            """
        )[0]
        status_totals = self._execute(
            """
            select
              status,
              count(*) as rows,
              coalesce(sum(quantity), 0) as qty_kg,
              coalesce(sum(quantity_in_litre), 0) as qty_ltr,
              coalesce(sum(quantity * rate), 0) as value
            from stock_status
            where deleted = false
            group by status
            order by value desc
            """
        )
        latest_sync = self._execute(
            """
            select sync_type, status, records_procesed, records_created, records_updated,
                   started_at, completed_at, error_message
            from sync_log
            order by coalesce(completed_at, started_at) desc nulls last
            limit 5
            """
        )
        return {
            "stock": stock_rows,
            "status_totals": status_totals,
            "latest_sync": latest_sync,
        }

    def daily_prices(self, *, days: int) -> dict[str, Any]:
        latest = self._execute(
            """
            select commodity_name, factory_price, packing_cost_kg, with_gst_kg, with_gst_ltr, date
            from daily_prices
            where date >= current_date - (%s::int * interval '1 day')
            order by date desc, commodity_name asc
            limit 80
            """,
            [days],
        )
        movement = self._execute(
            """
            with ranked as (
              select commodity_name, with_gst_kg, with_gst_ltr, date,
                     row_number() over (partition by commodity_name order by date desc) as rn
              from daily_prices
              where date >= current_date - (%s::int * interval '1 day')
            )
            select
              commodity_name,
              max(with_gst_kg) filter (where rn = 1) as latest_gst_kg,
              max(with_gst_kg) filter (where rn = 2) as previous_gst_kg,
              max(with_gst_ltr) filter (where rn = 1) as latest_gst_ltr,
              max(date) filter (where rn = 1) as latest_date,
              coalesce(
                max(with_gst_kg) filter (where rn = 1)
                - max(with_gst_kg) filter (where rn = 2),
                0
              ) as change_kg
            from ranked
            where rn <= 2
            group by commodity_name
            order by abs(coalesce(
              max(with_gst_kg) filter (where rn = 1)
              - max(with_gst_kg) filter (where rn = 2),
              0
            )) desc
            limit 12
            """,
            [days],
        )
        summary = self._execute(
            """
            select
              count(*) as rows,
              count(distinct commodity_name) as commodities,
              max(date) as latest_date,
              coalesce(avg(with_gst_kg), 0) as avg_gst_kg
            from daily_prices
            where date >= current_date - (%s::int * interval '1 day')
            """,
            [days],
        )[0]
        return {"summary": summary, "latest": latest, "movement": movement}

    def jivo_rates(self, *, days: int) -> dict[str, Any]:
        latest = self._execute(
            """
            select pack_type, commodity, rate, date
            from jivo_rates
            where date >= current_date - (%s::int * interval '1 day')
            order by date desc, commodity asc, pack_type asc
            limit 80
            """,
            [days],
        )
        top_rates = self._execute(
            """
            select pack_type, commodity, rate, date
            from jivo_rates
            where date >= current_date - (%s::int * interval '1 day')
            order by rate desc nulls last
            limit 12
            """,
            [days],
        )
        summary = self._execute(
            """
            select
              count(*) as rows,
              count(distinct commodity) as commodities,
              count(distinct pack_type) as pack_types,
              max(date) as latest_date,
              coalesce(avg(rate), 0) as avg_rate
            from jivo_rates
            where date >= current_date - (%s::int * interval '1 day')
            """,
            [days],
        )[0]
        return {"summary": summary, "latest": latest, "top_rates": top_rates}

    def tank_monitoring(self) -> dict[str, Any]:
        summary = self._execute(
            """
            select
              count(*) as tank_count,
              count(distinct item_code_id) filter (where item_code_id is not null) as item_count,
              coalesce(sum(tank_capacity), 0) as total_capacity,
              coalesce(sum(current_capacity), 0) as current_capacity,
              greatest(coalesce(sum(tank_capacity), 0) - coalesce(sum(current_capacity), 0), 0) as empty_capacity,
              coalesce((sum(current_capacity) / nullif(sum(tank_capacity), 0)) * 100, 0) as utilisation_rate
            from tank_data
            where is_active = true
            """
        )[0]
        item_wise = self._execute(
            """
            select
              td.item_code_id as item_code,
              coalesce(ti.tank_item_name, td.item_code_id, 'Unassigned') as item_name,
              coalesce(ti.color, '#64748b') as color,
              count(*) as tank_count,
              coalesce(sum(td.current_capacity), 0) as current_capacity,
              coalesce(sum(td.tank_capacity), 0) as total_capacity
            from tank_data td
            left join tank_item ti on ti.tank_item_code = td.item_code_id
            where td.is_active = true
            group by td.item_code_id, ti.tank_item_name, ti.color
            order by current_capacity desc
            limit 20
            """
        )
        tanks = self._execute(
            """
            select
              td.tank_code,
              td.tank_type,
              td.item_code_id as item_code,
              coalesce(ti.tank_item_name, '-') as item_name,
              td.tank_capacity,
              td.current_capacity,
              coalesce((td.current_capacity / nullif(td.tank_capacity, 0)) * 100, 0) as filled_percent
            from tank_data td
            left join tank_item ti on ti.tank_item_code = td.item_code_id
            where td.is_active = true
            order by filled_percent desc, td.tank_code asc
            limit 40
            """
        )
        return {"summary": summary, "item_wise": item_wise, "tanks": tanks}

    def in_tank_items(self) -> list[dict[str, Any]]:
        return self._execute(
            """
            select distinct
              td.item_code_id as item_code,
              coalesce(ti.tank_item_name, td.item_code_id) as item_name
            from tank_data td
            left join tank_item ti on ti.tank_item_code = td.item_code_id
            where td.is_active = true and td.item_code_id is not null
            order by td.item_code_id
            """
        )

    def item_wise_average(self, item_code: str) -> dict[str, Any]:
        if not item_code:
            raise ValueError("item_code is required")

        tank_rows = self._execute(
            """
            select coalesce(sum(current_capacity), 0) as total_capacity
            from tank_data
            where item_code_id = %s and is_active = true
            """,
            [item_code],
        )
        total_tank_capacity = Decimal(str(tank_rows[0]["total_capacity"] if tank_rows else 0))
        total_tank_capacity_kg = total_tank_capacity * Decimal("1.0989") if total_tank_capacity else Decimal("0.00")

        stock_records = self._execute(
            """
            select
              ss.id,
              ss.created_at,
              coalesce(ss.quantity_in_litre, 0) as quantity_in_litre,
              coalesce(ss.rate_in_litres, 0) as rate_in_litres,
              coalesce(ss.quantity, 0) as quantity,
              coalesce(ss.rate, 0) as rate,
              coalesce(p.card_name, 'N/A') as party,
              coalesce(ss.vehicle_number, 'N/A') as vehicle,
              coalesce(ss.transporter, 'N/A') as transporter
            from stock_status ss
            left join "Party" p on p.card_code = ss.vendor_code_id
            where ss.item_code_id = %s and ss.deleted = false and ss.status = 'IN_TANK'
            order by ss.created_at asc
            """,
            [item_code],
        )

        remaining = total_tank_capacity
        weighted_sum = Decimal("0.00")
        weighted_sum_kg = Decimal("0.00")
        breakdown: list[dict[str, Any]] = []

        for record in stock_records:
            if remaining <= 0:
                break

            quantity = Decimal(str(record.get("quantity_in_litre") or 0))
            rate = Decimal(str(record.get("rate_in_litres") or 0))
            rate_kg = Decimal(str(record.get("rate") or 0))
            consumed = min(quantity, remaining)
            consumed_kg = consumed / Decimal("1.0989") if consumed else Decimal("0.00")

            weighted_sum += rate * consumed
            weighted_sum_kg += rate_kg * consumed_kg
            remaining -= consumed

            breakdown.append(
                {
                    "stock_id": record["id"],
                    "created_at": record["created_at"],
                    "party": record["party"],
                    "vehicle": record["vehicle"],
                    "transporter": record["transporter"],
                    "rate_in_litres": rate,
                    "rate_in_kg": rate_kg,
                    "batch_quantity": quantity,
                    "batch_quantity_kg": (quantity / Decimal("1.0989")).quantize(Decimal("0.01")) if quantity else Decimal("0.00"),
                    "quantity_consumed": consumed,
                    "quantity_consumed_kg": consumed_kg.quantize(Decimal("0.01")),
                    "batch_total": (consumed * rate).quantize(Decimal("0.01")),
                    "batch_total_kg": (consumed_kg * rate_kg).quantize(Decimal("0.01")),
                }
            )

        quantity_matched = total_tank_capacity - remaining
        quantity_matched_kg = quantity_matched / Decimal("1.0989") if quantity_matched else Decimal("0.00")
        quantity_unmatched = remaining

        if quantity_matched == Decimal("0.00"):
            return _json_value(
                {
                    "item_code": item_code,
                    "tank_total_capacity": total_tank_capacity,
                    "tank_total_capacity_kg": total_tank_capacity_kg,
                    "quantity_matched": quantity_matched,
                    "quantity_matched_kg": quantity_matched_kg,
                    "quantity_unmatched": quantity_unmatched,
                    "average_rate(IN_TANK)": Decimal("0.00"),
                    "adjusted_average(STO)": Decimal("0.00"),
                    "average_rate_kg(IN_TANK)": Decimal("0.00"),
                    "adjusted_average_kg(STO)": Decimal("0.00"),
                    "breakdown": [],
                    "warning": "Tank has capacity but no IN_TANK stock records found. Average cost cannot be computed.",
                }
            )

        average_rate = (weighted_sum / total_tank_capacity).quantize(Decimal("0.01")) if total_tank_capacity else Decimal("0.00")
        adjusted_average = (weighted_sum / quantity_matched).quantize(Decimal("0.01")) if quantity_matched else Decimal("0.00")
        average_rate_kg = (weighted_sum_kg / total_tank_capacity_kg).quantize(Decimal("0.01")) if total_tank_capacity_kg else Decimal("0.00")
        adjusted_average_kg = (weighted_sum_kg / quantity_matched_kg).quantize(Decimal("0.01")) if quantity_matched_kg else Decimal("0.00")

        warning = None
        if quantity_unmatched > Decimal("0.00"):
            warning = f"{quantity_unmatched} units of tank capacity could not be matched to any IN_TANK stock record. Average is partial."

        return _json_value(
            {
                "item_code": item_code,
                "tank_total_capacity": total_tank_capacity,
                "tank_total_capacity_kg": total_tank_capacity_kg,
                "quantity_matched": quantity_matched,
                "quantity_matched_kg": quantity_matched_kg.quantize(Decimal("0.01")),
                "quantity_unmatched": quantity_unmatched,
                "average_rate(IN_TANK)": average_rate,
                "adjusted_average(STO)": adjusted_average,
                "average_rate_kg(IN_TANK)": average_rate_kg,
                "adjusted_average_kg(STO)": adjusted_average_kg,
                "breakdown": breakdown,
                "warning": warning,
            }
        )

    def vehicle_report(self) -> dict[str, Any]:
        statuses = ["ON_THE_WAY", "UNDER_LOADING", "OUT_SIDE_FACTORY", "IN_CONTRACT"]
        rows = self._execute(
            """
            select
              coalesce(ss.status, '-') as status,
              coalesce(ss.vehicle_number, '-') as vehicle_number,
              coalesce(ss.transporter, '-') as transporter,
              ss.item_code_id as item_code,
              coalesce(ti.tank_item_name, ss.item_code_id, '-') as item_name,
              ss.vendor_code_id as vendor_code,
              coalesce(p."card_name", ss.vendor_code_id, '-') as vendor_name,
              coalesce(sum(ss.quantity), 0) as quantity_kg,
              coalesce(sum(ss.quantity_in_litre), 0) as quantity_ltr,
              coalesce(max(ss.rate), 0) as rate,
              max(ss.eta) as eta,
              max(ss.job_work) as job_work
            from stock_status ss
            left join tank_item ti on ti.tank_item_code = ss.item_code_id
            left join "Party" p on p."card_code" = ss.vendor_code_id
            where ss.deleted = false and ss.status = any(%s)
            group by ss.status, ss.vehicle_number, ss.transporter, ss.item_code_id,
                     ti.tank_item_name, ss.vendor_code_id, p."card_name"
            order by eta asc nulls last, status asc, vehicle_number asc
            limit 200
            """,
            [statuses],
        )
        by_status = self._execute(
            """
            select
              status,
              count(distinct coalesce(vehicle_number, '-')) as vehicle_count,
              count(*) as rows,
              coalesce(sum(quantity), 0) as quantity_kg,
              coalesce(sum(quantity_in_litre), 0) as quantity_ltr
            from stock_status
            where deleted = false and status = any(%s)
            group by status
            order by quantity_kg desc
            """,
            [statuses],
        )
        return {"summary": by_status, "rows": rows}

    def shortage_report(self, *, days: int) -> dict[str, Any]:
        summary = self._execute(
            """
            select
              count(*) as rows,
              coalesce(sum(shortage_qty), 0) as shortage_qty,
              coalesce(sum(allowed_shortage_qty), 0) as allowed_shortage_qty,
              coalesce(sum(deducted_shortage_qty), 0) as deducted_shortage_qty,
              coalesce(sum(deduction_amount), 0) as deduction_amount
            from shortage_entries
            where created_at >= now() - (%s::int * interval '1 day')
            """,
            [days],
        )[0]
        top_rows = self._execute(
            """
            select item_code, item_name, supplier, vehicle_number, transporter,
                   load_qty, unload_qty, shortage_qty, deducted_shortage_qty,
                   deduction_amount, created_at
            from shortage_entries
            where created_at >= now() - (%s::int * interval '1 day')
            order by deduction_amount desc nulls last
            limit 20
            """,
            [days],
        )
        return {"summary": summary, "top_rows": top_rows}

    def contract_summary(self) -> dict[str, Any]:
        status_rows = self._execute(
            """
            select
              status,
              count(*) as rows,
              coalesce(sum(contract_qty), 0) as contract_qty,
              coalesce(sum(contract_total), 0) as contract_total,
              coalesce(sum(load_qty), 0) as load_qty,
              coalesce(sum(unload_qty), 0) as unload_qty,
              coalesce(sum(deduction_amount), 0) as deduction_amount
            from contracts
            where deleted = 0
            group by status
            order by rows desc
            """
        )
        summary = self._execute(
            """
            select
              count(*) as rows,
              coalesce(sum(contract_qty), 0) as contract_qty,
              coalesce(sum(contract_total), 0) as contract_total,
              coalesce(sum(freight_amount), 0) as freight_amount,
              coalesce(sum(brokerage_amount), 0) as brokerage_amount,
              coalesce(sum(deduction_amount), 0) as deduction_amount
            from contracts
            where deleted = 0
            """
        )[0]
        return {"summary": summary, "status_rows": status_rows}

    def license_summary(self) -> dict[str, Any]:
        advance = self._execute(
            """
            select
              count(*) as rows,
              count(*) filter (where status = 'OPEN') as open_rows,
              coalesce(sum(total_import), 0) as total_import,
              coalesce(sum(total_export), 0) as total_export,
              coalesce(sum(to_be_exported), 0) as to_be_exported,
              coalesce(sum(balance), 0) as balance,
              min(export_validity) filter (where status = 'OPEN') as nearest_export_validity
            from advance_license_headers
            """
        )[0]
        dfia = self._execute(
            """
            select
              count(*) as rows,
              count(*) filter (where upper(status) in ('OPEN', 'ACTIVE')) as open_rows,
              coalesce(sum(total_import), 0) as total_import,
              coalesce(sum(total_export), 0) as total_export,
              coalesce(sum(to_be_imported), 0) as to_be_imported,
              coalesce(sum(balance), 0) as balance,
              min(import_validity) filter (where upper(status) in ('OPEN', 'ACTIVE')) as nearest_import_validity
            from dfia_license_header
            """
        )[0]
        return {"advance": advance, "dfia": dfia}
