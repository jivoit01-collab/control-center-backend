from __future__ import annotations

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Phase 1 placeholder for incremental SAP-to-analytics FMCG sync orchestration."

    def add_arguments(self, parser):
        parser.add_argument("--company", default="", help="Optional SAP company key.")
        parser.add_argument("--dry-run", action="store_true", help="Print the sync plan without writing.")

    def handle(self, *args, **options):
        company = options["company"] or "default"
        mode = "dry-run" if options["dry_run"] else "plan"
        self.stdout.write(
            self.style.SUCCESS(
                f"FMCG analytics sync {mode} ready for company '{company}'. "
                "Wire this command to PostgreSQL analytics tables after schema deployment."
            )
        )

