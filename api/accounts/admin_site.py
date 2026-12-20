"""The /admin/ site, open to the Admin role rather than to `is_staff` users."""

from django import forms
from django.contrib import admin
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth.models import AbstractBaseUser, User
from django.http import HttpRequest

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
