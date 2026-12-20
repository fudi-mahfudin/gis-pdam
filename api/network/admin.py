"""/admin/: Admins edit Zone attributes and the Golongan Tarif lookup (schema.md § Golongan Tarif).

Writes go through `network_write`, so the triggers check them and the Edit History names the
Admin with operation `admin`. Nothing is deleted here: Customers and Nodes refer to both.
"""

from typing import Any

from django import forms
from django.contrib import admin
from django.db import connection
from django.http import HttpRequest

from network.models import ExportLog, GolonganTarif, Zone
from network.writes import network_write

OPERATION = "admin"


def kelompok_choices() -> list[tuple[str, str]]:
    """Kelompok's coded values (rule 9), in their spec order."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT value FROM network.coded_values WHERE domain = 'kelompok' ORDER BY sort_order"
        )
        return [(value, value) for (value,) in cursor.fetchall()]


class GolonganTarifForm(forms.ModelForm[GolonganTarif]):
    kelompok = forms.ChoiceField(choices=kelompok_choices)

    class Meta:
        model = GolonganTarif
        fields = ("code", "name", "kelompok")


@admin.register(Zone)
class ZoneAdmin(admin.ModelAdmin[Zone]):
    """Zone attributes only: Zones come from the Load, and their geometry is not edited here."""

    fields = ("code", "name", "supply_zone", "version")
    readonly_fields = ("version",)
    list_display = ("code", "name", "supply_zone")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def save_model(self, request: HttpRequest, obj: Zone, form: Any, change: bool) -> None:
        with network_write(request.user.get_username(), OPERATION) as cursor:
            cursor.execute(
                "UPDATE network.zones SET code = %s, name = %s, supply_zone = %s WHERE id = %s",
                [obj.code, obj.name, obj.supply_zone or None, obj.pk],
            )


@admin.register(GolonganTarif)
class GolonganTarifAdmin(admin.ModelAdmin[GolonganTarif]):
    form = GolonganTarifForm
    list_display = ("code", "name", "kelompok")

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def save_model(self, request: HttpRequest, obj: GolonganTarif, form: Any, change: bool) -> None:
        with network_write(request.user.get_username(), OPERATION) as cursor:
            if change:
                cursor.execute(
                    "UPDATE network.golongan_tarif SET code = %s, name = %s, kelompok = %s"
                    " WHERE id = %s",
                    [obj.code, obj.name, obj.kelompok, obj.pk],
                )
                return
            cursor.execute(
                "INSERT INTO network.golongan_tarif (code, name, kelompok)"
                " VALUES (%s, %s, %s) RETURNING id",
                [obj.code, obj.name, obj.kelompok],
            )
            row = cursor.fetchone()
            assert row is not None
            obj.pk = row[0]


@admin.register(ExportLog)
class ExportLogAdmin(admin.ModelAdmin[ExportLog]):
    """export_log, read-only (US-29): exports carry Customers' personal data (UU PDP 27/2022)."""

    list_display = ("at", "actor", "kind", "format", "layers", "table_name", "row_counts")
    list_filter = ("kind", "format")
    search_fields = ("actor", "table_name")
    date_hierarchy = "at"

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False
