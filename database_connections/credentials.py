from __future__ import annotations

from django.conf import settings

from .exceptions import CredentialError


class CredentialResolver:
    """Resolve secrets by reference so raw passwords are not stored in database rows."""

    def get_password(self, secret_key: str) -> str:
        env = getattr(settings, "SAP_ENV", {})
        value = env.get(secret_key)
        if not value:
            raise CredentialError(f"Missing database password secret: {secret_key}")
        return value
