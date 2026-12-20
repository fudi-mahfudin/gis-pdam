from django.apps import AppConfig
from django.contrib.admin.apps import AdminConfig


class AccountsConfig(AppConfig):
    name = "accounts"

    def ready(self) -> None:
        from django.contrib.auth.signals import user_logged_in

        from accounts.session_policy import record_sign_in

        user_logged_in.connect(record_sign_in, dispatch_uid="pdam-record-sign-in")


class PdamAdminConfig(AdminConfig):
    default_site = "accounts.admin_site.PdamAdminSite"
