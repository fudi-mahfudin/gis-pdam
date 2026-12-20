"""Read-only ORM views of the `network` tables Admins edit in /admin/ (schema owned by dbmate).

`managed = False`: Django never creates or alters them, and never writes them through the ORM
(CODING_STANDARDS.md § api/ is thin); network/admin.py writes them with network/writes.py.
"""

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
