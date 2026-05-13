from __future__ import annotations

from django.db import migrations, models
from django.utils.text import slugify


def normalize_keys(apps, _schema_editor):
    DatabaseConnection = apps.get_model("database_connections", "DatabaseConnection")
    used_keys = set()

    for connection in DatabaseConnection.objects.order_by("id"):
        current_key = connection.key or ""
        base_key = slugify(current_key)
        if base_key != current_key:
            base_key = slugify(connection.name) or base_key
        if not base_key:
            base_key = f"database-{connection.id}"

        candidate = base_key
        suffix = 2
        while candidate in used_keys or DatabaseConnection.objects.filter(key=candidate).exclude(id=connection.id).exists():
            candidate = f"{base_key}-{suffix}"
            suffix += 1

        used_keys.add(candidate)
        if connection.key != candidate:
            connection.key = candidate
            connection.save(update_fields=["key"])


class Migration(migrations.Migration):

    dependencies = [
        ("database_connections", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="databaseconnection",
            name="database_name",
            field=models.CharField(blank=True, default="", max_length=160),
        ),
        migrations.RunPython(normalize_keys, migrations.RunPython.noop),
    ]
