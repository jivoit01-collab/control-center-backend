from __future__ import annotations


class DatabaseConnectionError(Exception):
    """Base error for configured database connection failures."""


class UnsupportedDatabaseTypeError(DatabaseConnectionError):
    pass


class DatabaseInstanceNotFoundError(DatabaseConnectionError):
    pass


class CredentialError(DatabaseConnectionError):
    pass


class QueryExecutionError(DatabaseConnectionError):
    pass
