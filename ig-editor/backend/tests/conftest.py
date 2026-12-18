import asyncio
import importlib
import io
import json
import sys
from pathlib import Path

import pytest
from PIL import Image

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

VALID_PROFILE = {
    "score": 70,
    "color_palette": "tonos tierra",
    "mood": "viajero",
    "editing_style": "contraste suave",
    "overall_aesthetic": "feed de viajes cálido",
    "_generated_at": "2026-01-01T00:00:00+00:00",
    "_photo_count": 24,
}


def jpeg_bytes(color=(200, 120, 40), size=(64, 48)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="JPEG")
    return buf.getvalue()


def photo_reply(index: int, vibe_fit: int, feed_cohesion: int = 70, quality: int = 70) -> dict:
    return {
        "photo_index": index,
        "vibe_fit": vibe_fit,
        "feed_cohesion": feed_cohesion,
        "quality": quality,
        "feed_relation": "encaja",
        "vibe_reason": f"vibe {index}",
        "feed_reason": f"feed {index}",
        "quality_reason": f"calidad {index}",
        "adjustment_reason": f"ajustes {index}",
        "style_description": f"foto {index}",
        "brightness": index,
        "contrast": 0,
        "saturation": 0,
        "temperature": 0,
        "highlights": 0,
        "shadows": 0,
        "sharpness": 5,
    }


class FakeOpenClaw:
    """Stands in for pipeline.call_openclaw, answering from the photo indices in the prompt."""

    def __init__(self, scores: dict[int, int], fail: set[int] = frozenset(), reverse_delay: bool = False):
        self.scores = scores
        self.fail = set(fail)
        self.reverse_delay = reverse_delay
        self.photo_calls: list[list[int]] = []
        self.synthesis_calls = 0
        self.prompts: list[str] = []

    async def __call__(self, content, max_tokens, model=None, attempts=2):
        text = "\n".join(part["text"] for part in content if part["type"] == "text")
        self.prompts.append(text)
        indices = [int(line.split("=")[1].rstrip(":")) for line in text.splitlines() if line.startswith("FOTO NUEVA photo_index=")]
        if indices:
            self.photo_calls.append(indices)
            if self.reverse_delay:
                await asyncio.sleep(0.01 * (20 - indices[0]))
            failing = [i for i in indices if i in self.fail]
            if failing:
                from pipeline import AnalysisError
                raise AnalysisError("La IA tardó demasiado en responder")
            return {"photos": [photo_reply(i, self.scores[i]) for i in indices]}
        if "posting_order" in text:
            self.synthesis_calls += 1
            count = int(text.split("Grilla con las ")[1].split(" ")[0])
            return {
                "feed_aesthetic_summary": "resumen",
                "trend_analysis": "tendencia",
                "posting_order": [{"photo_index": i, "reason": f"pos {i}"} for i in range(count, 0, -1)],
                "posting_order_rationale": "lógica",
                "caption_ideas": ["caption"],
                "content_ideas": [{"idea": "idea", "description": "desc"}],
            }
        return {
            "target_mood": "mood propio",
            "target_palette": "paleta propia",
            "editing_guidelines": "edición propia",
            "composition_guidelines": "composición propia",
            "avoid": "evitar esto",
        }


@pytest.fixture
def app_env(tmp_path, monkeypatch):
    """Import main against an isolated data directory."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENCLAW_TOKEN", "test-token")
    (tmp_path / "data").mkdir()
    for name in ("main",):
        sys.modules.pop(name, None)
    main = importlib.import_module("main")
    conn = main.get_db()
    conn.execute("DELETE FROM feed_profiles")
    conn.execute("DELETE FROM vibe_policies")
    conn.commit()
    conn.close()
    return main


@pytest.fixture
def client(app_env):
    from fastapi.testclient import TestClient
    with TestClient(app_env.app) as c:
        yield c


def add_snapshot(main, profile=VALID_PROFILE) -> int:
    conn = main.get_db()
    try:
        main._insert_snapshot(conn, dict(profile))
        conn.commit()
        return conn.execute("SELECT MAX(id) FROM feed_profiles").fetchone()[0]
    finally:
        conn.close()


def read_stream(response) -> list[dict]:
    return [json.loads(line) for line in response.text.splitlines() if line.strip()]
