from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone

from .hana import HanaClient, table
from .models import (
    SapBatchStock,
    SapCompany,
    SapItem,
    SapItemGroup,
    SapItemWarehouseStock,
    SapInventoryAgingSnapshot,
    SapInventoryMovement,
    SapInventoryValuation,
    SapSyncRun,
    SapWarehouse,
)
from .sap_config import SapCompany as RuntimeCompany
from .sap_config import get_sap_config


@dataclass
class SectionResult:
    section: str
    read: int = 0
    upserted: int = 0


def decimal_value(value: Any) -> Decimal:
    if value is None:
        return Decimal("0")
    return Decimal(str(value))


def text_value(value: Any) -> str:
    return "" if value is None else str(value)


def date_value(value: Any) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
    return None


def int_value(value: Any) -> int | None:
    if value is None:
        return None
    return int(value)


def stock_status(on_hand: Any, committed: Any = 0, min_stock: Any = 0) -> str:
    on_hand_decimal = decimal_value(on_hand)
    min_stock_decimal = decimal_value(min_stock)

    if on_hand_decimal < 0:
        return "negative"
    if on_hand_decimal <= 0:
        return "out_of_stock"
    if min_stock_decimal > 0 and on_hand_decimal <= min_stock_decimal:
        return "low_stock"
    return "healthy"


class InventorySyncService:
    def __init__(self) -> None:
        self.config = get_sap_config()
        self.hana = HanaClient()

    def sync(
        self,
        company_keys: list[str] | None = None,
        sections: list[str] | None = None,
        limit_stock: int | None = None,
        limit_batches: int | None = None,
        limit_movements: int | None = None,
        limit_valuation: int | None = None,
        limit_aging: int | None = None,
    ) -> list[SapSyncRun]:
        requested_sections = self._sections(sections)
        companies = self._companies(company_keys)
        runs: list[SapSyncRun] = []

        for runtime_company in companies:
            company = self._upsert_company(runtime_company)
            run = SapSyncRun.objects.create(
                company=company,
                module="inventory",
                sections=requested_sections,
                status=SapSyncRun.STATUS_STARTED,
            )
            runs.append(run)

            try:
                results = []

                if "master" in requested_sections:
                    results.extend(
                        [
                            self.sync_item_groups(company),
                            self.sync_warehouses(company),
                            self.sync_items(company),
                        ]
                    )

                if "stock" in requested_sections:
                    results.append(self.sync_stock(company, limit=limit_stock))

                if "batches" in requested_sections:
                    results.append(self.sync_batches(company, limit=limit_batches))

                if "movements" in requested_sections:
                    results.append(self.sync_movements(company, limit=limit_movements))

                if "valuation" in requested_sections:
                    results.append(self.sync_valuation(company, limit=limit_valuation))

                if "aging" in requested_sections:
                    results.append(self.sync_aging(company, limit=limit_aging))

                run.records_read = sum(result.read for result in results)
                run.records_upserted = sum(result.upserted for result in results)
                run.status = SapSyncRun.STATUS_SUCCESS
                run.finished_at = timezone.now()
                run.save(update_fields=["records_read", "records_upserted", "status", "finished_at"])
            except Exception as exc:
                run.status = SapSyncRun.STATUS_FAILED
                run.finished_at = timezone.now()
                run.errors = [str(exc)]
                run.save(update_fields=["status", "finished_at", "errors"])
                raise

        return runs

    def sync_item_groups(self, company: SapCompany) -> SectionResult:
        now = timezone.now()
        rows = self.hana.fetch_all(
            f"""
            SELECT
                "ItmsGrpCod" AS "group_code",
                "ItmsGrpNam" AS "group_name",
                "Locked" AS "locked"
            FROM {table(company.database, "OITB")}
            ORDER BY "ItmsGrpCod"
            """
        )
        objects = [
            SapItemGroup(
                company=company,
                group_code=int(row["group_code"]),
                group_name=text_value(row["group_name"]),
                locked=text_value(row["locked"]),
                last_synced_at=now,
            )
            for row in rows
        ]
        self._bulk_upsert(
            SapItemGroup,
            objects,
            unique_fields=["company", "group_code"],
            update_fields=["group_name", "locked", "last_synced_at"],
        )
        return SectionResult("item_groups", len(rows), len(objects))

    def sync_warehouses(self, company: SapCompany) -> SectionResult:
        now = timezone.now()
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
                SUM(CASE WHEN COALESCE(s."MinStock", 0) > 0 AND COALESCE(s."OnHand", 0) <= COALESCE(s."MinStock", 0) THEN 1 ELSE 0 END) AS "low_stock_rows",
                SUM(CASE WHEN COALESCE(s."OnHand", 0) <= 0 THEN 1 ELSE 0 END) AS "out_of_stock_rows"
            FROM {table(company.database, "OWHS")} w
            LEFT JOIN {table(company.database, "OITW")} s ON s."WhsCode" = w."WhsCode"
            GROUP BY w."WhsCode", w."WhsName", w."City", w."State", w."Country", w."Inactive"
            """
        )
        objects = [
            SapWarehouse(
                company=company,
                warehouse_code=text_value(row["warehouse_code"]),
                warehouse_name=text_value(row["warehouse_name"]),
                city=text_value(row["city"]),
                state=text_value(row["state"]),
                country=text_value(row["country"]),
                inactive=text_value(row["inactive"]),
                stock_rows=int(row["stock_rows"] or 0),
                sku_count=int(row["sku_count"] or 0),
                on_hand=decimal_value(row["on_hand"]),
                committed=decimal_value(row["committed"]),
                ordered=decimal_value(row["ordered"]),
                inventory_value=decimal_value(row["inventory_value"]),
                low_stock_rows=int(row["low_stock_rows"] or 0),
                out_of_stock_rows=int(row["out_of_stock_rows"] or 0),
                last_synced_at=now,
            )
            for row in rows
        ]
        self._bulk_upsert(
            SapWarehouse,
            objects,
            unique_fields=["company", "warehouse_code"],
            update_fields=[
                "warehouse_name",
                "city",
                "state",
                "country",
                "inactive",
                "stock_rows",
                "sku_count",
                "on_hand",
                "committed",
                "ordered",
                "inventory_value",
                "low_stock_rows",
                "out_of_stock_rows",
                "last_synced_at",
            ],
        )
        return SectionResult("warehouses", len(rows), len(objects))

    def sync_items(self, company: SapCompany) -> SectionResult:
        now = timezone.now()
        rows = self.hana.fetch_all(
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
                i."LastPurPrc" AS "last_purchase_price",
                i."LastPurDat" AS "last_purchase_date",
                COALESCE(s."warehouse_count", 0) AS "warehouse_count",
                COALESCE(s."on_hand", 0) AS "on_hand",
                COALESCE(s."committed", 0) AS "committed",
                COALESCE(s."ordered", 0) AS "ordered",
                COALESCE(s."inventory_value", 0) AS "inventory_value",
                COALESCE(s."min_stock", 0) AS "min_stock"
            FROM {table(company.database, "OITM")} i
            LEFT JOIN {table(company.database, "OITB")} g ON g."ItmsGrpCod" = i."ItmsGrpCod"
            LEFT JOIN (
                SELECT
                    "ItemCode",
                    COUNT(*) AS "warehouse_count",
                    SUM("OnHand") AS "on_hand",
                    SUM("IsCommited") AS "committed",
                    SUM("OnOrder") AS "ordered",
                    SUM("StockValue") AS "inventory_value",
                    MAX("MinStock") AS "min_stock"
                FROM {table(company.database, "OITW")}
                GROUP BY "ItemCode"
            ) s ON s."ItemCode" = i."ItemCode"
            WHERE i."InvntItem" = 'Y'
            """
        )
        objects = []
        for row in rows:
            on_hand = decimal_value(row["on_hand"])
            committed = decimal_value(row["committed"])
            ordered = decimal_value(row["ordered"])
            objects.append(
                SapItem(
                    company=company,
                    item_code=text_value(row["item_code"]),
                    item_name=text_value(row["item_name"]),
                    foreign_name=text_value(row["foreign_name"]),
                    item_group_code=int(row["item_group_code"]) if row["item_group_code"] is not None else None,
                    item_group_name=text_value(row["item_group_name"]),
                    barcode=text_value(row["barcode"]),
                    default_warehouse=text_value(row["default_warehouse"]),
                    supplier_code=text_value(row["supplier_code"]),
                    purchase_item=text_value(row["purchase_item"]),
                    sales_item=text_value(row["sales_item"]),
                    inventory_item=text_value(row["inventory_item"]),
                    valid_for=text_value(row["valid_for"]),
                    frozen_for=text_value(row["frozen_for"]),
                    min_level=decimal_value(row["min_level"]),
                    max_level=decimal_value(row["max_level"]),
                    avg_price=decimal_value(row["avg_price"]),
                    last_purchase_price=decimal_value(row["last_purchase_price"]),
                    last_purchase_date=date_value(row["last_purchase_date"]),
                    warehouse_count=int(row["warehouse_count"] or 0),
                    on_hand=on_hand,
                    committed=committed,
                    ordered=ordered,
                    available=on_hand - committed,
                    projected_available=on_hand - committed + ordered,
                    inventory_value=decimal_value(row["inventory_value"]),
                    stock_status=stock_status(on_hand, committed, row["min_stock"]),
                    last_synced_at=now,
                )
            )

        self._bulk_upsert(
            SapItem,
            objects,
            unique_fields=["company", "item_code"],
            update_fields=[
                "item_name",
                "foreign_name",
                "item_group_code",
                "item_group_name",
                "barcode",
                "default_warehouse",
                "supplier_code",
                "purchase_item",
                "sales_item",
                "inventory_item",
                "valid_for",
                "frozen_for",
                "min_level",
                "max_level",
                "avg_price",
                "last_purchase_price",
                "last_purchase_date",
                "warehouse_count",
                "on_hand",
                "committed",
                "ordered",
                "available",
                "projected_available",
                "inventory_value",
                "stock_status",
                "last_synced_at",
            ],
        )
        return SectionResult("items", len(rows), len(objects))

    def sync_stock(self, company: SapCompany, limit: int | None = None) -> SectionResult:
        now = timezone.now()
        limit_sql = f"LIMIT {int(limit)}" if limit else ""
        rows = self.hana.fetch_all(
            f"""
            SELECT
                s."ItemCode" AS "item_code",
                i."ItemName" AS "item_name",
                g."ItmsGrpNam" AS "item_group_name",
                s."WhsCode" AS "warehouse_code",
                w."WhsName" AS "warehouse_name",
                s."OnHand" AS "on_hand",
                s."IsCommited" AS "committed",
                s."OnOrder" AS "ordered",
                s."MinStock" AS "min_stock",
                s."MaxStock" AS "max_stock",
                s."MinOrder" AS "min_order",
                s."AvgPrice" AS "avg_price",
                s."StockValue" AS "inventory_value",
                s."Locked" AS "locked"
            FROM {table(company.database, "OITW")} s
            LEFT JOIN {table(company.database, "OITM")} i ON i."ItemCode" = s."ItemCode"
            LEFT JOIN {table(company.database, "OITB")} g ON g."ItmsGrpCod" = i."ItmsGrpCod"
            LEFT JOIN {table(company.database, "OWHS")} w ON w."WhsCode" = s."WhsCode"
            ORDER BY s."ItemCode", s."WhsCode"
            {limit_sql}
            """
        )
        objects = []
        for row in rows:
            on_hand = decimal_value(row["on_hand"])
            committed = decimal_value(row["committed"])
            ordered = decimal_value(row["ordered"])
            objects.append(
                SapItemWarehouseStock(
                    company=company,
                    item_code=text_value(row["item_code"]),
                    item_name=text_value(row["item_name"]),
                    item_group_name=text_value(row["item_group_name"]),
                    warehouse_code=text_value(row["warehouse_code"]),
                    warehouse_name=text_value(row["warehouse_name"]),
                    on_hand=on_hand,
                    committed=committed,
                    ordered=ordered,
                    available=on_hand - committed,
                    projected_available=on_hand - committed + ordered,
                    min_stock=decimal_value(row["min_stock"]),
                    max_stock=decimal_value(row["max_stock"]),
                    min_order=decimal_value(row["min_order"]),
                    avg_price=decimal_value(row["avg_price"]),
                    inventory_value=decimal_value(row["inventory_value"]),
                    locked=text_value(row["locked"]),
                    stock_status=stock_status(on_hand, committed, row["min_stock"]),
                    last_synced_at=now,
                )
            )

        self._bulk_upsert(
            SapItemWarehouseStock,
            objects,
            unique_fields=["company", "item_code", "warehouse_code"],
            update_fields=[
                "item_name",
                "item_group_name",
                "warehouse_name",
                "on_hand",
                "committed",
                "ordered",
                "available",
                "projected_available",
                "min_stock",
                "max_stock",
                "min_order",
                "avg_price",
                "inventory_value",
                "locked",
                "stock_status",
                "last_synced_at",
            ],
        )
        return SectionResult("stock", len(rows), len(objects))

    def sync_batches(self, company: SapCompany, limit: int | None = None) -> SectionResult:
        now = timezone.now()
        limit_sql = f"LIMIT {int(limit)}" if limit else ""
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
                COALESCE(q."WhsCode", '') AS "warehouse_code",
                w."WhsName" AS "warehouse_name",
                COALESCE(q."Quantity", 0) AS "warehouse_quantity",
                COALESCE(q."CommitQty", 0) AS "committed_quantity"
            FROM {table(company.database, "OBTN")} b
            LEFT JOIN {table(company.database, "OBTQ")} q
                ON q."ItemCode" = b."ItemCode" AND q."SysNumber" = b."SysNumber"
            LEFT JOIN {table(company.database, "OWHS")} w ON w."WhsCode" = q."WhsCode"
            ORDER BY b."ItemCode", b."SysNumber", q."WhsCode"
            {limit_sql}
            """
        )
        objects = [
            SapBatchStock(
                company=company,
                item_code=text_value(row["item_code"]),
                item_name=text_value(row["item_name"]),
                system_number=int(row["system_number"] or 0),
                batch_number=text_value(row["batch_number"]),
                warehouse_code=text_value(row["warehouse_code"]),
                warehouse_name=text_value(row["warehouse_name"]),
                manufacturing_date=date_value(row["manufacturing_date"]),
                expiry_date=date_value(row["expiry_date"]),
                admission_date=date_value(row["admission_date"]),
                status=text_value(row["status"]),
                batch_quantity=decimal_value(row["batch_quantity"]),
                batch_balance=decimal_value(row["batch_balance"]),
                warehouse_quantity=decimal_value(row["warehouse_quantity"]),
                committed_quantity=decimal_value(row["committed_quantity"]),
                last_synced_at=now,
            )
            for row in rows
        ]
        self._bulk_upsert(
            SapBatchStock,
            objects,
            unique_fields=["company", "item_code", "system_number", "warehouse_code"],
            update_fields=[
                "item_name",
                "batch_number",
                "warehouse_name",
                "manufacturing_date",
                "expiry_date",
                "admission_date",
                "status",
                "batch_quantity",
                "batch_balance",
                "warehouse_quantity",
                "committed_quantity",
                "last_synced_at",
            ],
        )
        return SectionResult("batches", len(rows), len(objects))

    def sync_movements(self, company: SapCompany, limit: int | None = None) -> SectionResult:
        now = timezone.now()
        limit_sql = f"LIMIT {int(limit)}" if limit else ""
        rows = self.hana.fetch_all(
            f"""
            SELECT *
            FROM (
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
                    '' AS "from_warehouse_code",
                    l."WhsCode" AS "to_warehouse_code",
                    l."Quantity" AS "quantity_in",
                    0 AS "quantity_out",
                    l."Price" AS "unit_price",
                    l."LineTotal" AS "line_total"
                FROM {table(company.database, "OIGN")} h
                JOIN {table(company.database, "IGN1")} l ON l."DocEntry" = h."DocEntry"
                WHERE COALESCE(h."CANCELED", 'N') = 'N'

                UNION ALL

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
                    '' AS "to_warehouse_code",
                    0 AS "quantity_in",
                    l."Quantity" AS "quantity_out",
                    l."Price" AS "unit_price",
                    l."LineTotal" AS "line_total"
                FROM {table(company.database, "OIGE")} h
                JOIN {table(company.database, "IGE1")} l ON l."DocEntry" = h."DocEntry"
                WHERE COALESCE(h."CANCELED", 'N') = 'N'

                UNION ALL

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
                    COALESCE(l."FromWhsCod", h."Filler", '') AS "from_warehouse_code",
                    COALESCE(l."WhsCode", h."ToWhsCode", '') AS "to_warehouse_code",
                    l."Quantity" AS "quantity_in",
                    0 AS "quantity_out",
                    l."Price" AS "unit_price",
                    l."LineTotal" AS "line_total"
                FROM {table(company.database, "OWTR")} h
                JOIN {table(company.database, "WTR1")} l ON l."DocEntry" = h."DocEntry"
                WHERE COALESCE(h."CANCELED", 'N') = 'N'
            ) movements
            ORDER BY "doc_date" DESC, "doc_entry" DESC, "line_num"
            {limit_sql}
            """
        )
        objects = [
            SapInventoryMovement(
                company=company,
                movement_type=text_value(row["movement_type"]),
                doc_entry=int(row["doc_entry"] or 0),
                doc_num=int_value(row["doc_num"]),
                doc_date=date_value(row["doc_date"]),
                doc_status=text_value(row["doc_status"]),
                card_code=text_value(row["card_code"]),
                card_name=text_value(row["card_name"]),
                journal_trans_id=int_value(row["journal_trans_id"]),
                comments=text_value(row["comments"]),
                line_num=int(row["line_num"] or 0),
                item_code=text_value(row["item_code"]),
                item_name=text_value(row["item_name"]),
                warehouse_code=text_value(row["warehouse_code"]),
                from_warehouse_code=text_value(row["from_warehouse_code"]),
                to_warehouse_code=text_value(row["to_warehouse_code"]),
                quantity_in=decimal_value(row["quantity_in"]),
                quantity_out=decimal_value(row["quantity_out"]),
                unit_price=decimal_value(row["unit_price"]),
                line_total=decimal_value(row["line_total"]),
                last_synced_at=now,
            )
            for row in rows
        ]
        self._bulk_upsert(
            SapInventoryMovement,
            objects,
            unique_fields=["company", "movement_type", "doc_entry", "line_num"],
            update_fields=[
                "doc_num",
                "doc_date",
                "doc_status",
                "card_code",
                "card_name",
                "journal_trans_id",
                "comments",
                "item_code",
                "item_name",
                "warehouse_code",
                "from_warehouse_code",
                "to_warehouse_code",
                "quantity_in",
                "quantity_out",
                "unit_price",
                "line_total",
                "last_synced_at",
            ],
        )
        return SectionResult("movements", len(rows), len(objects))

    def sync_valuation(self, company: SapCompany, limit: int | None = None) -> SectionResult:
        now = timezone.now()
        limit_sql = f"LIMIT {int(limit)}" if limit else ""
        rows = self.hana.fetch_all(
            f"""
            SELECT
                v."TransSeq" AS "trans_seq",
                v."TransType" AS "trans_type",
                v."CreatedBy" AS "created_by",
                v."BASE_REF" AS "base_ref",
                v."DocLineNum" AS "doc_line_num",
                v."DocDate" AS "doc_date",
                v."CreateDate" AS "create_date",
                v."ItemCode" AS "item_code",
                v."LocCode" AS "warehouse_code",
                v."InQty" AS "in_qty",
                v."OutQty" AS "out_qty",
                v."Price" AS "price",
                v."Currency" AS "currency",
                v."Rate" AS "rate",
                v."OpenStock" AS "open_stock",
                v."InvntAct" AS "inventory_account",
                v."CostAct" AS "cost_account",
                v."CostMethod" AS "cost_method",
                v."MessageID" AS "message_id",
                k."TransNum" AS "trans_num",
                k."LayerID" AS "layer_id",
                k."RootID" AS "root_id"
            FROM {table(company.database, "OIVL")} v
            LEFT JOIN (
                SELECT
                    "TransSeq",
                    MIN("TransNum") AS "TransNum",
                    MIN("LayerID") AS "LayerID",
                    MIN("RootID") AS "RootID"
                FROM {table(company.database, "OIVK")}
                GROUP BY "TransSeq"
            ) k ON k."TransSeq" = v."TransSeq"
            ORDER BY v."DocDate" DESC, v."TransSeq" DESC
            {limit_sql}
            """
        )
        objects = [
            SapInventoryValuation(
                company=company,
                trans_seq=int(row["trans_seq"] or 0),
                trans_type=int_value(row["trans_type"]),
                created_by=int_value(row["created_by"]),
                base_ref=text_value(row["base_ref"]),
                doc_line_num=int_value(row["doc_line_num"]),
                doc_date=date_value(row["doc_date"]),
                create_date=date_value(row["create_date"]),
                item_code=text_value(row["item_code"]),
                warehouse_code=text_value(row["warehouse_code"]),
                in_qty=decimal_value(row["in_qty"]),
                out_qty=decimal_value(row["out_qty"]),
                price=decimal_value(row["price"]),
                currency=text_value(row["currency"]),
                rate=decimal_value(row["rate"]),
                open_stock=decimal_value(row["open_stock"]),
                inventory_account=text_value(row["inventory_account"]),
                cost_account=text_value(row["cost_account"]),
                cost_method=text_value(row["cost_method"]),
                message_id=int_value(row["message_id"]),
                trans_num=int_value(row["trans_num"]),
                layer_id=int_value(row["layer_id"]),
                root_id=int_value(row["root_id"]),
                last_synced_at=now,
            )
            for row in rows
        ]
        self._bulk_upsert(
            SapInventoryValuation,
            objects,
            unique_fields=["company", "trans_seq"],
            update_fields=[
                "trans_type",
                "created_by",
                "base_ref",
                "doc_line_num",
                "doc_date",
                "create_date",
                "item_code",
                "warehouse_code",
                "in_qty",
                "out_qty",
                "price",
                "currency",
                "rate",
                "open_stock",
                "inventory_account",
                "cost_account",
                "cost_method",
                "message_id",
                "trans_num",
                "layer_id",
                "root_id",
                "last_synced_at",
            ],
        )
        return SectionResult("valuation", len(rows), len(objects))

    def sync_aging(self, company: SapCompany, limit: int | None = None) -> SectionResult:
        now = timezone.now()
        limit_sql = f"LIMIT {int(limit)}" if limit else ""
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
            FROM {table(company.database, "OITW")} s
            LEFT JOIN {table(company.database, "OITM")} i ON i."ItemCode" = s."ItemCode"
            LEFT JOIN {table(company.database, "OWHS")} w ON w."WhsCode" = s."WhsCode"
            LEFT JOIN {table(company.database, "OIVL")} v
                ON v."ItemCode" = s."ItemCode" AND v."LocCode" = s."WhsCode"
            WHERE COALESCE(s."OnHand", 0) <> 0
            GROUP BY s."ItemCode", i."ItemName", s."WhsCode", w."WhsName", s."OnHand", s."StockValue"
            ORDER BY "days_since_movement" DESC NULLS LAST, ABS(s."StockValue") DESC
            {limit_sql}
            """
        )
        objects = [
            SapInventoryAgingSnapshot(
                company=company,
                item_code=text_value(row["item_code"]),
                item_name=text_value(row["item_name"]),
                warehouse_code=text_value(row["warehouse_code"]),
                warehouse_name=text_value(row["warehouse_name"]),
                on_hand=decimal_value(row["on_hand"]),
                inventory_value=decimal_value(row["inventory_value"]),
                last_movement_date=date_value(row["last_movement_date"]),
                days_since_movement=int_value(row["days_since_movement"]),
                aging_bucket=self._aging_bucket(row["days_since_movement"]),
                last_synced_at=now,
            )
            for row in rows
        ]
        self._bulk_upsert(
            SapInventoryAgingSnapshot,
            objects,
            unique_fields=["company", "item_code", "warehouse_code"],
            update_fields=[
                "item_name",
                "warehouse_name",
                "on_hand",
                "inventory_value",
                "last_movement_date",
                "days_since_movement",
                "aging_bucket",
                "last_synced_at",
            ],
        )
        return SectionResult("aging", len(rows), len(objects))

    def _upsert_company(self, runtime_company: RuntimeCompany) -> SapCompany:
        company, _created = SapCompany.objects.update_or_create(
            key=runtime_company.key,
            defaults={
                "env_key": runtime_company.env_key,
                "label": runtime_company.label,
                "database": runtime_company.database,
                "hana_ok": True,
                "last_seen_at": timezone.now(),
            },
        )
        return company

    def _companies(self, company_keys: list[str] | None) -> list[RuntimeCompany]:
        if not company_keys:
            return list(self.config.companies)
        return [self.config.company_for_key(key) for key in company_keys]

    @staticmethod
    def _sections(sections: list[str] | None) -> list[str]:
        selected = sections or ["master", "stock", "batches"]
        if "all" in selected:
            return ["master", "stock", "batches", "movements", "valuation", "aging"]
        return selected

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

    @staticmethod
    def _bulk_upsert(model, objects: list, unique_fields: list[str], update_fields: list[str]) -> None:
        if not objects:
            return

        with transaction.atomic():
            model.objects.bulk_create(
                objects,
                batch_size=1000,
                update_conflicts=True,
                unique_fields=unique_fields,
                update_fields=update_fields,
            )
