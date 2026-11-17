from django.contrib import admin
from django.urls import include, path
from django.conf.urls.static import static
from django.conf import settings

from shop.views import serve_media

urlpatterns = [
    path(settings.ADMIN_URL, admin.site.urls),
    path("api/", include("shop.urls")),
]

if settings.STORAGES["default"]["BACKEND"] == "shop.storage.DatabaseStorage":
    # Uploaded images kept in the database are served by the API itself.
    urlpatterns.append(path(settings.MEDIA_URL.lstrip("/") + "<path:name>", serve_media))
else:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)  # only active when DEBUG=True
