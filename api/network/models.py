"""Read-only ORM views of the `network` tables Admins edit in /admin/ (schema owned by dbmate).

`managed = False`: Django never creates or alters them, and never writes them through the ORM
(CODING_STANDARDS.md § api/ is thin); network/admin.py writes them with network/writes.py.
"""

from django.contrib.postgres.fields import ArrayField
from django.db import models


class Zone(models.Model):
    """Zone attributes (GLOSSARY.md). The geometry is not edited in the web MVP."""

    id = models.BigAutoField(primary_key=True)
    version = models.IntegerField()
    code = models.TextField(unique=True)
    name = models.TextField()
    supply_zone = models.TextField(blank=True)  # NULL in the DB reads as None

    class Meta:
        managed = False
        db_table = 'network"."zones'
        ordering = ("code",)

    def __str__(self) -> str:
        return f"{self.code} {self.name}"


class GolonganTarif(models.Model):
    """Golongan Tarif (GLOSSARY.md): tariff code, name and Kelompok."""

    id = models.BigAutoField(primary_key=True)
    version = models.IntegerField(default=1)
    code = models.TextField(unique=True)
    name = models.TextField()
    kelompok = models.TextField()

    class Meta:
        managed = False
        db_table = 'network"."golongan_tarif'
        ordering = ("code",)
        verbose_name = "Golongan Tarif"
        verbose_name_plural = "Golongan Tarif"

    def __str__(self) -> str:
        return f"{self.code} {self.name}"


class ExportLog(models.Model):
    """One export (US-29): who exported what and when. Written only by api/endpoints/exporting.py
    with SQL; read-only in /admin/, which only Admins reach."""

    id = models.BigAutoField(primary_key=True)
    at = models.DateTimeField()
    actor = models.TextField()
    kind = models.TextField()
    layers = ArrayField(models.TextField(), null=True)
    table_name = models.TextField(null=True)  # noqa: DJ001 -- NULL for a header export (dbmate's CHECK)
    format = models.TextField()
    scope = models.JSONField()
    filters = models.JSONField()
    row_counts = models.JSONField()

    class Meta:
        managed = False
        db_table = 'network"."export_log'
        ordering = ("-at",)
        verbose_name = "export log entry"
        verbose_name_plural = "export log"

    def __str__(self) -> str:
        return f"{self.at:%Y-%m-%d %H:%M} {self.actor} {self.kind}"
