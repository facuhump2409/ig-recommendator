import io
import zipfile

import pytest
from PIL import Image

import analyzer
import import_instagram_export
from conftest import VALID_PROFILE, jpeg_bytes


def export_bytes(count=3, missing=False):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        refs = "".join(f'<img src="media/posts/{i}.jpg">' for i in range(count))
        archive.writestr("your_instagram_activity/media/posts_1.html", refs)
        for i in range(count - int(missing)):
            archive.writestr(f"media/posts/{i}.jpg", jpeg_bytes(((i * 7) % 256, (i * 37) % 256, (i * 73) % 256)))
        archive.writestr("personal_information/private.txt", "not imported")
    return buf.getvalue()


def test_import_uses_all_post_images_and_replaces_cache(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "old.jpg").write_bytes(b"old")
    archive = io.BytesIO(export_bytes(count=30))

    assert import_instagram_export.import_export(archive, cache) == 30

    images = sorted(cache.glob("*.jpg"), reverse=True)
    assert len(images) == 30
    assert not (cache / "old.jpg").exists()
    assert (cache / ".cache-id").read_text()
    with Image.open(images[0]) as image:
        assert image.getexif() == {}
    assert not list(cache.rglob("private.txt"))


def test_import_excludes_metadata_images_and_unreferenced_media(tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("your_instagram_activity/media/posts_1.html", '<img src="media/posts/first.jpg">')
        archive.writestr("your_instagram_activity/media/posts.html", '<img src="media/posts/second.jpg">')
        for i, name in enumerate(("first", "second", "third")):
            archive.writestr(f"media/posts/{name}.jpg", jpeg_bytes((i * 70, 30, 40)))
    buf.seek(0)
    assert import_instagram_export.import_export(buf, tmp_path / "cache") == 1


def test_import_falls_back_to_posts_page_when_not_numbered(tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("your_instagram_activity/media/posts.html", '<img src="media/posts/a.jpg">')
        archive.writestr("media/posts/a.jpg", jpeg_bytes())
    buf.seek(0)
    assert import_instagram_export.import_export(buf, tmp_path / "cache") == 1


def test_import_deduplicates_distinct_paths_with_the_same_photo(tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("your_instagram_activity/media/posts_1.html",
                         '<img src="media/posts/a.jpg"><img src="media/posts/b.jpg"><img src="media/posts/c.jpg">')
        archive.writestr("media/posts/a.jpg", jpeg_bytes((20, 50, 80)))
        archive.writestr("media/posts/b.jpg", jpeg_bytes((20, 50, 80)))
        archive.writestr("media/posts/c.jpg", jpeg_bytes((180, 90, 40)))
    buf.seek(0)
    cache = tmp_path / "cache"
    assert import_instagram_export.import_export(buf, cache) == 2
    assert len(list(cache.glob("*.jpg"))) == 2


def test_failed_import_preserves_old_cache(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "old.jpg").write_bytes(b"old")
    with pytest.raises(import_instagram_export.ExportError, match="Falta una foto"):
        import_instagram_export.import_export(io.BytesIO(export_bytes(missing=True)), cache)
    assert (cache / "old.jpg").read_bytes() == b"old"
    assert sorted(p.name for p in cache.iterdir()) == ["old.jpg"]


def test_import_endpoint_creates_snapshot_from_all_images(client, app_env, monkeypatch):
    captured = []
    def fake_analyze(paths):
        captured.extend(paths)
        return {**VALID_PROFILE, "_photo_count": len(paths)}
    monkeypatch.setattr(app_env, "analyze_feed_profile", fake_analyze)
    response = client.post("/import-instagram", files={"archive": ("export.zip", export_bytes(30), "application/zip")})
    assert response.status_code == 200
    assert response.json()["count"] == 30
    with app_env._feed_profile_lock:
        pass
    assert len(captured) == 30
    snapshot = client.get("/feed-profile").json()["profile"]
    assert snapshot["_photo_count"] == 30
    assert snapshot["_cache_id"] == (app_env.CACHE_DIR / ".cache-id").read_text()


def test_profile_analysis_refuses_partial_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(analyzer, "FEED_PROFILE_PATH", tmp_path / "profile.json")
    monkeypatch.setattr(analyzer, "_analyze_feed_batch", lambda index, chunk: (dict(VALID_PROFILE), len(chunk)) if index == 0 else (None, 0))
    with pytest.raises(analyzer.FeedProfileError, match="todas las fotos"):
        analyzer.analyze_feed_profile([str(i) for i in range(9)])
    assert not analyzer.FEED_PROFILE_PATH.exists()


def test_default_profile_and_vibe_are_initialized(tmp_path, monkeypatch):
    import importlib
    import sys
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data").mkdir()
    sys.modules.pop("main", None)
    main = importlib.import_module("main")
    conn = main.get_db()
    try:
        assert main.get_snapshot(conn)["profile"]["_source"] == "local_ai_reviewed"
        assert main.vibe.get_active_policy(conn)["preset"] == "viajero_editorial"
    finally:
        conn.close()
