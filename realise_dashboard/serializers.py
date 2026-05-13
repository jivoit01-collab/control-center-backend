from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class DateRangeInput:
    start_date: str
    end_date: str
    period: str = ""


@dataclass(frozen=True)
class DrillDownInput:
    start_date: str
    end_date: str
    u_type: str
    u_sub_group: str
    drill_by: str
    month: str = ""
    year: str = ""
    filters: dict[str, Any] | None = None


def parse_date_range(payload: dict[str, Any]) -> DateRangeInput:
    start_date = _date_string(payload.get("start_date"), "start_date")
    end_date = _date_string(payload.get("end_date"), "end_date")
    return DateRangeInput(start_date=start_date, end_date=end_date, period=str(payload.get("period") or ""))


def parse_drill_down(payload: dict[str, Any]) -> DrillDownInput:
    start_date = _date_string(payload.get("start_date"), "start_date")
    end_date = _date_string(payload.get("end_date"), "end_date")
    u_type = _required_text(payload.get("u_type"), "u_type").upper()
    u_sub_group = _required_text(payload.get("u_sub_group"), "u_sub_group").upper()
    drill_by = _required_text(payload.get("drill_by"), "drill_by")
    filters = payload.get("filters")
    if filters is not None and not isinstance(filters, dict):
        raise ValueError("filters must be an object")
    return DrillDownInput(
        start_date=start_date,
        end_date=end_date,
        u_type=u_type,
        u_sub_group=u_sub_group,
        drill_by=drill_by,
        month=str(payload.get("month") or ""),
        year=str(payload.get("year") or ""),
        filters=filters,
    )


def parse_targets(payload: dict[str, Any]) -> list[dict[str, Any]]:
    targets = payload.get("targets")
    if not isinstance(targets, list):
        raise ValueError("targets must be a list")
    return targets


def parse_month_year(payload: dict[str, Any] | None = None, *, month: str | None = None, year: str | None = None) -> tuple[int, int]:
    payload = payload or {}
    raw_month = month if month is not None else payload.get("month")
    raw_year = year if year is not None else payload.get("year")
    month_value = int(raw_month)
    year_value = int(raw_year)
    if month_value < 1 or month_value > 12:
        raise ValueError("month must be between 1 and 12")
    if year_value < 2000 or year_value > 2100:
        raise ValueError("year must be between 2000 and 2100")
    return month_value, year_value


def _date_string(value: Any, field: str) -> str:
    text = _required_text(value, field)
    try:
        datetime.strptime(text, "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError(f"{field} must be YYYY-MM-DD") from exc
    return text


def _required_text(value: Any, field: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise ValueError(f"{field} is required")
    return text
