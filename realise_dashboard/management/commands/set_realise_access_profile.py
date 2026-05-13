from __future__ import annotations

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from realise_dashboard.models import RealiseAccessProfile


class Command(BaseCommand):
    help = "Attach optional Realise Dashboard access metadata to an existing Control Center user."

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True)
        parser.add_argument("--role", choices=["admin", "viewer"], default="viewer")
        parser.add_argument("--type-filter", choices=["", "PREMIUM", "COMMODITY"], default="")
        parser.add_argument("--can-edit", action="store_true")
        parser.add_argument("--display-name", default="")
        parser.add_argument("--inactive", action="store_true")

    def handle(self, *args, **options):
        username = options["username"].strip()
        if not username:
            raise CommandError("username is required")

        User = get_user_model()
        try:
            user = User.objects.get(username=username)
        except User.DoesNotExist as exc:
            raise CommandError(
                "Control Center user does not exist. Create it with create_control_center_user first."
            ) from exc

        RealiseAccessProfile.objects.update_or_create(
            user=user,
            defaults={
                "role": options["role"],
                "type_filter": options["type_filter"],
                "can_edit": options["can_edit"] or options["role"] == "admin",
                "display_name": options["display_name"] or user.get_full_name() or username,
                "is_active": not options["inactive"],
            },
        )

        self.stdout.write(self.style.SUCCESS(f"Updated Realise access profile for '{username}'"))
