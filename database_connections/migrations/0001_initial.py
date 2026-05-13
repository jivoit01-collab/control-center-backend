# Generated manually for the database_connections app.

from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="DatabaseConnection",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("key", models.SlugField(max_length=100, unique=True)),
                ("name", models.CharField(max_length=160)),
                (
                    "database_type",
                    models.CharField(
                        choices=[
                            ("postgresql", "PostgreSQL"),
                            ("sap_hana", "SAP HANA"),
                            ("sql_server", "Microsoft SQL Server"),
                        ],
                        max_length=40,
                    ),
                ),
                ("environment", models.CharField(default="dev", max_length=40)),
                ("host", models.CharField(max_length=255)),
                ("port", models.PositiveIntegerField()),
                ("database_name", models.CharField(max_length=160)),
                ("schema_name", models.CharField(blank=True, default="", max_length=160)),
                ("username", models.CharField(max_length=160)),
                ("password_secret_key", models.CharField(max_length=255)),
                ("pool_min_size", models.PositiveIntegerField(default=1)),
                ("pool_max_size", models.PositiveIntegerField(default=5)),
                ("connect_timeout_seconds", models.PositiveIntegerField(default=15)),
                ("options", models.JSONField(blank=True, default=dict)),
                ("is_active", models.BooleanField(default=True)),
                ("last_health_status", models.CharField(default="unknown", max_length=40)),
                ("last_health_error", models.TextField(blank=True, default="")),
                ("last_checked_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "ordering": ["database_type", "name"],
            },
        ),
        migrations.AddIndex(
            model_name="databaseconnection",
            index=models.Index(fields=["key"], name="database_co_key_83c5fd_idx"),
        ),
        migrations.AddIndex(
            model_name="databaseconnection",
            index=models.Index(fields=["database_type", "is_active"], name="database_co_databas_e3a443_idx"),
        ),
        migrations.AddIndex(
            model_name="databaseconnection",
            index=models.Index(fields=["environment"], name="database_co_environ_974a20_idx"),
        ),
    ]
