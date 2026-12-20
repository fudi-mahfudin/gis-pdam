"""URL map: /api (Ninja), /tiles, /admin and /healthz, as routed by the proxy."""

from django.contrib import admin
from django.urls import path

from endpoints.api import api
from endpoints.views import healthz
from tiles.views import tile

urlpatterns = [
    path("api/", api.urls),
    path("tiles/<str:layer>/<int:z>/<int:x>/<int:y>.pbf", tile, name="tile"),
    path("admin/", admin.site.urls),
    path("healthz", healthz, name="healthz"),
]
