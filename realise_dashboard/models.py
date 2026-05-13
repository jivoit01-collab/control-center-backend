from __future__ import annotations

from django.conf import settings
from django.db import models


class RealiseAccessProfile(models.Model):
    ROLE_ADMIN = "admin"
    ROLE_VIEWER = "viewer"
    TYPE_PREMIUM = "PREMIUM"
    TYPE_COMMODITY = "COMMODITY"

    ROLE_CHOICES = [
        (ROLE_ADMIN, "Admin"),
        (ROLE_VIEWER, "Viewer"),
    ]
    TYPE_CHOICES = [
        ("", "All"),
        (TYPE_PREMIUM, "Premium"),
        (TYPE_COMMODITY, "Commodity"),
    ]

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="realise_access")
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default=ROLE_VIEWER)
    type_filter = models.CharField(max_length=20, choices=TYPE_CHOICES, blank=True, default="")
    can_edit = models.BooleanField(default=False)
    display_name = models.CharField(max_length=160, blank=True, default="")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["user__username"]

    def __str__(self) -> str:
        return f"{self.user.username} ({self.role})"


class RealiseDefaultTarget(models.Model):
    product_type = models.CharField(max_length=40)
    product_name = models.CharField(max_length=120)
    target_sale = models.DecimalField(max_digits=18, decimal_places=3, default=0)
    target_realise = models.DecimalField(max_digits=18, decimal_places=3, default=0)
    difference6 = models.DecimalField(max_digits=18, decimal_places=3, default=0)
    updated_by = models.CharField(max_length=150, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["product_type", "product_name"]
        constraints = [
            models.UniqueConstraint(fields=["product_type", "product_name"], name="unique_realise_default_target"),
        ]

    def __str__(self) -> str:
        return f"{self.product_type}|{self.product_name}"


class RealiseMonthlyTarget(models.Model):
    month = models.PositiveSmallIntegerField()
    year = models.PositiveIntegerField()
    product_name = models.CharField(max_length=120)
    product_type = models.CharField(max_length=40)
    tgt_ltrs = models.DecimalField(max_digits=18, decimal_places=3, default=0)
    tgt_rate = models.DecimalField(max_digits=18, decimal_places=3, default=0)
    created_by = models.CharField(max_length=150, blank=True, default="")
    updated_by = models.CharField(max_length=150, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["year", "month", "product_type", "product_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["month", "year", "product_type", "product_name"],
                name="unique_realise_monthly_target",
            ),
        ]
        indexes = [
            models.Index(fields=["year", "month"]),
            models.Index(fields=["product_type", "product_name"]),
        ]

    def __str__(self) -> str:
        return f"{self.month}/{self.year} {self.product_type}|{self.product_name}"


class RealiseTargetAudit(models.Model):
    monthly_target = models.ForeignKey(RealiseMonthlyTarget, null=True, blank=True, on_delete=models.SET_NULL)
    month = models.PositiveSmallIntegerField()
    year = models.PositiveIntegerField()
    product_name = models.CharField(max_length=120)
    product_type = models.CharField(max_length=40)
    old_values = models.JSONField(null=True, blank=True)
    new_values = models.JSONField(default=dict)
    changed_by = models.CharField(max_length=150, blank=True, default="")
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-changed_at"]
        indexes = [
            models.Index(fields=["year", "month"]),
            models.Index(fields=["changed_by"]),
        ]
