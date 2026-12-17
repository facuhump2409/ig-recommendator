import asyncio

import pytest

import pipeline
import vibe
from conftest import FakeOpenClaw, VALID_PROFILE, jpeg_bytes


def make_policy(preset="calido_natural", policy_id=1):
    guidance = {k: vibe.PRESETS[preset][k] for k in vibe.GUIDANCE_FIELDS}
    return {"id": policy_id, **vibe.build_policy(preset, "", guidance)}


SNAPSHOT = {"id": 7, "created_at": "2026-01-01", "photo_count": 24, "profile": VALID_PROFILE}


def run(photos, fake, monkeypatch, per_call=2, reuse=None, policy=None):
    monkeypatch.setattr(pipeline, "call_openclaw", fake)
    monkeypatch.setattr(pipeline, "PHOTOS_PER_CALL", per_call)
    events = []

    async def on_event(event):
        events.append(event)

    result = asyncio.run(pipeline.analyze_feed(photos, policy or make_policy(), SNAPSHOT, [], reuse, on_event))
    return result, events


@pytest.mark.parametrize("per_call", [1, 2, 3])
def test_ten_photos_are_analyzed_in_parallel_batches_and_ranked(monkeypatch, per_call):
    scores = {i: 50 + 4 * i for i in range(1, 11)}
    fake = FakeOpenClaw(scores, reverse_delay=True)

    result, events = run([jpeg_bytes() for _ in range(10)], fake, monkeypatch, per_call)

    assert result["complete"] is True
    assert result["failed_photos"] == []
    assert sorted(i for call in fake.photo_calls for i in call) == list(range(1, 11))
    assert max(len(call) for call in fake.photo_calls) == per_call
    assert fake.synthesis_calls == 1
    assert [r["photo_index"] for r in result["photo_recommendations"]] == list(range(10, 0, -1))
    assert all(r["brightness"] == r["photo_index"] for r in result["photo_recommendations"])
    # vibe_fit >= 70 (photos 5-10) reaches the include threshold; the fake synthesis orders 10..1.
    assert [o["photo_index"] for o in result["posting_order"]] == [10, 9, 8, 7, 6, 5]
    assert sorted(e["photo_index"] for e in events if e["type"] == "photo") == list(range(1, 11))
    assert result["_meta"]["policy_id"] == 1
    assert result["_meta"]["snapshot_id"] == 7
    assert result["_meta"]["rubric_version"] == vibe.RUBRIC_VERSION


def test_posting_order_follows_set_sequence_for_included_photos(monkeypatch):
    fake = FakeOpenClaw({1: 95, 2: 95, 3: 10})

    result, _ = run([jpeg_bytes() for _ in range(3)], fake, monkeypatch, per_call=1)

    # The fake synthesis orders photos 3, 2, 1; photo 3 is excluded by the rubric.
    assert [(o["photo_index"], o["position"]) for o in result["posting_order"]] == [(2, 1), (1, 2)]


def test_failed_photos_are_reported_and_retry_reuses_successful_results(monkeypatch):
    scores = {i: 70 + i for i in range(1, 5)}
    first = FakeOpenClaw(scores, fail={3})

    result, events = run([jpeg_bytes() for _ in range(4)], first, monkeypatch, per_call=1)

    assert result["complete"] is False
    assert result["failed_photos"] == [{"photo_index": 3, "error": "La IA tardó demasiado en responder"}]
    assert sorted(r["photo_index"] for r in result["photo_recommendations"]) == [1, 2, 4]
    assert {"type": "photo", "photo_index": 3, "status": "failed", "error": "La IA tardó demasiado en responder"} in events

    reuse = {r["photo_index"]: r for r in result["photo_recommendations"]}
    retry = FakeOpenClaw(scores)
    retried, _ = run([jpeg_bytes() for _ in range(4)], retry, monkeypatch, per_call=1, reuse=reuse)

    assert retry.photo_calls == [[3]]
    assert retried["complete"] is True
    assert [r["photo_index"] for r in retried["photo_recommendations"]] == [4, 3, 2, 1]
    assert [r["rank"] for r in retried["photo_recommendations"]] == [1, 2, 3, 4]


def test_missing_photo_in_batch_reply_fails_only_that_photo(monkeypatch):
    fake = FakeOpenClaw({1: 80, 2: 80})
    original = fake.__call__

    async def drop_second(content, max_tokens, model=None, attempts=2):
        reply = await original(content, max_tokens, model, attempts)
        if "photos" in reply:
            reply["photos"] = [p for p in reply["photos"] if p["photo_index"] != 2]
        return reply

    result, _ = run([jpeg_bytes(), jpeg_bytes()], drop_second, monkeypatch, per_call=2)

    assert result["complete"] is False
    assert result["failed_photos"] == [{"photo_index": 2, "error": "La IA omitió esta foto"}]


def test_prompts_carry_the_selected_vibe_and_feed_snapshot(monkeypatch):
    fake = FakeOpenClaw({1: 80})
    run([jpeg_bytes()], fake, monkeypatch, policy=make_policy("urbano_contrastado"))
    urbano_prompt = fake.prompts[0]
    fake2 = FakeOpenClaw({1: 80})
    run([jpeg_bytes()], fake2, monkeypatch, policy=make_policy("minimalista"))

    assert "VIBE OBJETIVO: Urbano y contrastado" in urbano_prompt
    assert vibe.PRESETS["urbano_contrastado"]["editing_guidelines"] in urbano_prompt
    assert "feed de viajes cálido" in urbano_prompt
    assert "VIBE OBJETIVO: Minimalista y limpio" in fake2.prompts[0]
    assert all("VIBE OBJETIVO: Urbano y contrastado" in p for p in fake.prompts)
