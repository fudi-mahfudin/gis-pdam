"""`manage.py ensure_user <username> <role>`: create or reset a user with exactly one role.

The password is read from PDAM_USER_PASSWORD so it never shows in the process list. Used to
create the first Admin on a new install and by the dev and e2e seed scripts.
"""

import os
from typing import Any

from django.contrib.auth.models import Group, User
from django.contrib.auth.password_validation import validate_password
from django.core.management.base import BaseCommand, CommandError, CommandParser

from accounts.roles import Role


class Command(BaseCommand):
    help = "Create or reset a user with one role; password from PDAM_USER_PASSWORD."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("username")
        parser.add_argument("role", choices=[role.value for role in Role])

    def handle(self, *args: Any, **options: Any) -> None:
        password = os.environ.get("PDAM_USER_PASSWORD")
        if not password:
            raise CommandError("Set PDAM_USER_PASSWORD.")
        user, _ = User.objects.get_or_create(username=options["username"])
        validate_password(password, user)
        user.set_password(password)
        user.save()
        user.groups.set([Group.objects.get(name=options["role"])])
        self.stdout.write(f"{user.username}: {options['role']}")
