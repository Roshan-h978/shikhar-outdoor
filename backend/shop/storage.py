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


RESPONSIVE_WIDTHS = (320, 640, 960, 1280, 1920)


def variant_for(row, width):
    """A WebP copy of an image row at most `width` pixels wide, made once and stored.

    Returns the original row when it is already that small. Variant names end in
    "@<width>.webp" and are deleted along with the original.
    """
    from django.db import IntegrityError, transaction
    from .models import StoredFile

    name = f"{row.name}@{width}.webp"
    found = StoredFile.objects.filter(name=name).only("content", "content_type", "size", "created_at").first()
    if found:
        return found
    try:
        with Image.open(io.BytesIO(bytes(row.content))) as img:
            if img.width <= width:
                return row
            img = ImageOps.exif_transpose(img)
            img.thumbnail((width, width * 4))
            out = io.BytesIO()
            img.convert("RGBA" if img.mode in ("RGBA", "LA", "P") else "RGB").save(out, "WEBP", quality=80, method=4)
    except Exception:
        return row
    data = out.getvalue()
    if len(data) >= row.size:
        return row  # a smaller copy that isn't smaller is pointless
    try:
        with transaction.atomic():
            return StoredFile.objects.create(name=name, content=data, content_type="image/webp", size=len(data))
    except IntegrityError:  # another request made it first
        return StoredFile.objects.get(name=name)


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
            # The file and every resized copy of it.
            self._model().objects.filter(name=name).delete()
            self._model().objects.filter(name__startswith=f"{name}@").delete()

    def size(self, name):
        return self._model().objects.only("size").get(name=name).size

    def url(self, name):
        from django.conf import settings
        return f"{settings.MEDIA_URL}{name}"
