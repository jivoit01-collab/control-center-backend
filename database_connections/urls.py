from __future__ import annotations

from django.urls import path

from . import views

urlpatterns = [
    path("database-connections/", views.connections, name="database-connections"),
    path("database-connections/types/", views.connection_types, name="database-connection-types"),
    path("database-connections/<slug:key>/", views.connection_detail, name="database-connection-detail"),
    path("database-connections/<slug:key>/health/", views.connection_health, name="database-connection-health"),
    path("database-connections/<slug:key>/query/", views.connection_query, name="database-connection-query"),
]
