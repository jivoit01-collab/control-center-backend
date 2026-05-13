from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Any

from django.contrib.auth.models import AnonymousUser

from .db import HierarchyDatabase, normalize_row, normalize_rows


class EmployeeHierarchyService:
    def __init__(self, db: HierarchyDatabase | None = None):
        self.db = db or HierarchyDatabase()

    def user_scope(self, user) -> tuple[str, bool]:
        if not user or isinstance(user, AnonymousUser) or not user.is_authenticated:
            return "", False
        return user.username, bool(user.is_staff or user.is_superuser)

    def permissions(self, user) -> dict[str, bool]:
        can_manage = bool(user and user.is_authenticated and (user.is_staff or user.is_superuser))
        return {"can_view": bool(user and user.is_authenticated), "can_manage": can_manage}

    def dashboard_summary(self, user) -> dict[str, Any]:
        employee_code, is_admin = self.user_scope(user)
        rows = self.db.proc("sp_GetDashboardSummary_RoleBased", [employee_code, int(is_admin)])
        return normalize_row(rows[0]) if rows else {}

    def hierarchy_tree(self, user) -> list[dict[str, Any]]:
        employee_code, is_admin = self.user_scope(user)
        hods = normalize_rows(self.db.proc("sp_GetHierarchyTree_RoleBased", [employee_code, int(is_admin)]))

        for hod in hods:
            hod_id = hod.get("employee_id")
            if not hod_id:
                hod["departments"] = []
                hod["sub_hods"] = []
                continue

            departments = normalize_rows(self.db.proc("sp_GetDepartmentsForHOD", [hod_id]))
            sub_hods = normalize_rows(self.db.proc("sp_GetSubHODsForHOD_RoleBased", [hod_id, employee_code, int(is_admin)]))

            for sub_hod in sub_hods:
                sub_hod_id = sub_hod.get("employee_id") or 0
                executives = normalize_rows(
                    self.db.proc(
                        "sp_GetExecutivesForSubHOD_RoleBased",
                        [
                            sub_hod_id,
                            employee_code,
                            int(is_admin),
                            sub_hod.get("department_id"),
                            sub_hod.get("sub_department_id"),
                            hod_id,
                        ],
                    )
                )
                sub_hod["executives"] = executives

            hod["departments"] = departments
            hod["sub_hods"] = _merge_direct_executives(sub_hods)

        return hods

    def employees(
        self,
        user,
        *,
        search: str = "",
        role_type_id: int | None = None,
        department_id: int | None = None,
        is_active: bool | None = True,
        page: int = 1,
        page_size: int = 50,
    ) -> list[dict[str, Any]]:
        employee_code, is_admin = self.user_scope(user)
        rows = self.db.proc(
            "sp_SearchEmployees_RoleBased",
            [
                employee_code,
                int(is_admin),
                search or None,
                role_type_id,
                department_id,
                is_active,
                page,
                page_size,
            ],
        )
        return normalize_rows(rows)

    def employee_detail(self, user, employee_id: int) -> dict[str, Any] | None:
        employee_code, is_admin = self.user_scope(user)
        rows = self.db.proc("sp_GetEmployeeById_RoleBased", [employee_id, employee_code, int(is_admin)])
        if not rows:
            return None
        employee = normalize_row(rows[0])
        employee["reports_to"] = self.employee_reporting_to(employee_id)
        employee["direct_reports"] = self.direct_reports(employee_id)
        return employee

    def current_employee(self, user) -> dict[str, Any] | None:
        employee_code, _is_admin = self.user_scope(user)
        if not employee_code:
            return None
        rows = self.db.proc("sp_GetEmployeeByCode", [employee_code])
        return normalize_row(rows[0]) if rows else None

    def available_managers(self, employee_id: int) -> list[dict[str, Any]]:
        return normalize_rows(self.db.proc("sp_GetAvailableManagers", [employee_id]))

    def employee_reporting_to(self, employee_id: int, include_inactive: bool = False) -> list[dict[str, Any]]:
        return normalize_rows(self.db.proc("sp_GetEmployeeReportingTo", [employee_id, include_inactive]))

    def direct_reports(self, manager_id: int, include_inactive: bool = False) -> list[dict[str, Any]]:
        return normalize_rows(self.db.proc("sp_GetEmployeeDirectReports", [manager_id, include_inactive]))

    def departments(self, include_sub_departments: bool = False) -> list[dict[str, Any]]:
        departments = normalize_rows(self.db.proc("sp_GetDepartments", [include_sub_departments]))
        if include_sub_departments:
            for department in departments:
                department["sub_departments"] = self.sub_departments(int(department["department_id"]))
        return departments

    def sub_departments(self, department_id: int) -> list[dict[str, Any]]:
        return normalize_rows(self.db.proc("sp_GetSubDepartments", [department_id]))

    def role_types(self) -> list[dict[str, Any]]:
        return normalize_rows(self.db.proc("sp_GetRoleTypes"))

    def reporting_types(self) -> list[dict[str, Any]]:
        return normalize_rows(self.db.proc("sp_GetReportingTypes"))

    def orphan_employees(self) -> list[dict[str, Any]]:
        return normalize_rows(self.db.proc("sp_GetOrphanEmployees"))

    def create_employee(self, payload: dict[str, Any], user) -> dict[str, Any]:
        rows = self.db.proc(
            "sp_CreateEmployee",
            [
                required_text(payload, "employee_code"),
                required_text(payload, "employee_name", fallback="name"),
                text(payload.get("email")),
                text(payload.get("phone")),
                text(payload.get("designation")),
                required_int(payload, "role_type_id"),
                optional_int(payload.get("primary_department_id")),
                optional_date(payload.get("date_of_joining")),
                user.id,
            ],
        )
        return normalize_row(rows[0]) if rows else {"success": True, "message": "Employee created"}

    def update_employee(self, payload: dict[str, Any], user) -> dict[str, Any]:
        rows = self.db.proc(
            "sp_UpdateEmployee",
            [
                required_int(payload, "employee_id", fallback="id"),
                required_text(payload, "employee_code"),
                required_text(payload, "employee_name", fallback="name"),
                text(payload.get("email")),
                text(payload.get("phone")),
                text(payload.get("designation")),
                required_int(payload, "role_type_id"),
                optional_int(payload.get("primary_department_id")),
                optional_date(payload.get("date_of_joining")),
                bool(payload.get("is_active", True)),
                user.id,
            ],
        )
        return normalize_row(rows[0]) if rows else {"success": True, "message": "Employee updated"}

    def deactivate_employee(self, employee_id: int) -> dict[str, Any]:
        rows = self.db.proc("sp_DeactivateEmployee", [employee_id])
        return normalize_row(rows[0]) if rows else {"success": True, "message": "Employee deactivated"}

    def add_relationship(self, payload: dict[str, Any], user) -> dict[str, Any]:
        rows = self.db.proc(
            "sp_AddReportingRelationship",
            [
                required_int(payload, "employee_id"),
                required_int(payload, "reports_to_employee_id", fallback="manager_id"),
                optional_int(payload.get("reporting_type_id")) or 1,
                optional_int(payload.get("department_id")),
                optional_int(payload.get("sub_department_id")),
                bool(payload.get("is_primary", False)),
                optional_date(payload.get("effective_from")) or date.today(),
                text(payload.get("notes")),
                str(user.id),
            ],
        )
        return normalize_row(rows[0]) if rows else {"success": True, "message": "Relationship added"}

    def update_relationship(self, payload: dict[str, Any]) -> dict[str, Any]:
        rows = self.db.proc(
            "sp_UpdateReportingRelationship",
            [
                required_int(payload, "relationship_id", fallback="id"),
                optional_int(payload.get("reports_to_employee_id") or payload.get("manager_id")),
                optional_int(payload.get("reporting_type_id")),
                optional_int(payload.get("department_id")),
                optional_int(payload.get("sub_department_id")),
                payload.get("is_primary"),
                optional_date(payload.get("effective_from")),
                optional_date(payload.get("effective_to")),
                payload.get("is_active"),
                text(payload.get("notes")),
            ],
        )
        return normalize_row(rows[0]) if rows else {"success": True, "message": "Relationship updated"}

    def remove_relationship(self, relationship_id: int) -> dict[str, Any]:
        rows = self.db.proc("sp_RemoveReportingRelationship", [relationship_id])
        return normalize_row(rows[0]) if rows else {"success": True, "message": "Relationship removed"}

    def set_primary_relationship(self, relationship_id: int) -> dict[str, Any]:
        rows = self.db.proc("sp_SetPrimaryRelationship", [relationship_id])
        return normalize_row(rows[0]) if rows else {"success": True, "message": "Primary relationship set"}


def _merge_direct_executives(sub_hods: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[Any, Any], dict[str, Any]] = {}
    ordered: list[dict[str, Any]] = []

    for sub_hod in sub_hods:
        key = (sub_hod.get("department_id"), sub_hod.get("sub_department_id"))
        if sub_hod.get("employee_id"):
            grouped.setdefault(key, sub_hod)
            ordered.append(sub_hod)
            continue

        direct_executives = sub_hod.get("executives") or []
        if key in grouped:
            existing_codes = {
                executive.get("employee_code")
                for executive in grouped[key].get("executives", [])
            }
            grouped[key].setdefault("direct_executives", [])
            for executive in direct_executives:
                if executive.get("employee_code") not in existing_codes:
                    grouped[key]["direct_executives"].append(executive)
            continue

        ordered.append(sub_hod)

    return ordered


def text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def required_text(payload: dict[str, Any], field: str, *, fallback: str | None = None) -> str:
    value = text(payload.get(field))
    if not value and fallback:
        value = text(payload.get(fallback))
    if not value:
        raise ValueError(f"{field} is required")
    return value


def optional_int(value: Any) -> int | None:
    if value in (None, ""):
        return None
    return int(value)


def required_int(payload: dict[str, Any], field: str, *, fallback: str | None = None) -> int:
    value = payload.get(field)
    if value in (None, "") and fallback:
        value = payload.get(fallback)
    if value in (None, ""):
        raise ValueError(f"{field} is required")
    return int(value)


def optional_date(value: Any) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])
