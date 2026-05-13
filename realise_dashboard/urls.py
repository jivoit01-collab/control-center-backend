from __future__ import annotations

from django.urls import path

from . import views

urlpatterns = [
    path("realise-dashboard/", views.dashboard_page, name="realise-dashboard"),
    path("api/realise/session", views.session_view, name="realise-session"),
    path("api/realise/verify-pin", views.verify_pin, name="realise-verify-pin"),
    path("api/realise/health", views.health, name="realise-health"),
    path("api/realise/sales-data", views.sales_data, name="realise-sales-data"),
    path("api/realise/historical-realise", views.historical_realise, name="realise-historical-realise"),
    path("api/realise/drill-down", views.drill_down, name="realise-drill-down"),
    path("api/realise/export-raw-csv", views.export_raw_csv, name="realise-export-raw-csv"),
    path("api/realise/targets", views.targets, name="realise-targets"),
    path("api/realise/save-targets", views.save_targets, name="realise-save-targets"),
    path("api/realise/targets-v2", views.targets_v2, name="realise-targets-v2"),
    path("api/realise/save-targets-v2", views.save_targets_v2, name="realise-save-targets-v2"),
    path("api/realise/migrate-targets", views.migrate_targets, name="realise-migrate-targets"),
]
