from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.db import transaction

from .constants import DEFAULT_TARGETS
from .models import RealiseDefaultTarget, RealiseMonthlyTarget, RealiseTargetAudit


class RealiseTargetService:
    def legacy_targets(self) -> dict[str, dict[str, float]]:
        merged: dict[str, dict[str, float]] = {
            key: {
                "target_sale": float(value["tgt_ltrs"]),
                "target_realise": float(value["tgt_rate"]),
            }
            for key, value in DEFAULT_TARGETS.items()
        }

        for target in RealiseDefaultTarget.objects.all():
            merged[f"{target.product_type}|{target.product_name}"] = {
                "target_sale": float(target.target_sale),
                "target_realise": float(target.target_realise),
                "difference6": float(target.difference6),
            }
        return merged

    @transaction.atomic
    def save_legacy_targets(self, targets: list[dict[str, Any]], updated_by: str) -> int:
        saved = 0
        for item in targets:
            product_type, product_name = split_product_key(str(item.get("key", "")))
            RealiseDefaultTarget.objects.update_or_create(
                product_type=product_type,
                product_name=product_name,
                defaults={
                    "target_sale": decimal_value(item.get("target_sale")),
                    "target_realise": decimal_value(item.get("target_realise")),
                    "difference6": decimal_value(item.get("difference6")),
                    "updated_by": updated_by,
                },
            )
            saved += 1
        return saved

    def monthly_targets(self, month: int, year: int) -> dict[str, dict[str, Any]]:
        merged: dict[str, dict[str, Any]] = {}
        default_overrides = {
            f"{target.product_type}|{target.product_name}": target
            for target in RealiseDefaultTarget.objects.all()
        }
        monthly_targets = {
            f"{target.product_type}|{target.product_name}": target
            for target in RealiseMonthlyTarget.objects.filter(month=month, year=year)
        }

        all_keys = set(DEFAULT_TARGETS) | set(default_overrides) | set(monthly_targets)
        for key in all_keys:
            monthly = monthly_targets.get(key)
            if monthly:
                merged[key] = {
                    "tgt_ltrs": float(monthly.tgt_ltrs),
                    "tgt_rate": float(monthly.tgt_rate),
                    "source": "database",
                }
                continue

            override = default_overrides.get(key)
            if override:
                merged[key] = {
                    "tgt_ltrs": float(override.target_sale),
                    "tgt_rate": float(override.target_realise),
                    "source": "default_override",
                }
                continue

            default = DEFAULT_TARGETS.get(key, {"tgt_ltrs": 0, "tgt_rate": 0})
            merged[key] = {
                "tgt_ltrs": float(default["tgt_ltrs"]),
                "tgt_rate": float(default["tgt_rate"]),
                "source": "default",
            }

        return dict(sorted(merged.items(), key=lambda item: (0 if item[0].startswith("PREMIUM|") else 1, item[0])))

    @transaction.atomic
    def save_monthly_targets(self, targets: list[dict[str, Any]], updated_by: str) -> int:
        saved = 0
        for item in targets:
            month = int(item.get("month"))
            year = int(item.get("year"))
            product_name = str(item.get("product_name", "")).strip().upper()
            product_type = str(item.get("product_type", "")).strip().upper()
            if not product_name or not product_type:
                raise ValueError("product_name and product_type are required")

            defaults = {
                "tgt_ltrs": decimal_value(item.get("tgt_ltrs")),
                "tgt_rate": decimal_value(item.get("tgt_rate")),
                "updated_by": updated_by,
            }
            target, created = RealiseMonthlyTarget.objects.get_or_create(
                month=month,
                year=year,
                product_type=product_type,
                product_name=product_name,
                defaults={**defaults, "created_by": updated_by},
            )
            old_values = None
            if not created:
                old_values = {
                    "tgt_ltrs": float(target.tgt_ltrs),
                    "tgt_rate": float(target.tgt_rate),
                }
                for field, value in defaults.items():
                    setattr(target, field, value)
                target.save(update_fields=["tgt_ltrs", "tgt_rate", "updated_by", "updated_at"])

            RealiseTargetAudit.objects.create(
                monthly_target=target,
                month=month,
                year=year,
                product_name=product_name,
                product_type=product_type,
                old_values=old_values,
                new_values={"tgt_ltrs": float(defaults["tgt_ltrs"]), "tgt_rate": float(defaults["tgt_rate"])},
                changed_by=updated_by,
            )
            saved += 1
        return saved

    @transaction.atomic
    def migrate_defaults(self, month: int, year: int, updated_by: str) -> dict[str, int]:
        seeded = 0
        skipped = 0
        for key, value in self.legacy_targets().items():
            product_type, product_name = split_product_key(key)
            target, created = RealiseMonthlyTarget.objects.get_or_create(
                month=month,
                year=year,
                product_type=product_type,
                product_name=product_name,
                defaults={
                    "tgt_ltrs": decimal_value(value.get("target_sale")),
                    "tgt_rate": decimal_value(value.get("target_realise")),
                    "created_by": updated_by,
                    "updated_by": updated_by,
                },
            )
            if created:
                seeded += 1
                RealiseTargetAudit.objects.create(
                    monthly_target=target,
                    month=month,
                    year=year,
                    product_name=product_name,
                    product_type=product_type,
                    old_values=None,
                    new_values={"tgt_ltrs": float(target.tgt_ltrs), "tgt_rate": float(target.tgt_rate)},
                    changed_by=updated_by,
                )
            else:
                skipped += 1
        return {"seeded": seeded, "skipped": skipped}


def targets_for_sales(month: int | None = None, year: int | None = None) -> dict[str, dict[str, Any]]:
    service = RealiseTargetService()
    if month and year:
        return {
            key: {"target_sale": value["tgt_ltrs"], "target_realise": value["tgt_rate"]}
            for key, value in service.monthly_targets(month, year).items()
        }
    return service.legacy_targets()


def split_product_key(key: str) -> tuple[str, str]:
    parts = key.split("|", 1)
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise ValueError(f"Invalid product key: {key}")
    return parts[0].strip().upper(), parts[1].strip().upper()


def decimal_value(value: Any) -> Decimal:
    if value is None or value == "":
        return Decimal("0")
    return Decimal(str(value))
