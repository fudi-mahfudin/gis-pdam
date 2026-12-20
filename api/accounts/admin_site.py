"""The /admin/ site, open to the Admin role rather than to `is_staff` users."""

from collections.abc import Callable
from functools import wraps
from typing import Any, cast

from django import forms
from django.contrib import admin
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth.models import AbstractBaseUser, User
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest, HttpResponse

from accounts.roles import Role, role_of


class AdminRoleAuthenticationForm(AdminAuthenticationForm):
    def confirm_login_allowed(self, user: AbstractBaseUser) -> None:
        if not isinstance(user, User) or role_of(user) != Role.ADMIN:
            raise forms.ValidationError(
                self.error_messages["invalid_login"],
                code="invalid_login",
                params={"username": self.username_field.verbose_name},
            )


class PdamAdminSite(admin.AdminSite):
    site_header = "PDAM Web GIS administration"
    site_title = "PDAM Web GIS"
    login_form = AdminRoleAuthenticationForm

    def has_permission(self, request: HttpRequest) -> bool:
        return role_of(request.user) == Role.ADMIN

    def admin_view[V: Callable[..., Any]](self, view: V, cacheable: bool = False) -> V:
        """A signed-in Editor or Viewer gets 403 (US-02, S6), not the login form again."""
        inner = super().admin_view(view, cacheable)

        @wraps(view)
        def guarded(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
            if request.user.is_authenticated and not self.has_permission(request):
                raise PermissionDenied
            response: HttpResponse = inner(request, *args, **kwargs)
            return response

        return cast(V, guarded)
