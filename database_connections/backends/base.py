from __future__ import annotations

from abc import ABC, abstractmethod
import threading
from typing import Any, Iterable


class BaseDatabaseBackend(ABC):
    def __init__(self, config, password: str):
        self.config = config
        self.password = password
        self._execute_lock = threading.RLock()

    @abstractmethod
    def connect(self):
        raise NotImplementedError

    @abstractmethod
    def close(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def execute(self, sql: str, params: Iterable[Any] | None = None) -> list[dict[str, Any]]:
        raise NotImplementedError

    @abstractmethod
    def health_check(self) -> dict[str, Any]:
        raise NotImplementedError
