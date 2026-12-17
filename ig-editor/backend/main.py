from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
import shutil
import base64
import tempfile
import os
import json
import sqlite3
from datetime import datetime, timezone
from PIL import Image
import io

import asyncio
import threading

from scraper import scrape_profile, get_cached_images
from analyzer import analyze_photos, analyze_stories, analyze_feed_profile, get_feed_profile

# Track feed profile analysis state
_feed_profile_status = {"running": False, "error": None}

app = FastAPI(title="IG Editor")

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
        CREATE TABLE IF NOT EXISTS feed_profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            score INTEGER,
            photo_count INTEGER NOT NULL,
            profile_json TEXT NOT NULL
        );
    """)
    # Migration: add analysis_type column if missing
    try:
        conn.execute("ALTER TABLE analyses ADD COLUMN analysis_type TEXT NOT NULL DEFAULT 'feed'")
        conn.commit()
    except Exception:
        pass  # column already exists
    conn.commit()
    conn.close()


init_db()


def _run_feed_profile_bg():
    """Run feed profile analysis in a background thread."""
    _feed_profile_status["running"] = True
    _feed_profile_status["error"] = None
    try:
        photos = get_cached_images()
        if photos:
            profile = analyze_feed_profile(photos)
            # Save to history DB
            conn = get_db()
            try:
                conn.execute(
                    "INSERT INTO feed_profiles (created_at, score, photo_count, profile_json) VALUES (?, ?, ?, ?)",
                    (
                        profile.get("_generated_at", datetime.now(timezone.utc).isoformat()),
                        profile.get("score"),
                        profile.get("_photo_count", len(photos)),
                        json.dumps(profile, ensure_ascii=False),
                    ),
                )
                conn.commit()
            finally:
                conn.close()
    except Exception as e:
        _feed_profile_status["error"] = str(e)
        print(f"[feed-profile] Background error: {e}")
    finally:
        _feed_profile_status["running"] = False


@app.post("/scrape")
async def scrape():
    try:
        images = scrape_profile()
        # Auto-trigger feed profile analysis in background
        threading.Thread(target=_run_feed_profile_bg, daemon=True).start()
        return {"status": "ok", "count": len(images), "images": images, "feed_profile_started": True}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/feed-profile")
async def trigger_feed_profile():
    """Manually trigger feed profile analysis."""
    if _feed_profile_status["running"]:
        return {"status": "already_running"}
    threading.Thread(target=_run_feed_profile_bg, daemon=True).start()
    return {"status": "started"}


@app.get("/feed-profile")
async def read_feed_profile():
    """Get the saved feed profile and current status."""
    profile = get_feed_profile()
    return {
        "profile": profile,
        "running": _feed_profile_status["running"],
        "error": _feed_profile_status["error"],
    }


@app.get("/feed-profile-history")
async def feed_profile_history():
    """Get all historical feed profiles for trend tracking."""
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT id, created_at, score, photo_count, profile_json FROM feed_profiles ORDER BY created_at ASC"
        ).fetchall()
        return {
            "history": [
                {
                    "id": r["id"],
                    "created_at": r["created_at"],
                    "score": r["score"],
                    "photo_count": r["photo_count"],
                    "profile": json.loads(r["profile_json"]),
                }
                for r in rows
            ]
        }
    finally:
        conn.close()


@app.get("/profile-cache")
async def profile_cache():
    images = get_cached_images()
    result = []
    for path in images:
        with open(path, "rb") as f:
            img = Image.open(f)
            img.thumbnail((600, 600), Image.LANCZOS)
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=82)
            b64 = base64.b64encode(buf.getvalue()).decode()
        result.append({
            "path": path,
            "filename": os.path.basename(path),
            "data": f"data:image/jpeg;base64,{b64}"
        })
    return {"images": result}


@app.post("/analyze")
async def analyze(photos: list[UploadFile] = File(...)):
    if len(photos) > 10:
        raise HTTPException(status_code=400, detail="Max 10 photos")

    # Save uploaded photos to temp
    temp_paths = []
    try:
        for photo in photos:
            suffix = Path(photo.filename).suffix or ".jpg"
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix, dir=str(UPLOADS_DIR))
            content = await photo.read()
            tmp.write(content)
            tmp.close()
            temp_paths.append(tmp.name)

        profile_photos = get_cached_images()
        result = analyze_photos(temp_paths, profile_photos)
        return result

    finally:
        for p in temp_paths:
            try:
                os.unlink(p)
            except:
                pass


@app.post("/analyze-stories")
async def analyze_story_photos(photos: list[UploadFile] = File(...)):
    if len(photos) > 5:
        raise HTTPException(status_code=400, detail="Max 5 photos for stories")

    temp_paths = []
    try:
        for photo in photos:
            suffix = Path(photo.filename).suffix or ".jpg"
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix, dir=str(UPLOADS_DIR))
            content = await photo.read()
            tmp.write(content)
            tmp.close()
            temp_paths.append(tmp.name)

        profile_photos = get_cached_images()
        result = analyze_stories(temp_paths, profile_photos)
        return result

    finally:
        for p in temp_paths:
            try:
                os.unlink(p)
            except:
                pass
@app.post("/analyses")
async def save_analysis(data: dict):
    """Save an analysis result with photo thumbnails."""
    result_json = data.get("result")
    thumbnails = data.get("thumbnails", [])
    analysis_type = data.get("type", "feed")
    if not result_json:
        raise HTTPException(status_code=400, detail="Missing result")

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
            "SELECT id, created_at, photo_count FROM analyses ORDER BY id DESC"
        ).fetchall()
        result = []
        for row in rows:
            thumbs = conn.execute(
                "SELECT photo_index, thumbnail_b64 FROM analysis_thumbnails WHERE analysis_id = ? ORDER BY photo_index LIMIT 3",
                (row["id"],),
            ).fetchall()
            result.append({
                "id": row["id"],
                "created_at": row["created_at"],
                "photo_count": row["photo_count"],
                "analysis_type": row["analysis_type"] if "analysis_type" in row.keys() else "feed",
                "preview_thumbnails": [{"photo_index": t["photo_index"], "data": t["thumbnail_b64"]} for t in thumbs],
            })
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
        api_prefixes = ("scrape", "profile-cache", "analyze", "analyze-stories", "analyses", "feed-profile", "feed-profile-history")
        if full_path.split("/")[0] in api_prefixes:
            raise HTTPException(status_code=404, detail="Not found")
        file = static_path / full_path
        if file.exists() and file.is_file():
            return FileResponse(str(file))
        return FileResponse(str(static_path / "index.html"))
