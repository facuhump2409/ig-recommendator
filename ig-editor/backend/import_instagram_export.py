"""Import feed photos from a private Instagram HTML export into the local cache."""
import io
import hashlib
import re
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

from PIL import Image, ImageOps

from scraper import CACHE_DIR

POSTS_PAGE = re.compile(r"your_instagram_activity/media/posts(?:_(\d+))?\.html$")
POST_IMAGE = re.compile(r"media/posts/[^/\\]+\.(?:jpg|jpeg|png)$", re.IGNORECASE)
MAX_HTML_BYTES = 10 * 1024 * 1024
MAX_IMAGE_BYTES = 20 * 1024 * 1024


class ExportError(ValueError):
    pass


class PostImages(HTMLParser):
    def __init__(self):
        super().__init__()
        self.images = []

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            src = dict(attrs).get("src", "")
            if POST_IMAGE.fullmatch(src):
                self.images.append(src)


def import_export(archive, cache_dir: Path = CACHE_DIR) -> int:
    """Replace the cache only after all selected images have been validated."""
    cache_dir.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive) as export:
        pages = sorted(
            (info for info in export.infolist() if POSTS_PAGE.fullmatch(info.filename)),
            key=lambda info: (POSTS_PAGE.fullmatch(info.filename).group(1) is None,
                              int(POSTS_PAGE.fullmatch(info.filename).group(1) or 0)),
        )
        if not pages:
            raise ExportError("No se encontró la página de publicaciones del export HTML.")
        numbered_pages = [page for page in pages if POSTS_PAGE.fullmatch(page.filename).group(1) is not None]
        pages = numbered_pages or pages
        names = set()
        images = []
        for page in pages:
            if page.file_size > MAX_HTML_BYTES:
                raise ExportError("La página de publicaciones es demasiado grande.")
            parser = PostImages()
            parser.feed(export.read(page).decode("utf-8"))
            for name in parser.images:
                if name not in names:
                    names.add(name)
                    images.append(name)
        if not images:
            raise ExportError("No se encontraron fotos de publicaciones en el export.")

        with tempfile.TemporaryDirectory(prefix=".instagram-import-", dir=cache_dir.parent) as tmp:
            stage = Path(tmp) / "new"
            stage.mkdir(mode=0o700)
            hashes = set()
            for index, name in enumerate(images):
                try:
                    info = export.getinfo(name)
                except KeyError as exc:
                    raise ExportError("Falta una foto referenciada por el export.") from exc
                if info.file_size > MAX_IMAGE_BYTES:
                    raise ExportError("Una foto del export es demasiado grande.")
                try:
                    with Image.open(io.BytesIO(export.read(info))) as image:
                        image = ImageOps.exif_transpose(image).convert("RGB")
                        output = stage / f"{len(images) - index:08}.jpg"
                        image.save(output, format="JPEG")
                        digest = hashlib.sha256(output.read_bytes()).digest()
                        if digest in hashes:
                            output.unlink()
                        else:
                            hashes.add(digest)
                except (OSError, ValueError, Image.DecompressionBombError) as exc:
                    raise ExportError("No se pudo leer una foto del export.") from exc

            (stage / ".cache-id").write_text(uuid4().hex)
            backup = Path(tmp) / "previous"
            had_cache = cache_dir.exists()
            if had_cache:
                cache_dir.rename(backup)
            try:
                stage.rename(cache_dir)
            except OSError:
                if had_cache:
                    backup.rename(cache_dir)
                raise
    return len(hashes)
