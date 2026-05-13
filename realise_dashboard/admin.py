from __future__ import annotations

from django.contrib import admin

from .models import (
    RealiseAccessProfile,
    RealiseDefaultTarget,
    RealiseMonthlyTarget,
    RealiseTargetAudit,
)


@admin.register(RealiseAccessProfile)
class RealiseAccessProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "type_filter", "can_edit", "is_active", "updated_at")
    list_filter = ("role", "type_filter", "can_edit", "is_active")
    search_fields = ("user__username", "display_name")


@admin.register(RealiseDefaultTarget)
class RealiseDefaultTargetAdmin(admin.ModelAdmin):
    list_display = ("product_type", "product_name", "target_sale", "target_realise", "updated_by", "updated_at")
    list_filter = ("product_type",)
    search_fields = ("product_name",)


@admin.register(RealiseMonthlyTarget)
class RealiseMonthlyTargetAdmin(admin.ModelAdmin):
    list_display = ("month", "year", "product_type", "product_name", "tgt_ltrs", "tgt_rate", "updated_by")
    list_filter = ("year", "month", "product_type")
    search_fields = ("product_name",)


@admin.register(RealiseTargetAudit)
class RealiseTargetAuditAdmin(admin.ModelAdmin):
    list_display = ("month", "year", "product_type", "product_name", "changed_by", "changed_at")
    list_filter = ("year", "month", "product_type")
    search_fields = ("product_name", "changed_by")
    readonly_fields = ("old_values", "new_values", "changed_at")
