from __future__ import annotations

import requests
import urllib3

from .sap_config import SapCompany, get_sap_config

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


class ServiceLayerClient:
    """Small SAP B1 Service Layer client for login and health checks."""

    def __init__(self) -> None:
        self.config = get_sap_config()

    def login(self, company: SapCompany) -> dict:
        response = requests.post(
            f"{self.config.service_layer_base_url}/Login",
            json={
                "CompanyDB": company.database,
                "UserName": self.config.service_layer_user,
                "Password": self.config.service_layer_password,
            },
            timeout=30,
            verify=False,
        )
        response.raise_for_status()
        return response.json()

    def health(self) -> list[dict]:
        results = []
        for company in self.config.companies:
            try:
                payload = self.login(company)
                results.append(
                    {
                        "company": company.key,
                        "label": company.label,
                        "database": company.database,
                        "service_layer": "ok" if payload.get("SessionId") else "unknown",
                    }
                )
            except requests.RequestException as exc:
                results.append(
                    {
                        "company": company.key,
                        "label": company.label,
                        "database": company.database,
                        "service_layer": "error",
                        "error": str(exc),
                    }
                )

        return results
