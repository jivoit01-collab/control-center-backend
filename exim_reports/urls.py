from __future__ import annotations

from django.urls import path

from . import views

urlpatterns = [
    path("exim/dashboard/", views.dashboard, name="exim-dashboard"),
    path("exim/daily-prices/", views.daily_prices, name="exim-daily-prices"),
    path("exim/jivo-rates/", views.jivo_rates, name="exim-jivo-rates"),
    path("exim/tank-monitoring/", views.tank_monitoring, name="exim-tank-monitoring"),
    path("exim/in-tank-items/", views.in_tank_items, name="exim-in-tank-items"),
    path("exim/item-wise-average/", views.item_wise_average, name="exim-item-wise-average"),
    path("exim/vehicle-report/", views.vehicle_report, name="exim-vehicle-report"),
]
