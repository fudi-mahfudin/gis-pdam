"""The three roles (GLOSSARY.md: Admin / Editor / Viewer), held as Django groups."""

from enum import StrEnum

from django.contrib.auth.models import AnonymousUser, User


class Role(StrEnum):
    """A role is the name of the Django group that grants it. Ordered from most to least."""

    ADMIN = "admin"
    EDITOR = "editor"
    VIEWER = "viewer"


ALL_ROLES = frozenset(Role)


def role_of(user: User | AnonymousUser) -> Role | None:
    """The user's role, or None for an anonymous, inactive or group-less user.

    A superuser counts as an Admin, so the account created by `createsuperuser` can sign in.
    A user in several role groups gets the highest.
    """
    if not user.is_authenticated or not user.is_active:
        return None
    if user.is_superuser:
        return Role.ADMIN
    group_names = set(user.groups.values_list("name", flat=True))
    return next((role for role in Role if role in group_names), None)
