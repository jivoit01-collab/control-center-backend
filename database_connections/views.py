from __future__ import annotations

from django.conf import settings
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from core.http import api_error, api_response, request_payload

from .exceptions import DatabaseConnectionError
from .manager import DatabaseConnectionManager
from .models import DatabaseConnection
from .repositories import DatabaseConnectionRepository
from .serializers import clean_connection_payload, connection_to_dict
from .services.health_service import DatabaseHealthService
from .services.query_service import DatabaseQueryService


repository = DatabaseConnectionRepository()


@require_GET
def connection_types(_request):
    return api_response(
        {
            "results": [
                {"key": key, "label": label}
                for key, label in DatabaseConnection.DATABASE_TYPE_CHOICES
            ]
        }
    )


@csrf_exempt
@require_http_methods(["GET", "POST"])
def connections(request):
    if request.method == "GET":
        database_type = request.GET.get("type")
        return api_response(
            {
                "results": [
                    connection_to_dict(item)
                    for item in repository.list(database_type=database_type)
                ]
            }
        )

    try:
        payload = clean_connection_payload(request_payload(request))
        connection = repository.create(payload)
    except ValueError as exc:
        return api_error(str(exc), status=400)
    except Exception as exc:
        return api_error("Database connection could not be created", detail=str(exc))

    return api_response(connection_to_dict(connection), status=201)


@csrf_exempt
@require_http_methods(["DELETE", "GET", "PATCH"])
def connection_detail(request, key: str):
    try:
        connection = repository.get(key)
    except DatabaseConnection.DoesNotExist:
        return api_error("Database connection not found", status=404)

    if request.method == "GET":
        return api_response(connection_to_dict(connection))

    if request.method == "DELETE":
        if connection.last_health_status == DatabaseConnection.STATUS_HEALTHY:
            return api_error("Only unhealthy database connections can be deleted.", status=409)

        DatabaseConnectionManager().close_connection(connection.key)
        deleted_key = connection.key
        repository.delete(connection)
        return api_response({"status": "deleted", "key": deleted_key})

    try:
        previous_key = connection.key
        payload = clean_connection_payload(request_payload(request))
        connection = repository.update(connection, payload)
        manager = DatabaseConnectionManager()
        manager.close_connection(previous_key)
        if connection.key != previous_key:
            manager.close_connection(connection.key)
    except ValueError as exc:
        return api_error(str(exc), status=400)
    except Exception as exc:
        return api_error("Database connection could not be updated", detail=str(exc))

    return api_response(connection_to_dict(connection))


@csrf_exempt
@require_POST
def connection_health(_request, key: str):
    try:
        result = DatabaseHealthService().check(key)
        connection = repository.get(key)
    except DatabaseConnection.DoesNotExist:
        return api_error("Database connection not found", status=404)
    except DatabaseConnectionError as exc:
        return api_error("Database health check failed", detail=str(exc))

    return api_response({"connection": connection_to_dict(connection), "result": result})


@csrf_exempt
@require_POST
def connection_query(request, key: str):
    if not settings.DEBUG:
        return api_error("Ad-hoc query endpoint is disabled outside DEBUG.", status=403)

    try:
        payload = request_payload(request)
        sql = payload.get("sql", "")
        params = payload.get("params", [])
        if not sql:
            return api_error("SQL is required.")
        rows = DatabaseQueryService().execute(key, sql, params)
    except DatabaseConnectionError as exc:
        return api_error("Query failed", detail=str(exc))
    except Exception as exc:
        return api_error("Query failed", detail=str(exc))

    return api_response({"results": rows})
