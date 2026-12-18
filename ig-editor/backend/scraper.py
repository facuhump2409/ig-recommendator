import instaloader
import os
import shutil
from pathlib import Path

CACHE_DIR = Path("data/profile_cache")
USERNAME = "facuhump"

def scrape_profile() -> list[str]:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    # Clear old cache
    for f in CACHE_DIR.glob("*.jpg"):
        f.unlink()

    L = instaloader.Instaloader(
        download_videos=False,
        download_video_thumbnails=False,
        download_geotags=False,
        download_comments=False,
        save_metadata=False,
        post_metadata_txt_pattern="",
        filename_pattern="{date_utc}_UTC",
        dirname_pattern=str(CACHE_DIR),
        quiet=True,
    )

    # Load saved session
    session_file = Path.home() / ".config/instaloader/session-facuhump"
    if session_file.exists():
        L.load_session_from_file(USERNAME, str(session_file))

    profile = instaloader.Profile.from_username(L.context, USERNAME)
    posts = []
    for post in profile.get_posts():
        if len(posts) >= 24:
            break
        if not post.is_video:
            posts.append(post)

    for post in posts:
        L.download_post(post, target=CACHE_DIR)

    # Return sorted list of jpg paths
    images = sorted(CACHE_DIR.glob("*.jpg"), reverse=True)[:24]
    return [str(p) for p in images]


def get_cached_images(limit: int | None = 24) -> list[str]:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    images = sorted(CACHE_DIR.glob("*.jpg"), reverse=True)
    if limit is not None:
        images = images[:limit]
    return [str(p) for p in images]
