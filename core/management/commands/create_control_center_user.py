from __future__ import annotations

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Create or update a Control Center login user."

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True)
        parser.add_argument("--password", required=True)
        parser.add_argument("--email", default="")
        parser.add_argument("--first-name", default="")
        parser.add_argument("--last-name", default="")
        parser.add_argument("--staff", action="store_true", help="Allow admin/edit actions in Control Center modules.")
        parser.add_argument("--superuser", action="store_true", help="Grant Django superuser access.")

    def handle(self, *args, **options):
        username = options["username"].strip()
        if not username:
            raise CommandError("username is required")

        User = get_user_model()
        user, created = User.objects.get_or_create(username=username)
        user.email = options["email"]
        user.first_name = options["first_name"]
        user.last_name = options["last_name"]
        user.is_staff = bool(options["staff"] or options["superuser"])
        user.is_superuser = bool(options["superuser"])
        user.set_password(options["password"])
        user.save()

        action = "Created" if created else "Updated"
        self.stdout.write(self.style.SUCCESS(f"{action} Control Center user '{username}'"))
