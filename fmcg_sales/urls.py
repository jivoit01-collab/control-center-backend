from __future__ import annotations

from django.urls import path

from . import views


dashboard_patterns = [
    path("dashboard/", views.dashboard, name="fmcg-dashboard"),
    path("dashboard/executive/", views.executive, name="fmcg-dashboard-executive"),
    path("dashboard/gt/", views.gt, name="fmcg-dashboard-gt"),
    path("dashboard/mt/", views.mt, name="fmcg-dashboard-mt"),
    path("dashboard/ecom/", views.ecommerce, name="fmcg-dashboard-ecom"),
    path("dashboard/inventory/", views.inventory, name="fmcg-dashboard-inventory"),
    path("dashboard/forecast/", views.forecast, name="fmcg-dashboard-forecast"),
    path("architecture/", views.architecture, name="fmcg-architecture"),
]

urlpatterns = [
    *[path(f"fmcg/{pattern.pattern}", pattern.callback, name=pattern.name) for pattern in dashboard_patterns],
    *[path(f"fmcg/v1/{pattern.pattern}", pattern.callback, name=f"v1-{pattern.name}") for pattern in dashboard_patterns],
]

