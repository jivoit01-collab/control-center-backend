from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class FmcgDashboardFilters:
    company: str | None
    date_from: date
    date_to: date
    channel: str | None = None
    region: str | None = None
    sku: str | None = None

    @classmethod
    def from_query(cls, query) -> "FmcgDashboardFilters":
        today = date.today()
        default_from = today - timedelta(days=180)

        return cls(
            company=(query.get("company") or "").strip() or None,
            date_from=_date_or_default(query.get("date_from"), default_from),
            date_to=_date_or_default(query.get("date_to"), today),
            channel=_clean(query.get("channel")),
            region=_clean(query.get("region")),
            sku=_clean(query.get("sku")),
        )

    def cache_key(self, namespace: str) -> str:
        return ":".join(
            [
                "fmcg",
                namespace,
                self.company or "default",
                self.date_from.isoformat(),
                self.date_to.isoformat(),
                self.channel or "all_channels",
                self.region or "all_regions",
                self.sku or "all_skus",
            ]
        )


def _clean(value: str | None) -> str | None:
    cleaned = (value or "").strip()
    return cleaned or None


def _date_or_default(value: str | None, fallback: date) -> date:
    if not value:
        return fallback
    try:
        return date.fromisoformat(value)
    except ValueError:
        return fallback

