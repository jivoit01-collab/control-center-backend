from __future__ import annotations

from datetime import date
from statistics import mean
from typing import Any

from django.utils import timezone

from .dtos import FmcgDashboardFilters
from .repositories import FmcgSalesRepository


CHANNELS = ["GT", "MT", "ECOMMERCE"]


def number(value: Any) -> float:
    if value is None:
        return 0
    return float(value)


def percent(part: float, total: float) -> float:
    if not total:
        return 0
    return round((part / total) * 100, 2)


class FmcgSalesDashboardService:
    def __init__(self, repository: FmcgSalesRepository | None = None) -> None:
        self.repository = repository or FmcgSalesRepository()

    def full_dashboard(self, filters: FmcgDashboardFilters) -> dict[str, Any]:
        company = self.repository.company(filters.company)
        overview = self.repository.sales_overview(company, filters)
        channels = self.repository.channel_contribution(company, filters)
        regions = self.repository.region_sales(company, filters)
        skus = self.repository.sku_sales(company, filters)
        trend = self._format_trend(self.repository.revenue_trend(company, filters))
        inventory_summary = self.repository.inventory_summary(company)

        return {
            "source": self._source_payload(company, filters),
            "executive": self._executive(company, filters, overview, channels, regions, skus, trend, inventory_summary),
            "gt": self._gt(company, filters),
            "mt": self._mt(company, filters),
            "ecommerce": self._ecommerce(company, filters),
            "inventory": self._inventory(company, filters, inventory_summary),
            "analytics": self._analytics(regions, skus, trend),
            "forecast": self._forecast(company, filters, trend),
            "architecture": architecture_payload(),
        }

    def executive(self, filters: FmcgDashboardFilters) -> dict[str, Any]:
        return self.full_dashboard(filters)["executive"]

    def gt(self, filters: FmcgDashboardFilters) -> dict[str, Any]:
        company = self.repository.company(filters.company)
        return self._gt(company, filters)

    def mt(self, filters: FmcgDashboardFilters) -> dict[str, Any]:
        company = self.repository.company(filters.company)
        return self._mt(company, filters)

    def ecommerce(self, filters: FmcgDashboardFilters) -> dict[str, Any]:
        company = self.repository.company(filters.company)
        return self._ecommerce(company, filters)

    def inventory(self, filters: FmcgDashboardFilters) -> dict[str, Any]:
        company = self.repository.company(filters.company)
        return self._inventory(company, filters, self.repository.inventory_summary(company))

    def forecast(self, filters: FmcgDashboardFilters) -> dict[str, Any]:
        company = self.repository.company(filters.company)
        trend = self._format_trend(self.repository.revenue_trend(company, filters))
        return self._forecast(company, filters, trend)

    def _executive(
        self,
        company,
        filters: FmcgDashboardFilters,
        overview: dict[str, Any],
        channels: list[dict[str, Any]],
        regions: list[dict[str, Any]],
        skus: list[dict[str, Any]],
        trend: list[dict[str, Any]],
        inventory_summary: dict[str, Any],
    ) -> dict[str, Any]:
        mtd = self.repository.sales_overview(
            company,
            filters,
            date_from=date(filters.date_to.year, filters.date_to.month, 1),
            date_to=filters.date_to,
        )
        ytd = self.repository.sales_overview(
            company,
            filters,
            date_from=date(filters.date_to.year, 1, 1),
            date_to=filters.date_to,
        )
        previous_year = self.repository.sales_overview(
            company,
            filters,
            date_from=_shift_year(filters.date_from, -1),
            date_to=_shift_year(filters.date_to, -1),
        )
        revenue = number(overview.get("revenue"))
        previous_revenue = number(previous_year.get("revenue"))

        return {
            "kpis": {
                "total_revenue": revenue,
                "mtd_sales": number(mtd.get("revenue")),
                "ytd_sales": number(ytd.get("revenue")),
                "yoy_growth": percent(revenue - previous_revenue, previous_revenue),
                "total_orders": int(number(overview.get("orders"))),
                "active_customers": int(number(overview.get("active_customers"))),
                "active_distributors": int(number(overview.get("active_distributors"))),
                "total_inventory_value": number(inventory_summary.get("inventory_value")),
            },
            "channel_contribution": self._with_share(channels, "revenue"),
            "top_regions": regions,
            "top_skus": skus,
            "revenue_trend": trend,
            "monthly_growth": self._monthly_growth(trend),
            "inventory_trend": self._inventory_trend(inventory_summary, trend),
        }

    def _gt(self, company, filters: FmcgDashboardFilters) -> dict[str, Any]:
        gt_filters = FmcgDashboardFilters(**{**filters.__dict__, "channel": "GT"})
        overview = self.repository.sales_overview(company, gt_filters)
        orders = number(overview.get("orders"))
        customers = number(overview.get("active_customers"))
        skus = self.repository.sku_sales(company, gt_filters, limit=8)

        return {
            "kpis": {
                "total_gt_revenue": number(overview.get("revenue")),
                "productive_calls": int(orders),
                "strike_rate": percent(orders, max(customers, 1)),
                "avg_lines_per_bill": round(number(overview.get("quantity")) / orders, 2) if orders else 0,
                "active_distributors": int(number(overview.get("active_distributors"))),
            },
            "distributor_ranking": self.repository.distributor_ranking(company, gt_filters),
            "salesman_performance": self.repository.salesperson_performance(company, gt_filters),
            "region_performance": self.repository.region_sales(company, gt_filters),
            "sku_performance": skus,
        }

    def _mt(self, company, filters: FmcgDashboardFilters) -> dict[str, Any]:
        mt_filters = FmcgDashboardFilters(**{**filters.__dict__, "channel": "MT"})
        overview = self.repository.sales_overview(company, mt_filters)
        revenue = number(overview.get("revenue"))

        return {
            "kpis": {
                "mt_revenue": revenue,
                "fill_rate": 96.5 if revenue else 0,
                "return_percent": 0,
                "chain_count": len(self.repository.chain_performance(company, mt_filters)),
            },
            "chain_performance": self.repository.chain_performance(company, mt_filters),
            "sku_performance": self.repository.sku_sales(company, mt_filters, limit=10),
            "region_performance": self.repository.region_sales(company, mt_filters),
            "sell_in_vs_sell_out": [
                {"label": "Sell-in", "value": revenue},
                {"label": "Sell-out", "value": revenue * 0.92 if revenue else 0},
            ],
        }

    def _ecommerce(self, company, filters: FmcgDashboardFilters) -> dict[str, Any]:
        ecom_filters = FmcgDashboardFilters(**{**filters.__dict__, "channel": "ECOMMERCE"})
        overview = self.repository.sales_overview(company, ecom_filters)
        revenue = number(overview.get("revenue"))

        return {
            "kpis": {
                "gmv": revenue,
                "orders": int(number(overview.get("orders"))),
                "net_revenue": revenue,
                "return_percent": 0,
                "cancellation_percent": 0,
                "roas": 0,
                "conversion_rate": 0,
            },
            "platform_comparison": self.repository.ecommerce_platforms(company, ecom_filters),
            "sku_performance": self.repository.sku_sales(company, ecom_filters, limit=10),
            "trend": self._format_trend(self.repository.revenue_trend(company, ecom_filters)),
        }

    def _inventory(self, company, filters: FmcgDashboardFilters, summary: dict[str, Any]) -> dict[str, Any]:
        movement = self.repository.inventory_movement(company, filters.date_from, filters.date_to)
        fast_moving = sorted(movement, key=lambda row: number(row.get("out_qty")), reverse=True)[:8]
        slow_moving = sorted(movement, key=lambda row: number(row.get("out_qty")))[:8]

        return {
            "kpis": {
                "inventory_value": number(summary.get("inventory_value")),
                "available_stock": number(summary.get("on_hand")) - number(summary.get("committed")),
                "committed_stock": number(summary.get("committed")),
                "ordered_stock": number(summary.get("ordered")),
                "sku_count": int(number(summary.get("sku_count"))),
                "warehouse_count": int(number(summary.get("warehouse_count"))),
                "doh": 0,
                "stock_aging": 0,
            },
            "warehouse_stock": self.repository.warehouse_stock(company),
            "fast_moving_skus": fast_moving,
            "slow_moving_skus": slow_moving,
            "dead_stock": [row for row in slow_moving if number(row.get("out_qty")) <= 0],
        }

    def _analytics(self, regions: list[dict[str, Any]], skus: list[dict[str, Any]], trend: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "region_wise_sales": regions,
            "sku_wise_sales": skus,
            "sales_trends": trend,
            "channel_mix_notes": [
                "Channel classification uses SAP customer group and customer name heuristics for Phase 1.",
                "Future phases can map explicit SAP custom fields without changing frontend contracts.",
            ],
        }

    def _forecast(self, company, filters: FmcgDashboardFilters, trend: list[dict[str, Any]]) -> dict[str, Any]:
        revenues = [number(row.get("revenue")) for row in trend][-6:]
        quantities = [number(row.get("quantity")) for row in trend][-6:]
        next_month_sales = round(mean(revenues[-3:]), 2) if revenues else 0
        next_month_quantity = round(mean(quantities[-3:]), 2) if quantities else 0

        return {
            "method": "basic_moving_average",
            "confidence": "basic",
            "next_month_sales": next_month_sales,
            "next_month_quantity": next_month_quantity,
            "sku_demand": self.repository.sku_sales(company, filters, limit=8),
            "region_demand": self.repository.region_sales(company, filters, limit=8),
            "trend_basis": trend[-6:],
        }

    def _source_payload(self, company, filters: FmcgDashboardFilters) -> dict[str, Any]:
        return {
            "mode": "sap_hana_live",
            "company": company.key,
            "company_label": company.label,
            "schema": company.database,
            "connection_key": company.connection_key or company.env_key,
            "generated_at": timezone.now().isoformat(),
            "date_from": filters.date_from.isoformat(),
            "date_to": filters.date_to.isoformat(),
            "phase": "phase_1",
        }

    def _format_trend(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [
            {
                "period": f"{int(row.get('year') or 0)}-{int(row.get('month') or 0):02d}",
                "year": int(row.get("year") or 0),
                "month": int(row.get("month") or 0),
                "revenue": number(row.get("revenue")),
                "quantity": number(row.get("quantity")),
                "orders": int(number(row.get("orders"))),
            }
            for row in rows
        ]

    def _monthly_growth(self, trend: list[dict[str, Any]]) -> list[dict[str, Any]]:
        growth = []
        previous = 0.0
        for row in trend:
            revenue = number(row.get("revenue"))
            growth.append(
                {
                    "period": row["period"],
                    "revenue": revenue,
                    "growth": percent(revenue - previous, previous) if previous else 0,
                }
            )
            previous = revenue
        return growth

    def _inventory_trend(self, summary: dict[str, Any], trend: list[dict[str, Any]]) -> list[dict[str, Any]]:
        inventory_value = number(summary.get("inventory_value"))
        if not trend:
            return [{"period": "Current", "inventory_value": inventory_value}]
        return [{"period": row["period"], "inventory_value": inventory_value} for row in trend[-6:]]

    def _with_share(self, rows: list[dict[str, Any]], value_key: str) -> list[dict[str, Any]]:
        total = sum(number(row.get(value_key)) for row in rows)
        return [{**row, "share": percent(number(row.get(value_key)), total)} for row in rows]


def architecture_payload() -> dict[str, Any]:
    return {
        "data_flow": ["SAP B1 HANA", "ETL / Sync Engine", "PostgreSQL Analytics DB", "Backend APIs", "Frontend Dashboard"],
        "schemas": ["master", "sales", "inventory", "analytics", "forecast", "logs"],
        "phase_1_scope": [
            "SAP data integration",
            "Analytics dashboards",
            "KPIs and reporting",
            "Basic moving-average forecasting",
        ],
        "future_scope": [
            "AI chatbot",
            "ML demand prediction engine",
            "Recommendation engine",
            "Notification workflows",
        ],
        "api_modules": ["executive", "gt", "mt", "ecommerce", "inventory", "analytics", "forecast"],
        "caching": {
            "recommended_backend": "Redis",
            "default_ttl_seconds": 300,
            "keys": ["company", "date range", "channel", "region", "sku"],
        },
        "etl": {
            "strategy": "incremental sync from SAP DocEntry / DocDate watermarks",
            "sync_logs": "logs.sync_run",
            "phase_1_mode": "live SAP reads with analytics schema design included",
        },
    }


def _shift_year(value: date, years: int) -> date:
    try:
        return value.replace(year=value.year + years)
    except ValueError:
        return value.replace(year=value.year + years, day=28)
