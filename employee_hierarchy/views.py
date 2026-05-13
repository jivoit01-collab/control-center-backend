from __future__ import annotations

import logging

from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from core.http import api_error, api_response, int_query_param, request_payload

from .services import EmployeeHierarchyService

logger = logging.getLogger(__name__)


def _service() -> EmployeeHierarchyService:
    return EmployeeHierarchyService()


def _bool_param(value: str | None, default: bool | None = None) -> bool | None:
    if value in (None, ""):
        return default
    return value.lower() in {"1", "true", "yes", "on"}


def _require_manager(request):
    if not request.user.is_staff and not request.user.is_superuser:
        raise PermissionError("Employee Hierarchy admin permission required")


def _handle(handler, *, error_message: str):
    try:
        return api_response(handler())
    except PermissionError as exc:
        return api_error(str(exc), status=403)
    except ValueError as exc:
        return api_error(str(exc), status=400)
    except Exception as exc:
        logger.exception("%s: %s", error_message, exc)
        return api_error(error_message, status=500, detail=str(exc))


def _checked_result(result: dict):
    success = result.get("success")
    if success in {False, 0, "0"} or str(success).lower() == "false":
        raise ValueError(str(result.get("message") or "Employee hierarchy operation failed"))
    return result


@require_GET
def permissions(request):
    return api_response(_service().permissions(request.user))


@require_GET
def summary(request):
    return _handle(lambda: _service().dashboard_summary(request.user), error_message="Employee hierarchy summary failed")


@require_GET
def tree(request):
    return _handle(lambda: {"results": _service().hierarchy_tree(request.user)}, error_message="Employee hierarchy tree failed")


@require_GET
def employees(request):
    def run():
        page = int_query_param(request, "page", 1, minimum=1)
        page_size = int_query_param(request, "page_size", 50, minimum=1, maximum=500)
        rows = _service().employees(
            request.user,
            search=request.GET.get("search", ""),
            role_type_id=int(request.GET["role_type_id"]) if request.GET.get("role_type_id") else None,
            department_id=int(request.GET["department_id"]) if request.GET.get("department_id") else None,
            is_active=_bool_param(request.GET.get("is_active"), True),
            page=page,
            page_size=page_size,
        )
        return {"results": rows, "page": page, "page_size": page_size}

    return _handle(run, error_message="Employee search failed")


@csrf_exempt
@require_http_methods(["GET", "POST"])
def employee_collection(request):
    if request.method == "GET":
        return employees(request)

    def run():
        _require_manager(request)
        return _checked_result(_service().create_employee(request_payload(request), request.user))

    return _handle(run, error_message="Employee create failed")


@csrf_exempt
@require_http_methods(["DELETE", "GET", "PATCH"])
def employee_detail(request, employee_id: int):
    if request.method == "GET":
        return _handle(
            lambda: _employee_detail_payload(request, employee_id),
            error_message="Employee detail failed",
        )

    if request.method == "DELETE":
        return _handle(
            lambda: (_require_manager(request) or _checked_result(_service().deactivate_employee(employee_id))),
            error_message="Employee deactivate failed",
        )

    def run():
        _require_manager(request)
        payload = request_payload(request)
        payload["employee_id"] = employee_id
        return _checked_result(_service().update_employee(payload, request.user))

    return _handle(run, error_message="Employee update failed")


def _employee_detail_payload(request, employee_id: int):
    employee = _service().employee_detail(request.user, employee_id)
    if not employee:
        raise ValueError("Employee not found")
    return employee


@require_GET
def current_employee(request):
    return _handle(lambda: {"employee": _service().current_employee(request.user)}, error_message="Current employee lookup failed")


@require_GET
def available_managers(_request, employee_id: int):
    return _handle(lambda: {"results": _service().available_managers(employee_id)}, error_message="Manager lookup failed")


@require_GET
def reporting_to(request, employee_id: int):
    include_inactive = _bool_param(request.GET.get("include_inactive"), False)
    return _handle(
        lambda: {"results": _service().employee_reporting_to(employee_id, bool(include_inactive))},
        error_message="Reporting-to lookup failed",
    )


@require_GET
def direct_reports(request, manager_id: int):
    include_inactive = _bool_param(request.GET.get("include_inactive"), False)
    return _handle(
        lambda: {"results": _service().direct_reports(manager_id, bool(include_inactive))},
        error_message="Direct reports lookup failed",
    )


@csrf_exempt
@require_POST
def add_relationship(request):
    return _handle(
        lambda: (_require_manager(request) or _checked_result(_service().add_relationship(request_payload(request), request.user))),
        error_message="Relationship create failed",
    )


@csrf_exempt
@require_http_methods(["PATCH", "DELETE"])
def relationship_detail(request, relationship_id: int):
    if request.method == "DELETE":
        return _handle(
            lambda: (_require_manager(request) or _checked_result(_service().remove_relationship(relationship_id))),
            error_message="Relationship remove failed",
        )

    def run():
        _require_manager(request)
        payload = request_payload(request)
        payload["relationship_id"] = relationship_id
        return _checked_result(_service().update_relationship(payload))

    return _handle(run, error_message="Relationship update failed")


@csrf_exempt
@require_POST
def set_primary_relationship(request, relationship_id: int):
    return _handle(
        lambda: (_require_manager(request) or _checked_result(_service().set_primary_relationship(relationship_id))),
        error_message="Primary relationship update failed",
    )


@require_GET
def departments(request):
    include_sub_departments = _bool_param(request.GET.get("include_sub_departments"), False)
    return _handle(
        lambda: {"results": _service().departments(bool(include_sub_departments))},
        error_message="Department lookup failed",
    )


@require_GET
def sub_departments(_request, department_id: int):
    return _handle(lambda: {"results": _service().sub_departments(department_id)}, error_message="Sub-department lookup failed")


@require_GET
def role_types(_request):
    return _handle(lambda: {"results": _service().role_types()}, error_message="Role type lookup failed")


@require_GET
def reporting_types(_request):
    return _handle(lambda: {"results": _service().reporting_types()}, error_message="Reporting type lookup failed")


@require_GET
def orphans(_request):
    return _handle(lambda: {"results": _service().orphan_employees()}, error_message="Orphan employee lookup failed")
