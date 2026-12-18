import json

import pipeline
import vibe
from conftest import FakeOpenClaw, VALID_PROFILE, add_snapshot, jpeg_bytes, read_stream


def files(n, data=None):
    return [("photos", (f"p{i}.jpg", data or jpeg_bytes(), "image/jpeg")) for i in range(n)]


def save_preset(client, preset="calido_natural"):
    guidance = {k: vibe.PRESETS[preset][k] for k in vibe.GUIDANCE_FIELDS}
    response = client.post("/vibe", json={"preset": preset, "custom_text": "", "guidance": guidance})
    assert response.status_code == 200
    return response.json()


def test_vibe_settings_persist_and_latest_is_active(client):
    assert client.get("/vibe").json()["active"] is None

    first = save_preset(client, "minimalista")
    second = save_preset(client, "vibrante")

    active = client.get("/vibe").json()["active"]
    assert (active["id"], active["label"]) == (second["id"], "Vibrante y colorido")
    assert first["id"] < second["id"]


def test_vibe_preview_normalizes_custom_text_without_saving(client, monkeypatch):
    monkeypatch.setattr(pipeline, "call_openclaw", FakeOpenClaw({}))

    response = client.post("/vibe/preview", json={"preset": "minimalista", "custom_text": "más playa y menos ciudad"})

    assert response.status_code == 200
    assert response.json() == {
        "preset": "minimalista",
        "custom_text": "más playa y menos ciudad",
        "guidance": {
            "target_mood": "mood propio",
            "target_palette": "paleta propia",
            "editing_guidelines": "edición propia",
            "composition_guidelines": "composición propia",
            "avoid": "evitar esto",
        },
    }
    assert client.get("/vibe").json()["active"] is None


def test_vibe_save_rejects_invalid_input(client):
    response = client.post("/vibe", json={"preset": "nope", "custom_text": "", "guidance": {}})
    assert response.status_code == 400


def test_analyze_requires_saved_vibe_and_valid_snapshot(client, app_env):
    response = client.post("/analyze", files=files(1))
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "no_vibe"

    save_preset(client)
    add_snapshot(app_env, {"error": "All batches failed"})
    response = client.post("/analyze", files=files(1))
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "no_snapshot"


def test_analyze_enforces_photo_count_and_image_validity(client, app_env):
    save_preset(client)
    add_snapshot(app_env)

    assert client.post("/analyze", files=files(11)).status_code == 400
    assert client.post("/analyze", files=files(1, data=b"not an image")).status_code == 400
    assert client.post("/analyze-stories", files=files(6)).status_code == 400


def test_analyze_streams_progress_and_complete_result(client, app_env, monkeypatch):
    policy = save_preset(client)
    snapshot_id = add_snapshot(app_env)
    fake = FakeOpenClaw({i: 60 + 3 * i for i in range(1, 11)})
    monkeypatch.setattr(pipeline, "call_openclaw", fake)

    response = client.post("/analyze", files=files(10))

    events = read_stream(response)
    assert response.status_code == 200
    assert events[0] == {"type": "start", "photo_count": 10, "reused": []}
    assert sorted(e["photo_index"] for e in events if e["type"] == "photo") == list(range(1, 11))
    result = events[-1]["result"]
    assert events[-1]["type"] == "result"
    assert result["complete"] is True
    assert len(result["photo_recommendations"]) == 10
    assert (result["_meta"]["policy_id"], result["_meta"]["snapshot_id"]) == (policy["id"], snapshot_id)


def test_retry_uses_original_vibe_even_after_settings_change(client, app_env, monkeypatch):
    original = save_preset(client, "cinematografico")
    add_snapshot(app_env)
    monkeypatch.setattr(pipeline, "PHOTOS_PER_CALL", 1)
    monkeypatch.setattr(pipeline, "call_openclaw", FakeOpenClaw({1: 80, 2: 80}, fail={2}))
    first = read_stream(client.post("/analyze", files=files(2)))[-1]["result"]
    assert first["complete"] is False

    save_preset(client, "vibrante")
    retry_fake = FakeOpenClaw({1: 80, 2: 80})
    monkeypatch.setattr(pipeline, "call_openclaw", retry_fake)
    response = client.post(
        "/analyze",
        files=files(2),
        data={
            "policy_id": str(first["_meta"]["policy_id"]),
            "snapshot_id": str(first["_meta"]["snapshot_id"]),
            "reuse": json.dumps(first["photo_recommendations"]),
        },
    )

    events = read_stream(response)
    result = events[-1]["result"]
    assert events[0]["reused"] == [1]
    assert retry_fake.photo_calls == [[2]]
    assert result["complete"] is True
    assert result["_meta"]["policy_id"] == original["id"]
    assert all("VIBE OBJETIVO: Cinematográfico / moody" in p for p in retry_fake.prompts)


def test_old_snapshot_does_not_use_new_import_as_visual_reference(client, app_env, monkeypatch):
    save_preset(client)
    add_snapshot(app_env)
    (app_env.CACHE_DIR / ".cache-id").write_text("new-import")
    (app_env.CACHE_DIR / "photo.jpg").write_bytes(jpeg_bytes())
    seen = []

    async def fake_analyze(images, policy, snapshot, feed_paths, reused, on_event):
        seen.append(feed_paths)
        return {"complete": True}

    monkeypatch.setattr(pipeline, "analyze_feed", fake_analyze)
    read_stream(client.post("/analyze", files=files(1)))
    assert seen == [[]]


def test_incomplete_results_cannot_be_saved(client):
    response = client.post("/analyses", json={"result": {"complete": False}, "thumbnails": [], "type": "feed"})
    assert response.status_code == 409

    legacy = client.post("/analyses", json={"result": {"photo_recommendations": []}, "thumbnails": [], "type": "feed"})
    assert legacy.status_code == 200


def test_history_list_returns_three_previews_per_analysis(client):
    thumbs = [{"photo_index": i, "data": f"data:{i}"} for i in range(1, 6)]
    for _ in range(2):
        client.post("/analyses", json={"result": {"complete": True}, "thumbnails": thumbs, "type": "feed"})

    analyses = client.get("/analyses").json()["analyses"]

    assert [len(a["preview_thumbnails"]) for a in analyses] == [3, 3]
    assert [t["photo_index"] for t in analyses[0]["preview_thumbnails"]] == [1, 2, 3]


def test_existing_profile_file_becomes_initial_snapshot(tmp_path, monkeypatch):
    import importlib
    import sys

    monkeypatch.chdir(tmp_path)
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "feed_profile.json").write_text(json.dumps(VALID_PROFILE))
    sys.modules.pop("main", None)
    main = importlib.import_module("main")

    conn = main.get_db()
    try:
        snapshot = main.get_snapshot(conn)
    finally:
        conn.close()
    assert (snapshot["photo_count"], snapshot["profile"]["mood"]) == (24, "viajero")
