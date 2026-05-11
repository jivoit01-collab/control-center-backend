from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from inventory.sync import InventorySyncService


class Command(BaseCommand):
    help = "Sync read-only SAP inventory data into the local Control Tower database."

    def add_arguments(self, parser):
        parser.add_argument(
            "--company",
            action="append",
            dest="companies",
            help="Company key to sync. Can be passed multiple times. Defaults to all companies.",
        )
        parser.add_argument(
            "--section",
            action="append",
            dest="sections",
            choices=["all", "master", "stock", "batches", "movements", "valuation", "aging"],
            help="Section to sync. Can be passed multiple times. Defaults to master, stock, batches.",
        )
        parser.add_argument(
            "--limit-stock",
            type=int,
            default=None,
            help="Limit stock rows for smoke tests.",
        )
        parser.add_argument(
            "--limit-batches",
            type=int,
            default=None,
            help="Limit batch rows for smoke tests.",
        )
        parser.add_argument(
            "--limit-movements",
            type=int,
            default=None,
            help="Limit movement rows for smoke tests.",
        )
        parser.add_argument(
            "--limit-valuation",
            type=int,
            default=None,
            help="Limit valuation rows for smoke tests.",
        )
        parser.add_argument(
            "--limit-aging",
            type=int,
            default=None,
            help="Limit aging rows for smoke tests.",
        )

    def handle(self, *args, **options):
        try:
            runs = InventorySyncService().sync(
                company_keys=options["companies"],
                sections=options["sections"],
                limit_stock=options["limit_stock"],
                limit_batches=options["limit_batches"],
                limit_movements=options["limit_movements"],
                limit_valuation=options["limit_valuation"],
                limit_aging=options["limit_aging"],
            )
        except Exception as exc:
            raise CommandError(str(exc)) from exc

        for run in runs:
            company = run.company.key if run.company else "all"
            self.stdout.write(
                self.style.SUCCESS(
                    f"{company}: {run.status}; read={run.records_read}; upserted={run.records_upserted}"
                )
            )
