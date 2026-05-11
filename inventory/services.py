from __future__ import annotations

from datetime import date
from math import ceil
from typing import Any

from .hana import HanaClient, table
from .sap_config import SapCompany, get_sap_config
from .service_layer import ServiceLayerClient


class InventoryService:
    def __init__(self) -> None:
        self.config = get_sap_config()
        self.hana = HanaClient()

    def companies(self) -> list[dict[str, Any]]:
        return [
            {
                "key": company.key,
                "label": company.label,
                "database": company.database,
                "env_key": company.env_key,
            }
            for company in self.config.companies
        ]

    def sap_health(self) -> dict[str, Any]:
        hana_status = "ok"
        hana_error = None

        try:
            self.hana.scalar("SELECT 1 FROM DUMMY")
        except Exception as exc:  # pragma: no cover - useful in live setup
            hana_status = "error"
            hana_error = str(exc)

        return {
            "hana": {"status": hana_status, "error": hana_error},
            "service_layer_companies": ServiceLayerClient().health(),
        }

    def dashboard(self, company_key: str | None = None) -> dict[str, Any]:
        companies = self._selected_companies(company_key)
        summaries = [self._company_summary(company) for company in companies]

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

        warehouses: list[dict[str, Any]] = []
        for company in companies:
            warehouses.extend(self.warehouses(company.key, limit=10)["results"])

        return {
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
        company = self.config.company_for_key(company_key)
        page, page_size, offset = self._pagination(page, page_size)
        schema = company.database

        stock_where = ""
        stock_params: list[Any] = []
        if warehouse:
            stock_where = 'WHERE "WhsCode" = ?'
            stock_params.append(warehouse)

        stock_subquery = f"""
            SELECT
                "ItemCode",
                COUNT(*) AS "warehouse_count",
                SUM("OnHand") AS "on_hand",
                SUM("IsCommited") AS "committed",
                SUM("OnOrder") AS "ordered",
                SUM("StockValue") AS "inventory_value",
                MAX("MinStock") AS "min_stock"
            FROM {table(schema, "OITW")}
            {stock_where}
            GROUP BY "ItemCode"
        """

        where = ['i."InvntItem" = ?']
        params: list[Any] = ["Y", *stock_params]

        if warehouse:
            where.append('s."warehouse_count" IS NOT NULL')

        if item_group:
            where.append('i."ItmsGrpCod" = ?')
            params.append(item_group)

        if search:
            term = f"%{search.upper()}%"
            where.append('(UPPER(i."ItemCode") LIKE ? OR UPPER(i."ItemName") LIKE ?)')
            params.extend([term, term])

        status = (stock_status or "").lower().strip()
        if status == "out_of_stock":
            where.append('COALESCE(s."on_hand", 0) <= 0')
        elif status == "negative":
            where.append('COALESCE(s."on_hand", 0) < 0')
        elif status == "low_stock":
            where.append(
                'COALESCE(s."on_hand", 0) > 0 AND COALESCE(s."min_stock", 0) > 0 '
                'AND COALESCE(s."on_hand", 0) <= COALESCE(s."min_stock", 0)'
            )
        elif status == "healthy":
            where.append(
                'COALESCE(s."on_hand", 0) > 0 AND '
                '(COALESCE(s."min_stock", 0) = 0 OR COALESCE(s."on_hand", 0) > COALESCE(s."min_stock", 0))'
            )

        where_sql = " AND ".join(where)
        from_sql = f"""
            FROM {table(schema, "OITM")} i
            LEFT JOIN {table(schema, "OITB")} g ON g."ItmsGrpCod" = i."ItmsGrpCod"
            LEFT JOIN ({stock_subquery}) s ON s."ItemCode" = i."ItemCode"
            WHERE {where_sql}
        """

        total = int(
            self.hana.scalar(
                f'SELECT COUNT(*) AS "total" {from_sql}',
                params,
            )
            or 0
        )

        rows = self.hana.fetch_all(
            f"""
            SELECT
                i."ItemCode" AS "item_code",
                i."ItemName" AS "item_name",
                i."ItmsGrpCod" AS "item_group_code",
                g."ItmsGrpNam" AS "item_group_name",
                i."CodeBars" AS "barcode",
                i."DfltWH" AS "default_warehouse",
                i."CardCode" AS "supplier_code",
                i."validFor" AS "valid_for",
                i."frozenFor" AS "frozen_for",
                i."MinLevel" AS "min_level",
                i."AvgPrice" AS "avg_price",
                i."LastPurPrc" AS "last_purchase_price",
                i."LastPurDat" AS "last_purchase_date",
                COALESCE(s."warehouse_count", 0) AS "warehouse_count",
                COALESCE(s."on_hand", 0) AS "on_hand",
                COALESCE(s."committed", 0) AS "committed",
                COALESCE(s."ordered", 0) AS "ordered",
                COALESCE(s."inventory_value", 0) AS "inventory_value",
                COALESCE(s."min_stock", 0) AS "min_stock"
            {from_sql}
            ORDER BY i."ItemCode"
            LIMIT {page_size} OFFSET {offset}
            """,
            params,
        )

        return {
            "company": self._company_payload(company),
            "page": page,
            "page_size": page_size,
            "total": total,
            "page_count": ceil(total / page_size) if page_size else 0,
            "results": [self._with_stock_status(row) for row in rows],
        }

    def item_detail(self, company_key: str, item_code: str) -> dict[str, Any]:
        company = self.config.company_for_key(company_key)
        schema = company.database
        row = self.hana.fetch_one(
            f"""
            SELECT
                i."ItemCode" AS "item_code",
                i."ItemName" AS "item_name",
                i."FrgnName" AS "foreign_name",
                i."ItmsGrpCod" AS "item_group_code",
                g."ItmsGrpNam" AS "item_group_name",
                i."CodeBars" AS "barcode",
                i."DfltWH" AS "default_warehouse",
                i."CardCode" AS "supplier_code",
                i."PrchseItem" AS "purchase_item",
                i."SellItem" AS "sales_item",
                i."InvntItem" AS "inventory_item",
                i."validFor" AS "valid_for",
                i."frozenFor" AS "frozen_for",
                i."MinLevel" AS "min_level",
                i."MaxLevel" AS "max_level",
                i."AvgPrice" AS "avg_price",
                i."StockValue" AS "stock_value",
                i."LastPurPrc" AS "last_purchase_price",
                i."LastPurDat" AS "last_purchase_date",
                i."UserText" AS "notes"
            FROM {table(schema, "OITM")} i
            LEFT JOIN {table(schema, "OITB")} g ON g."ItmsGrpCod" = i."ItmsGrpCod"
            WHERE i."ItemCode" = ?
            """,
            [item_code],
        )

        if not row:
            raise LookupError(f"Item '{item_code}' was not found in {company.label}.")

        stock = self.hana.fetch_one(
            f"""
            SELECT
                COUNT(*) AS "warehouse_count",
                SUM("OnHand") AS "on_hand",
                SUM("IsCommited") AS "committed",
                SUM("OnOrder") AS "ordered",
                SUM("StockValue") AS "inventory_value",
                MAX("MinStock") AS "min_stock"
            FROM {table(schema, "OITW")}
            WHERE "ItemCode" = ?
            """,
            [item_code],
        ) or {}

        row.update(stock)
        return {
            "company": self._company_payload(company),
            "item": self._with_stock_status(row),
            "source_reference": {
                "system": "SAP_B1_HANA",
                "company_db": company.database,
                "table": "OITM",
                "key": item_code,
            },
        }

    def item_warehouses(self, company_key: str, item_code: str) -> dict[str, Any]:
        company = self.config.company_for_key(company_key)
        schema = company.database
        rows = self.hana.fetch_all(
            f"""
            SELECT
                s."WhsCode" AS "warehouse_code",
                w."WhsName" AS "warehouse_name",
                w."City" AS "city",
                w."State" AS "state",
                w."Inactive" AS "inactive",
                s."OnHand" AS "on_hand",
                s."IsCommited" AS "committed",
                s."OnOrder" AS "ordered",
                s."MinStock" AS "min_stock",
                s."MaxStock" AS "max_stock",
                s."MinOrder" AS "min_order",
                s."AvgPrice" AS "avg_price",
                s."StockValue" AS "inventory_value",
                s."Locked" AS "locked"
            FROM {table(schema, "OITW")} s
            LEFT JOIN {table(schema, "OWHS")} w ON w."WhsCode" = s."WhsCode"
            WHERE s."ItemCode" = ?
            ORDER BY ABS(s."StockValue") DESC, s."WhsCode"
            """,
            [item_code],
        )
        return {"company": self._company_payload(company), "results": [self._with_stock_status(row) for row in rows]}

    def item_batches(self, company_key: str, item_code: str) -> dict[str, Any]:
        company = self.config.company_for_key(company_key)
        schema = company.database
        rows = self.hana.fetch_all(
            f"""
            SELECT
                b."ItemCode" AS "item_code",
                b."itemName" AS "item_name",
                b."SysNumber" AS "system_number",
                b."DistNumber" AS "batch_number",
                b."MnfDate" AS "manufacturing_date",
                b."ExpDate" AS "expiry_date",
                b."InDate" AS "admission_date",
                b."Status" AS "status",
                b."Quantity" AS "batch_quantity",
                b."Balance" AS "batch_balance",
                q."WhsCode" AS "warehouse_code",
                w."WhsName" AS "warehouse_name",
                COALESCE(q."Quantity", 0) AS "warehouse_quantity",
                COALESCE(q."CommitQty", 0) AS "committed_quantity"
            FROM {table(schema, "OBTN")} b
            LEFT JOIN {table(schema, "OBTQ")} q
                ON q."ItemCode" = b."ItemCode" AND q."SysNumber" = b."SysNumber"
            LEFT JOIN {table(schema, "OWHS")} w ON w."WhsCode" = q."WhsCode"
            WHERE b."ItemCode" = ?
            ORDER BY b."ExpDate" NULLS LAST, b."DistNumber", q."WhsCode"
            """,
            [item_code],
        )
        return {"company": self._company_payload(company), "results": rows}

    def warehouses(self, company_key: str | None, limit: int | None = None) -> dict[str, Any]:
        company = self.config.company_for_key(company_key)
        schema = company.database
        limit_sql = f"LIMIT {int(limit)}" if limit else ""
        rows = self.hana.fetch_all(
            f"""
            SELECT
                w."WhsCode" AS "warehouse_code",
                w."WhsName" AS "warehouse_name",
                w."City" AS "city",
                w."State" AS "state",
                w."Country" AS "country",
                w."Inactive" AS "inactive",
                COUNT(s."ItemCode") AS "stock_rows",
                COUNT(CASE WHEN s."OnHand" <> 0 THEN 1 END) AS "sku_count",
                SUM(COALESCE(s."OnHand", 0)) AS "on_hand",
                SUM(COALESCE(s."IsCommited", 0)) AS "committed",
                SUM(COALESCE(s."OnOrder", 0)) AS "ordered",
                SUM(COALESCE(s."StockValue", 0)) AS "inventory_value",
                SUM(CASE WHEN COALESCE(s."OnHand", 0) <= 0 THEN 1 ELSE 0 END) AS "out_of_stock_rows",
                SUM(CASE WHEN COALESCE(s."MinStock", 0) > 0 AND COALESCE(s."OnHand", 0) <= COALESCE(s."MinStock", 0) THEN 1 ELSE 0 END) AS "low_stock_rows"
            FROM {table(schema, "OWHS")} w
            LEFT JOIN {table(schema, "OITW")} s ON s."WhsCode" = w."WhsCode"
            GROUP BY w."WhsCode", w."WhsName", w."City", w."State", w."Country", w."Inactive"
            ORDER BY "inventory_value" DESC
            {limit_sql}
            """
        )
        for row in rows:
            row["company"] = company.key
            row["company_label"] = company.label
        return {"company": self._company_payload(company), "results": rows}

    def warehouse_stock(
        self,
        company_key: str,
        warehouse_code: str,
        search: str | None,
        page: int,
        page_size: int,
    ) -> dict[str, Any]:
        company = self.config.company_for_key(company_key)
        page, page_size, offset = self._pagination(page, page_size)
        schema = company.database
        where = ['s."WhsCode" = ?']
        params: list[Any] = [warehouse_code]

        if search:
            term = f"%{search.upper()}%"
            where.append('(UPPER(s."ItemCode") LIKE ? OR UPPER(i."ItemName") LIKE ?)')
            params.extend([term, term])

        where_sql = " AND ".join(where)
        from_sql = f"""
            FROM {table(schema, "OITW")} s
            LEFT JOIN {table(schema, "OITM")} i ON i."ItemCode" = s."ItemCode"
            LEFT JOIN {table(schema, "OITB")} g ON g."ItmsGrpCod" = i."ItmsGrpCod"
            WHERE {where_sql}
        """
        total = int(self.hana.scalar(f'SELECT COUNT(*) AS "total" {from_sql}', params) or 0)
        rows = self.hana.fetch_all(
            f"""
            SELECT
                s."ItemCode" AS "item_code",
                i."ItemName" AS "item_name",
                g."ItmsGrpNam" AS "item_group_name",
                s."WhsCode" AS "warehouse_code",
                s."OnHand" AS "on_hand",
                s."IsCommited" AS "committed",
                s."OnOrder" AS "ordered",
                s."MinStock" AS "min_stock",
                s."MaxStock" AS "max_stock",
                s."AvgPrice" AS "avg_price",
                s."StockValue" AS "inventory_value",
                s."Locked" AS "locked"
            {from_sql}
            ORDER BY ABS(s."StockValue") DESC, s."ItemCode"
            LIMIT {page_size} OFFSET {offset}
            """,
            params,
        )
        return {
            "company": self._company_payload(company),
            "warehouse_code": warehouse_code,
            "page": page,
            "page_size": page_size,
            "total": total,
            "page_count": ceil(total / page_size) if page_size else 0,
            "results": [self._with_stock_status(row) for row in rows],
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
        company = self.config.company_for_key(company_key)
        page, page_size, offset = self._pagination(page, page_size)
        schema = company.database

        queries: list[str] = []
        params: list[Any] = []

        def common_filters(
            alias: str,
            line_alias: str,
            include_transfer_warehouse: bool = False,
        ) -> tuple[str, list[Any]]:
            filters = []
            filter_params: list[Any] = []
            if item_code:
                filters.append(f'{line_alias}."ItemCode" = ?')
                filter_params.append(item_code)
            if warehouse_code:
                if include_transfer_warehouse:
                    filters.append(f'({line_alias}."WhsCode" = ? OR {line_alias}."FromWhsCod" = ?)')
                    filter_params.extend([warehouse_code, warehouse_code])
                else:
                    filters.append(f'{line_alias}."WhsCode" = ?')
                    filter_params.append(warehouse_code)
            if date_from:
                filters.append(f'{alias}."DocDate" >= ?')
                filter_params.append(date_from)
            if date_to:
                filters.append(f'{alias}."DocDate" <= ?')
                filter_params.append(date_to)
            sql = (" AND " + " AND ".join(filters)) if filters else ""
            return sql, filter_params

        wanted = (movement_type or "").lower().strip()

        if wanted in {"", "goods_receipt", "receipt"}:
            filter_sql, filter_params = common_filters("h", "l")
            queries.append(
                f"""
                SELECT
                    'goods_receipt' AS "movement_type",
                    h."DocEntry" AS "doc_entry",
                    h."DocNum" AS "doc_num",
                    h."DocDate" AS "doc_date",
                    h."DocStatus" AS "doc_status",
                    h."CardCode" AS "card_code",
                    h."CardName" AS "card_name",
                    h."TransId" AS "journal_trans_id",
                    h."Comments" AS "comments",
                    l."LineNum" AS "line_num",
                    l."ItemCode" AS "item_code",
                    l."Dscription" AS "item_name",
                    l."WhsCode" AS "warehouse_code",
                    NULL AS "from_warehouse_code",
                    l."WhsCode" AS "to_warehouse_code",
                    l."Quantity" AS "quantity_in",
                    0 AS "quantity_out",
                    l."Price" AS "unit_price",
                    l."LineTotal" AS "line_total"
                FROM {table(schema, "OIGN")} h
                JOIN {table(schema, "IGN1")} l ON l."DocEntry" = h."DocEntry"
                WHERE COALESCE(h."CANCELED", 'N') = 'N'
                {filter_sql}
                """
            )
            params.extend(filter_params)

        if wanted in {"", "goods_issue", "issue"}:
            filter_sql, filter_params = common_filters("h", "l")
            queries.append(
                f"""
                SELECT
                    'goods_issue' AS "movement_type",
                    h."DocEntry" AS "doc_entry",
                    h."DocNum" AS "doc_num",
                    h."DocDate" AS "doc_date",
                    h."DocStatus" AS "doc_status",
                    h."CardCode" AS "card_code",
                    h."CardName" AS "card_name",
                    h."TransId" AS "journal_trans_id",
                    h."Comments" AS "comments",
                    l."LineNum" AS "line_num",
                    l."ItemCode" AS "item_code",
                    l."Dscription" AS "item_name",
                    l."WhsCode" AS "warehouse_code",
                    l."WhsCode" AS "from_warehouse_code",
                    NULL AS "to_warehouse_code",
                    0 AS "quantity_in",
                    l."Quantity" AS "quantity_out",
                    l."Price" AS "unit_price",
                    l."LineTotal" AS "line_total"
                FROM {table(schema, "OIGE")} h
                JOIN {table(schema, "IGE1")} l ON l."DocEntry" = h."DocEntry"
                WHERE COALESCE(h."CANCELED", 'N') = 'N'
                {filter_sql}
                """
            )
            params.extend(filter_params)

        if wanted in {"", "stock_transfer", "transfer"}:
            filter_sql, filter_params = common_filters("h", "l", include_transfer_warehouse=True)
            queries.append(
                f"""
                SELECT
                    'stock_transfer' AS "movement_type",
                    h."DocEntry" AS "doc_entry",
                    h."DocNum" AS "doc_num",
                    h."DocDate" AS "doc_date",
                    h."DocStatus" AS "doc_status",
                    h."CardCode" AS "card_code",
                    h."CardName" AS "card_name",
                    h."TransId" AS "journal_trans_id",
                    h."Comments" AS "comments",
                    l."LineNum" AS "line_num",
                    l."ItemCode" AS "item_code",
                    l."Dscription" AS "item_name",
                    l."WhsCode" AS "warehouse_code",
                    COALESCE(l."FromWhsCod", h."Filler") AS "from_warehouse_code",
                    COALESCE(l."WhsCode", h."ToWhsCode") AS "to_warehouse_code",
                    CASE WHEN ? IS NULL OR l."WhsCode" = ? THEN l."Quantity" ELSE 0 END AS "quantity_in",
                    CASE WHEN ? IS NOT NULL AND COALESCE(l."FromWhsCod", h."Filler") = ? THEN l."Quantity" ELSE 0 END AS "quantity_out",
                    l."Price" AS "unit_price",
                    l."LineTotal" AS "line_total"
                FROM {table(schema, "OWTR")} h
                JOIN {table(schema, "WTR1")} l ON l."DocEntry" = h."DocEntry"
                WHERE COALESCE(h."CANCELED", 'N') = 'N'
                {filter_sql}
                """
            )
            params.extend([warehouse_code, warehouse_code, warehouse_code, warehouse_code])
            params.extend(filter_params)

        if not queries:
            return {
                "company": self._company_payload(company),
                "page": page,
                "page_size": page_size,
                "total": 0,
                "page_count": 0,
                "results": [],
            }

        union_sql = " UNION ALL ".join(queries)
        count = int(self.hana.scalar(f'SELECT COUNT(*) AS "total" FROM ({union_sql}) movements', params) or 0)
        rows = self.hana.fetch_all(
            f"""
            SELECT *
            FROM ({union_sql}) movements
            ORDER BY "doc_date" DESC, "doc_entry" DESC, "line_num" ASC
            LIMIT {page_size} OFFSET {offset}
            """,
            params,
        )

        return {
            "company": self._company_payload(company),
            "page": page,
            "page_size": page_size,
            "total": count,
            "page_count": ceil(count / page_size) if page_size else 0,
            "results": rows,
        }

    def valuation(
        self,
        company_key: str | None,
        warehouse_code: str | None,
        item_group: str | None,
        page: int,
        page_size: int,
    ) -> dict[str, Any]:
        company = self.config.company_for_key(company_key)
        page, page_size, offset = self._pagination(page, page_size)
        schema = company.database

        where = []
        params: list[Any] = []
        if warehouse_code:
            where.append('s."WhsCode" = ?')
            params.append(warehouse_code)
        if item_group:
            where.append('i."ItmsGrpCod" = ?')
            params.append(item_group)
        where_sql = f"WHERE {' AND '.join(where)}" if where else ""

        from_sql = f"""
            FROM {table(schema, "OITW")} s
            LEFT JOIN {table(schema, "OITM")} i ON i."ItemCode" = s."ItemCode"
            LEFT JOIN {table(schema, "OITB")} g ON g."ItmsGrpCod" = i."ItmsGrpCod"
            LEFT JOIN {table(schema, "OWHS")} w ON w."WhsCode" = s."WhsCode"
            {where_sql}
        """
        total = int(self.hana.scalar(f'SELECT COUNT(*) AS "total" {from_sql}', params) or 0)
        totals = self.hana.fetch_one(
            f"""
            SELECT
                SUM(COALESCE(s."OnHand", 0)) AS "on_hand",
                SUM(COALESCE(s."StockValue", 0)) AS "inventory_value"
            {from_sql}
            """,
            params,
        ) or {"on_hand": 0, "inventory_value": 0}
        rows = self.hana.fetch_all(
            f"""
            SELECT
                s."ItemCode" AS "item_code",
                i."ItemName" AS "item_name",
                g."ItmsGrpNam" AS "item_group_name",
                s."WhsCode" AS "warehouse_code",
                w."WhsName" AS "warehouse_name",
                s."OnHand" AS "on_hand",
                s."AvgPrice" AS "avg_price",
                s."StockValue" AS "inventory_value"
            {from_sql}
            ORDER BY ABS(s."StockValue") DESC, s."ItemCode", s."WhsCode"
            LIMIT {page_size} OFFSET {offset}
            """,
            params,
        )
        return {
            "company": self._company_payload(company),
            "totals": totals,
            "page": page,
            "page_size": page_size,
            "total": total,
            "page_count": ceil(total / page_size) if page_size else 0,
            "results": rows,
        }

    def aging(
        self,
        company_key: str | None,
        warehouse_code: str | None,
        page: int,
        page_size: int,
    ) -> dict[str, Any]:
        company = self.config.company_for_key(company_key)
        page, page_size, offset = self._pagination(page, page_size)
        schema = company.database

        where = ['COALESCE(s."OnHand", 0) <> 0']
        params: list[Any] = []
        if warehouse_code:
            where.append('s."WhsCode" = ?')
            params.append(warehouse_code)
        where_sql = " AND ".join(where)
        from_sql = f"""
            FROM {table(schema, "OITW")} s
            LEFT JOIN {table(schema, "OITM")} i ON i."ItemCode" = s."ItemCode"
            LEFT JOIN {table(schema, "OWHS")} w ON w."WhsCode" = s."WhsCode"
            LEFT JOIN {table(schema, "OIVL")} v
                ON v."ItemCode" = s."ItemCode" AND v."LocCode" = s."WhsCode"
            WHERE {where_sql}
            GROUP BY s."ItemCode", i."ItemName", s."WhsCode", w."WhsName", s."OnHand", s."StockValue"
        """
        total = int(
            self.hana.scalar(
                f'SELECT COUNT(*) FROM (SELECT s."ItemCode" {from_sql}) aging_count',
                params,
            )
            or 0
        )
        rows = self.hana.fetch_all(
            f"""
            SELECT
                s."ItemCode" AS "item_code",
                i."ItemName" AS "item_name",
                s."WhsCode" AS "warehouse_code",
                w."WhsName" AS "warehouse_name",
                s."OnHand" AS "on_hand",
                s."StockValue" AS "inventory_value",
                MAX(v."DocDate") AS "last_movement_date",
                DAYS_BETWEEN(MAX(v."DocDate"), CURRENT_DATE) AS "days_since_movement"
            {from_sql}
            ORDER BY "days_since_movement" DESC NULLS LAST, ABS(s."StockValue") DESC
            LIMIT {page_size} OFFSET {offset}
            """,
            params,
        )
        for row in rows:
            row["aging_bucket"] = self._aging_bucket(row.get("days_since_movement"))
        return {
            "company": self._company_payload(company),
            "page": page,
            "page_size": page_size,
            "total": total,
            "page_count": ceil(total / page_size) if page_size else 0,
            "results": rows,
        }

    def _company_summary(self, company: SapCompany) -> dict[str, Any]:
        schema = company.database
        stock = self.hana.fetch_one(
            f"""
            SELECT
                COUNT(*) AS "stock_rows",
                SUM(COALESCE("OnHand", 0)) AS "on_hand",
                SUM(COALESCE("IsCommited", 0)) AS "committed",
                SUM(COALESCE("OnOrder", 0)) AS "ordered",
                SUM(COALESCE("StockValue", 0)) AS "inventory_value",
                SUM(CASE WHEN COALESCE("MinStock", 0) > 0 AND COALESCE("OnHand", 0) <= COALESCE("MinStock", 0) THEN 1 ELSE 0 END) AS "low_stock_rows",
                SUM(CASE WHEN COALESCE("OnHand", 0) <= 0 THEN 1 ELSE 0 END) AS "out_of_stock_rows",
                SUM(CASE WHEN COALESCE("OnHand", 0) < 0 THEN 1 ELSE 0 END) AS "negative_stock_rows"
            FROM {table(schema, "OITW")}
            """
        ) or {}
        item_count = int(
            self.hana.scalar(
                f'SELECT COUNT(*) FROM {table(schema, "OITM")} WHERE "InvntItem" = ?',
                ["Y"],
            )
            or 0
        )
        warehouse_count = int(self.hana.scalar(f"SELECT COUNT(*) FROM {table(schema, 'OWHS')}") or 0)
        batch_count = int(self.hana.scalar(f"SELECT COUNT(*) FROM {table(schema, 'OBTN')}") or 0)
        stock.update(
            {
                "company": company.key,
                "label": company.label,
                "database": company.database,
                "item_count": item_count,
                "warehouse_count": warehouse_count,
                "batch_count": batch_count,
            }
        )
        return stock

    def _selected_companies(self, company_key: str | None) -> list[SapCompany]:
        if company_key:
            return [self.config.company_for_key(company_key)]
        return list(self.config.companies)

    @staticmethod
    def _company_payload(company: SapCompany) -> dict[str, str]:
        return {"key": company.key, "label": company.label, "database": company.database}

    @staticmethod
    def _pagination(page: int, page_size: int) -> tuple[int, int, int]:
        page = max(1, int(page or 1))
        page_size = min(250, max(1, int(page_size or 50)))
        return page, page_size, (page - 1) * page_size

    @staticmethod
    def _with_stock_status(row: dict[str, Any]) -> dict[str, Any]:
        on_hand = float(row.get("on_hand") or 0)
        committed = float(row.get("committed") or 0)
        ordered = float(row.get("ordered") or 0)
        min_stock = float(row.get("min_stock") or row.get("min_level") or 0)

        row["available"] = on_hand - committed
        row["projected_available"] = on_hand - committed + ordered

        if on_hand < 0:
            row["stock_status"] = "negative"
        elif on_hand <= 0:
            row["stock_status"] = "out_of_stock"
        elif min_stock > 0 and on_hand <= min_stock:
            row["stock_status"] = "low_stock"
        else:
            row["stock_status"] = "healthy"

        return row

    @staticmethod
    def _aging_bucket(days: Any) -> str:
        if days is None:
            return "unknown"

        days = int(days)
        if days <= 30:
            return "0-30"
        if days <= 60:
            return "31-60"
        if days <= 90:
            return "61-90"
        if days <= 180:
            return "91-180"
        if days <= 365:
            return "181-365"
        return "365+"
