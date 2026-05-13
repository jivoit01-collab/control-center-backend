from __future__ import annotations

from django.contrib import admin
from django.urls import include, path

from core.http import api_response


def health(_request):
    return api_response({"status": "ok", "service": "control-tower-backend"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", health, name="health"),
    path("", include("realise_dashboard.urls")),
    path("api/", include("core.urls")),
    path("api/", include("database_connections.urls")),
    path("api/", include("employee_hierarchy.urls")),
    path("api/", include("exim_reports.urls")),
    path("api/", include("fmcg_sales.urls")),
    path("api/", include("inventory.urls")),
]
