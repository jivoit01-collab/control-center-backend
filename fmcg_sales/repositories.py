from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from django.conf import settings

from database_connections.services.query_service import DatabaseQueryService
from inventory.sap_config import SapCompany, get_sap_config


def _json_value(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, list):
        return [_json_value(item) for item in value]
    if isinstance(value, dict):
        return {key: _json_value(item) for key, item in value.items()}
    return value


def _q(identifier: str) -> str:
    return f'"{identifier.replace(chr(34), chr(34) + chr(34))}"'


def _table(schema: str, name: str) -> str:
    return f"{_q(schema)}.{_q(name)}"


class FmcgSalesRepository:
    """SAP B1 HANA read repository for Phase 1 FMCG analytics."""

    def __init__(self, query_service: DatabaseQueryService | None = None) -> None:
        self.query_service = query_service or DatabaseQueryService()
        self.config = get_sap_config()

    def company(self, company_key: str | None) -> SapCompany:
        if self.config.companies:
            return self.config.company_for_key(company_key)

        connection_key = getattr(settings, "FMCG_SALES_CONNECTION_KEY", "")
        schema = getattr(settings, "FMCG_SALES_SCHEMA", "") or getattr(
            settings,
            "REALISE_DASHBOARD_SCHEMA",
            "",
        )
        if not connection_key or not schema:
            raise LookupError("No SAP HANA company is configured for FMCG sales analytics.")

        return SapCompany(
            key=schema.lower(),
            env_key=connection_key,
            label=schema,
            database=schema,
            connection_key=connection_key,
        )

    def sales_overview(self, company: SapCompany, filters, *, date_from: date | None = None, date_to: date | None = None) -> dict[str, Any]:
        row = self._one(
            company,
            f"""
            select
              coalesce(sum(line."LineTotal"), 0) as "revenue",
              coalesce(sum(line."Quantity"), 0) as "quantity",
              count(distinct inv."DocEntry") as "orders",
              count(distinct inv."CardCode") as "active_customers",
              count(distinct case when {self._channel_expr()} = 'GT' then inv."CardCode" end) as "active_distributors"
            {self._sales_from(company.database)}
            {self._sales_where(filters, date_from=date_from, date_to=date_to)}
            """,
            self._sales_params(filters, date_from=date_from, date_to=date_to),
        )
        return _json_value(row)

    def channel_contribution(self, company: SapCompany, filters) -> list[dict[str, Any]]:
        rows = self._execute(
            company,
            f"""
            select
              {self._channel_expr()} as "channel",
              coalesce(sum(line."LineTotal"), 0) as "revenue",
              coalesce(sum(line."Quantity"), 0) as "quantity",
              count(distinct inv."DocEntry") as "orders"
            {self._sales_from(company.database)}
            {self._sales_where(filters)}
            group by {self._channel_expr()}
            order by "revenue" desc
            """,
            self._sales_params(filters),
        )
        return _json_value(rows)

    def region_sales(self, company: SapCompany, filters, *, limit: int = 12) -> list[dict[str, Any]]:
        rows = self._execute(
            company,
            f"""
            select
              {self._region_expr()} as "region",
              coalesce(sum(line."LineTotal"), 0) as "revenue",
              coalesce(sum(line."Quantity"), 0) as "quantity",
              count(distinct inv."CardCode") as "customers"
            {self._sales_from(company.database)}
            {self._sales_where(filters)}
            group by {self._region_expr()}
            order by "revenue" desc
            limit {int(limit)}
            """,
            self._sales_params(filters),
        )
        return _json_value(rows)

    def sku_sales(self, company: SapCompany, filters, *, limit: int = 12) -> list[dict[str, Any]]:
        rows = self._execute(
            company,
            f"""
            select
              coalesce(line."ItemCode", 'UNASSIGNED') as "sku",
              coalesce(max(item."ItemName"), max(coalesce(line."ItemCode", 'Unassigned SKU'))) as "sku_name",
              coalesce(max(item_group."ItmsGrpNam"), 'Unassigned') as "category",
              coalesce(sum(line."LineTotal"), 0) as "revenue",
              coalesce(sum(line."Quantity"), 0) as "quantity"
            {self._sales_from(company.database)}
            {self._sales_where(filters)}
            group by coalesce(line."ItemCode", 'UNASSIGNED')
            order by "revenue" desc
            limit {int(limit)}
            """,
            self._sales_params(filters),
        )
        return _json_value(rows)

    def revenue_trend(self, company: SapCompany, filters, *, months: int = 12) -> list[dict[str, Any]]:
        rows = self._execute(
            company,
            f"""
            select
              year(inv."DocDate") as "year",
              month(inv."DocDate") as "month",
              coalesce(sum(line."LineTotal"), 0) as "revenue",
              coalesce(sum(line."Quantity"), 0) as "quantity",
              count(distinct inv."DocEntry") as "orders"
            {self._sales_from(company.database)}
            {self._sales_where(filters)}
            group by year(inv."DocDate"), month(inv."DocDate")
            order by "year", "month"
            limit {int(months)}
            """,
            self._sales_params(filters),
        )
        return _json_value(rows)

    def distributor_ranking(self, company: SapCompany, filters, *, limit: int = 10) -> list[dict[str, Any]]:
        rows = self._execute(
            company,
            f"""
            select
              inv."CardCode" as "customer_code",
              coalesce(max(customer."CardName"), inv."CardCode") as "customer_name",
              {self._region_expr()} as "region",
              coalesce(sum(line."LineTotal"), 0) as "revenue",
              count(distinct inv."DocEntry") as "orders"
            {self._sales_from(company.database)}
            {self._sales_where(filters, forced_channel="GT")}
            group by inv."CardCode", {self._region_expr()}
            order by "revenue" desc
            limit {int(limit)}
            """,
            self._sales_params(filters, forced_channel="GT"),
        )
        return _json_value(rows)

    def salesperson_performance(self, company: SapCompany, filters, *, limit: int = 10) -> list[dict[str, Any]]:
        rows = self._execute(
            company,
            f"""
            select
              coalesce(max(salesperson."SlpName"), 'Unassigned') as "salesperson",
              coalesce(sum(line."LineTotal"), 0) as "revenue",
              count(distinct inv."CardCode") as "customers",
              count(distinct inv."DocEntry") as "orders"
            {self._sales_from(company.database)}
            {self._sales_where(filters)}
            group by inv."SlpCode"
            order by "revenue" desc
            limit {int(limit)}
            """,
            self._sales_params(filters),
        )
        return _json_value(rows)

    def chain_performance(self, company: SapCompany, filters, *, limit: int = 10) -> list[dict[str, Any]]:
        rows = self._execute(
            company,
            f"""
            select
              coalesce(max(bp_group."GroupName"), 'Modern Trade') as "chain",
              coalesce(sum(line."LineTotal"), 0) as "revenue",
              count(distinct inv."DocEntry") as "orders",
              count(distinct inv."CardCode") as "customers"
            {self._sales_from(company.database)}
            {self._sales_where(filters, forced_channel="MT")}
            group by customer."GroupCode"
            order by "revenue" desc
            limit {int(limit)}
            """,
            self._sales_params(filters, forced_channel="MT"),
        )
        return _json_value(rows)

    def ecommerce_platforms(self, company: SapCompany, filters) -> list[dict[str, Any]]:
        rows = self._execute(
            company,
            f"""
            select
              {self._platform_expr()} as "platform",
              coalesce(sum(line."LineTotal"), 0) as "gmv",
              count(distinct inv."DocEntry") as "orders",
              count(distinct line."ItemCode") as "sku_count"
            {self._sales_from(company.database)}
            {self._sales_where(filters, forced_channel="ECOMMERCE")}
            group by {self._platform_expr()}
            order by "gmv" desc
            """,
            self._sales_params(filters, forced_channel="ECOMMERCE"),
        )
        return _json_value(rows)

    def inventory_summary(self, company: SapCompany) -> dict[str, Any]:
        row = self._one(
            company,
            f"""
            select
              count(distinct stock."ItemCode") as "sku_count",
              count(distinct stock."WhsCode") as "warehouse_count",
              coalesce(sum(stock."OnHand"), 0) as "on_hand",
              coalesce(sum(stock."IsCommited"), 0) as "committed",
              coalesce(sum(stock."OnOrder"), 0) as "ordered",
              coalesce(sum(stock."StockValue"), 0) as "inventory_value"
            from {_table(company.database, "OITW")} stock
            """,
            [],
        )
        return _json_value(row)

    def warehouse_stock(self, company: SapCompany, *, limit: int = 10) -> list[dict[str, Any]]:
        rows = self._execute(
            company,
            f"""
            select
              stock."WhsCode" as "warehouse_code",
              coalesce(max(warehouse."WhsName"), stock."WhsCode") as "warehouse_name",
              coalesce(sum(stock."OnHand"), 0) as "on_hand",
              coalesce(sum(stock."IsCommited"), 0) as "committed",
              coalesce(sum(stock."StockValue"), 0) as "inventory_value",
              count(distinct stock."ItemCode") as "sku_count"
            from {_table(company.database, "OITW")} stock
            left join {_table(company.database, "OWHS")} warehouse on warehouse."WhsCode" = stock."WhsCode"
            group by stock."WhsCode"
            order by "inventory_value" desc
            limit {int(limit)}
            """,
            [],
        )
        return _json_value(rows)

    def inventory_movement(self, company: SapCompany, date_from: date, date_to: date, *, limit: int = 12) -> list[dict[str, Any]]:
        rows = self._execute(
            company,
            f"""
            select
              coalesce(movement."ItemCode", 'UNASSIGNED') as "sku",
              coalesce(max(item."ItemName"), max(coalesce(movement."ItemCode", 'Unassigned SKU'))) as "sku_name",
              coalesce(sum(movement."OutQty"), 0) as "out_qty",
              coalesce(sum(movement."InQty"), 0) as "in_qty"
            from {_table(company.database, "OINM")} movement
            left join {_table(company.database, "OITM")} item on item."ItemCode" = movement."ItemCode"
            where movement."DocDate" between ? and ?
            group by coalesce(movement."ItemCode", 'UNASSIGNED')
            order by "out_qty" desc
            limit {int(limit)}
            """,
            [date_from, date_to],
        )
        return _json_value(rows)

    def _execute(self, company: SapCompany, sql: str, params: list[Any]) -> list[dict[str, Any]]:
        connection_key = company.connection_key or company.env_key
        return self.query_service.execute(connection_key, sql, params)

    def _one(self, company: SapCompany, sql: str, params: list[Any]) -> dict[str, Any]:
        rows = self._execute(company, sql, params)
        return rows[0] if rows else {}

    def _sales_from(self, schema: str) -> str:
        return f"""
            from {_table(schema, "OINV")} inv
            join {_table(schema, "INV1")} line on line."DocEntry" = inv."DocEntry"
            left join {_table(schema, "OCRD")} customer on customer."CardCode" = inv."CardCode"
            left join {_table(schema, "OCRG")} bp_group on bp_group."GroupCode" = customer."GroupCode"
            left join {_table(schema, "OITM")} item on item."ItemCode" = line."ItemCode"
            left join {_table(schema, "OITB")} item_group on item_group."ItmsGrpCod" = item."ItmsGrpCod"
            left join {_table(schema, "OSLP")} salesperson on salesperson."SlpCode" = inv."SlpCode"
        """

    def _sales_where(self, filters, *, date_from: date | None = None, date_to: date | None = None, forced_channel: str | None = None) -> str:
        where = ['coalesce(inv."CANCELED", \'N\') = \'N\'', 'inv."DocDate" between ? and ?']
        channel = forced_channel or filters.channel
        if channel:
            where.append(f"{self._channel_expr()} = ?")
        if filters.region:
            where.append(f"upper({self._region_expr()}) = ?")
        if filters.sku:
            where.append('upper(line."ItemCode") = ?')
        return "where " + " and ".join(where)

    def _sales_params(self, filters, *, date_from: date | None = None, date_to: date | None = None, forced_channel: str | None = None) -> list[Any]:
        params: list[Any] = [date_from or filters.date_from, date_to or filters.date_to]
        channel = forced_channel or filters.channel
        if channel:
            params.append(channel.upper())
        if filters.region:
            params.append(filters.region.upper())
        if filters.sku:
            params.append(filters.sku.upper())
        return params

    def _channel_expr(self) -> str:
        group_name = 'upper(coalesce(bp_group."GroupName", \'\'))'
        card_name = 'upper(coalesce(customer."CardName", \'\'))'
        return f"""
          case
            when {group_name} like '%ECOM%' or {group_name} like '%ONLINE%' or {card_name} like '%AMAZON%'
              or {card_name} like '%FLIPKART%' or {card_name} like '%BLINKIT%' or {card_name} like '%ZEPTO%'
              or {card_name} like '%BIGBASKET%' or {card_name} like '%INSTAMART%' then 'ECOMMERCE'
            when {group_name} like '%MODERN%' or {group_name} like '%MT%' or {group_name} like '%CHAIN%'
              or {card_name} like '%RELIANCE%' or {card_name} like '%DMART%' then 'MT'
            else 'GT'
          end
        """

    def _platform_expr(self) -> str:
        card_name = 'upper(coalesce(customer."CardName", \'\'))'
        return f"""
          case
            when {card_name} like '%AMAZON%' then 'Amazon'
            when {card_name} like '%FLIPKART%' then 'Flipkart'
            when {card_name} like '%BLINKIT%' then 'Blinkit'
            when {card_name} like '%ZEPTO%' then 'Zepto'
            when {card_name} like '%INSTAMART%' or {card_name} like '%SWIGGY%' then 'Swiggy Instamart'
            when {card_name} like '%BIGBASKET%' then 'BigBasket'
            else 'Other Ecommerce'
          end
        """

    def _region_expr(self) -> str:
        return 'coalesce(nullif(customer."City", \'\'), \'Unassigned\')'
