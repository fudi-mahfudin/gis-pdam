"""Authentication backend that gives the Admin role every permission (for Django admin)."""

from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.models import AnonymousUser, User
from django.db.models import Model

from accounts.roles import Role, role_of


class RoleBackend(ModelBackend):
    """ModelBackend, except that membership of group `admin` grants every permission.

    Roles are groups (docs/spec/architecture.md § API), so an Admin needs no per-model
    permission rows and no `is_staff` flag to manage users in /admin/.
    """

    def has_perm(self, user_obj: User | AnonymousUser, perm: str, obj: Model | None = None) -> bool:
        return role_of(user_obj) == Role.ADMIN or super().has_perm(user_obj, perm, obj)

    def has_module_perms(self, user_obj: User | AnonymousUser, app_label: str) -> bool:
        return role_of(user_obj) == Role.ADMIN or super().has_module_perms(user_obj, app_label)
