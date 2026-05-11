from __future__ import annotations

from django.urls import path

from . import views

urlpatterns = [
    path("sap/companies/", views.companies, name="sap-companies"),
    path("sap/health/", views.sap_health, name="sap-health"),
    path("inventory/cache/summary/", views.cache_summary, name="inventory-cache-summary"),
    path("inventory/dashboard/", views.dashboard, name="inventory-dashboard"),
    path("inventory/items/", views.items, name="inventory-items"),
    path("inventory/stock/", views.stock, name="inventory-stock"),
    path("inventory/batches/", views.batches, name="inventory-batches"),
    path(
        "inventory/items/<str:company_key>/<path:item_code>/warehouses/",
        views.item_warehouses,
        name="inventory-item-warehouses",
    ),
    path(
        "inventory/items/<str:company_key>/<path:item_code>/batches/",
        views.item_batches,
        name="inventory-item-batches",
    ),
    path(
        "inventory/items/<str:company_key>/<path:item_code>/movements/",
        views.item_movements,
        name="inventory-item-movements",
    ),
    path(
        "inventory/items/<str:company_key>/<path:item_code>/",
        views.item_detail,
        name="inventory-item-detail",
    ),
    path("inventory/warehouses/", views.warehouses, name="inventory-warehouses"),
    path(
        "inventory/warehouses/<str:company_key>/<str:warehouse_code>/stock/",
        views.warehouse_stock,
        name="inventory-warehouse-stock",
    ),
    path("inventory/movements/", views.movements, name="inventory-movements"),
    path("inventory/valuation/", views.valuation, name="inventory-valuation"),
    path("inventory/aging/", views.aging, name="inventory-aging"),
    path("sync/sap/inventory/runs/", views.sync_runs, name="inventory-sync-runs"),
    path("sync/sap/inventory/run/", views.trigger_inventory_sync, name="inventory-sync-run"),
]
