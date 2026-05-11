from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from urllib.parse import urlparse

from django.conf import settings


@dataclass(frozen=True)
class SapCompany:
    key: str
    env_key: str
    label: str
    database: str


@dataclass(frozen=True)
class SapRuntimeConfig:
    hana_host: str
    hana_port: int
    hana_user: str
    hana_password: str
    service_layer_base_url: str
    service_layer_user: str
    service_layer_password: str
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


def service_layer_base_url(raw_url: str) -> str:
    raw_url = raw_url.rstrip("/")
    parsed = urlparse(raw_url)

    if parsed.path.rstrip("/").endswith("/b1s/v2"):
        return raw_url

    origin = f"{parsed.scheme}://{parsed.netloc}" if parsed.scheme and parsed.netloc else raw_url
    return f"{origin}/b1s/v2"


@lru_cache(maxsize=1)
def get_sap_config() -> SapRuntimeConfig:
    env = settings.SAP_ENV
    companies = []

    for env_key, database in sorted(env.items()):
        if not env_key.startswith("COMPANY_DB_"):
            continue
        if not database:
            continue
        companies.append(
            SapCompany(
                key=normalize_company_key(env_key),
                env_key=env_key,
                label=label_from_key(env_key),
                database=database,
            )
        )

    return SapRuntimeConfig(
        hana_host=env.get("HANA_HOST", ""),
        hana_port=int(env.get("HANA_PORT", "30015")),
        hana_user=env.get("HANA_USER", ""),
        hana_password=env.get("HANA_PASSWORD", ""),
        service_layer_base_url=service_layer_base_url(env.get("SL_URL", "")),
        service_layer_user=env.get("SL_USER", ""),
        service_layer_password=env.get("SL_PASSWORD", ""),
        companies=tuple(companies),
    )
