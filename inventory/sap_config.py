from __future__ import annotations

import re
from dataclasses import dataclass

from django.db import OperationalError, ProgrammingError


@dataclass(frozen=True)
class SapCompany:
    key: str
    env_key: str
    label: str
    database: str
    connection_key: str = ""


@dataclass(frozen=True)
class SapRuntimeConfig:
    companies: tuple[SapCompany, ...]

    def company_for_key(self, value: str | None) -> SapCompany:
        if not self.companies:
            raise LookupError("No SAP company databases are configured.")

        if not value:
            return self.companies[0]

        normalized = normalize_company_key(value)
        for company in self.companies:
            if normalized in {
                company.key,
                normalize_company_key(company.env_key),
                normalize_company_key(company.database),
                normalize_company_key(company.connection_key),
            }:
                return company

        raise LookupError(f"Unknown SAP company '{value}'.")


def normalize_company_key(value: str) -> str:
    normalized = value.strip().lower()
    normalized = normalized.removeprefix("company_db_")
    normalized = re.sub(r"[^a-z0-9]+", "_", normalized)
    return normalized.strip("_")


def label_from_key(value: str) -> str:
    key = normalize_company_key(value)
    return " ".join(part.capitalize() for part in key.split("_"))


def _connection_companies() -> list[SapCompany]:
    try:
        from database_connections.models import DatabaseConnection
    except Exception:
        return []

    try:
        connections = DatabaseConnection.objects.filter(
            database_type=DatabaseConnection.TYPE_SAP_HANA,
            is_active=True,
        ).order_by("name", "key")
    except (OperationalError, ProgrammingError):
        return []

    companies: list[SapCompany] = []
    for connection in connections:
        schema = connection.schema_name or connection.database_name or connection.name
        if not schema:
            continue
        companies.append(
            SapCompany(
                key=normalize_company_key(schema),
                env_key=connection.key,
                label=connection.name or label_from_key(schema),
                database=schema,
                connection_key=connection.key,
            )
        )
    return companies


def get_sap_config() -> SapRuntimeConfig:
    return SapRuntimeConfig(
        companies=tuple(_connection_companies()),
    )
