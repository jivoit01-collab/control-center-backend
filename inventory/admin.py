from __future__ import annotations

from django.contrib import admin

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


@admin.register(SapCompany)
class SapCompanyAdmin(admin.ModelAdmin):
    list_display = ("label", "key", "database", "hana_ok", "service_layer_ok", "last_seen_at")
    search_fields = ("label", "key", "database")


@admin.register(SapSyncRun)
class SapSyncRunAdmin(admin.ModelAdmin):
    list_display = ("module", "company", "status", "records_read", "records_upserted", "started_at", "finished_at")
    list_filter = ("module", "status", "company")


@admin.register(SapItemGroup)
class SapItemGroupAdmin(admin.ModelAdmin):
    list_display = ("company", "group_code", "group_name", "locked", "last_synced_at")
    search_fields = ("group_name",)
    list_filter = ("company",)


@admin.register(SapWarehouse)
class SapWarehouseAdmin(admin.ModelAdmin):
    list_display = ("company", "warehouse_code", "warehouse_name", "sku_count", "inventory_value", "last_synced_at")
    search_fields = ("warehouse_code", "warehouse_name")
    list_filter = ("company", "inactive")


@admin.register(SapItem)
class SapItemAdmin(admin.ModelAdmin):
    list_display = ("company", "item_code", "item_name", "item_group_name", "on_hand", "inventory_value", "stock_status")
    search_fields = ("item_code", "item_name")
    list_filter = ("company", "stock_status", "inventory_item")


@admin.register(SapItemWarehouseStock)
class SapItemWarehouseStockAdmin(admin.ModelAdmin):
    list_display = ("company", "item_code", "warehouse_code", "on_hand", "inventory_value", "stock_status")
    search_fields = ("item_code", "item_name", "warehouse_code")
    list_filter = ("company", "warehouse_code", "stock_status")


@admin.register(SapBatchStock)
class SapBatchStockAdmin(admin.ModelAdmin):
    list_display = ("company", "item_code", "batch_number", "warehouse_code", "warehouse_quantity", "expiry_date")
    search_fields = ("item_code", "batch_number", "warehouse_code")
    list_filter = ("company", "warehouse_code", "status")


@admin.register(SapInventoryMovement)
class SapInventoryMovementAdmin(admin.ModelAdmin):
    list_display = ("company", "movement_type", "doc_num", "doc_date", "item_code", "warehouse_code", "quantity_in", "quantity_out")
    search_fields = ("item_code", "item_name", "doc_num", "warehouse_code")
    list_filter = ("company", "movement_type", "doc_date")


@admin.register(SapInventoryValuation)
class SapInventoryValuationAdmin(admin.ModelAdmin):
    list_display = ("company", "trans_seq", "doc_date", "item_code", "warehouse_code", "in_qty", "out_qty", "price")
    search_fields = ("item_code", "warehouse_code", "base_ref")
    list_filter = ("company", "trans_type", "doc_date")


@admin.register(SapInventoryAgingSnapshot)
class SapInventoryAgingSnapshotAdmin(admin.ModelAdmin):
    list_display = ("company", "item_code", "warehouse_code", "on_hand", "inventory_value", "last_movement_date", "aging_bucket")
    search_fields = ("item_code", "item_name", "warehouse_code")
    list_filter = ("company", "warehouse_code", "aging_bucket")
