from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
import base64
import tempfile
import os
import json
import sqlite3
import logging
from datetime import datetime, timezone
from PIL import Image
import io

import asyncio
from contextlib import asynccontextmanager
import threading
from zipfile import BadZipFile

from scraper import get_cached_images
from analyzer import analyze_stories, analyze_feed_profile, get_feed_profile, is_valid_profile, FeedProfileError, DEFAULT_PROFILE
from import_instagram_export import import_export, ExportError
import pipeline
import vibe

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("ig-editor")

# Track feed profile analysis state
_feed_profile_status = {"running": False, "error": None}
_feed_profile_lock = threading.Lock()

@asynccontextmanager
async def lifespan(_app):
    yield
    await pipeline.close_client()


app = FastAPI(title="IG Editor", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DATA_DIR = Path("data")
CACHE_DIR = DATA_DIR / "profile_cache"
UPLOADS_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "analyses.db"

CACHE_DIR.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)


def get_db():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS analyses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            photo_count INTEGER NOT NULL,
            result_json TEXT NOT NULL,
            analysis_type TEXT NOT NULL DEFAULT 'feed'
        );
        CREATE TABLE IF NOT EXISTS analysis_thumbnails (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            analysis_id INTEGER NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
            photo_index INTEGER NOT NULL,
            thumbnail_b64 TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_thumbnails_analysis ON analysis_thumbnails(analysis_id, photo_index);
        CREATE TABLE IF NOT EXISTS feed_profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            score INTEGER,
            photo_count INTEGER NOT NULL,
            profile_json TEXT NOT NULL
        );
    """)
    vibe.init_tables(conn)
    # Migration: add analysis_type column if missing
    try:
        conn.execute("ALTER TABLE analyses ADD COLUMN analysis_type TEXT NOT NULL DEFAULT 'feed'")
    except sqlite3.OperationalError:
        pass  # column already exists
    # Migration: keep the on-disk profile usable as a snapshot when the table has none.
    has_snapshot = conn.execute("SELECT 1 FROM feed_profiles LIMIT 1").fetchone()
    file_profile = get_feed_profile()
    if not has_snapshot and is_valid_profile(file_profile):
        _insert_snapshot(conn, file_profile)
    elif not has_snapshot:
        _insert_snapshot(conn, DEFAULT_PROFILE)
    if vibe.get_active_policy(conn) is None:
        preset = vibe.PRESETS["viajero_editorial"]
        vibe.save_policy(conn, vibe.build_policy("viajero_editorial", "", preset))
    conn.commit()
    conn.close()


def _insert_snapshot(conn, profile: dict):
    conn.execute(
        "INSERT INTO feed_profiles (created_at, score, photo_count, profile_json) VALUES (?, ?, ?, ?)",
        (
            profile.get("_generated_at", datetime.now(timezone.utc).isoformat()),
            profile.get("score"),
            profile.get("_photo_count", 0),
            json.dumps(profile, ensure_ascii=False),
        ),
    )


def _row_to_snapshot(row) -> dict | None:
    if row is None:
        return None
    profile = json.loads(row["profile_json"])
    if not is_valid_profile(profile) or not row["photo_count"]:
        return None
    return {"id": row["id"], "created_at": row["created_at"], "photo_count": row["photo_count"], "profile": profile}


def get_snapshot(conn, snapshot_id: int | None = None) -> dict | None:
    """Return the requested snapshot, or the latest valid one."""
    if snapshot_id is not None:
        return _row_to_snapshot(conn.execute(
            "SELECT * FROM feed_profiles WHERE id = ?", (snapshot_id,)
        ).fetchone())
    for row in conn.execute("SELECT * FROM feed_profiles ORDER BY id DESC LIMIT 20"):
        snapshot = _row_to_snapshot(row)
        if snapshot:
            return snapshot
    return None


init_db()


def _run_feed_profile_bg(lock_acquired=False):
    """Run feed profile analysis in a background thread."""
    if not lock_acquired and not _feed_profile_lock.acquire(blocking=False):
        return
    _feed_profile_status["running"] = True
    _feed_profile_status["error"] = None
    try:
        photos = get_cached_images(limit=None)
        if not photos:
            raise FeedProfileError("No hay fotos del feed. Actualizá el feed primero.")
        profile = analyze_feed_profile(photos)
        marker = CACHE_DIR / ".cache-id"
        if marker.exists():
            profile["_cache_id"] = marker.read_text()
        conn = get_db()
        try:
            _insert_snapshot(conn, profile)
            conn.commit()
        finally:
            conn.close()
    except Exception as e:
        _feed_profile_status["error"] = str(e)
        log.warning("[feed-profile] Background error: %s", e)
    finally:
        _feed_profile_status["running"] = False
        _feed_profile_lock.release()


@app.post("/import-instagram")
async def import_instagram(archive: UploadFile = File(...)):
    if archive.size is not None and archive.size > 250 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="El archivo supera el límite de 250 MB.")
    if not _feed_profile_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Ya se está actualizando el perfil.")
    _feed_profile_status["running"] = True
    _feed_profile_status["error"] = None
    try:
        count = await asyncio.to_thread(import_export, archive.file)
    except (BadZipFile, UnicodeError, ExportError) as exc:
        _feed_profile_status["running"] = False
        _feed_profile_lock.release()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        _feed_profile_status["running"] = False
        _feed_profile_lock.release()
        raise
    finally:
        await archive.close()
    _thumb_cache.clear()
    threading.Thread(target=_run_feed_profile_bg, kwargs={"lock_acquired": True}, daemon=True).start()
    return {"status": "ok", "count": count}


@app.post("/feed-profile")
async def trigger_feed_profile():
    """Manually trigger feed profile analysis."""
    if not _feed_profile_lock.acquire(blocking=False):
        return {"status": "already_running"}
    _feed_profile_status["running"] = True
    _feed_profile_status["error"] = None
    threading.Thread(target=_run_feed_profile_bg, kwargs={"lock_acquired": True}, daemon=True).start()
    return {"status": "started"}


@app.get("/feed-profile")
async def read_feed_profile():
    """Get the latest valid feed profile snapshot and current status."""
    conn = get_db()
    try:
        snapshot = get_snapshot(conn)
    finally:
        conn.close()
    return {
        "profile": snapshot["profile"] if snapshot else None,
        "snapshot_id": snapshot["id"] if snapshot else None,
        "running": _feed_profile_status["running"],
        "error": _feed_profile_status["error"],
    }


@app.get("/feed-profile-history")
async def feed_profile_history():
    """Get all valid historical feed profiles for trend tracking."""
    conn = get_db()
    try:
        rows = conn.execute("SELECT * FROM feed_profiles ORDER BY created_at ASC").fetchall()
        history = []
        for r in rows:
            snapshot = _row_to_snapshot(r)
            if snapshot:
                history.append({
                    "id": r["id"],
                    "created_at": r["created_at"],
                    "score": r["score"],
                    "photo_count": r["photo_count"],
                    "profile": snapshot["profile"],
                })
        return {"history": history}
    finally:
        conn.close()


_thumb_cache: dict[str, tuple[float, str]] = {}


def _cached_thumbnail(path: str) -> str:
    mtime = os.path.getmtime(path)
    cached = _thumb_cache.get(path)
    if cached and cached[0] == mtime:
        return cached[1]
    with Image.open(path) as img:
        img.thumbnail((600, 600), Image.LANCZOS)
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=82)
    data = f"data:image/jpeg;base64,{base64.b64encode(buf.getvalue()).decode()}"
    _thumb_cache[path] = (mtime, data)
    return data


@app.get("/profile-cache")
async def profile_cache():
    images = get_cached_images()
    thumbs = await asyncio.gather(*(asyncio.to_thread(_cached_thumbnail, p) for p in images))
    return {"images": [
        {"path": p, "filename": os.path.basename(p), "data": d} for p, d in zip(images, thumbs)
    ]}


# ── Vibe settings ─────────────────────────────────────────────────────────

@app.get("/vibe")
async def read_vibe():
    conn = get_db()
    try:
        active = vibe.get_active_policy(conn)
    finally:
        conn.close()
    presets = [{"key": k, **v} for k, v in vibe.PRESETS.items()]
    return {"active": active, "presets": presets, "rubric": vibe.RUBRIC}


@app.post("/vibe/preview")
async def preview_vibe(data: dict):
    """Turn a preset and/or custom description into structured guidance for the owner to review."""
    preset = data.get("preset") or None
    custom_text = (data.get("custom_text") or "").strip()
    if preset is not None and preset not in vibe.PRESETS:
        raise HTTPException(status_code=400, detail="Preset desconocido")
    if len(custom_text) > vibe.MAX_CUSTOM_TEXT:
        raise HTTPException(status_code=400, detail=f"La descripción no puede superar {vibe.MAX_CUSTOM_TEXT} caracteres")
    if not preset and not custom_text:
        raise HTTPException(status_code=400, detail="Elegí un preset o escribí tu vibe")
    base = {k: vibe.PRESETS[preset][k] for k in vibe.GUIDANCE_FIELDS} if preset else None
    if not custom_text:
        return {"preset": preset, "custom_text": "", "guidance": base}
    try:
        raw = await pipeline.call_openclaw(pipeline.vibe_normalization_content(base, custom_text), max_tokens=1500)
        guidance = vibe.normalize_guidance(raw)
    except (pipeline.AnalysisError, vibe.PolicyError) as e:
        raise HTTPException(status_code=502, detail=f"No se pudo interpretar tu vibe: {e}")
    return {"preset": preset, "custom_text": custom_text, "guidance": guidance}


@app.post("/vibe")
async def save_vibe(data: dict):
    try:
        policy = vibe.build_policy(data.get("preset") or None, data.get("custom_text") or "", data.get("guidance") or {})
    except vibe.PolicyError as e:
        raise HTTPException(status_code=400, detail=str(e))
    conn = get_db()
    try:
        return vibe.save_policy(conn, policy)
    finally:
        conn.close()


# ── Analysis ──────────────────────────────────────────────────────────────

async def _read_uploads(photos: list[UploadFile], limit: int, max_side: int) -> list[bytes]:
    if not 1 <= len(photos) <= limit:
        raise HTTPException(status_code=400, detail=f"Subí entre 1 y {limit} fotos")
    raw = []
    for photo in photos:
        data = await photo.read(pipeline.MAX_UPLOAD_BYTES + 1)
        if len(data) > pipeline.MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail=f"'{photo.filename}' supera los 25 MB")
        raw.append(data)
    results = await asyncio.gather(
        *(asyncio.to_thread(pipeline.prepare_image, data, max_side) for data in raw),
        return_exceptions=True,
    )
    for photo, result in zip(photos, results):
        if isinstance(result, pipeline.UploadImageError):
            raise HTTPException(status_code=400, detail=f"'{photo.filename}': {result}")
        if isinstance(result, Exception):
            raise result
    return results


def _parse_reuse(reuse: str | None, count: int) -> dict[int, dict]:
    if not reuse:
        return {}
    try:
        items = json.loads(reuse)
        recs = {}
        for item in items:
            index = int(item["photo_index"])
            if not 1 <= index <= count:
                raise ValueError("photo_index fuera de rango")
            recs[index] = pipeline.validate_photo(item, index)
        return recs
    except (ValueError, KeyError, TypeError, pipeline.AnalysisError) as e:
        raise HTTPException(status_code=400, detail=f"Resultados previos inválidos: {e}")


@app.post("/analyze")
async def analyze(
    photos: list[UploadFile] = File(...),
    policy_id: int | None = Form(None),
    snapshot_id: int | None = Form(None),
    reuse: str | None = Form(None),
):
    """Stream NDJSON progress events, ending with the full result or an error."""
    conn = get_db()
    try:
        policy = vibe.get_policy(conn, policy_id) if policy_id else vibe.get_active_policy(conn)
        snapshot = get_snapshot(conn, snapshot_id)
    finally:
        conn.close()
    if policy is None:
        raise HTTPException(status_code=409, detail={"code": "no_vibe", "message": "Elegí tu vibe en Perfil antes de analizar."})
    if snapshot is None:
        raise HTTPException(status_code=409, detail={"code": "no_snapshot", "message": "No hay un perfil del feed válido. Actualizá el perfil antes de analizar."})

    images = await _read_uploads(photos, pipeline.MAX_FEED_PHOTOS, pipeline.ANALYSIS_SIDE)
    reused = _parse_reuse(reuse, len(images))
    marker = CACHE_DIR / ".cache-id"
    feed_paths = get_cached_images() if not marker.exists() or snapshot["profile"].get("_cache_id") == marker.read_text() else []
    queue: asyncio.Queue = asyncio.Queue()

    async def on_event(event: dict):
        await queue.put(event)

    async def run():
        try:
            result = await pipeline.analyze_feed(images, policy, snapshot, feed_paths, reused, on_event)
            await queue.put({"type": "result", "result": result})
        except Exception as e:
            log.exception("Feed analysis crashed")
            await queue.put({"type": "error", "error": f"Error inesperado: {e}"})

    async def stream():
        task = asyncio.create_task(run())
        try:
            yield json.dumps({"type": "start", "photo_count": len(images), "reused": sorted(reused)}) + "\n"
            while True:
                event = await queue.get()
                yield json.dumps(event, ensure_ascii=False) + "\n"
                if event["type"] in ("result", "error"):
                    break
        finally:
            if not task.done():
                task.cancel()

    return StreamingResponse(stream(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@app.post("/analyze-stories")
async def analyze_story_photos(photos: list[UploadFile] = File(...)):
    images = await _read_uploads(photos, pipeline.MAX_STORY_PHOTOS, 1600)
    temp_paths = []
    try:
        for data in images:
            with tempfile.NamedTemporaryFile(delete=False, suffix=".jpg", dir=str(UPLOADS_DIR)) as tmp:
                tmp.write(data)
                temp_paths.append(tmp.name)
        return await asyncio.to_thread(analyze_stories, temp_paths, get_cached_images())
    finally:
        for p in temp_paths:
            try:
                os.unlink(p)
            except OSError:
                pass


@app.post("/analyses")
async def save_analysis(data: dict):
    """Save an analysis result with photo thumbnails."""
    result_json = data.get("result")
    thumbnails = data.get("thumbnails", [])
    analysis_type = data.get("type", "feed")
    if not result_json:
        raise HTTPException(status_code=400, detail="Missing result")
    if result_json.get("complete") is False:
        raise HTTPException(status_code=409, detail="El análisis está incompleto; reintentá las fotos fallidas antes de guardar")

    conn = get_db()
    try:
        cur = conn.execute(
            "INSERT INTO analyses (created_at, photo_count, result_json, analysis_type) VALUES (?, ?, ?, ?)",
            (datetime.now(timezone.utc).isoformat(), len(thumbnails), json.dumps(result_json), analysis_type),
        )
        analysis_id = cur.lastrowid
        for thumb in thumbnails:
            conn.execute(
                "INSERT INTO analysis_thumbnails (analysis_id, photo_index, thumbnail_b64) VALUES (?, ?, ?)",
                (analysis_id, thumb["photo_index"], thumb["data"]),
            )
        conn.commit()
        return {"id": analysis_id, "status": "saved"}
    finally:
        conn.close()


@app.get("/analyses")
async def list_analyses():
    """List all saved analyses (newest first)."""
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT id, created_at, photo_count, analysis_type FROM analyses ORDER BY id DESC"
        ).fetchall()
        previews: dict[int, list] = {}
        for t in conn.execute("""
            SELECT analysis_id, photo_index, thumbnail_b64 FROM (
                SELECT analysis_id, photo_index, thumbnail_b64,
                       ROW_NUMBER() OVER (PARTITION BY analysis_id ORDER BY photo_index) AS n
                FROM analysis_thumbnails
            ) WHERE n <= 3
        """):
            previews.setdefault(t["analysis_id"], []).append({"photo_index": t["photo_index"], "data": t["thumbnail_b64"]})
        result = [{
            "id": row["id"],
            "created_at": row["created_at"],
            "photo_count": row["photo_count"],
            "analysis_type": row["analysis_type"],
            "preview_thumbnails": previews.get(row["id"], []),
        } for row in rows]
        return {"analyses": result}
    finally:
        conn.close()


@app.get("/analyses/{analysis_id}")
async def get_analysis(analysis_id: int):
    """Get a specific analysis with full results and thumbnails."""
    conn = get_db()
    try:
        row = conn.execute("SELECT * FROM analyses WHERE id = ?", (analysis_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Analysis not found")
        thumbs = conn.execute(
            "SELECT photo_index, thumbnail_b64 FROM analysis_thumbnails WHERE analysis_id = ? ORDER BY photo_index",
            (analysis_id,),
        ).fetchall()
        return {
            "id": row["id"],
            "created_at": row["created_at"],
            "photo_count": row["photo_count"],
            "analysis_type": row["analysis_type"] if "analysis_type" in row.keys() else "feed",
            "result": json.loads(row["result_json"]),
            "thumbnails": [{"photo_index": t["photo_index"], "data": t["thumbnail_b64"]} for t in thumbs],
        }
    finally:
        conn.close()


@app.delete("/analyses/{analysis_id}")
async def delete_analysis(analysis_id: int):
    conn = get_db()
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        cur = conn.execute("DELETE FROM analyses WHERE id = ?", (analysis_id,))
        conn.execute("DELETE FROM analysis_thumbnails WHERE analysis_id = ?", (analysis_id,))
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Analysis not found")
        return {"status": "deleted"}
    finally:
        conn.close()


# Serve frontend
static_path = Path("static/dist")
if static_path.exists():
    app.mount("/assets", StaticFiles(directory=str(static_path / "assets")), name="assets")

    @app.get("/")
    async def root():
        return FileResponse(str(static_path / "index.html"))

    @app.get("/{full_path:path}")
    async def spa(full_path: str):
        # Don't intercept API routes
        api_prefixes = ("import-instagram", "profile-cache", "analyze", "analyze-stories", "analyses", "feed-profile", "feed-profile-history", "vibe")
        if full_path.split("/")[0] in api_prefixes:
            raise HTTPException(status_code=404, detail="Not found")
        file = static_path / full_path
        if file.exists() and file.is_file():
            return FileResponse(str(file))
        return FileResponse(str(static_path / "index.html"))
