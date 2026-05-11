from __future__ import annotations

from django.db import models
from django.utils import timezone


class SapCompany(models.Model):
    key = models.CharField(max_length=80, unique=True)
    env_key = models.CharField(max_length=120, unique=True)
    label = models.CharField(max_length=160)
    database = models.CharField(max_length=160, unique=True)
    hana_ok = models.BooleanField(default=False)
    service_layer_ok = models.BooleanField(default=False)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["label"]

    def __str__(self) -> str:
        return f"{self.label} ({self.database})"


class SapSyncRun(models.Model):
    STATUS_STARTED = "started"
    STATUS_SUCCESS = "success"
    STATUS_FAILED = "failed"

    STATUS_CHOICES = [
        (STATUS_STARTED, "Started"),
        (STATUS_SUCCESS, "Success"),
        (STATUS_FAILED, "Failed"),
    ]

    company = models.ForeignKey(SapCompany, null=True, blank=True, on_delete=models.SET_NULL)
    module = models.CharField(max_length=80, default="inventory")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_STARTED)
    sections = models.JSONField(default=list, blank=True)
    started_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True, blank=True)
    records_read = models.PositiveIntegerField(default=0)
    records_upserted = models.PositiveIntegerField(default=0)
    errors = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["-started_at"]
        indexes = [
            models.Index(fields=["module", "status"]),
            models.Index(fields=["started_at"]),
        ]

    def __str__(self) -> str:
        company = self.company.key if self.company else "all"
        return f"{self.module}:{company}:{self.status}:{self.started_at:%Y-%m-%d %H:%M:%S}"


class SapItemGroup(models.Model):
    company = models.ForeignKey(SapCompany, on_delete=models.CASCADE)
    group_code = models.IntegerField()
    group_name = models.CharField(max_length=240)
    locked = models.CharField(max_length=8, blank=True, default="")
    last_synced_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = [("company", "group_code")]
        ordering = ["company", "group_name"]

    def __str__(self) -> str:
        return f"{self.company.key}:{self.group_name}"


class SapWarehouse(models.Model):
    company = models.ForeignKey(SapCompany, on_delete=models.CASCADE)
    warehouse_code = models.CharField(max_length=80)
    warehouse_name = models.CharField(max_length=240, blank=True, default="")
    city = models.CharField(max_length=120, blank=True, default="")
    state = models.CharField(max_length=120, blank=True, default="")
    country = models.CharField(max_length=80, blank=True, default="")
    inactive = models.CharField(max_length=8, blank=True, default="")
    stock_rows = models.PositiveIntegerField(default=0)
    sku_count = models.PositiveIntegerField(default=0)
    on_hand = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    committed = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    ordered = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    inventory_value = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    low_stock_rows = models.PositiveIntegerField(default=0)
    out_of_stock_rows = models.PositiveIntegerField(default=0)
    last_synced_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = [("company", "warehouse_code")]
        ordering = ["company", "warehouse_code"]
        indexes = [
            models.Index(fields=["warehouse_code"]),
            models.Index(fields=["inventory_value"]),
        ]

    def __str__(self) -> str:
        return f"{self.company.key}:{self.warehouse_code}"


class SapItem(models.Model):
    company = models.ForeignKey(SapCompany, on_delete=models.CASCADE)
    item_code = models.CharField(max_length=120)
    item_name = models.CharField(max_length=400, blank=True, default="")
    foreign_name = models.CharField(max_length=400, blank=True, default="")
    item_group_code = models.IntegerField(null=True, blank=True)
    item_group_name = models.CharField(max_length=240, blank=True, default="")
    barcode = models.CharField(max_length=160, blank=True, default="")
    default_warehouse = models.CharField(max_length=80, blank=True, default="")
    supplier_code = models.CharField(max_length=120, blank=True, default="")
    purchase_item = models.CharField(max_length=8, blank=True, default="")
    sales_item = models.CharField(max_length=8, blank=True, default="")
    inventory_item = models.CharField(max_length=8, blank=True, default="")
    valid_for = models.CharField(max_length=8, blank=True, default="")
    frozen_for = models.CharField(max_length=8, blank=True, default="")
    min_level = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    max_level = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    avg_price = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    last_purchase_price = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    last_purchase_date = models.DateField(null=True, blank=True)
    warehouse_count = models.PositiveIntegerField(default=0)
    on_hand = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    committed = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    ordered = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    available = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    projected_available = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    inventory_value = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    stock_status = models.CharField(max_length=40, default="healthy")
    last_synced_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = [("company", "item_code")]
        ordering = ["company", "item_code"]
        indexes = [
            models.Index(fields=["item_code"]),
            models.Index(fields=["item_name"]),
            models.Index(fields=["stock_status"]),
            models.Index(fields=["inventory_value"]),
        ]

    def __str__(self) -> str:
        return f"{self.company.key}:{self.item_code}"


class SapItemWarehouseStock(models.Model):
    company = models.ForeignKey(SapCompany, on_delete=models.CASCADE)
    item_code = models.CharField(max_length=120)
    warehouse_code = models.CharField(max_length=80)
    item_name = models.CharField(max_length=400, blank=True, default="")
    item_group_name = models.CharField(max_length=240, blank=True, default="")
    warehouse_name = models.CharField(max_length=240, blank=True, default="")
    on_hand = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    committed = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    ordered = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    available = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    projected_available = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    min_stock = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    max_stock = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    min_order = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    avg_price = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    inventory_value = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    locked = models.CharField(max_length=8, blank=True, default="")
    stock_status = models.CharField(max_length=40, default="healthy")
    last_synced_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = [("company", "item_code", "warehouse_code")]
        ordering = ["company", "item_code", "warehouse_code"]
        indexes = [
            models.Index(fields=["item_code"]),
            models.Index(fields=["warehouse_code"]),
            models.Index(fields=["stock_status"]),
            models.Index(fields=["inventory_value"]),
        ]

    def __str__(self) -> str:
        return f"{self.company.key}:{self.item_code}:{self.warehouse_code}"


class SapBatchStock(models.Model):
    company = models.ForeignKey(SapCompany, on_delete=models.CASCADE)
    item_code = models.CharField(max_length=120)
    item_name = models.CharField(max_length=400, blank=True, default="")
    system_number = models.IntegerField()
    batch_number = models.CharField(max_length=160)
    warehouse_code = models.CharField(max_length=80, blank=True, default="")
    warehouse_name = models.CharField(max_length=240, blank=True, default="")
    manufacturing_date = models.DateField(null=True, blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    admission_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=40, blank=True, default="")
    batch_quantity = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    batch_balance = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    warehouse_quantity = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    committed_quantity = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    last_synced_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = [("company", "item_code", "system_number", "warehouse_code")]
        ordering = ["company", "item_code", "batch_number", "warehouse_code"]
        indexes = [
            models.Index(fields=["item_code"]),
            models.Index(fields=["batch_number"]),
            models.Index(fields=["warehouse_code"]),
            models.Index(fields=["expiry_date"]),
        ]

    def __str__(self) -> str:
        return f"{self.company.key}:{self.item_code}:{self.batch_number}"


class SapInventoryMovement(models.Model):
    company = models.ForeignKey(SapCompany, on_delete=models.CASCADE)
    movement_type = models.CharField(max_length=40)
    doc_entry = models.IntegerField()
    doc_num = models.IntegerField(null=True, blank=True)
    doc_date = models.DateField(null=True, blank=True)
    doc_status = models.CharField(max_length=20, blank=True, default="")
    card_code = models.CharField(max_length=120, blank=True, default="")
    card_name = models.CharField(max_length=240, blank=True, default="")
    journal_trans_id = models.IntegerField(null=True, blank=True)
    comments = models.TextField(blank=True, default="")
    line_num = models.IntegerField()
    item_code = models.CharField(max_length=120)
    item_name = models.CharField(max_length=400, blank=True, default="")
    warehouse_code = models.CharField(max_length=80, blank=True, default="")
    from_warehouse_code = models.CharField(max_length=80, blank=True, default="")
    to_warehouse_code = models.CharField(max_length=80, blank=True, default="")
    quantity_in = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    quantity_out = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    unit_price = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    line_total = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    last_synced_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = [("company", "movement_type", "doc_entry", "line_num")]
        ordering = ["company", "-doc_date", "-doc_entry", "line_num"]
        indexes = [
            models.Index(fields=["movement_type"]),
            models.Index(fields=["doc_date"]),
            models.Index(fields=["item_code"]),
            models.Index(fields=["warehouse_code"]),
            models.Index(fields=["journal_trans_id"]),
        ]

    def __str__(self) -> str:
        return f"{self.company.key}:{self.movement_type}:{self.doc_entry}:{self.line_num}"


class SapInventoryValuation(models.Model):
    company = models.ForeignKey(SapCompany, on_delete=models.CASCADE)
    trans_seq = models.IntegerField()
    trans_type = models.IntegerField(null=True, blank=True)
    created_by = models.IntegerField(null=True, blank=True)
    base_ref = models.CharField(max_length=120, blank=True, default="")
    doc_line_num = models.IntegerField(null=True, blank=True)
    doc_date = models.DateField(null=True, blank=True)
    create_date = models.DateField(null=True, blank=True)
    item_code = models.CharField(max_length=120)
    warehouse_code = models.CharField(max_length=80, blank=True, default="")
    in_qty = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    out_qty = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    price = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    currency = models.CharField(max_length=20, blank=True, default="")
    rate = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    open_stock = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    inventory_account = models.CharField(max_length=120, blank=True, default="")
    cost_account = models.CharField(max_length=120, blank=True, default="")
    cost_method = models.CharField(max_length=40, blank=True, default="")
    message_id = models.IntegerField(null=True, blank=True)
    trans_num = models.IntegerField(null=True, blank=True)
    layer_id = models.IntegerField(null=True, blank=True)
    root_id = models.IntegerField(null=True, blank=True)
    last_synced_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = [("company", "trans_seq")]
        ordering = ["company", "-doc_date", "-trans_seq"]
        indexes = [
            models.Index(fields=["trans_seq"]),
            models.Index(fields=["doc_date"]),
            models.Index(fields=["item_code"]),
            models.Index(fields=["warehouse_code"]),
            models.Index(fields=["trans_type"]),
            models.Index(fields=["trans_num"]),
        ]

    def __str__(self) -> str:
        return f"{self.company.key}:{self.trans_seq}:{self.item_code}"


class SapInventoryAgingSnapshot(models.Model):
    company = models.ForeignKey(SapCompany, on_delete=models.CASCADE)
    item_code = models.CharField(max_length=120)
    item_name = models.CharField(max_length=400, blank=True, default="")
    warehouse_code = models.CharField(max_length=80)
    warehouse_name = models.CharField(max_length=240, blank=True, default="")
    on_hand = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    inventory_value = models.DecimalField(max_digits=24, decimal_places=6, default=0)
    last_movement_date = models.DateField(null=True, blank=True)
    days_since_movement = models.IntegerField(null=True, blank=True)
    aging_bucket = models.CharField(max_length=40, default="unknown")
    last_synced_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = [("company", "item_code", "warehouse_code")]
        ordering = ["company", "-days_since_movement", "-inventory_value"]
        indexes = [
            models.Index(fields=["item_code"]),
            models.Index(fields=["warehouse_code"]),
            models.Index(fields=["aging_bucket"]),
            models.Index(fields=["days_since_movement"]),
        ]

    def __str__(self) -> str:
        return f"{self.company.key}:{self.item_code}:{self.warehouse_code}:{self.aging_bucket}"
