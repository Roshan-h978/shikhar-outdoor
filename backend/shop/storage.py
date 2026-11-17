"""Keep uploaded images in the database.

Render's free plan wipes its disk on every restart and deploy, so files saved
there vanish. Storing them as rows in PostgreSQL keeps them for as long as the
database lives, with no extra service to sign up for. Large photos are scaled
down on the way in so the free database lasts.
"""
import io
import mimetypes

from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible
from PIL import Image, ImageOps

MAX_SIDE = 2000          # pixels; plenty for product pages and zoom
SHRINK_OVER = 600 * 1024  # re-encode anything bigger than this


def shrink_image(data, name):
    """Scale big photos down and re-encode them. Returns the original bytes if
    the file is already small or isn't an image Pillow can rewrite."""
    if len(data) <= SHRINK_OVER:
        return data
    try:
        with Image.open(io.BytesIO(data)) as img:
            fmt = img.format
            if fmt not in ("JPEG", "PNG", "WEBP"):
                return data
            img = ImageOps.exif_transpose(img)  # keep phone photos the right way up
            img.thumbnail((MAX_SIDE, MAX_SIDE))
            out = io.BytesIO()
            if fmt == "JPEG":
                img.convert("RGB").save(out, "JPEG", quality=85, optimize=True, progressive=True)
            elif fmt == "WEBP":
                img.save(out, "WEBP", quality=85, method=6)
            else:
                img.save(out, "PNG", optimize=True)
            smaller = out.getvalue()
            return smaller if len(smaller) < len(data) else data
    except Exception:
        return data


@deconstructible
class DatabaseStorage(Storage):
    """A Django storage backend whose files are rows in shop.StoredFile."""

    def _model(self):
        from .models import StoredFile  # models import storage indirectly; avoid a cycle
        return StoredFile

    def _open(self, name, mode="rb"):
        row = self._model().objects.get(name=name)
        return ContentFile(bytes(row.content), name=name)

    def _save(self, name, content):
        content.seek(0)
        data = shrink_image(content.read(), name)
        name = self.get_available_name(name)
        ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
        self._model().objects.create(name=name, content=data, content_type=ctype, size=len(data))
        return name

    def exists(self, name):
        return self._model().objects.filter(name=name).exists()

    def delete(self, name):
        if name:
            self._model().objects.filter(name=name).delete()

    def size(self, name):
        return self._model().objects.only("size").get(name=name).size

    def url(self, name):
        from django.conf import settings
        return f"{settings.MEDIA_URL}{name}"
