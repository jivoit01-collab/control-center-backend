from __future__ import annotations

from django.urls import path

from . import views

urlpatterns = [
    path("employee-hierarchy/permissions/", views.permissions, name="employee-hierarchy-permissions"),
    path("employee-hierarchy/summary/", views.summary, name="employee-hierarchy-summary"),
    path("employee-hierarchy/tree/", views.tree, name="employee-hierarchy-tree"),
    path("employee-hierarchy/employees/", views.employee_collection, name="employee-hierarchy-employees"),
    path("employee-hierarchy/employees/current/", views.current_employee, name="employee-hierarchy-current-employee"),
    path("employee-hierarchy/employees/<int:employee_id>/", views.employee_detail, name="employee-hierarchy-employee-detail"),
    path("employee-hierarchy/employees/<int:employee_id>/available-managers/", views.available_managers, name="employee-hierarchy-available-managers"),
    path("employee-hierarchy/employees/<int:employee_id>/reports-to/", views.reporting_to, name="employee-hierarchy-reports-to"),
    path("employee-hierarchy/employees/<int:manager_id>/direct-reports/", views.direct_reports, name="employee-hierarchy-direct-reports"),
    path("employee-hierarchy/relationships/", views.add_relationship, name="employee-hierarchy-add-relationship"),
    path("employee-hierarchy/relationships/<int:relationship_id>/", views.relationship_detail, name="employee-hierarchy-relationship-detail"),
    path("employee-hierarchy/relationships/<int:relationship_id>/primary/", views.set_primary_relationship, name="employee-hierarchy-set-primary"),
    path("employee-hierarchy/departments/", views.departments, name="employee-hierarchy-departments"),
    path("employee-hierarchy/departments/<int:department_id>/sub-departments/", views.sub_departments, name="employee-hierarchy-sub-departments"),
    path("employee-hierarchy/role-types/", views.role_types, name="employee-hierarchy-role-types"),
    path("employee-hierarchy/reporting-types/", views.reporting_types, name="employee-hierarchy-reporting-types"),
    path("employee-hierarchy/orphans/", views.orphans, name="employee-hierarchy-orphans"),
]
